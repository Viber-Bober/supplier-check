# Supplier invoice matching in SQL (SQLite)

A local SQLite version of the storage and three-way match of a purchasing demo: each invoice is
checked against the purchase order, the goods receipt and the contract. The demo itself was built
with Excel and Power Automate; its flows are not in this repository, and this folder does not
connect to them. All companies, contracts and numbers are invented test data. Written with an AI
assistant (Claude).

## Run

Python 3 with SQLite 3.33 or newer, no other packages. Run from this folder (`sql/`).

```sh
python3 run.py                     # replay the recorded test runs
python3 -m unittest -v test_match  # 20 tests
```

`python3 run.py --db demo.db` also keeps the database (the file must not exist yet).

## Files

The demo's steps are numbered PR0 to PR7. The "Flow it mirrors" column uses these numbers.

| File | What it does | Flow it mirrors |
|---|---|---|
| `schema.sql` | 6 tables with keys and checks | Excel sheets |
| `intake.sql` | adds one invoice, sets the supplier check | PR4, invoice intake |
| `match.sql` | CTEs, joins, `GROUP BY` sums, a window `SUM`, then `UPDATE` | PR5, three-way match |
| `receipt_rules.sql` | triggers: refuse a receipt above the order, mark the order received | PR3, goods receipt |
| `scenario.json` | test orders, receipts, decisions, expected results | |
| `invoices/` | 23 invented invoices in ISDOC, the Czech XML invoice format | |
| `run.py`, `test_match.py` | ISDOC parsing, replay, tests | |

Match codes: `NO-ORDER`, `WRONG-SUPPLIER`, `WRONG-CONTRACT`, `PRICE-DIFF`,
`QTY-OVER-ORDER`, `QTY-OVER-RECEIVED`, `NewSupplier`, `AccountChanged`, `Exception`,
plus waiting for goods receipt. Intake also stops duplicates and files that need a person.

The window sum makes invoices earlier in the same run count against the order. The flow
once passed two invoices for the same goods and needed run variables to fix that.

## Result of the replay

22 of 22 results are as expected under the current rules. 13 equal the result recorded
from Power Automate. 9 differ because a rule (contract owner, cumulative
`QTY-OVER-ORDER`) was added after that run; in one of them (2026-0159) the flow also had
the defect above.

## Not covered

Supplier onboarding (PR0), purchase requests and spend approval (PR1), order creation
(PR2), the approval cards, the registry check before payment (PR6, Make) and marking as
paid (PR7).

## Limits

- Orders, receipts, supplier and decisions are typed in by hand from the notes of the test
  runs, not exported from the Excel register. Only the invoices are real input files of
  those runs, and their content is invented.
- Approval decisions must be given before the run. In the flow they arrive during it. An
  undecided exception holds its quantity, and invoices flagged because of it are not
  re-checked after a later rejection.
- It is a replay, not a working register: no command for a new invoice or a decision,
  one user, no concurrent runs.
- As in the flow, `QTY-OVER-RECEIVED` has no rounding tolerance, so decimal quantities
  can be flagged by mistake (there is a test that shows it).
