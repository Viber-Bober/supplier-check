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
- The page downloads [the snapshot on main](https://raw.githubusercontent.com/Viber-Bober/supplier-check/main/data/unreliable_vat.json) directly. This works independently of Pages rebuilds after automated commits. The browser matches the ARES DIČ locally, preserving leading zeros. Only ARES receives the entered IČO. The page stores no results and hides records of natural persons.
- A match triggers S2 even in an older snapshot. Dissolution and liquidation also take precedence. An active ARES insolvency warning still asks the buyer to check ISIR (S1 unless S2 applies).
- With no DIČ the page reports a non-payer according to ARES (S3). Only a complete list up to 72 hours old can give OK for an eligible DIČ absent from the list. A partial list keeps listed matches (S2) and fresh explicit unregistered results (S3). Every other partial result goes to the buyer (S1), including a covered NE. Missing, invalid, future or stale data cannot give OK. OK concerns the list only. It does not confirm VAT registration, check published accounts or approve payment.

### VAT updates

Run `python3 vat_list.py` or start **Refresh VAT list** in GitHub Actions. The workflow runs daily at 04:17 UTC and on changes to the script or workflow on main. It needs permission to push the JSON to main. Until the first successful publication the page can still show ARES results.

The script calls [the Czech tax administration SOAP service](https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP) using `getSeznamNespolehlivyPlatce`. The file contains the UTC retrieval time (`generated_at`), source URL, unique count and sorted DIČ strings without CZ. All arrays keep only eight-digit DIČs and nine-digit VAT group DIČs starting with 699. Other formats return unknown (S1) on the page. A successful refresh changes the timestamp even if membership stays the same.

If the service rejects the operation, the script reads the Firms list in `n8n/daily_check.json`, resolves DIČs through ARES and calls `getStatusNespolehlivyPlatce`. A partial snapshot sets `partial` to true. Only returned DIČs appear in `covered`. An explicit NENALEZEN goes into `unregistered` (S3). A partial result can have zero matches if valid statuses were returned. Missing service status, unknown or malformed payer rows, empty replies, parsing failures and transport errors abort before replacement.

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
cat vat.js tests/vat.js | node
```

Offline fixtures cover the Python checks and browser decisions. The second command uses Node.js. On macOS use `cat vat.js tests/vat.js | osascript -l JavaScript -` instead.

## Status and limits

- The Python check was run against the live tax service on 27 December 2026 with outcomes S4, S2, S1 and S3 (account not in the list).
- `--ares` has been tested with invented data only.
- Not checked by any part of this project: the insolvency register itself (ISIR), EU and Czech sanctions lists, owners, court registers, news.
- Only legal entities are intended to be checked.

---

By Yaroslav Mykolaienko. Built with AI coding agents.
