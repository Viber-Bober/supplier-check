#!/usr/bin/env python3
"""Load the ISDOC test invoices into SQLite and replay the recorded matching runs.

    python3 run.py                  # in memory, prints the result of every run
    python3 run.py --db demo.db     # also keep the database (the file must not exist yet)
"""
import argparse
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
INVOICES = HERE / "invoices"
NS = {"i": "http://isdoc.cz/namespace/2013"}


def sql(name):
    return (HERE / name).read_text(encoding="utf-8")


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(sql("schema.sql"))
    return db


def parse_isdoc(path):
    path = Path(path)
    if path.suffix.lower() != ".isdoc":
        raise ValueError("NEEDS_HUMAN: not an .isdoc file")
    root = ET.parse(path).getroot()

    def text(xpath):
        return (root.findtext(xpath, default="", namespaces=NS) or "").strip()

    invoice = {
        "ico": text(".//i:AccountingSupplierParty//i:PartyIdentification/i:ID"),
        "name": text(".//i:AccountingSupplierParty//i:PartyName/i:Name"),
        "invoice_no": text("i:ID"),
        "due_date": text(".//i:PaymentMeans//i:PaymentDueDate"),
        "contract": text(".//i:ContractReferences/i:ContractReference/i:ID"),
        "po": text(".//i:OrderReferences/i:OrderReference/i:ExternalOrderID"),
        "quantity": float(text(".//i:InvoiceLine/i:InvoicedQuantity") or 0),
        "unit_price": float(text(".//i:InvoiceLine/i:UnitPrice") or 0),
        "amount_ex_vat": float(text(".//i:LegalMonetaryTotal/i:TaxExclusiveAmount") or 0),
        "amount_to_pay": text(".//i:LegalMonetaryTotal/i:PayableAmount"),
        "iban": text(".//i:PaymentMeans//i:IBAN"),
        "lines": len(root.findall(".//i:InvoiceLine", NS)),
        "file_name": path.name,
    }
    if not (invoice["ico"] and invoice["invoice_no"] and invoice["amount_to_pay"]):
        raise ValueError("NEEDS_HUMAN: ICO, invoice number or amount is missing")
    invoice["amount_to_pay"] = float(invoice["amount_to_pay"])
    return invoice


def intake(db, path):
    """Add one invoice. A repeated ICO|number raises sqlite3.IntegrityError (DUPLICATE)."""
    with db:
        db.execute(sql("intake.sql"), parse_isdoc(path))


def match(db):
    """Run match.sql and return {invoice_key: (result, billed_before)}."""
    db.executescript("BEGIN;\n" + sql("match.sql") + "\nCOMMIT;")
    return {
        row["invoice_key"]: (
            "WAITING" if row["waiting"] else row["reasons"].rstrip("; ") or "MATCH-OK",
            row["billed_before"],
        )
        for row in db.execute("SELECT * FROM match_result")
    }


def key_of(db, invoice_no):
    rows = db.execute("SELECT invoice_key FROM invoices WHERE invoice_no = ?", (invoice_no,)).fetchall()
    assert len(rows) == 1, f"{invoice_no}: {len(rows)} rows"
    return rows[0][0]


def replay(db, scenario):
    """Apply the recorded runs in order. Yields one dict per expected result."""
    with db:
        db.executemany("INSERT INTO suppliers VALUES (:ico, :name, :iban)", scenario["suppliers"])
        db.executemany("INSERT INTO contracts VALUES (:contract_no, :owner_name)", scenario["contracts"])
    for run in scenario["runs"]:
        if run.get("enable_receipt_rules"):
            db.executescript(sql("receipt_rules.sql"))
        with db:
            db.executemany(
                "INSERT INTO orders (po_number, supplier_ico, quantity, unit_price, contract_no)"
                " VALUES (?, ?, ?, ?, ?)", run.get("orders", []))
        for po, quantity, *refused in run.get("receipts", []):
            try:
                with db:
                    db.execute("INSERT INTO receipts (po_number, accepted_quantity) VALUES (?, ?)", (po, quantity))
            except sqlite3.IntegrityError as error:
                assert refused and str(error) == refused[0], f"receipt {po} {quantity}: {error}"
            else:
                assert not refused, f"receipt {po} {quantity} should have been refused"
        for name in run.get("intake", []):
            intake(db, INVOICES / name)
        for name in run.get("intake_duplicates", []):
            try:
                intake(db, INVOICES / name)
            except sqlite3.IntegrityError as error:
                assert "invoice_key" in str(error), error
            else:
                raise AssertionError(f"{name}: duplicate was accepted")
        if not run.get("no_match"):
            with db:
                for invoice_no, decision in run.get("decisions", {}).items():
                    db.execute("INSERT INTO decisions VALUES (?, ?)", (key_of(db, invoice_no), decision))
            results = match(db)
            expected = {key_of(db, no): (no, want) for no, want in run.get("expect", {}).items()}
            assert set(results) == set(expected), f"{run['name']}: matched {sorted(results)}"
            for key, (invoice_no, want) in expected.items():
                got, billed_before = results[key]
                yield {"run": run["name"], "invoice": invoice_no, "got": got,
                       "billed_sql": billed_before, **want}
        with db:
            for invoice_no, status in run.get("register_after", {}).items():
                db.execute("UPDATE invoices SET approval_status = ? WHERE invoice_no = ?", (status, invoice_no))


def load_scenario():
    return json.loads(sql("scenario.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help="keep the database in this new file")
    args = parser.parse_args()
    if args.db and Path(args.db).exists():
        sys.exit(f"{args.db} already exists; choose a new file name")
    db = connect(args.db or ":memory:")
    wrong = same = defect = total = 0
    for case in replay(db, load_scenario()):
        total += 1
        ok = case["got"] == case["sql"]
        wrong += not ok
        same += case["got"] == case["flow"]
        defect += case.get("flow_defect", False)
        note = "" if case["got"] == case["flow"] else f"   (flow then: {case['flow']})"
        print(f"{'ok  ' if ok else 'FAIL'} {case['invoice']}  {case['got']}{note}")
    print(f"\n{total - wrong}/{total} as expected; {same} identical to the recorded flow result, "
          f"{total - same} differ: {total - same - defect} because of rules added after that run, "
          f"{defect} also because of a flow defect")
    db.close()
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
