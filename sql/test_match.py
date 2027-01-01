"""Tests. Run:  python3 -m unittest -v test_match

ReplayTests use the ISDOC test files and the recorded runs.
RuleTests use synthetic rows, for rules that no recorded run exercises.
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import run

ICO = "00000000"
IBAN = "CZ0000000000000000000000"
LATER_RULES = {"WRONG-CONTRACT", "QTY-OVER-ORDER"}


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = run.connect()
        cls.cases = list(run.replay(db, run.load_scenario()))
        db.close()

    def test_every_case_as_expected(self):
        for case in self.cases:
            with self.subTest(invoice=case["invoice"], run=case["run"]):
                self.assertEqual(case["got"], case["sql"])

    def test_billed_before(self):
        checked = [c for c in self.cases if "billed_before" in c]
        self.assertTrue(checked)
        for case in checked:
            with self.subTest(invoice=case["invoice"]):
                self.assertEqual(case["billed_sql"], case["billed_before"])

    def test_differences_from_flow_are_explained(self):
        for case in self.cases:
            flow = set(case["flow"].split("; ")) - {"MATCH-OK"}
            got = set(case["got"].split("; ")) - {"MATCH-OK"}
            with self.subTest(invoice=case["invoice"]):
                self.assertLessEqual(flow, got, "a code the flow raised is missing")
                # 2026-0159: the flow did not count an invoice decided seconds earlier in the same run
                defect = {"QTY-OVER-RECEIVED"} if case.get("flow_defect") else set()
                self.assertLessEqual(got - flow, LATER_RULES | defect)

    def test_every_invoice_file_is_used(self):
        used = {name for r in run.load_scenario()["runs"] for name in r.get("intake", [])}
        self.assertEqual(used, {p.name for p in run.INVOICES.glob("*.isdoc")})


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.db = run.connect()
        self.addCleanup(self.db.close)
        self.db.executemany("INSERT INTO suppliers VALUES (?, ?, ?)",
                            [(ICO, "Beta Montaz", IBAN), ("00000002", "Gama IT", IBAN)])
        self.db.execute("INSERT INTO contracts VALUES ('C-102', 'Beta Montaz')")
        self.order("PO-1", quantity=10, price=42)
        self.db.executescript(run.sql("receipt_rules.sql"))

    def order(self, po, ico=ICO, quantity=10, price=42, contract=""):
        self.db.execute("INSERT INTO orders (po_number, supplier_ico, quantity, unit_price, contract_no)"
                        " VALUES (?, ?, ?, ?, ?)", (po, ico, quantity, price, contract))

    def receive(self, po, quantity):
        self.db.execute("INSERT INTO receipts (po_number, accepted_quantity) VALUES (?, ?)", (po, quantity))

    def invoice(self, number, **changes):
        row = {"ico": ICO, "name": "Beta Montaz", "invoice_no": number, "po": "PO-1", "contract": "",
               "quantity": 10, "unit_price": 42, "amount_ex_vat": 420, "amount_to_pay": 508.2,
               "due_date": "2027-01-26", "iban": IBAN, "lines": 1, "file_name": number + ".isdoc"}
        row.update(changes)
        self.db.execute(run.sql("intake.sql"), row)
        self.db.commit()
        return f"{row['ico']}|{number}"

    def result(self, key):
        return run.match(self.db)[key][0]

    def status(self, key):
        return tuple(self.db.execute(
            "SELECT approval_status, payment_status FROM invoices WHERE invoice_key = ?", (key,)).fetchone())

    def test_wrong_supplier(self):
        self.receive("PO-1", 10)
        key = self.invoice("A", ico="00000002", name="Gama IT")
        self.assertEqual(self.result(key), "WRONG-SUPPLIER")
        self.assertEqual(self.status(key), ("Pending", "OnHold"))

    def test_contract_differs_from_order(self):
        self.order("PO-2", contract="C-999")
        self.receive("PO-2", 10)
        self.assertEqual(self.result(self.invoice("A", po="PO-2", contract="C-102")), "WRONG-CONTRACT")

    def test_contract_not_in_register(self):
        self.receive("PO-1", 10)
        self.assertEqual(self.result(self.invoice("A", contract="C-777")), "WRONG-CONTRACT")

    def test_more_than_one_line(self):
        self.receive("PO-1", 10)
        self.assertEqual(self.result(self.invoice("A", lines=2)), "Exception")

    def test_iban_ignores_spaces_and_case(self):
        self.receive("PO-1", 10)
        key = self.invoice("A", iban="cz00 0000 0000 0000 0000 0000")
        self.assertEqual(self.result(key), "MATCH-OK")
        self.assertEqual(self.status(key), ("NotNeeded", "Unpaid"))

    def test_rejected_invoice_in_same_run_frees_the_quantity(self):
        self.receive("PO-1", 10)
        first = self.invoice("A", unit_price=45)
        second = self.invoice("B")
        self.db.execute("INSERT INTO decisions VALUES (?, 'Reject')", (first,))
        results = run.match(self.db)
        self.assertEqual((results[first][0], results[second][0]), ("PRICE-DIFF", "MATCH-OK"))
        self.assertEqual(self.status(first), ("Rejected", "OnHold"))

    def test_undecided_exception_holds_the_quantity(self):
        self.receive("PO-1", 10)
        self.invoice("A", unit_price=45)
        second = self.invoice("B")
        self.assertEqual(self.result(second), "QTY-OVER-ORDER; QTY-OVER-RECEIVED")

    def test_pending_is_not_matched_again(self):
        self.receive("PO-1", 10)
        self.invoice("A", unit_price=45)
        self.assertEqual(len(run.match(self.db)), 1)
        self.assertEqual(run.match(self.db), {})

    def test_waiting_takes_no_quantity(self):
        first = self.invoice("A")
        second = self.invoice("B")
        results = run.match(self.db)
        self.assertEqual((results[first], results[second]), (("WAITING", 0), ("WAITING", 0)))
        self.assertEqual(self.status(first), ("NotStarted", "OnHold"))

    def test_decimal_quantities_adding_up_to_the_order(self):
        self.order("PO-3", quantity=0.3)
        for part in (0.1, 0.2):
            self.receive("PO-3", part)          # must not raise OVER_ORDER
        codes = self.result(self.invoice("A", po="PO-3", quantity=0.3))
        self.assertNotIn("QTY-OVER-ORDER", codes)

    def test_parts_adding_up_to_the_order_are_not_over_it(self):
        self.order("PO-5", quantity=0.3)
        self.receive("PO-5", 0.3)
        self.invoice("A", po="PO-5", quantity=0.1)
        second = self.invoice("B", po="PO-5", quantity=0.2)
        self.assertNotIn("QTY-OVER-ORDER", self.result(second))

    def test_pending_from_an_earlier_run_counts_as_billed(self):
        self.receive("PO-1", 10)
        self.invoice("A", unit_price=45)
        run.match(self.db)                      # A is now Pending
        self.assertEqual(self.result(self.invoice("B")), "QTY-OVER-ORDER; QTY-OVER-RECEIVED")

    def test_known_gap_over_received_has_no_tolerance(self):
        """Same behaviour as the flow: 0.2 billed + 0.1 is compared to 0.3 received without tolerance."""
        self.order("PO-4", quantity=1)
        self.receive("PO-4", 0.3)
        self.invoice("A", po="PO-4", quantity=0.1)
        second = self.invoice("B", po="PO-4", quantity=0.2)
        self.assertEqual(self.result(second), "QTY-OVER-RECEIVED")

    def test_duplicate(self):
        self.invoice("A")
        with self.assertRaises(sqlite3.IntegrityError):
            self.invoice("A")

    def test_bad_quantity_and_over_order_receipt(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.receive("PO-1", 0)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "OVER_ORDER"):
            self.receive("PO-1", 10.5)

    def test_needs_human(self):
        with self.assertRaisesRegex(ValueError, "NEEDS_HUMAN"):
            run.parse_isdoc("scan.pdf")
        with tempfile.TemporaryDirectory() as folder:
            empty = Path(folder) / "empty.isdoc"
            empty.write_text('<Invoice xmlns="http://isdoc.cz/namespace/2013"><ID>1</ID></Invoice>')
            with self.assertRaisesRegex(ValueError, "NEEDS_HUMAN"):
                run.parse_isdoc(empty)


if __name__ == "__main__":
    unittest.main()
