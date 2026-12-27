# supplier-check

Checks a Czech company before you order from it or pay it: what the public registers say, which rule applies, and what was not checked. The tool never approves a supplier; a person decides.

**Who it is for:** a buyer (the person who picks suppliers and places orders), before signing or before a payment.

**Web page, nothing to install:** <https://viber-bober.github.io/supplier-check/> (in Czech). Type the company number, press **Zkontrolovat**.

## Links

| What | Where |
|---|---|
| Web page | <https://viber-bober.github.io/supplier-check/> |
| Code | <https://github.com/Viber-Bober/supplier-check> |
| List refresh runs | <https://github.com/Viber-Bober/supplier-check/actions> |
| Downloaded list | [data/unreliable_vat.json](data/unreliable_vat.json) |
| Company register ARES | <https://ares.gov.cz/> |
| VAT register, to check an account by hand | <https://adisspr.mfcr.cz/dpr/DphReg> |
| Insolvency register ISIR | <https://isir.justice.cz/> |
| n8n, Make, Power Automate, Copilot Studio, Zapier | private accounts, no public link |

## Words used here

| Word | Meaning |
|---|---|
| IČO | Czech company number, 8 digits. It is printed on the supplier's invoice or contract. A shorter number gets zeros on the left. |
| DIČ | Tax number: CZ followed by digits. You do not type it, ARES gives it. |
| DPH (VAT) | Value added tax. |
| VAT group | Several companies paying VAT under one shared tax number starting with CZ699. |
| Unreliable VAT payer | A payer that the tax administration has published on its list of unreliable payers. |
| ARES | State register of Czech companies, run by the Ministry of Finance. Free web service. |
| ISIR | Insolvency register. This project does not read it; it only sees the mark that ARES shows. |
| SOAP, JSON | Formats in which the tax service (SOAP) and ARES (JSON) answer a program. |
| SQLite | A database kept in one file. |
| IBAN | International form of a bank account number. |
| partial | Mark in the list file: only some companies were asked, so it can never give OK. |
| GitHub Actions, Refresh VAT list | GitHub's service that runs a script on a schedule; Refresh VAT list is the job of this project that downloads the list. |
| Node.js, osascript | Two programs that can run the JavaScript tests. |
| n8n data table | A simple table inside n8n where the workflow writes its rows. |
| n8n | A tool where a workflow is drawn as connected blocks and run on a schedule. |
| S1, S2, S3, S4 | Names of the four results. They are not grades. |
| Buyer, head of purchasing | The person who orders, and that person's manager. |

## How the parts connect

```text
CONNECTED (one chain)

  GitHub Actions (daily) --> list of unreliable payers --+
  ARES (asked at the moment of the check) ---------------+
                                                         v
  a person types an IČO ---------------------------> web page --> S1-S4 --> a person decides

STILL SEPARATE (nothing passes between these and the chain above)

  supplier.py        IČO --> ARES + tax service --> card file                   by hand
  n8n                20 organisations --> ARES + tax service --> n8n table      daily 08:41
  Make               one fixed IČO --> ARES --> result stays in Make            daily 12:43
  Power Automate A   invoice vs contract rules --> approval --> Excel log       by hand
  Power Automate B   Excel rows marked New --> approval --> Excel log           daily 12:50
  Copilot Studio     answers from its own files --> approval --> Excel log     when asked
  Zapier             ARES check by e-mail; a Telegram reminder                  Mondays
```

Power Automate A, B and Copilot Studio share one Excel log and one approvals inbox, nothing else. Their contracts are invented. Make, Zapier and the Copilot agent have their own rules and do not read the unreliable-payer list. n8n, Make, Power Automate, Copilot Studio and Zapier run in the author's accounts; only the n8n workflow has a copy in this repository.

Files in this repository:

| Part | Files | What it does |
|---|---|---|
| Web page | `index.html`, `vat.js` | You type an IČO. It asks ARES and compares both tax numbers with the daily list. Stores nothing. |
| Command line | `supplier.py` | You give an IČO, optionally the ARES record and the account to be paid. It asks the tax service directly and writes a card. |
| Daily check | `n8n/daily_check.json` | n8n checks 20 public organisations every day and writes one table row for each. Their company numbers are in the block **Firms**; change the list there. |
| List refresh | `vat_list.py`, `.github/workflows/vat-list.yml` | GitHub Actions downloads the list of unreliable payers once a day into `data/unreliable_vat.json`, which the web page reads. |
| Tests | `tests/` | Checks of the rules with invented data, no network. |

## Order of a check (web page)

1. You type the IČO.
2. The page asks ARES for: name, dissolution date, own DIČ, VAT group DIČ and the insolvency-register mark.
3. It downloads the daily list of unreliable payers and looks for both DIČ in it.
4. It shows the first row of this table that fits. A higher row always wins.

| If | Result | What to do |
|---|---|---|
| The company has ceased to exist, its name says "v likvidaci" (in liquidation), or its own or group DIČ is on the unreliable list (an older copy of the list counts too) | **S2** stop | Stop. Send to the head of purchasing. |
| ARES does not know the IČO or does not answer; or ARES shows an insolvency-register record; or the list could not be downloaded, is older than 72 hours or is incomplete | **S1** cannot be completed | Send to the buyer. Check an insolvency record in ISIR. |
| The company is not a VAT payer (ARES shows no DIČ or no VAT registration, or the tax service does not know the number) and it is not in an active VAT group | **S3** flag | Send to the buyer. |
| None of the above | **S4** no flags found | Not an approval. A person decides; check the bank account in the VAT register before paying. |

