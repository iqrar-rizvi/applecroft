"""Proves each report in the library ties out on the fixed data, and shows the seeded faults on the problem data.

    python -m unittest discover -s tests -v

The expected numbers are written here by hand, not read from the generator.
"""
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
import generate  # noqa: E402
import reports  # noqa: E402

TMP = None

ROWS = {"recommendations_not_quoted": 50, "technician_comments": 1091, "discounts_given": 140, "contract_visit_schedule": 55}


def setUpModule():
    global TMP
    TMP = Path(tempfile.mkdtemp(prefix="applecroft-lib-"))
    generate.build(TMP / "data")


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def db(version):
    return TMP / "data" / version / f"applecroft_{version}.sqlite"


def edited(version, sql, tag):
    dest = TMP / f"edit-{tag}.sqlite"
    shutil.copyfile(db(version), dest)
    con = sqlite3.connect(dest)
    con.executescript(sql)
    con.commit()
    con.close()
    return dest


def failing(lib):
    return {(r["id"], t["label"]) for r in lib["reports"] for t in r["tie_outs"] if not t["ok"]}


class Library(unittest.TestCase):
    def test_the_library_has_four_reports_with_the_expected_row_counts(self):
        lib = reports.build_library(db("fixed"))
        self.assertEqual({r["id"]: len(r["rows"]) for r in lib["reports"]}, ROWS)

    def test_every_tie_out_balances_on_the_fixed_data(self):
        lib = reports.build_library(db("fixed"))
        self.assertEqual(failing(lib), set())
        self.assertEqual(sum(len(r["tie_outs"]) for r in lib["reports"]), 15)

    def test_the_problem_data_shows_exactly_two_unbalanced_tie_outs(self):
        lib = reports.build_library(db("problem"))
        self.assertEqual(failing(lib), {
            ("technician_comments", "Comments written by someone other than the job's technician (should be 0)"),
            ("discounts_given", "Discounted jobs with no invoice (should be 0)"),
        })

    def test_the_headline_numbers(self):
        r = {x["id"]: x for x in reports.build_library(db("fixed"))["reports"]}
        self.assertIn("50 recommendations worth $76,719.50 have no quote", r["recommendations_not_quoted"]["summary"])
        self.assertIn("1091 comments from 12 technicians", r["technician_comments"]["summary"])
        self.assertIn("140 discounts worth $21,994.14", r["discounts_given"]["summary"])
        self.assertIn("55 contracts, 139 visits done, 0 missed", r["contract_visit_schedule"]["summary"])

    def test_the_four_new_tables_leave_the_old_rows_alone(self):
        # The older tables are built from their own random streams, so their row counts do not move.
        con = sqlite3.connect(db("fixed"))
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("customers", "work_orders", "invoices", "payments", "wo_labour", "wo_materials")}
        self.assertEqual(counts, {"customers": 150, "work_orders": 2449, "invoices": 2872, "payments": 2927, "wo_labour": 2456, "wo_materials": 5775})


class DeliberateBreaks(unittest.TestCase):
    """Each tie-out must fail when the thing it guards is broken on purpose."""

    def test_a_not_quoted_row_with_a_quote_date_is_caught(self):
        p = edited("fixed", "UPDATE service_recommendations SET quoted_date = '2025-02-01' WHERE rec_id = (SELECT MIN(rec_id) FROM service_recommendations WHERE status = 'not_quoted');", "q")
        self.assertIn(("recommendations_not_quoted", "Not-quoted rows that have a quote date (should be 0)"), failing(reports.build_library(p)))

    def test_a_discount_that_does_not_match_its_invoice_is_caught(self):
        p = edited("fixed", "UPDATE wo_discounts SET discount_amount = discount_amount + 5 WHERE discount_id = 'DSC0001';", "d")
        self.assertIn(("discounts_given", "List price minus discount equals the invoice subtotal (dollars)"), failing(reports.build_library(p)))

    def test_a_visit_tied_to_another_contracts_job_is_caught(self):
        p = edited("fixed", "UPDATE contract_visits SET wo_id = (SELECT wo_id FROM work_orders WHERE contract_id IS NOT NULL AND contract_id != 'SC001' AND wo_type = 'maintenance' LIMIT 1) WHERE visit_id = 'VIS0001';", "v")
        self.assertIn(("contract_visit_schedule", "Visits tied to a job from a different contract (should be 0)"), failing(reports.build_library(p)))

    def test_a_comment_on_an_open_job_is_caught(self):
        p = edited("fixed", "UPDATE work_orders SET status = 'in_progress' WHERE wo_id = (SELECT wo_id FROM wo_comments LIMIT 1);", "c")
        self.assertIn(("technician_comments", "Comments on jobs that are not completed (should be 0)"), failing(reports.build_library(p)))


class CommandLine(unittest.TestCase):
    def run_cli(self, version, out):
        return subprocess.run([sys.executable, str(ROOT / "reports.py"), str(db(version)), "--json", str(out)], capture_output=True, text=True)

    def test_exit_code_is_zero_when_balanced_and_one_when_not(self):
        ok = self.run_cli("fixed", TMP / "ok.json")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = self.run_cli("problem", TMP / "bad.json")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("UNBALANCED", bad.stdout)
        self.assertEqual(len(json.loads((TMP / "bad.json").read_text(encoding="utf-8"))["reports"]), 4)

    def test_the_committed_json_matches_a_fresh_run(self):
        for version in ("fixed", "problem"):
            fresh = reports.build_library(db(version))
            committed = json.loads((ROOT / "output" / f"reports_{version}.json").read_text(encoding="utf-8"))
            self.assertEqual(fresh, committed, version)


if __name__ == "__main__":
    unittest.main()
