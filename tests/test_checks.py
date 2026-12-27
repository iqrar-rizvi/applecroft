"""Proves each check fails on the problem data with the seeded count, and passes on the fixed data.

    python -m unittest discover -s tests -v

The expected counts are written here on purpose, not read from generate.py, so a change to the
generator cannot quietly change what the tests expect.
"""
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402
import generate  # noqa: E402

# The answer key, written out by hand.
EXPECTED_FOUND = {
    "completed_wo_without_invoice": 14,
    "contracts_cost_over_revenue": 1,
    "invoices_open_over_60_days": 23,
    "payroll_hours_vs_labour_hours": 1,
    "completed_wo_missing_technician_or_item": 11,
}
TIE_OUTS = ["billed_ties_out", "collected_ties_out", "open_balance_ties_out", "payroll_hours_tie_to_time_records", "payments_match_invoices"]

TMP = None


def setUpModule():
    global TMP
    TMP = Path(tempfile.mkdtemp(prefix="applecroft-"))
    generate.build(TMP / "data")


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def db(version):
    return TMP / "data" / version / f"applecroft_{version}.sqlite"


def run(version):
    return {c["name"]: c for c in check.run_checks(db(version))["checks"]}


def edited_copy(version, sql):
    """A copy of one database with some SQL applied: used to fix or break one thing on purpose."""
    dest = TMP / f"edit-{hashlib.md5(sql.encode()).hexdigest()[:8]}.sqlite"
    shutil.copyfile(db(version), dest)
    con = sqlite3.connect(dest)
    con.executescript(sql)
    con.commit()
    con.close()
    return dest


def found(path):
    return {c["name"]: c["found"] for c in check.run_checks(path)["checks"]}


class ProblemChecks(unittest.TestCase):
    def test_every_problem_check_fails_on_the_problem_data_with_the_seeded_count(self):
        got = run("problem")
        for name, count in EXPECTED_FOUND.items():
            self.assertEqual(got[name]["status"], "FAILED", name)
            self.assertEqual(got[name]["found"], count, name)
            self.assertEqual(got[name]["expected"], 0, name)

    def test_every_problem_check_passes_on_the_fixed_data(self):
        got = run("fixed")
        for name in EXPECTED_FOUND:
            self.assertEqual(got[name]["status"], "PASSED", name)
            self.assertEqual(got[name]["found"], 0, name)

    def test_revenue_leak_finds_exactly_the_seeded_jobs(self):
        con = sqlite3.connect(db("problem"))
        ids = [r[0] for r in con.execute("SELECT wo_id FROM work_orders w WHERE status='completed' AND contract_id IS NULL AND NOT EXISTS (SELECT 1 FROM invoices i WHERE i.wo_id = w.wo_id)")]
        seeded = json.loads((TMP / "data" / "problems.json").read_text())["seeded"]["revenue_leak"]
        self.assertEqual(sorted(ids), sorted(seeded))

    def test_losing_contract_is_the_seeded_one_and_only_that_one(self):
        detail = run("problem")["contracts_cost_over_revenue"]["detail"]
        seeded = json.loads((TMP / "data" / "problems.json").read_text())["seeded"]["losing_contract"]
        self.assertEqual(seeded, ["SC047"])
        self.assertIn("SC047", detail)
        self.assertEqual(detail.count("loss"), 1)

    def test_aging_counts_part_payments_and_shows_what_a_naive_list_misses(self):
        d = run("problem")["invoices_open_over_60_days"]["detail"]
        self.assertIn("23 invoices are open after 60 days (8 with a part payment)", d)
        self.assertIn("misses", d)

    def test_hours_mismatch_is_about_18_percent_for_one_technician(self):
        c = run("problem")["payroll_hours_vs_labour_hours"]
        self.assertIn("T07", c["detail"])
        self.assertIn("18.0 percent", c["detail"])

    def test_data_entry_gap_splits_into_six_and_five(self):
        self.assertIn("6 with no technician, 5 with no service item", run("problem")["completed_wo_missing_technician_or_item"]["detail"])


