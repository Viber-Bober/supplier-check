# Kontrola dodavatele a nákup od žádanky po platbu

**Co to je:** nástroje, které před objednávkou nebo platbou prověří českou firmu podle IČO ve veřejných registrech a vedou nákup od žádanky přes objednávku, příjem zboží a fakturu po označení platby; rozhoduje vždy člověk.

- Stav popisu: 28. 12. 2026.
- Prověrka firem pracuje se skutečnými veřejnými registry.
- V nákupním řetězci jsou **všechny firmy, smlouvy, částky a faktury smyšlené (testovací údaje)**. Peníze se nikam neposílají.
- Autor: Yaroslav Mykolaienko. Kód a toky vznikly s pomocí AI agentů.

**Webová stránka, nic se neinstaluje:** <https://viber-bober.github.io/supplier-check/>

## Obsah

1. [Dvě části a co mezi nimi není propojeno](#1-dvě-části-a-co-mezi-nimi-není-propojeno)
2. [Kdo to používá a kdy](#2-kdo-to-používá-a-kdy)
3. [Schéma: co s čím souvisí](#3-schéma-co-s-čím-souvisí)
4. [Část A: prověrka firmy](#4-část-a-prověrka-firmy)
5. [Část B: nákup od žádanky po platbu](#5-část-b-nákup-od-žádanky-po-platbu)
6. [Jak nahrát fakturu ISDOC](#6-jak-nahrát-fakturu-isdoc)
7. [Pravidla pro faktury a stavy](#7-pravidla-pro-faktury-a-stavy)
8. [Asistent v Copilot Studiu](#8-asistent-v-copilot-studiu)
9. [Když něco nejde](#9-když-něco-nejde)
10. [Co systém nedělá, co není propojeno a co není ověřeno](#10-co-systém-nedělá-co-není-propojeno-a-co-není-ověřeno)
11. [Nastavení v jednotlivých systémech (snímky)](#11-nastavení-v-jednotlivých-systémech-snímky)
12. [Slovníček](#12-slovníček)
13. [Soubory a testy](#13-soubory-a-testy)

## 1. Dvě části a co mezi nimi není propojeno

| Část | Co dělá | Kde běží | Lze spustit z tohoto repozitáře |
|---|---|---|---|
| **A. Prověrka firmy** | podle IČO zjistí, co o firmě říkají registry, a vydá výsledek S1 až S4 | webová stránka, program `supplier.py`, n8n, Make | ano: web, program, n8n |
| **B. Nákup a asistent** | žádanka, objednávka, příjem, faktura, párování, platba; asistent vysvětluje, proč faktura stojí | Power Automate, Excel, Approvals, Copilot Studio v účtu autora | ne: toky v repozitáři nejsou |

**Části A a B nejsou propojené.** Výsledek prověrky z části A se do nákupu sám nepřenese.

## 2. Kdo to používá a kdy

| Kdo | Kdy | Co udělá |
|---|---|---|
| Nákupčí (vybírá dodavatele a objednává) | před smlouvou, objednávkou nebo platbou | zadá IČO na webové stránce |
| Zaměstnanec | potřebuje něco koupit | spustí PR1 |
| Schvalovatel | přijde mu karta v Approvals | klikne Approve nebo Reject |
| Nákupčí | po schválení žádanky | spustí PR2; nového dodavatele zakládá PR0 |
| Sklad | zboží dorazilo | spustí PR3 |
| Účetní | přišla faktura | spustí PR4, pak PR5; před platbou PR6, po platbě PR7 |

PR0 až PR7 jsou toky Power Automate. Ve zkouškách hraje všechny tyto role jeden účet a schvalování klikal AI agent při testu (komentář začíná `TEST by Claude`).

## 3. Schéma: co s čím souvisí

Plná čára: propojeno a zkoušeno. Přerušovaná: nepropojeno nebo neověřeno.

<p><img src="docs/img/schema_nakup.png" width="480" alt="Schéma nákupu: toky PR0 až PR7 v Power Automate, listy Excelu, schvalování v Approvals, asistent v Copilot Studiu a samostatná prověrka firmy (web, Python, n8n, Make)."></p>

### Kdo za co odpovídá a jak si části předávají data

| Část | Za co odpovídá | Odkud bere | Kam předává |
|---|---|---|---|
| Webová stránka (`index.html`, `vat.js`) | prověrka jednoho IČO | ARES, soubor se seznamem nespolehlivých plátců | jen na obrazovku |
| GitHub Actions (`vat_list.py`) | obnovuje seznam nespolehlivých plátců | finanční správa | `data/unreliable_vat.json` |
| `supplier.py` | prověrka IČO a účtu z příkazové řádky | ARES, finanční správa | soubor `cards/<IČO>.txt` a `.json`, historie v `data/supplier.sqlite` |
| n8n | denně prověří 20 státních a velkých organizací | ARES, registr DPH | tabulka v n8n |
| Make (2 scénáře) | prověrka firmy a účtu; denní dotaz na jednu firmu | ARES, registr DPH | zůstává v Make |
| Power Automate PR0 až PR7 | samotný nákupní proces | to, co zadá člověk, a soubor faktury | jeden sešit Excel: listy `Suppliers`, `Requests`, `Orders`, `Receipts`, `Invoices` |
| Approvals | rozhodnutí člověka | karta z PR1, PR5, PR6 | zpět do toku a do Excelu |
| Copilot Studio | odpovídá na otázky o fakturách a pravidlech | listy Excelu, nahrané soubory s pravidly | odpověď v chatu; na požádání vlastní schvalování do listu `Log` |

## 4. Část A: prověrka firmy

### Co zadat

| Co | Formát | Kde to vzít |
|---|---|---|
| **IČO** | 8 číslic; kratší číslo doplňte nulami zleva | faktura nebo smlouva dodavatele |
| **Účet** (jen `supplier.py`, parametr `--account`) | `předčíslí-číslo/kód banky`, `číslo/kód banky` nebo český IBAN | z faktury, kterou se chystáte zaplatit |

DIČ nezadáváte, najde ho ARES.

### Výsledek: co znamená a komu ho předat

Pravidla se procházejí shora dolů. **Platí první, které sedí**, takže S2 je silnější než S1, S1 silnější než S3.

| Pořadí | Když | Výsledek | Co udělat a komu předat |
|---|---|---|---|
| 1 | firma zanikla, nebo má v názvu „v likvidaci“, nebo je její vlastní či skupinové DIČ v seznamu nespolehlivých plátců (platí i starší kopie seznamu) | **S2** stop | zastavit a předat **vedoucímu nákupu** |
| 2 | ARES IČO nezná nebo neodpověděl; nebo ARES eviduje insolvenční záznam; nebo seznam chybí, je starší než 72 hodin či je neúplný | **S1** nelze dokončit | předat **nákupčímu**; insolvenční záznam ověřit v ISIR |
| 3 | firma není plátcem DPH a není ani v aktivní skupině DPH (`supplier.py`: také když účet z `--account` není zveřejněný) | **S3** upozornění | předat **nákupčímu** |
| 4 | nic z výše uvedeného | **S4** žádné varovné znaky | **není to schválení**: o dodavateli rozhodne člověk a před platbou ověří účet |

Členství v aktivní skupině DPH samo o sobě není varování; výsledek jen dostane poznámku.

Příklady (stav registrů 27. 12. 2026): ČEZ `45274649` dává S4. Letiště Praha `28244532` dává S4 s poznámkou o skupině DPH. Sberbank CZ `25083325` dává S2, protože je v likvidaci.

S4 z webové stránky nebo z n8n nikdy neznamená, že byl zkontrolován bankovní účet.

### Odkud jsou data a jak často se obnovují

| Data | Zdroj | Kdy se čtou nebo obnovují |
|---|---|---|
| firma, DIČ, zánik, insolvenční značka | [ARES](https://ares.gov.cz/) | v okamžiku prověrky |
| seznam nespolehlivých plátců pro web | [služba finanční správy](https://adisrws.mfcr.cz/dpr/axis2/services/rozhraniCRPDPH.rozhraniCRPDPHSOAP) | GitHub Actions jednou denně v 04:17 UTC (05:17 v Praze v zimě) |
| plátce DPH a zveřejněné účty | [registr DPH](https://adisspr.mfcr.cz/dpr/DphReg) | `supplier.py`, n8n a Make se ptají při každém běhu; zveřejněné účty kontrolují jen `supplier.py` a Make, n8n zjišťuje jen stav plátce DPH |
| 20 organizací v n8n | ARES a registr DPH | denně v 08:41 (Praha) |
| jedna firma v Make | ARES | denně ve 12:43 |

### Kroky mezi vstupem a výsledkem (webová stránka)

1. Zadáte IČO a kliknete **Zkontrolovat**.
2. Stránka se zeptá ARES na název, datum zániku, DIČ firmy, DIČ skupiny DPH a insolvenční značku.
3. Stáhne denní seznam nespolehlivých plátců a hledá v něm obě DIČ.
4. Ukáže první řádek z tabulky pravidel, který sedí.

### Jak to spustit sami

**Web:** otevřete <https://viber-bober.github.io/supplier-check/>, zadejte IČO, klikněte **Zkontrolovat**.

**Program v příkazové řádce** (potřebuje git a Python 3, zkoušeno s 3.10; na Macu aplikace **Terminal**). Příkazy zadávejte po jednom:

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

`rules` vypíše pravidla, `check` se zeptá ARES a finanční správy a uloží kartu do složky `cards/`, `test-icos` prověří tři ukázková čísla (poslední, `99999999`, neexistuje). Volba `--ares soubor.json` použije uloženou odpověď ARES.

**Denní kontrola v n8n:**

1. V n8n zvolte Import from file a vyberte `n8n/daily_check.json`.
2. V bloku **Log to table** vyberte vlastní tabulku se sloupci `checked_at`, `ico`, `company`, `ares_status`, `vat_status`, `rule`.
3. Jednou stiskněte **Execute**, potom **Publish**.

Seznam 20 IČO je v bloku **Firms**.

### Dva scénáře v Make

| Scénář | Spuštění | Vstup | Výstup |
|---|---|---|---|
| firma a účet | ručně; je vypnutý | IČO a IBAN | S1 až S4, zda je účet zveřejněný (Yes/No), čas kontroly |
| dotaz do ARES | sám denně ve 12:43 | jedno pevné IČO | nalezeno / nenalezeno / ARES nedostupný |

Zkušební běhy prvního scénáře: `47114983` dává S4, `25083325` dává S2, `99999999` dává S1. Výsledky zůstávají v Make, do Excelu se nezapisují.

## 5. Část B: nákup od žádanky po platbu

Toky běží v účtu autora v Power Automate. Spustit je může jen ten, kdo do účtu vidí: **Power Automate → My flows → název toku → Run → vyplnit pole → Run flow**. Výsledek se kontroluje v sešitu Excel.

Názvy polí jsou v tocích anglicky, proto je níže uvádíme přesně.

| Tok | Kdo | Co zadá (pole) | Co se stane | Jak ověřit |
|---|---|---|---|---|
| **PR0** nový dodavatel (**neověřeno: tok ještě nikdy neběžel**) | nákupčí | `Supplier ICO`, `Supplier name`, `VAT ID (DIC)`, `Bank account (IBAN) approved by buyer` | řádek v `Suppliers`; IČO, které už tam je, zastaví tok | nový řádek v `Suppliers` |
| **PR1** žádanka | zaměstnanec | `What (item or service)`, `Quantity`, `Needed by`, `Purpose`, `Estimate CZK (optional)` | žádanka se stavem `Pending`, karta schválení, potom `Approved` nebo `Rejected`; pole dodavatele ve formuláři není | řádek v `Requests`; číslo žádanky začíná `PR-` |
| **PR2** objednávka | nákupčí | `RequestID`, `Supplier ICO`, `Unit price CZK without VAT`, `Quantity (empty = as requested)`, `Contract number (optional)` | jen pro schválenou žádanku; IČO dodavatele se zadává poprvé tady; dodavatel musí být v `Suppliers` a nesmí mít `S2` | řádek v `Orders` (číslo začíná `PO-`), žádanka `Ordered` |
| **PR3** příjem zboží | sklad | `PO number`, `Accepted quantity`, `Delivery note number` | řádek v `Receipts`, objednávka `Received`; víc než objednáno nepřijme. Trvá asi 1 až 2 minuty | řádek v `Receipts` |
| **PR4** příjem faktury | účetní | `Invoice file (.isdoc)` | řádek v `Invoices` se stavy `NotStarted` a `Unpaid` | viz [kapitola 6](#6-jak-nahrát-fakturu-isdoc) |
| **PR5** párování | účetní | nic, jen `Run` | zpracuje všechny faktury `NotStarted`; viz [pravidla](#7-pravidla-pro-faktury-a-stavy). Naměřeno od 1 do 7 minut | sloupce `ApprovalStatus`, `PaymentStatus`, `Comment` |
| **PR6** kontrola před platbou | účetní, těsně před platbou | `InvoiceKey (ICO\|number)` | zapíše `REQUESTED` a čeká na výsledek registrů; `S4` a zveřejněný účet dají `ReadyToPay`, jinak pauza a schválení | `PaymentStatus` |
| **PR7** označení platby | účetní | `InvoiceKey (ICO\|number)`, `Paid on` | jen pro `ReadyToPay` s dnešní kontrolou: stav `Paid` | `PaymentStatus`, `PaidAt` |

`InvoiceKey` je IČO, svislá čára a číslo faktury:

```text
00000000|2026-0148
```

**Odkud PR2 bere S2:** ze sloupce `CheckRule` na listu `Suppliers`. Žádný tok tam výsledek prověrky nezapisuje (PR0 zapíše jen `REQUESTED`) a Make s Excelem propojen není, takže `S2` tam může zapsat jen člověk. Jiná hodnota, i `REQUESTED` nebo prázdná, objednávku nezastaví.

**PR6 a registry:** výsledek registrů zatím nikdo automaticky nezapisuje (Make není s Excelem propojen). Ve zkouškách se hodnoty vepsaly do řádku faktury ručně: `AccountPublished` (`Yes`), `CheckedAt` (`'2026-12-28 10:15`, pražský čas, s apostrofem, ne starší než spuštění PR6) a jako poslední `CheckRule` (`S4`). Je to náhrada pro zkoušku, ne skutečná kontrola.

**Pořadí PR4 a PR5:** PR5 spusťte, až běh PR4 ukáže `Succeeded`; PR4 ve zkouškách běžel 47 s až 2 min 12 s. Ověřeno: nová faktura i tři faktury za sebou tak vyšly `MATCH-OK`. Když PR5 spustíte, dokud PR4 ještě běží, tuto fakturu bez hlášení vynechá; vezme ji až další spuštění PR5.

Řetězec PR1 až PR7 byl projit skutečnými běhy 27. 12. 2026 až do stavu `Paid`; nezávislá zkouška 28. 12. prošla 8 případů se správným výsledkem.

## 6. Jak nahrát fakturu ISDOC

ISDOC je český XML formát elektronické faktury. Soubor s příponou `.isdoc` se **nahrává tlačítkem v PR4** (nevkládá se do složky ani do chatu asistenta).

1. Otevřete Power Automate, **My flows**, tok **PR4 - Invoice intake (ISDOC)**.
2. Nahoře klikněte **Run**.
3. V panelu **Run flow** vyberte soubor v poli **Invoice file (.isdoc)**.
4. Klikněte **Run flow**.
5. Počkejte, až běh PR4 ukáže `Succeeded` (ve zkouškách 47 s až 2 min 12 s). Dřív PR5 nespouštějte.
6. Otevřete sešit Excel, list **Invoices**: přibude řádek `Unpaid` / `NotStarted`.
7. Potom spusťte PR5.

Snímek panelu je v [kapitole 11](#power-automate).

### Co musí faktura obsahovat

Povinné: IČO dodavatele, číslo faktury a částka k úhradě. Bez nich tok skončí `NEEDS_HUMAN`. Aby faktura prošla párováním, musí mít i číslo existující objednávky.

| Údaj | Prvek v ISDOC |
|---|---|
| IČO dodavatele | `AccountingSupplierParty` → `PartyIdentification/ID` |
| název dodavatele | `AccountingSupplierParty` → `PartyName/Name` |
| číslo faktury, datum vystavení | `Invoice/ID`, `Invoice/IssueDate` |
| číslo objednávky | `OrderReferences/OrderReference/ExternalOrderID` |
| číslo smlouvy | `ContractReferences/ContractReference/ID` |
| množství, jednotková cena | `InvoiceLine/InvoicedQuantity`, `InvoiceLine/UnitPrice` |
| částka bez DPH, k úhradě | `LegalMonetaryTotal/TaxExclusiveAmount`, `PayableAmount` |
| splatnost, účet, variabilní symbol | `PaymentMeans` → `PaymentDueDate`, `IBAN`, `VariableSymbol` |

<details>
<summary>Ukázkový zkušební soubor (všechny údaje smyšlené)</summary>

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

Před nahráním nahraďte `PO-000000-000000` číslem objednávky z listu `Orders`, která má volné množství, a změňte `ID` i `VariableSymbol`. Stejné IČO a číslo faktury podruhé dají `DUPLICATE`.

</details>

## 7. Pravidla pro faktury a stavy

### Při příjmu (PR4), sloupec `CheckStatus`

Platí první, které sedí:

| Pořadí | Když | Hodnota |
|---|---|---|
| 1 | faktura má víc než jeden řádek zboží | `Exception` |
| 2 | dodavatel není v `Suppliers` | `NewSupplier` |
| 3 | IBAN se shoduje se schváleným | `Known` |
| 4 | IBAN se liší | `AccountChanged` |

### Při párování (PR5)

1. Objednávka existuje, ale **nic z ní nebylo přijato**: faktura čeká (`OnHold`, poznámka `Waiting for goods receipt`), karta schválení nevzniká. **Komu:** skladu, ať zapíše příjem přes PR3; potom znovu PR5. Faktura zůstává ve stavu `ApprovalStatus` = `NotStarted`, takže ji další spuštění PR5 vezme znovu (ověřeno: po PR3 vyšla `MATCH-OK`).
2. Jinak se posbírají všechny důvody z tabulky níže. **Žádný důvod:** `NotNeeded`, poznámka `MATCH-OK`, nikdo nic neschvaluje.
3. **Aspoň jeden důvod:** vznikne **jedna karta v Approvals se všemi důvody najednou** (mezi důvody není pořadí). **Komu:** schvalovateli. `Approve` → `Approved` / `Unpaid`. `Reject` → `Rejected` / `OnHold`, faktura se vrací dodavateli (to dělá člověk, tok nic neposílá).

| Kód | Podmínka |
|---|---|
| `NO-ORDER` | číslo objednávky z faktury není v `Orders` |
| `WRONG-SUPPLIER` | objednávka byla u jiného dodavatele (jiné IČO) |
| `WRONG-CONTRACT` | smlouva na faktuře se liší od smlouvy v objednávce, nebo patří jinému dodavateli |
| `PRICE-DIFF` | jednotková cena se liší od objednávky |
| `QTY-OVER-ORDER` | tato faktura spolu s dřívějšími přesahuje objednané množství |
| `QTY-OVER-RECEIVED` | tato faktura spolu s dřívějšími přesahuje přijaté množství |
| `NewSupplier` | dodavatel není v `Suppliers` |
| `AccountChanged` | účet na faktuře se liší od účtu v `Suppliers` |
| `Exception` | faktura má víc než jeden řádek zboží; musí ji zkontrolovat člověk |

### Před platbou (PR6)

`ReadyToPay` vznikne jen při `CheckRule = S4` **a** `AccountPublished = Yes`. Jinak `OnHold`, poznámka `PAUSED: registry ...` a karta `Payment paused` pro schvalovatele: `Approve` = fakturu ponechat, vyřešit s dodavatelem a zkontrolovat znovu; `Reject` = vrátit fakturu.

V tomto kroku znamenají kódy: S1 žádná spolehlivá odpověď ARES či registru DPH nebo aktivní insolvenční záznam; S2 firma zanikla, je v likvidaci nebo je nespolehlivý plátce; S3 firma není v registru DPH; S4 bez varování.

### Stavy

| Sloupec | Hodnoty |
|---|---|
| `ApprovalStatus` | `NotStarted` (ještě nespárováno), `NotNeeded` (sedí), `Pending` (čeká na člověka), `Approved`, `Rejected` |
| `PaymentStatus` | `Unpaid`, `OnHold` (stojí), `ReadyToPay` (lze zaplatit dnes), `Paid` |

**Schváleno neznamená zaplaceno.** `Paid` je jen stav v Excelu.

## 8. Asistent v Copilot Studiu

**Procurement Check Assistant** je asistent (agent) v Copilot Studiu. Čte listy `Invoices`, `Orders`, `Receipts`, `Suppliers`, `Requests` a nahrané soubory s pravidly, smlouvami a kartami dodavatelů. Vysvětlí, proč faktura stojí a kdo je na řadě. **Neschvaluje, neplatí a stavy nemění.** Na požádání pošle fakturu napsanou do chatu ke schválení vlastním workflow a zapíše ji do listu `Log` (ne do `Invoices`).

Jak použít (jen v účtu autora): Copilot Studio → agent → záložka **Preview** → nový chat → otázka anglicky nebo rusky, například:

```text
Why is invoice 2026-0172 in discrepancy, and who has to do what now?
```

Očekávaná odpověď: `PRICE-DIFF`, cena 45 místo 42, stavy `Rejected` / `OnHold`. Zkoušeno 28. 12. a porovnáno s Excelem.

Agent není publikován. Jedna otázka spotřebuje zhruba 21 až 39 kreditů (účtovací jednotky Copilot Studia).

## 9. Když něco nejde

### Prověrka firmy

| Co vidíte | Co udělat |
|---|---|
| „IČO má 8 číslic“ | zadejte 8 číslic, doplňte nuly zleva |
| „ARES neodpověděl“ | zkuste za pár minut; do té doby firma není zkontrolovaná |
| „seznam se nepodařilo stáhnout“ | zkuste za pár minut; pokud trvá, ověřte DIČ v [registru DPH](https://adisspr.mfcr.cz/dpr/DphReg) |
| „seznam je zastaralý“ | ověřte DIČ v registru DPH a spusťte **Refresh VAT list** v GitHub Actions (správce repozitáře) |
| `ICO must be 8 digits`, `account format: ...` | opravte zadanou hodnotu |
| v kartě `VAT register: not checked (...)` | finanční správa neodpověděla; spusťte později |

### Nákupní toky (chybový kód v detailu běhu)

| Kód | Tok | Co znamená a co udělat |
|---|---|---|
| `EXISTS` | PR0 | IČO už v `Suppliers` je; nic se nepřidalo |
| `NOT_APPROVED` | PR2 | žádanka není schválená |
| `NEW_SUPPLIER` | PR2 | dodavatel není v `Suppliers`; nejdřív ho založit |
| `SUPPLIER_STOP` | PR2 | v `Suppliers` je zapsáno `S2`; zeptat se vedoucího nákupu |
| `BAD_QUANTITY` | PR3 | množství musí být větší než 0 |
| `OVER_ORDER` | PR3 | dohromady by bylo přijato víc, než je objednáno; nic se nezapsalo |
| `NEEDS_HUMAN` | PR4 | soubor není `.isdoc` nebo chybí IČO, číslo či částka; zapsat ručně |
| `DUPLICATE` | PR4 | tato faktura už v `Invoices` je; nic se nepřidalo |
| `LOOKUP_FAILED` | PR4 | duplicitu nešlo ověřit; spustit znovu |
| `NOT_ALLOWED` | PR6 | faktura je zaplacená, ještě nespárovaná nebo zamítnutá |
| `NOT_READY` | PR7 | faktura není `ReadyToPay` nebo kontrola není dnešní; nejdřív PR6 |

Když další běh PR3 nebo PR5 stojí ve stavu `Waiting`, čeká na předchozí. U PR5 nejdřív odpovězte na otevřenou kartu v Approvals a tlačítko `Run` nemačkejte podruhé.

## 10. Co systém nedělá, co není propojeno a co není ověřeno

**Nedělá**

- Neschvaluje dodavatele a neposílá peníze; banka není připojena.
- Nečte insolvenční rejstřík (vidí jen značku v ARES), sankční seznamy EU a ČR, vlastníky, soudy ani zprávy.
- Webová stránka a n8n nekontrolují bankovní účet.
- Smlouvu porovnává jen podle toho, **komu patří** (a zda se shoduje s objednávkou). Cenu, předmět, platnost ani finanční strop smlouvy nekontroluje.
- Nevybírá schvalovatele podle částky a nehlídá splatnost. Všechna schvalování jdou na jeden účet.
- Fakturu ve formátu PDF nezpracuje.
- Prověřovat má jen právnické osoby.

**Není propojeno**

- Make s Excelem: PR6 čeká na výsledek, který nikdo automaticky nezapíše.
- Prověrka firmy (část A) s nákupem (část B).
- PR4 se spouští tlačítkem; sledování složky se soubory nastaveno není.

**Omezení**

- Otevřená karta schválení z PR5 zdrží ostatní faktury i další běh.
- Excel vrací čerstvě zapsané řádky se zpožděním.
- `QTY-OVER-ORDER` není tvrdý zákaz: schvalovatel může dát Approve.
- Seznam vlastníků smluv je pevně zapsaný v PR5; novou smlouvu je třeba doplnit ručně.

**Neověřeno**

- PR0 (založení nového dodavatele): tok ještě nikdy neběžel; má povinné pole bankovního účtu.
- Make v nákupním řetězci: hodnoty `S4` / `Yes` ve zkouškách byly vepsány ručně.
- Dvě nahrání stejné faktury rychle po sobě nebo současně: mohou projít obě.
- Otázky na karty dodavatelů u asistenta nebyly nezávisle zkoušeny.

## 11. Nastavení v jednotlivých systémech (snímky)

Pod každým snímkem je napsáno, co je nastaveno a jak se to používá. Nákupní toky, asistent, n8n a Make jsou v účtech autora; bez přístupu je lze jen prohlédnout zde.

- [Power Automate](#power-automate)
- [Copilot Studio](#copilot-studio)
- [n8n](#n8n)
- [Make](#make)
- [Webová stránka](#webová-stránka)

### Power Automate

**Seznam toků**

![Seznam toků v Power Automate: PR0 až PR7 zapnuté, dva starší toky vypnuté, dole Procurement approval (agent)](docs/img/pa_seznam_flow.png)

**Nastaveno:** toky PR0 až PR7 jsou zapnuté (sloupec `Enabled`) a typu `Instant`, spouštějí se tedy tlačítkem. `Procurement exception approval` a `Make inbox to approval` jsou vypnuté starší toky. `Procurement approval (agent)` je schvalovací workflow asistenta.

**Jak používat:** **My flows** → název toku → **Run**.

**PR4: panel Run flow**

![Panel Run flow toku PR4 s polem Invoice file (.isdoc), tlačítkem Import a tlačítkem Run flow](docs/img/pa_pr4_run_flow.png)

**Nastaveno:** jediný vstup je soubor `.isdoc`; tok používá připojení Excel Online (Business).

**Jak používat:** **Import** → vybrat soubor → **Run flow** (podrobně [kapitola 6](#6-jak-nahrát-fakturu-isdoc)).

**PR4: historie běhů**

![Historie běhů toku PR4: sloupce Start, Duration a Status, u všech běhů Succeeded](docs/img/pa_pr4_historie.png)

**Co je vidět:** na stránce toku v části **28-day run history** je čas spuštění, délka a stav běhu (zkušební běhy z 28. 12.). Delší běhy na snímku (25 až 48 s) patří verzi s čekáním na konci, kratší (4 až 5 s) verzi před ní. Při pozdějším ověření trval běh PR4 47 s až 2 min 12 s.

**Jak používat:** po **Run flow** zkontrolujte nový řádek; kliknutím na čas se otevře detail běhu.

### Copilot Studio

**Pokyny asistenta**

![Část pokynů asistenta: odkud bere pravidla a data a jak vysvětlit fakturu](docs/img/copilot_nakup_pokyny.png)

**Nastaveno:** pravidla bere ze souborů se znalostmi, údaje o konkrétní faktuře vždy čte z tabulek Excelu.

**Jak používat:** pokyny se upravují v záložce **Build**, pole **Instructions**.

**Nástroje**

![Nástroje asistenta: List rows present in a table a Procurement approval (agent); model Auto](docs/img/copilot_nakup_nastroje.png)

**Nastaveno:** čtení řádků z Excelu a schvalovací workflow.

**Jak používat:** nic se nemačká; asistent volá nástroje sám podle otázky.

**Soubory se znalostmi**

![Seznam devíti souborů se znalostmi: kódy, proces, pravidla a karty dodavatelů](docs/img/copilot_nakup_znalosti.png)

**Nastaveno:** 9 souborů: kódy a stavy, popis procesu, pravidla a smlouvy, pravidla rizika a karty dodavatelů.

**Jak používat:** soubory se přidávají v **Build**, část **Knowledge**.

**Workflow pro schválení**

![Detail workflow Procurement approval (agent): popis pro AI a vstupy supplier a amount_czk](docs/img/copilot_nakup_workflow.png)

**Nastaveno:** popis říká, kdy ho použít: jen po výsledku `EXCEPTION`, když o to uživatel požádá. Vstupy (na snímku `supplier` a `amount_czk`) vyplní AI.

**Jak používat:** v **Preview** napište fakturu do chatu a po výsledku `EXCEPTION` požádejte o odeslání ke schválení.

### n8n

![Běh workflow v n8n: osm bloků od rozvrhu 08:41 po zápis do tabulky, dole výstup s IČO, názvem firmy a pravidlem](docs/img/n8n_denni_kontrola.png)

**Nastaveno:** `Every day 08:41` → `Firms` (20 IČO) → `ARES` → `Classify ARES` → `VAT request` → `VAT register` → `Rules S1-S4` → `Log to table`.

**Jak používat:** běží sám, pokud n8n na počítači běží; ručně tlačítkem **Execute**. Na snímku je běh z 27. 12. 2026.

### Make

**Firma a účet**

![Scénář Make s pěti bloky: nastavení vstupů, dotaz GET do ARES, dotaz POST do registru DPH a dvě vyhodnocení](docs/img/make_firma_a_ucet.png)

**Nastaveno:** vstupy → ARES → registr DPH → vyhodnocení (S1 až S4 a zveřejnění účtu). Scénář je vypnutý.

**Jak používat:** **Run once**; IČO a IBAN se nastavují v prvním bloku; hodnoty ukáže bublina u posledního bloku. Do Excelu se nic nezapisuje.

**Denní dotaz do ARES**

![Scénář Make s bloky vstup IČO, dotaz do ARES, rozdělení na nalezeno a nenalezeno a větev pro nedostupný ARES; nahoře rozvrh Daily at 12:43 a přepínač Active](docs/img/make_denni_kontrola.jpg)

**Nastaveno:** rozvrh `Daily at 12:43`, přepínač `Active`. Bloky: vstup IČO → dotaz do ARES → rozcestník „Found“ / „Not found“; chyba dotazu jde do zvláštní větve.

**Jak používat:** nic, běží sám. Ručně tlačítkem **Run once**; firma se mění v prvním bloku.

![Výstup bloku po ručním běhu: result FOUND, name ČEZ, a. s. a tři příznaky s hodnotou NO](docs/img/make_vysledek_behu.jpg)

**Co je vidět:** po běhu se klikne na bublinu s číslem u bloku a ukážou se hodnoty: nalezeno, název a příznaky „mladá firma“, „likvidace“, „není plátce DPH“.

**Jak používat:** historie běhů je v záložce **History**.

### Webová stránka

![Stránka Kontrola dodavatele po zadání IČO 45274649: výsledek S4, název firmy a ověřené údaje; vpravo pravidla](docs/img/web_kontrola.png)

**Nastaveno:** veřejná stránka na GitHub Pages; seznam nespolehlivých plátců obnovuje GitHub Actions.

**Jak používat:** zadejte IČO → **Zkontrolovat**. Výsledek není schválení dodavatele.

### Snímky, které budou doplněny

| Snímek | Co na něm bude | Jak tu část používat |
|---|---|---|
| Excel: list `Invoices` | řádek faktury se stavy a poznámkou | zde se čte výsledek PR4 až PR7 |
| Approvals: karta výjimky | důvody, objednávka, příjem, faktura, tlačítka | **Approve** nebo **Reject** a komentář |

## 12. Slovníček

| Pojem | Význam |
|---|---|
| IČO | identifikační číslo firmy, 8 číslic |
| DIČ | daňové identifikační číslo: CZ a číslice |
| DPH | daň z přidané hodnoty |
| Skupina DPH | několik firem, které platí DPH pod jedním DIČ (začíná CZ699) |
| Nespolehlivý plátce | plátce DPH, kterého finanční správa zveřejnila v seznamu nespolehlivých |
| ARES | státní registr ekonomických subjektů (Ministerstvo financí) |
| ISIR | insolvenční rejstřík |
| S1, S2, S3, S4 | názvy čtyř výsledků prověrky; nejsou to známky |
| ISDOC, XML | český formát elektronické faktury; XML je textový zápis dat se značkami |
| IBAN | mezinárodní tvar čísla účtu |
| Variabilní symbol | číslo, podle kterého se platba přiřadí k faktuře |
| PO | číslo objednávky (purchase order), začíná `PO-` |
| PR0 až PR7 | označení toků nákupu v pořadí kroků. `PR-...` je zároveň číslo žádanky |
| Párování tří dokladů | porovnání objednávky, příjmu zboží a faktury |
| `MATCH-OK` | objednávka, příjem a faktura sedí |
| Tok, workflow, scénář | řetězec automatických kroků (Power Automate, Copilot Studio, n8n, Make) |
| Power Automate | služba Microsoftu pro automatické toky kroků |
| Approvals | schvalovací karty Microsoftu (Approve / Reject) |
| Copilot Studio, agent | nástroj Microsoftu pro asistenty s chatem; agent je jeden takový asistent |
| Preview | zkušební chat v Copilot Studiu před publikováním |
| n8n, Make | nástroje, kde se postup skládá z bloků a spouští ručně nebo podle rozvrhu |
| GitHub Actions | služba GitHubu, která podle rozvrhu spouští skript |
| SOAP, JSON, SQLite | formáty odpovědí registrů (SOAP, JSON) a databáze v jednom souboru (SQLite) |
| Terminal | okno pro psaní příkazů na Macu |

## 13. Soubory a testy

| Soubor | K čemu |
|---|---|
| `index.html`, `vat.js` | webová stránka |
| `supplier.py` | program v příkazové řádce |
| `vat_list.py`, `.github/workflows/vat-list.yml` | denní stažení seznamu nespolehlivých plátců |
| `data/unreliable_vat.json` | stažený seznam |
| `n8n/daily_check.json` | denní kontrola 20 státních a velkých organizací |
| `tests/` | zkoušky pravidel na smyšlených datech, bez internetu |

```sh
python3 -m unittest discover -s tests
```

```sh
cat vat.js tests/vat.js | node
```

28. 12. 2026 na kopii repozitáře: `Ran 22 tests`, `OK` a `list cases passed`.

---

Autor: Yaroslav Mykolaienko. Vytvořeno s AI agenty pro psaní kódu.
