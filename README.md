# Supplier check and purchasing from request to payment

**What it is:** tools that check a Czech company by its IČO (company ID number) in public registers before an order or a payment, and run a purchase from the request through the order, goods receipt and invoice to marking it as paid. A person always decides.

- This description is as of 28 December 2026.
- The company check works with real public registers.
- In the purchasing chain **all companies, contracts, amounts and invoices are made up (test data)**. No money is sent anywhere.
- Author: Yaroslav Mykolaienko. The code and the flows were built with the help of AI agents.

**Web page, nothing to install:** <https://viber-bober.github.io/supplier-check/>

## Contents

1. [Two parts and what is not connected between them](#1-two-parts-and-what-is-not-connected-between-them)
2. [Who uses it and when](#2-who-uses-it-and-when)
3. [Diagram: what is linked to what](#3-diagram-what-is-linked-to-what)
4. [Part A: company check](#4-part-a-company-check)
5. [Part B: purchasing from request to payment](#5-part-b-purchasing-from-request-to-payment)
6. [How to upload an ISDOC invoice](#6-how-to-upload-an-isdoc-invoice)
7. [Invoice rules and statuses](#7-invoice-rules-and-statuses)
8. [Assistant in Copilot Studio](#8-assistant-in-copilot-studio)
9. [When something does not work](#9-when-something-does-not-work)
10. [What the system does not do, what is not connected and what is not verified](#10-what-the-system-does-not-do-what-is-not-connected-and-what-is-not-verified)
11. [Settings in each system (screenshots)](#11-settings-in-each-system-screenshots)
12. [Glossary](#12-glossary)
13. [Files and tests](#13-files-and-tests)

## 1. Two parts and what is not connected between them

| Part | What it does | Where it runs | Can be run from this repository |
|---|---|---|---|
| **A. Company check** | by IČO, finds what the registers say about the company and gives a result from S1 to S4 | web page, the `supplier.py` program, n8n, Make | yes: web page, program, n8n |
| **B. Purchasing and assistant** | request, order, goods receipt, invoice, matching, payment; the assistant explains why an invoice is stuck | Power Automate, Excel, Approvals, Copilot Studio in the author's account | no: the flows are not in the repository |

**Parts A and B are not connected.** A check result from part A does not move into purchasing by itself.

## 2. Who uses it and when

| Who | When | What they do |
|---|---|---|
| Buyer (chooses suppliers and orders) | before a contract, an order or a payment | enters the IČO on the web page |
| Employee | needs to buy something | starts PR1 |
| Approver | gets a card in Approvals | clicks Approve or Reject |
| Buyer | after the request is approved | starts PR2; a new supplier is added with PR0 |
| Warehouse | the goods have arrived | starts PR3 |
| Accountant | an invoice has come in | starts PR4, then PR5; PR6 before payment, PR7 after payment |

PR0 to PR7 are Power Automate flows (a flow is a chain of automatic steps). In testing, one account plays all these roles, and the approvals were clicked by an AI agent during the test (the comment starts with `TEST by Claude`).

## 3. Diagram: what is linked to what

Solid line: connected and tested. Dashed line: not connected or not verified.

<p><img src="docs/img/schema_nakup.png" width="480" alt="Purchasing diagram: Power Automate flows PR0 to PR7, Excel sheets, approvals in Approvals, the assistant in Copilot Studio and the separate company check (web, Python, n8n, Make)."></p>

### Which part does what and how data is passed

| Part | Responsible for | Takes data from | Passes it to |
|---|---|---|---|
| Web page (`index.html`, `vat.js`) | check of one IČO | ARES (the state register of companies), the file with the list of unreliable VAT payers | the screen only |
| GitHub Actions (`vat_list.py`) | refreshes the list of unreliable VAT payers | tax administration | `data/unreliable_vat.json` |
| `supplier.py` | check of an IČO and a bank account from the command line | ARES, tax administration | files `cards/<IČO>.txt` and `.json`, history in `data/supplier.sqlite` |
| n8n | checks 20 state-owned and large organisations every day | ARES, VAT register | a table in n8n |
| Make (2 scenarios) | check of a company and an account; a daily query about one company | ARES, VAT register | stays in Make |
| Power Automate PR0 to PR7 | the purchasing process itself | what a person types in, and the invoice file | one Excel workbook: sheets `Suppliers`, `Requests`, `Orders`, `Receipts`, `Invoices` |
| Approvals | a person's decision | a card from PR1, PR5, PR6 | back to the flow and to Excel |
| Copilot Studio | answers questions about invoices and rules | Excel sheets, uploaded files with rules | an answer in the chat; on request, its own approval written to the `Log` sheet |

## 4. Part A: company check

### What to enter

| What | Format | Where to find it |
|---|---|---|
| **IČO** | 8 digits; add zeros on the left to a shorter number | the supplier's invoice or contract |
| **Account** (`supplier.py` only, option `--account`) | `prefix-number/bank code`, `number/bank code` or a Czech IBAN | the invoice you are about to pay |

You do not enter the DIČ (tax ID); ARES provides it.

### Result: what it means and who to hand it to

The rules are read from top to bottom. **The first one that applies wins**, so S2 is stronger than S1, and S1 is stronger than S3.

| Order | If | Result | What to do and who to hand it to |
|---|---|---|---|
| 1 | the company has ceased to exist, or its name contains "v likvidaci" (in liquidation), or its own or group DIČ is on the list of unreliable VAT payers (an older copy of the list also counts) | **S2** stop | stop and hand over to the **head of purchasing** |
| 2 | ARES does not know the IČO or did not answer; or ARES has an insolvency record; or the list is missing, older than 72 hours or incomplete | **S1** cannot be completed | hand over to the **buyer**; verify the insolvency record in ISIR (the insolvency register) |
| 3 | the company is not a VAT payer and is not in an active VAT group (`supplier.py`: also when the account given with `--account` is not published) | **S3** flag | hand over to the **buyer** |
| 4 | none of the above | **S4** no warning signs | **this is not an approval**: a person decides about the supplier and verifies the account before payment |

Membership in an active VAT group is not a warning by itself; the result only gets a note.

Examples (state of the registers on 27 December 2026): ČEZ `45274649` gives S4. Letiště Praha (Prague Airport) `28244532` gives S4 with a note about the VAT group. Sberbank CZ `25083325` gives S2 because it is in liquidation.

S4 from the web page or from n8n never means that the bank account has been checked.

### Where the data comes from and how often it is refreshed

| Data | Source | When it is read or refreshed |
|---|---|---|
| company, DIČ, end date, insolvency mark | [ARES](https://ares.gov.cz/) | at the moment of the check |
| list of unreliable VAT payers for the web page | [tax administration service](https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP) | GitHub Actions once a day at 04:17 UTC (05:17 in Prague in winter) |
| VAT payer and published accounts | [VAT register](https://adisspr.mfcr.cz/dpr/DphReg) | `supplier.py`, n8n and Make ask on every run; only `supplier.py` and Make check published accounts, n8n only gets the VAT payer status |
| 20 organisations in n8n | ARES and VAT register | every day at 08:41 (Prague) |
| one company in Make | ARES | every day at 12:43 |

### Steps between input and result (web page)

1. You enter the IČO and click **Check**.
2. The page asks ARES for the name, the end date, the company's DIČ, the VAT group DIČ and the insolvency mark.
3. It downloads the daily list of unreliable VAT payers and looks for both DIČ in it.
4. It shows the first row of the rules table that applies.

### How to run it yourself

**Web:** open <https://viber-bober.github.io/supplier-check/>, enter an IČO, click **Check**.

**Command-line program** (needs git and Python 3, tested with 3.10; on a Mac use the **Terminal** app). Enter the commands one at a time:

```sh
git clone https://github.com/Viber-Bober/supplier-check.git
```

```sh
cd supplier-check
```

```sh
python3 supplier.py rules
```

```sh
python3 supplier.py check 28244532
```

```sh
python3 supplier.py check 28244532 --account 801812025/2700
```

```sh
python3 supplier.py test-icos
```

`rules` prints the rules, `check` asks ARES and the tax administration and saves a card to the `cards/` folder, `test-icos` checks three sample numbers (the last one, `99999999`, does not exist). The option `--ares file.json` uses a saved ARES answer.

**Daily check in n8n:**

1. In n8n choose Import from file and pick `n8n/daily_check.json`.
2. In the **Log to table** block choose your own table with the columns `checked_at`, `ico`, `company`, `ares_status`, `vat_status`, `rule`.
3. Press **Execute** once, then **Publish**.

The list of 20 IČO is in the **Firms** block.

### Two scenarios in Make

| Scenario | Start | Input | Output |
|---|---|---|---|
| company and account | by hand; it is switched off | IČO and IBAN | S1 to S4, whether the account is published (Yes/No), time of the check |
| ARES query | by itself every day at 12:43 | one fixed IČO | found / not found / ARES unavailable |

Test runs of the first scenario: `47114983` gives S4, `25083325` gives S2, `99999999` gives S1. The results stay in Make and are not written to Excel.

## 5. Part B: purchasing from request to payment

The flows run in the author's Power Automate account. Only someone with access to that account can start them: **Power Automate → My flows → flow name → Run → fill in the fields → Run flow**. The result is checked in the Excel workbook.

The field names in the flows are given exactly as they are.

| Flow | Who | What they enter (fields) | What happens | How to verify |
|---|---|---|---|---|
| **PR0** new supplier (**not verified: the flow has never been run**) | buyer | `Supplier ICO`, `Supplier name`, `VAT ID (DIC)`, `Bank account (IBAN) approved by buyer` | a row in `Suppliers`; an IČO that is already there stops the flow | a new row in `Suppliers` |
| **PR1** request | employee | `What (item or service)`, `Quantity`, `Needed by`, `Purpose`, `Estimate CZK (optional)` | a request with status `Pending`, an approval card, then `Approved` or `Rejected`; the form has no supplier field | a row in `Requests`; the request number starts with `PR-` |
| **PR2** order | buyer | `RequestID`, `Supplier ICO`, `Unit price CZK without VAT`, `Quantity (empty = as requested)`, `Contract number (optional)` | only for an approved request; the supplier's IČO is entered here for the first time; the supplier must be in `Suppliers` and must not have `S2` | a row in `Orders` (the number starts with `PO-`), the request becomes `Ordered` |
| **PR3** goods receipt | warehouse | `PO number`, `Accepted quantity`, `Delivery note number` | a row in `Receipts`, the order becomes `Received`; it does not accept more than was ordered. Takes about 1 to 2 minutes | a row in `Receipts` |
| **PR4** invoice intake | accountant | `Invoice file (.isdoc)` | a row in `Invoices` with statuses `NotStarted` and `Unpaid` | see [section 6](#6-how-to-upload-an-isdoc-invoice) |
| **PR5** matching | accountant | nothing, just `Run` | processes all `NotStarted` invoices; see [the rules](#7-invoice-rules-and-statuses). Measured: from 1 to 7 minutes | columns `ApprovalStatus`, `PaymentStatus`, `Comment` |
| **PR6** check before payment | accountant, right before payment | `InvoiceKey (ICO\|number)` | writes `REQUESTED` and waits for the register result; `S4` and a published account give `ReadyToPay`, otherwise a pause and an approval | `PaymentStatus` |
| **PR7** mark as paid | accountant | `InvoiceKey (ICO\|number)`, `Paid on` | only for `ReadyToPay` with a check made today: status `Paid` | `PaymentStatus`, `PaidAt` |

`InvoiceKey` is the IČO, a vertical bar and the invoice number:

```text
00000000|2026-0148
```

**Where PR2 gets S2 from:** from the `CheckRule` column on the `Suppliers` sheet. No flow writes a check result there (PR0 writes only `REQUESTED`), and Make is not connected to Excel, so only a person can put `S2` there. Any other value, including `REQUESTED` or an empty one, does not stop the order.

**PR6 and the registers:** for now nothing writes the register result automatically (Make is not connected to Excel). In testing, the values were typed into the invoice row by hand: `AccountPublished` (`Yes`), `CheckedAt` (`'2026-12-28 10:15`, Prague time, with an apostrophe, not older than the start of PR6) and `CheckRule` (`S4`) last. This is a stand-in for testing, not a real check.

**Order of PR4 and PR5:** start PR5 when the PR4 run shows `Succeeded`; in testing PR4 ran from 47 s to 2 min 12 s. Verified: a new invoice, and three invoices in a row, got `MATCH-OK` this way. If you start PR5 while PR4 is still running, it skips that invoice without any message; only the next PR5 run picks it up.

The chain PR1 to PR7 was walked through with real runs on 27 December 2026 up to the status `Paid`; an independent test on 28 December passed 8 cases with the correct result.

## 6. How to upload an ISDOC invoice

ISDOC is a Czech XML format for electronic invoices. A file with the `.isdoc` extension is **uploaded with a button in PR4** (it is not placed in a folder or dropped into the assistant's chat).

1. Open Power Automate, **My flows**, the flow **PR4 - Invoice intake (ISDOC)**.
2. Click **Run** at the top.
3. In the **Run flow** panel choose the file in the **Invoice file (.isdoc)** field.
4. Click **Run flow**.
5. Wait until the PR4 run shows `Succeeded` (in testing 47 s to 2 min 12 s). Do not start PR5 earlier.
6. Open the Excel workbook, sheet **Invoices**: a row `Unpaid` / `NotStarted` appears.
7. Then start PR5.

A screenshot of the panel is in [section 11](#power-automate).

### What the invoice must contain

Required: the supplier's IČO, the invoice number and the amount to pay. Without them the flow ends with `NEEDS_HUMAN`. To pass matching, the invoice must also carry the number of an existing order.

| Data | Element in ISDOC |
|---|---|
| supplier's IČO | `AccountingSupplierParty` → `PartyIdentification/ID` |
| supplier's name | `AccountingSupplierParty` → `PartyName/Name` |
| invoice number, issue date | `Invoice/ID`, `Invoice/IssueDate` |
| order number | `OrderReferences/OrderReference/ExternalOrderID` |
| contract number | `ContractReferences/ContractReference/ID` |
| quantity, unit price | `InvoiceLine/InvoicedQuantity`, `InvoiceLine/UnitPrice` |
| amount without VAT, amount to pay | `LegalMonetaryTotal/TaxExclusiveAmount`, `PayableAmount` |
| due date, account, variable symbol (payment reference) | `PaymentMeans` → `PaymentDueDate`, `IBAN`, `VariableSymbol` |

<details>
<summary>Sample test file (all data is made up)</summary>

```xml
<?xml version="1.0" encoding="utf-8"?>
<Invoice xmlns="http://isdoc.cz/namespace/2013" version="6.0.1">
<DocumentType>1</DocumentType><ID>2026-0900</ID><IssueDate>2026-12-28</IssueDate>
<AccountingSupplierParty><Party><PartyIdentification><ID>00000000</ID></PartyIdentification><PartyName><Name>Beta Montaz</Name></PartyName></Party></AccountingSupplierParty>
<OrderReferences><OrderReference id="o1"><SalesOrderID>TEST</SalesOrderID><ExternalOrderID>PO-000000-000000</ExternalOrderID></OrderReference></OrderReferences>
<ContractReferences><ContractReference id="c1"><ID>C-102</ID></ContractReference></ContractReferences>
<InvoiceLines><InvoiceLine><ID>1</ID><InvoicedQuantity unitCode="ks">5</InvoicedQuantity><LineExtensionAmount>210</LineExtensionAmount><UnitPrice>42</UnitPrice><Item><Description>Test</Description></Item></InvoiceLine></InvoiceLines>
<LegalMonetaryTotal><TaxExclusiveAmount>210</TaxExclusiveAmount><TaxInclusiveAmount>254.1</TaxInclusiveAmount><PayableAmount>254.1</PayableAmount></LegalMonetaryTotal>
<PaymentMeans><Payment><PaidAmount>254.1</PaidAmount><PaymentMeansCode>42</PaymentMeansCode><Details><PaymentDueDate>2027-01-28</PaymentDueDate><ID>0</ID><BankCode>0000</BankCode><IBAN>CZ0000000000000000000000</IBAN><VariableSymbol>20260900</VariableSymbol></Details></Payment></PaymentMeans>
</Invoice>
```

Before uploading, replace `PO-000000-000000` with the number of an order from the `Orders` sheet that still has free quantity, and change `ID` and `VariableSymbol`. The same IČO and invoice number a second time give `DUPLICATE`.

</details>

## 7. Invoice rules and statuses

### At intake (PR4), column `CheckStatus`

The first one that applies wins:

| Order | If | Value |
|---|---|---|
| 1 | the invoice has more than one item line | `Exception` |
| 2 | the supplier is not in `Suppliers` | `NewSupplier` |
| 3 | the IBAN matches the approved one | `Known` |
| 4 | the IBAN is different | `AccountChanged` |

### At matching (PR5)

1. The order exists but **nothing from it has been received**: the invoice waits (`OnHold`, note `Waiting for goods receipt`), and no approval card is created. **Who acts:** the warehouse records the receipt with PR3; then run PR5 again. The invoice stays in `ApprovalStatus` = `NotStarted`, so the next PR5 run takes it again (verified: after PR3 it came out `MATCH-OK`).
2. Otherwise all reasons from the table below are collected. **No reason:** `NotNeeded`, note `MATCH-OK`, nobody approves anything.
3. **At least one reason:** **one card in Approvals with all the reasons at once** is created (the reasons have no order). **Who acts:** the approver. `Approve` → `Approved` / `Unpaid`. `Reject` → `Rejected` / `OnHold`, the invoice goes back to the supplier (a person does that, the flow sends nothing).

| Code | Condition |
|---|---|
| `NO-ORDER` | the order number from the invoice is not in `Orders` |
| `WRONG-SUPPLIER` | the order was placed with a different supplier (different IČO) |
| `WRONG-CONTRACT` | the contract on the invoice differs from the contract in the order, or belongs to another supplier |
| `PRICE-DIFF` | the unit price differs from the order |
| `QTY-OVER-ORDER` | this invoice together with earlier ones exceeds the ordered quantity |
| `QTY-OVER-RECEIVED` | this invoice together with earlier ones exceeds the received quantity |
| `NewSupplier` | the supplier is not in `Suppliers` |
| `AccountChanged` | the account on the invoice differs from the account in `Suppliers` |
| `Exception` | the invoice has more than one item line; a person must check it |

### Before payment (PR6)

`ReadyToPay` is set only when `CheckRule = S4` **and** `AccountPublished = Yes`. Otherwise `OnHold`, note `PAUSED: registry ...` and a `Payment paused` card for the approver: `Approve` = keep the invoice, sort it out with the supplier and check again; `Reject` = return the invoice.

In this step the codes mean: S1 no reliable answer from ARES or the VAT register, or an active insolvency record; S2 the company has ceased to exist, is in liquidation or is an unreliable VAT payer; S3 the company is not in the VAT register; S4 no warnings.

### Statuses

| Column | Values |
|---|---|
| `ApprovalStatus` | `NotStarted` (not matched yet), `NotNeeded` (matches), `Pending` (waiting for a person), `Approved`, `Rejected` |
| `PaymentStatus` | `Unpaid`, `OnHold` (stopped), `ReadyToPay` (can be paid today), `Paid` |

**Approved does not mean paid.** `Paid` is only a status in Excel.

## 8. Assistant in Copilot Studio

**Procurement Check Assistant** is an assistant (agent) in Copilot Studio. It reads the sheets `Invoices`, `Orders`, `Receipts`, `Suppliers`, `Requests` and uploaded files with rules, contracts and supplier cards. It explains why an invoice is stuck and whose turn it is. **It does not approve, does not pay and does not change statuses.** On request it sends an invoice typed into the chat for approval with its own workflow and writes it to the `Log` sheet (not to `Invoices`).

How to use it (only in the author's account): Copilot Studio → the agent → **Preview** tab → new chat → a question in English or Russian, for example:

```text
Why is invoice 2026-0172 in discrepancy, and who has to do what now?
```

Expected answer: `PRICE-DIFF`, price 45 instead of 42, statuses `Rejected` / `OnHold`. Tested on 28 December and compared with Excel.

The agent is not published. One question uses about 21 to 39 credits (Copilot Studio billing units).

## 9. When something does not work

### Company check

| What you see | What to do |
|---|---|
| "IČO has 8 digits" | enter 8 digits, add zeros on the left |
| "ARES did not answer" | try again in a few minutes; until then the company is not checked |
| "the list could not be downloaded" | try again in a few minutes; if it lasts, verify the DIČ in the [VAT register](https://adisspr.mfcr.cz/dpr/DphReg) |
| "the list is out of date" | verify the DIČ in the VAT register and run **Refresh VAT list** in GitHub Actions (repository maintainer) |
| `ICO must be 8 digits`, `account format: ...` | correct the value you entered |
| `VAT register: not checked (...)` in the card | the tax administration did not answer; run it later |

### Purchasing flows (error code in the run details)

| Code | Flow | What it means and what to do |
|---|---|---|
| `EXISTS` | PR0 | the IČO is already in `Suppliers`; nothing was added |
| `NOT_APPROVED` | PR2 | the request is not approved |
| `NEW_SUPPLIER` | PR2 | the supplier is not in `Suppliers`; add the supplier first |
| `SUPPLIER_STOP` | PR2 | `S2` is written in `Suppliers`; ask the head of purchasing |
| `BAD_QUANTITY` | PR3 | the quantity must be greater than 0 |
| `OVER_ORDER` | PR3 | in total more would be received than was ordered; nothing was written |
| `NEEDS_HUMAN` | PR4 | the file is not `.isdoc`, or the IČO, number or amount is missing; enter it by hand |
| `DUPLICATE` | PR4 | this invoice is already in `Invoices`; nothing was added |
| `LOOKUP_FAILED` | PR4 | the duplicate check could not be done; run it again |
| `NOT_ALLOWED` | PR6 | the invoice is paid, not matched yet or rejected |
| `NOT_READY` | PR7 | the invoice is not `ReadyToPay` or the check is not from today; run PR6 first |

When the next PR3 or PR5 run stays in `Waiting`, it is waiting for the previous one. For PR5, first answer the open card in Approvals and do not press `Run` a second time.

## 10. What the system does not do, what is not connected and what is not verified

**Does not do**

- It does not approve suppliers and does not send money; no bank is connected.
- It does not read the insolvency register (it only sees the mark in ARES), EU and Czech sanctions lists, owners, courts or news.
- The web page and n8n do not check the bank account.
- It compares a contract only by **whom it belongs to** (and whether it matches the order). It does not check the contract's price, subject, validity or financial limit.
- It does not choose approvers by amount and does not watch due dates. All approvals go to one account.
- It does not process invoices in PDF format.
- It should be used to check legal entities only.

**Not connected**

- Make with Excel: PR6 waits for a result that nothing writes automatically.
- The company check (part A) with purchasing (part B).
- PR4 is started with a button; no folder watching for files is set up.

**Limits**

- An open approval card from PR5 holds up other invoices and the next run.
- Excel returns freshly written rows with a delay.
- `QTY-OVER-ORDER` is not a hard block: the approver can click Approve.
- The list of contract owners is hard-coded in PR5; a new contract has to be added by hand.

**Not verified**

- PR0 (adding a new supplier): the flow has never been run; it has a required bank account field.
- Make in the purchasing chain: the values `S4` / `Yes` were typed in by hand during testing.
- Two uploads of the same invoice shortly after each other or at the same time: both may get through.
- Questions about the supplier cards in the assistant were not tested independently.

## 11. Settings in each system (screenshots)

Under each screenshot you can read what is set up and how it is used. The purchasing flows, the assistant, n8n and Make are in the author's accounts; without access they can only be viewed here.

- [Power Automate](#power-automate)
- [Copilot Studio](#copilot-studio)
- [n8n](#n8n)
- [Make](#make)
- [Web page](#web-page)

### Power Automate

**List of flows**

![List of flows in Power Automate: PR0 to PR7 switched on, two older flows switched off, Procurement approval (agent) at the bottom](docs/img/pa_seznam_flow.png)

**Set up:** flows PR0 to PR7 are switched on (column `Enabled`) and of type `Instant`, so they are started with a button. `Procurement exception approval` and `Make inbox to approval` are older flows that are switched off. `Procurement approval (agent)` is the assistant's approval workflow.

**How to use:** **My flows** → flow name → **Run**.

**PR4: the Run flow panel**

![Run flow panel of PR4 with the Invoice file (.isdoc) field, the Import button and the Run flow button](docs/img/pa_pr4_run_flow.png)

**Set up:** the only input is an `.isdoc` file; the flow uses the Excel Online (Business) connection.

**How to use:** **Import** → choose the file → **Run flow** (details in [section 6](#6-how-to-upload-an-isdoc-invoice)).

**PR4: run history**

![PR4 run history: columns Start, Duration and Status, all runs Succeeded](docs/img/pa_pr4_historie.png)

**What you see:** the **28-day run history** part of the flow page shows the start time, duration and status of each run (test runs from 28 December). The longer runs in the screenshot (25 to 48 s) belong to the version with the wait at the end, the shorter ones (4 to 5 s) to the version before it. In a later verification a PR4 run took 47 s to 2 min 12 s.

**How to use:** after **Run flow** check the new row; click the time to open the run details.

### Copilot Studio

**Assistant instructions**

![Part of the assistant's instructions: where it takes rules and data from and how to explain an invoice](docs/img/copilot_nakup_pokyny.png)

**Set up:** it takes the rules from the knowledge files and always reads data about a specific invoice from the Excel tables.

**How to use:** the instructions are edited on the **Build** tab, field **Instructions**.

**Tools**

![Assistant tools: List rows present in a table and Procurement approval (agent); model Auto](docs/img/copilot_nakup_nastroje.png)

**Set up:** reading rows from Excel and the approval workflow.

**How to use:** there is nothing to press; the assistant calls the tools itself depending on the question.

**Knowledge files**

![List of nine knowledge files: codes, process, rules and supplier cards](docs/img/copilot_nakup_znalosti.png)

**Set up:** 9 files: codes and statuses, the process description, rules and contracts, risk rules and supplier cards.

**How to use:** files are added under **Build**, section **Knowledge**.

**Approval workflow**

![Detail of the Procurement approval (agent) workflow: description for the AI and the inputs supplier and amount_czk](docs/img/copilot_nakup_workflow.png)

**Set up:** the description says when to use it: only after the result `EXCEPTION`, when the user asks. The inputs (`supplier` and `amount_czk` in the screenshot) are filled in by the AI.

**How to use:** in **Preview** type an invoice into the chat and, after the result `EXCEPTION`, ask to send it for approval.

### n8n

![A workflow run in n8n: eight blocks from the 08:41 schedule to writing into a table, below the output with IČO, company name and rule](docs/img/n8n_denni_kontrola.png)

**Set up:** `Every day 08:41` → `Firms` (20 IČO) → `ARES` → `Classify ARES` → `VAT request` → `VAT register` → `Rules S1-S4` → `Log to table`. The company names in the output are Czech official names.

**How to use:** it runs by itself while n8n is running on the computer; by hand with the **Execute** button. The screenshot shows the run from 27 December 2026.

### Make

**Company and account**

![Make scenario with five blocks: setting the inputs, a GET query to ARES, a POST query to the VAT register and two evaluations](docs/img/make_firma_a_ucet.png)

**Set up:** inputs → ARES → VAT register → evaluation (S1 to S4 and whether the account is published). The scenario is switched off.

**How to use:** **Run once**; IČO and IBAN are set in the first block; the bubble of the last block shows the values. Nothing is written to Excel.

**Daily ARES query**

![Make scenario with blocks for the IČO input, the ARES query, a split into found and not found and a branch for ARES being unavailable; at the top the Daily at 12:43 schedule and the Active switch](docs/img/make_denni_kontrola.jpg)

**Set up:** schedule `Daily at 12:43`, switch `Active`. Blocks: IČO input → ARES query → router "Found" / "Not found"; a query error goes to a separate branch.

**How to use:** nothing, it runs by itself. By hand with **Run once**; the company is changed in the first block.

![Block output after a manual run: result FOUND, name ČEZ, a. s. and three flags with the value NO](docs/img/make_vysledek_behu.jpg)

**What you see:** after a run, clicking the bubble with the number next to a block shows the values: found, the name and the flags "young company", "liquidation", "not a VAT payer". The dates in this screenshot are in Czech ("prosince" means December).

**How to use:** the run history is on the **History** tab.

### Web page

![The check page after entering IČO 45274649: result S4, company name and checked data; the rules on the right](docs/img/web_kontrola.png)

**What you see:** the result for ČEZ (IČO `45274649`) from real register answers, taken on 28 December 2026 (the list of unreliable VAT payers is dated 27 December): S4, what was checked, and on the right the rules. The company name stays in Czech, as registered ("a. s." means joint-stock company). S4 is not an approval.

**Set up:** a public page on GitHub Pages; GitHub Actions refreshes the list of unreliable VAT payers.

**How to use:** enter an IČO → **Check**. The result is not an approval of the supplier.

### Screenshots still to be added

| Screenshot | What it will show | How that part is used |
|---|---|---|
| Excel: `Invoices` sheet | an invoice row with statuses and a note | this is where the result of PR4 to PR7 is read |
| Approvals: exception card | reasons, order, receipt, invoice, buttons | **Approve** or **Reject** and a comment |

## 12. Glossary

| Term | Meaning |
|---|---|
| IČO | company identification number, 8 digits |
| DIČ | tax identification number: CZ and digits |
| DPH | value added tax (VAT) |
| VAT group | several companies that pay VAT under one DIČ (starts with CZ699) |
| Unreliable VAT payer | a VAT payer that the tax administration has published on its list of unreliable payers |
| ARES | the state register of economic subjects (Ministry of Finance) |
| ISIR | insolvency register |
| S1, S2, S3, S4 | names of the four check results; they are not grades |
| ISDOC, XML | Czech format of electronic invoices; XML is a text record of data with tags |
| IBAN | international form of an account number |
| Variable symbol | a number used to match a payment to an invoice |
| PO | purchase order number, starts with `PO-` |
| PR0 to PR7 | names of the purchasing flows in the order of the steps. `PR-...` is also the request number |
| Three-way matching | comparison of the order, the goods receipt and the invoice |
| `MATCH-OK` | order, receipt and invoice match |
| Flow, workflow, scenario | a chain of automatic steps (Power Automate, Copilot Studio, n8n, Make) |
| Power Automate | Microsoft service for automatic flows of steps |
| Approvals | Microsoft approval cards (Approve / Reject) |
| Copilot Studio, agent | Microsoft tool for chat assistants; an agent is one such assistant |
| Preview | test chat in Copilot Studio before publishing |
| n8n, Make | tools where a procedure is built from blocks and started by hand or on a schedule |
| GitHub Actions | GitHub service that runs a script on a schedule |
| SOAP, JSON, SQLite | formats of register answers (SOAP, JSON) and a database in one file (SQLite) |
| Terminal | the window for typing commands on a Mac |

## 13. Files and tests

| File | Purpose |
|---|---|
| `index.html`, `vat.js` | web page |
| `supplier.py` | command-line program |
| `vat_list.py`, `.github/workflows/vat-list.yml` | daily download of the list of unreliable VAT payers |
| `data/unreliable_vat.json` | the downloaded list |
| `n8n/daily_check.json` | daily check of 20 state-owned and large organisations |
| `tests/` | rule tests on made-up data, without the internet |

```sh
python3 -m unittest discover -s tests
```

```sh
cat vat.js tests/vat.js | node
```

On 28 December 2026, on a copy of the repository: `Ran 22 tests`, `OK` and `list cases passed`.

---

Author: Yaroslav Mykolaienko. Built with AI coding agents.

## SQL version of the invoice matching

The [`sql/`](sql/README.md) folder replays the three-way invoice match (order, goods receipt, contract) in SQLite on invented test invoices.
It is a separate local version, not the Power Automate flows. Run: `cd sql && python3 run.py`; tests: `python3 -m unittest -v test_match`.

## Docker and CI

The [`Dockerfile`](Dockerfile) packs the command-line check and its tests into one image: Python 3.12 with no extra packages, plus Node for the test of the web page rules.

```sh
docker build -t supplier-check .
docker run --rm supplier-check                   # print the rules
docker run --rm supplier-check check 28244532    # check one company (needs internet)
```

Cards and history stay inside the container and are removed with it.

GitHub Actions ([`tests.yml`](.github/workflows/tests.yml)) runs on pushes to `main` and on pull requests: the rule tests, the web page test and the SQL matching, then it builds the image and runs the same tests inside the container with the network switched off.