class TieOuts(unittest.TestCase):
    def test_every_tie_out_passes_on_both_versions(self):
        for version in ("problem", "fixed"):
            got = run(version)
            for name in TIE_OUTS:
                self.assertEqual(got[name]["status"], "PASSED", f"{version} {name}")

    def test_a_tie_out_fails_when_a_total_is_off(self):
        # a payment for an invoice that does not exist: collected no longer ties to open balances, and the payment is an orphan
        bad = edited_copy("fixed", "INSERT INTO payments VALUES ('PAYX1','NOPE','2025-12-01',100.0,'cheque');")
        got = {c["name"]: c for c in check.run_checks(bad)["checks"]}
        self.assertEqual(got["payments_match_invoices"]["status"], "FAILED")
        self.assertEqual(got["collected_ties_out"]["status"], "FAILED")

    def test_a_naive_join_does_not_equal_billed(self):
        con = sqlite3.connect(db("fixed"))
        naive = con.execute("SELECT SUM(i.total) FROM invoices i JOIN payments p ON p.invoice_id = i.invoice_id").fetchone()[0]
        billed = con.execute("SELECT SUM(total) FROM invoices").fetchone()[0]
        self.assertNotAlmostEqual(naive, billed, places=2)


class DeliberateBreaks(unittest.TestCase):
    """Repair or break one seeded problem on purpose and see that the check notices."""

    def test_invoicing_one_leaked_job_drops_the_count_to_13(self):
        con = sqlite3.connect(db("problem"))
        wo = con.execute("SELECT wo_id FROM work_orders w WHERE status='completed' AND contract_id IS NULL AND NOT EXISTS (SELECT 1 FROM invoices i WHERE i.wo_id = w.wo_id) ORDER BY wo_id").fetchone()[0]
        cust = con.execute("SELECT customer_id FROM work_orders WHERE wo_id=?", (wo,)).fetchone()[0]
        path = edited_copy("problem", f"INSERT INTO invoices VALUES ('INVX1','{cust}','{wo}',NULL,'work_order','2025-06-01','2025-07-01',100.0,13.0,113.0);")
        self.assertEqual(found(path)["completed_wo_without_invoice"], 13)

    def test_repricing_the_contract_clears_it(self):
        path = edited_copy("problem", "UPDATE invoices SET subtotal = 800.0, tax = 104.0, total = 904.0 WHERE contract_id = 'SC047';")
        self.assertEqual(found(path)["contracts_cost_over_revenue"], 0)

    def test_paying_one_aged_invoice_drops_the_count_to_22(self):
        con = sqlite3.connect(db("problem"))
        inv, total = con.execute("""SELECT i.invoice_id, i.total - COALESCE((SELECT SUM(amount) FROM payments p WHERE p.invoice_id = i.invoice_id), 0) FROM invoices i
            WHERE i.invoice_date <= '2025-10-01' AND i.total - COALESCE((SELECT SUM(amount) FROM payments p WHERE p.invoice_id = i.invoice_id), 0) > 0.005 ORDER BY i.invoice_id""").fetchone()
        path = edited_copy("problem", f"INSERT INTO payments VALUES ('PAYX1','{inv}','2025-12-01',{round(total, 2)},'cheque');")
        self.assertEqual(found(path)["invoices_open_over_60_days"], 22)

    def test_a_second_technician_with_extra_hours_makes_it_two(self):
        path = edited_copy("problem", """INSERT INTO time_records VALUES ('TRX1','T03','2025-06-02','job',NULL,300.0);
            INSERT INTO payroll_pays VALUES ('PPX1','T03','2025-06-01','2025-06-15',88.0,212.0,35.0,9000.0);""")
        self.assertEqual(found(path)["payroll_hours_vs_labour_hours"], 2)

    def test_filling_in_one_missing_technician_drops_the_count_to_10(self):
        con = sqlite3.connect(db("problem"))
        wo = con.execute("SELECT wo_id FROM work_orders WHERE status='completed' AND technician_id IS NULL ORDER BY wo_id").fetchone()[0]
        path = edited_copy("problem", f"UPDATE work_orders SET technician_id='T01' WHERE wo_id='{wo}';")
        self.assertEqual(found(path)["completed_wo_missing_technician_or_item"], 10)

    def test_a_check_that_hard_codes_the_wrong_count_would_be_caught(self):
        # the same idea in one line: after one repair the found count no longer equals the seeded count
        con = sqlite3.connect(db("problem"))
        wo = con.execute("SELECT wo_id FROM work_orders WHERE status='completed' AND service_item_id IS NULL ORDER BY wo_id").fetchone()[0]
        path = edited_copy("problem", f"UPDATE work_orders SET service_item_id=(SELECT service_item_id FROM service_items LIMIT 1) WHERE wo_id='{wo}';")
        self.assertNotEqual(found(path)["completed_wo_missing_technician_or_item"], EXPECTED_FOUND["completed_wo_missing_technician_or_item"])


