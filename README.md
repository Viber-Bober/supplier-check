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

Terms: **IČO** is the 8-digit company number. **DIČ** is the tax number (CZ plus digits). **DPH** is VAT. **ARES** is the state register of economic subjects run by the Ministry of Finance. A **VAT group** is several firms paying VAT under one shared number (CZ699...). **ISIR** is the insolvency register. **S1-S4** are the names of the four results.

Order of work:

1. You enter an IČO.
2. From ARES come the name, dissolution date, own DIČ (`dic`), VAT group DIČ (`dicSkDph`) and the insolvency-register flag.
3. Both DIČ are compared with the tax administration's unreliable-payer data (the page uses a daily copy of the list, `supplier.py` asks the service directly).
4. The result comes from the table. When several rows apply, the higher one wins.

Web page (`decide` in `vat.js`):

| If | Result | What to do |
|---|---|---|
| The firm has ceased to exist, its name says "v likvidaci", or its own or group DIČ is on the unreliable list (an older copy counts too) | S2 stop | Stop, send to the head of purchasing |
| ARES does not know the IČO or does not answer; or ARES reports an insolvency-register record; or the list is missing, older than 72 hours or incomplete, so the DIČ cannot be checked | S1 cannot be completed | Send to the buyer; check ISIR if there is a record |
| ARES has no DIČ (or the number is not in the VAT register) and the firm is not in an active VAT group | S3 flag | Send to the buyer |
| None of the above | S4 no flags found | Not an approval: a person decides |

Membership in an active VAT group is noted, not flagged. The page does **not** check bank accounts.

The other two versions of the rules differ:

- `supplier.py` needs the ARES record as a file (`--ares`) to know the dissolution date and the VAT group. It also gives S3 when the account to be paid (`--account`) is not among the published accounts, and S1 when the number is unknown and there is no ARES record. It does not look at the insolvency-register flag.
- The n8n workflow gives only S1, S2 and S4. It treats the insolvency-register flag as S2 and does not look at the dissolution date.

These rules are not the policy of any particular company. The result is not an approval. A person decides.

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
Not the policy of any company and not an approval. A person decides.
```

## Web page

Open `index.html` in a browser, or serve the folder with any static host such as GitHub Pages.

- ARES allows requests from a browser, so the page shows the name, legal form, date of establishment, registered address, liquidation by name, dissolution date, and, as ARES reports them, VAT registration and an insolvency-register record.
- The page downloads the daily list from two addresses: `data/unreliable_vat.json` on the same site and [the file on main](https://raw.githubusercontent.com/Viber-Bober/supplier-check/main/data/unreliable_vat.json). The newest usable copy wins, so one refusing address does not matter. If neither works, or the copy is too old, the page says why (HTTP code, or age in hours). The browser matches the ARES DIČ locally, preserving leading zeros. Only ARES receives the entered IČO. The page stores no results and hides records of natural persons.
- A match triggers S2 even in an older snapshot. Dissolution and liquidation also take precedence. An active ARES insolvency warning still asks the buyer to check ISIR (S1 unless S2 applies).
- With no DIČ and no active VAT group the page reports a non-payer according to ARES (S3). Only a complete list up to 72 hours old can give OK for an eligible DIČ absent from the list. A partial list keeps listed matches (S2) and fresh explicit unregistered results (S3). Every other partial result goes to the buyer (S1), including a covered NE. Missing, invalid, future or stale data cannot give OK. OK concerns the list only. It does not confirm VAT registration, check published accounts or approve payment.

### VAT updates

Run `python3 vat_list.py` or start **Refresh VAT list** in GitHub Actions. The workflow runs daily at 04:17 UTC and on changes to the script or workflow on main. It needs permission to push the JSON to main. Until the first successful publication the page can still show ARES results.

The script calls [the Czech tax administration SOAP service](https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP) using `getSeznamNespolehlivyPlatce`. The file contains the UTC retrieval time (`generated_at`), source URL, unique count and sorted DIČ strings without CZ. All arrays keep only eight-digit DIČs and nine-digit VAT group DIČs starting with 699. Other formats return unknown (S1) on the page. A successful refresh changes the timestamp even if membership stays the same.

If the service rejects the operation, the script reads the Firms list in `n8n/daily_check.json`, resolves DIČs (own and VAT group) through ARES and calls `getStatusNespolehlivyPlatce`. A partial snapshot sets `partial` to true. Only returned DIČs appear in `covered`. An explicit NENALEZEN goes into `unregistered` (S3). A partial result can have zero matches if valid statuses were returned. Missing service status, unknown or malformed payer rows, empty replies, parsing failures and transport errors abort before replacement.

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
cat vat.js tests/vat.js | node   # also checks the two list addresses
```

Offline fixtures cover the Python checks and browser decisions. The second command uses Node.js. On macOS use `cat vat.js tests/vat.js | osascript -l JavaScript -` instead.

## Status and limits

- The Python check was run against the live tax service on 27 December 2026 with outcomes S4, S2, S1 and S3 (account not in the list).
- `--ares` has been tested with invented data only.
- Not checked by any part of this project: the insolvency register itself (ISIR), EU and Czech sanctions lists, owners, court registers, news.
- Only legal entities are intended to be checked.

---

By Yaroslav Mykolaienko. Built with AI coding agents.
