# supplier-check

Checks a Czech company before a payment: what the public registers say, which rule applies, and what was not checked.
Python standard library only. The tool never approves a supplier; a person decides.

## What it does

- Asks the tax administration SOAP service whether the company is published as an unreliable VAT payer and which bank accounts it has published.
- Reads an ARES company record passed in as a JSON file (`--ares`, optional).
- Applies rules S1-S4 in code. The same answers give the same result.
- Writes one card per company (text and JSON) and keeps the history in SQLite. A repeated check on the same day does not create duplicates.
- `index.html`: a Czech web page that looks up a company number in ARES straight from the browser.

## Rules

The rules are illustrative, not a company policy.

| Rule | Meaning | Goes to |
|---|---|---|
| S1 | Cannot be checked: the tax service did not answer, or does not know the number and there is no ARES record | buyer |
| S2 | Stop: published as unreliable, in liquidation, or ceased to exist | head of purchasing |
| S3 | Flag: not a registered VAT subject (ARES knows the company), or the account to be paid is not published | buyer |
| S4 | No flags found (never "reliable" or "safe to sign") | - |

## Flow

```mermaid
flowchart LR
  A[Company number<br>and account] --> B[VAT payer register]
  A --> C[ARES record]
  B --> D{Rules S1-S4}
  C --> D
  D --> E[Card: result and<br>what was not checked]
  D --> F[(SQLite history)]
  E --> G[A person decides<br>outside this repository]
```

## Run

```sh
python3 supplier.py rules
python3 supplier.py check 45274649
python3 supplier.py check 45274649 --account 123456-1234567890/0100 --ares ares.json
python3 supplier.py test-icos        # three sample company numbers
```

Cards go to `cards/`, the history to `data/supplier.sqlite` (both ignored by git). Requests to the tax service are limited to one per second.

Sample card (invented company and invented service answer, produced by the code):

```text
SUPPLIER RISK CARD: Example Supplier s.r.o.
ICO 12345678. Checked 2026-12-27T11:29:10+00:00 (UTC).
RESULT BY RULES (computed by code): S3: risk flag present. Send to the buyer.

VAT register: PLATCE_DPH, not listed as unreliable, 1 published account(s).
The account to be paid is NOT among the published accounts.
Note: the check digit of this company number does not match.

Not checked: ARES company register, insolvency register (ISIR), EU and Czech sanctions lists, owners, court registers, news.
VAT status and accounts change: check again before each payment. Card too old after 2027-01-26.
Illustrative rules, not an approval. A person decides.
```

## Web page

Open `index.html` in a browser, or serve the folder with any static host such as GitHub Pages.

- ARES allows requests from a browser, so the page shows the name, legal form, date of establishment, registered address, liquidation by name, dissolution date, and, as ARES reports them, VAT registration and an insolvency-register record.
- The tax administration service allows only its own origin, so reliability of the VAT payer and published accounts cannot be checked in the page; it links to the VAT register instead. By the rules the result stays S1 (or S2 for a dissolved company or one in liquidation).
- Records of natural persons are not displayed. Nothing is stored; only the company number is sent, and only to ARES.

## n8n schedule

`n8n/daily_check.json` runs every day at 08:41 (Europe/Prague): 20 public organisations, ARES, VAT register, rules, one row per organisation in an n8n data table.

1. Import the file in n8n.
2. In the node "Log to table" choose your own data table (columns `checked_at`, `ico`, `company`, `ares_status`, `vat_status`, `rule`).
3. Run once by hand, then activate.

It is a separate JavaScript version of the rules and does not call `supplier.py`: it covers S1, S2 and S4 (no account check) and also treats an active insolvency-register flag in ARES as S2.
The same workflow ran on its schedule in a local n8n on 27 December 2026. This export differs only in the workflow name and the table id, which you set in step 2.

## Tests

```sh
python3 -m unittest discover -s tests
```

11 tests, offline, with invented service answers.

## Status and limits

- The Python check was run against the live tax service on 27 December 2026 with outcomes S4, S2, S1 and S3 (account not in the list).
- `--ares` has been tested with invented data only.
- Not checked by any part of this project: the insolvency register itself (ISIR), EU and Czech sanctions lists, owners, court registers, news.
- Only legal entities are intended to be checked.

---

By Yaroslav Mykolaienko. Built with AI coding agents.