class Build(unittest.TestCase):
    def test_the_data_builds_the_same_way_every_time(self):
        other = Path(tempfile.mkdtemp(prefix="applecroft-again-"))
        try:
            generate.build(other / "data")
            for version in ("problem", "fixed"):
                for f in sorted((TMP / "data" / version / "csv").glob("*.csv")):
                    a = hashlib.sha256(f.read_bytes()).hexdigest()
                    b = hashlib.sha256((other / "data" / version / "csv" / f.name).read_bytes()).hexdigest()
                    self.assertEqual(a, b, f"{version}/{f.name}")
            self.assertEqual((TMP / "data" / "problems.json").read_text(), (other / "data" / "problems.json").read_text())
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_the_two_versions_differ_only_where_the_problems_were_seeded(self):
        p, f = sqlite3.connect(db("problem")), sqlite3.connect(db("fixed"))
        for table in ("customers", "service_items", "technicians", "work_orders", "wo_materials"):
            a = p.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            b = f.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            self.assertEqual(a, b, table)
        self.assertEqual(f.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] - p.execute("SELECT COUNT(*) FROM invoices").fetchone()[0], 14)

    def test_the_size_matches_the_brief(self):
        con = sqlite3.connect(db("fixed"))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM technicians").fetchone()[0], 12)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 150)
        first, last = con.execute("SELECT MIN(work_date), MAX(work_date) FROM time_records").fetchone()
        self.assertTrue(first.startswith("2025-01") and last.startswith("2025-12"))

    def test_every_table_is_exported_as_csv_with_its_header(self):
        for version in ("problem", "fixed"):
            for table in generate.TABLES:
                first = (TMP / "data" / version / "csv" / f"{table}.csv").read_text(encoding="utf-8").splitlines()[0]
                self.assertEqual(first, ",".join(generate.COLUMNS[table]))

    def test_every_problem_has_the_three_lines_and_says_illustrative(self):
        meta = json.loads((TMP / "data" / "problems.json").read_text())
        self.assertEqual(meta["root_causes"], "illustrative")
        self.assertEqual(len(meta["problems"]), 5)
        for pr in meta["problems"]:
            for key in ("anomaly", "illustrative_root_cause", "enablement_fix"):
                self.assertTrue(pr[key].strip(), f"{pr['no']} {key}")

    def test_no_real_company_or_product_names_in_the_data_or_the_text(self):
        banned = ("quickbooks", "sage ", "servicetitan", "salesforce", "netsuite", "microsoft", "oracle", "sap ")
        blob = " ".join(f.read_text(encoding="utf-8", errors="ignore").lower() for f in (TMP / "data").rglob("*.csv"))
        blob += (ROOT / "generate.py").read_text(encoding="utf-8").lower() + (TMP / "data" / "problems.json").read_text().lower()
        for word in banned:
            self.assertNotIn(word, blob, word)


class Command(unittest.TestCase):
    def cli(self, version, json_path):
        return subprocess.run([sys.executable, str(ROOT / "check.py"), str(db(version)), "--json", str(json_path)], capture_output=True, text=True)

    def test_exit_code_is_1_on_the_problem_data_and_0_on_the_fixed_data(self):
        self.assertEqual(self.cli("problem", TMP / "p.json").returncode, 1)
        self.assertEqual(self.cli("fixed", TMP / "f.json").returncode, 0)

    def test_console_says_failed_with_the_count(self):
        out = self.cli("problem", TMP / "p2.json").stdout
        self.assertIn("completed_wo_without_invoice == 0 -> FAILED: 14 found", out)
        self.assertIn("5 of 10 checks passed, 5 failed", out)

    def test_json_has_what_the_page_will_read(self):
        self.cli("problem", TMP / "p3.json")
        rep = json.loads((TMP / "p3.json").read_text())
        self.assertEqual(rep["summary"], {"checks": 10, "passed": 5, "failed": 5})
        for c in rep["checks"]:
            for key in ("name", "status", "found", "expected", "detail", "kind"):
                self.assertIn(key, c)
            self.assertIn(c["status"], ("PASSED", "FAILED"))
        self.assertEqual([c["found"] for c in rep["checks"] if c["kind"] == "problem"], [14, 1, 23, 1, 11])


if __name__ == "__main__":
    unittest.main()