Membership in an active VAT group is noted on the result. It is not a warning.

ARES is asked at the moment of the check, so it is as fresh as ARES itself. To check a bank account by hand, open the [VAT register](https://adisspr.mfcr.cz/dpr/DphReg), type the digits of the DIČ (for a group member, the group DIČ) after CZ, press **Hledej** and look for the account under **Bankovní účty určené ke zveřejnění** (published bank accounts).

The page does **not** check bank accounts, sanctions lists, owners, courts or news.

Examples on 27 December 2026: ČEZ `45274649` gives S4; Letiště Praha `28244532` gives S4 with a VAT group note; Sberbank CZ `25083325` gives S2.

## One table for all three tools

The web page, `supplier.py` and the n8n workflow follow the table above, in the same order: S2, then S1, then S3, then S4. Two extras: `supplier.py` also gives S3 when the account to be paid (`--account`) is not published; the page and n8n do not check accounts. So S4 from the page or from n8n never means that an account was checked.

The rules were written for this project. They are not any company's purchasing policy.

## Run the command line tool

You need git and Python 3 (tested with 3.10); no other packages. Open a terminal (on a Mac: the **Terminal** app) and type the lines one by one. `git --version` and `python3 --version` show whether both are there. `cd` means "go into this folder".

```sh
git clone https://github.com/Viber-Bober/supplier-check.git
cd supplier-check
python3 supplier.py rules
python3 supplier.py check 28244532
python3 supplier.py check 28244532 --account 801812025/2700
python3 supplier.py test-icos
```

- `rules` prints the rules.
- `check` asks ARES and the tax service and writes the card; `28244532` gives S4 with the VAT group note, the same as the web page.
- `--account` is the account you are about to pay, as printed on the invoice: `prefix-number/bank`, `number/bank` or a Czech IBAN (the long international form starting with CZ).
- `--ares file.json` uses a saved ARES answer instead of asking ARES.
- `test-icos` checks three sample numbers (the last one, 99999999, does not exist).

The result is printed and also saved as `cards/<IČO>.txt` and `.json`; the history goes to `data/supplier.sqlite` (both ignored by git). Attach the card to the purchase request or send it to the person named in the result. Requests to the tax service are limited to one per second.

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

## When something fails

| What you see | What to do |
|---|---|
| Page: "IČO má 8 číslic" | Type 8 digits; add zeros on the left. |
| Page: "ARES neodpověděl" (ARES did not answer) | Try again in a few minutes. Until then the company is not checked. |
| Page: "seznam se nepodařilo stáhnout" (list not downloaded, with HTTP codes) | Try again in a few minutes. If it stays, check the DIČ in the VAT register: <https://adisspr.mfcr.cz/dpr/DphReg>. |
| Page: "seznam je zastaralý" (list too old) | Check the DIČ in the VAT register and tell the page owner (the repository owner), who starts **Refresh VAT list** in GitHub Actions. |
| `ICO must be 8 digits` or `account format: ...` | Fix the value you typed. |
| Card says `VAT register: not checked (...)` | The tax service did not answer. Run the same command later. |

## Web page details

- The page downloads the daily list from two addresses: `data/unreliable_vat.json` on the same site and [the file on main](https://raw.githubusercontent.com/Viber-Bober/supplier-check/main/data/unreliable_vat.json). The newest usable copy wins, so one refusing address does not matter.
- Why a copy and not a direct question: the browser cannot ask the tax service itself. So the page cannot see published bank accounts.
- Only ARES receives the IČO you type. The page stores nothing and hides records of natural persons.
- "OK" about the list means only that the DIČ is not on the list of unreliable payers.
- Open it locally: serve the folder with any static web server, or use the public address above.

### List refresh

Run `python3 vat_list.py` or start **Refresh VAT list** in GitHub Actions. The workflow runs daily at 04:17 UTC and on changes to the script or the workflow on main. It needs permission to push the JSON to main.

The script calls [the Czech tax administration SOAP service](https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP) with `getSeznamNespolehlivyPlatce`. The file holds the retrieval time (`generated_at`), source URL, count and sorted DIČ without CZ (8 digits, or 9 digits starting with 699 for VAT groups). If the service rejects the request, the script asks only about the companies listed in `n8n/daily_check.json` (own and group DIČ) and marks the file `partial`; such a file can report a listed company but never gives OK. Any broken or empty answer leaves the old file in place.

## Daily check in n8n

Blocks, left to right: schedule (08:41 Europe/Prague), list of 20 IČO, ARES, sort the answers, build one request, VAT register, rules, write rows to a data table.

1. In n8n choose Import from file and pick `n8n/daily_check.json`.
2. Open the block **Log to table** and choose your own data table with columns `checked_at`, `ico`, `company`, `ares_status`, `vat_status`, `rule`.
3. Press **Execute** once, then **Publish**.

It is a separate JavaScript version of the rules and does not call `supplier.py`. The current code was run by hand in a local n8n on 27 December 2026 (20 rows: 19 S4, 1 S2).

## Tests

```sh
python3 -m unittest discover -s tests
cat vat.js tests/vat.js | node   # also checks the two list addresses
```

The second command needs Node.js. On macOS without it: `cat vat.js tests/vat.js | osascript -l JavaScript -` (skips the two-address checks).

## Status and limits

- On 27 December 2026 the Python check was run against the live tax service and real ARES records of three companies.
- Not checked by any part of this project: the insolvency register itself (ISIR), EU and Czech sanctions lists, owners, court registers, news.
- Only legal entities are intended to be checked.

---

By Yaroslav Mykolaienko. Built with AI coding agents.
