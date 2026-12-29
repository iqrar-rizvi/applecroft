"""Proves the morning brief: every check behind a line, green and red decided by the count, and the two plain rules at their edges.

Run from the project folder:
    python -I -m unittest discover -s tests
"""
import contextlib
import io
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import brief  # noqa: E402
import check  # noqa: E402

FIXED = ROOT / "data" / "fixed" / "applecroft_fixed.sqlite"
PROBLEM = ROOT / "data" / "problem" / "applecroft_problem.sqlite"


def data_lines(b):
    return [x for x in b["lines"] if x["kind"] == "data"]


class Lines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixed = brief.build_brief(FIXED)
        cls.problem = brief.build_brief(PROBLEM)

    def test_fixed_data_has_every_data_line_green_and_one_work_line_to_chase(self):
        self.assertEqual([x["label"] for x in data_lines(self.fixed) if x["status"] == "red"], [])
        self.assertEqual([x["label"] for x in self.fixed["lines"] if x["status"] == "red"], ["Recommendations with no quote after 90 days"])
        self.assertEqual(self.fixed["summary"]["red_data"], 0)
        self.assertEqual(self.fixed["summary"]["red_work"], 1)
        self.assertEqual(self.fixed["headline"], "11 of 11 data lines are green. 1 work line to chase.")

    def test_problem_data_turns_the_five_faults_and_the_unbalanced_reports_red(self):
        red = {x["label"] for x in data_lines(self.problem) if x["status"] == "red"}
        self.assertEqual(red, {"Completed jobs with no invoice", "Contracts that cost more than they bring in", "Invoices still open after 60 days",
                               "Paid hours stay close to job hours", "Completed jobs missing a technician or a service item", "Report library tie-outs balance"})
        self.assertEqual(self.problem["headline"], "5 of 11 data lines are green, 6 red. 1 work line to chase.")

    def test_each_line_names_the_check_it_comes_from_and_every_check_has_a_line(self):
        sources = {x["source"] for x in self.fixed["lines"]}
        for c in check.run_checks(FIXED)["checks"]:
            self.assertIn(f"check.py: {c['name']}", sources, c["name"])
        for x in self.fixed["lines"]:
            self.assertTrue(x["detail"].strip(), x["label"])
            self.assertTrue(x["source"].strip(), x["label"])

    def test_a_line_is_red_exactly_when_its_count_is_above_zero(self):
        for b in (self.fixed, self.problem):
            for x in b["lines"]:
                self.assertEqual(x["status"], "green" if x["found"] == 0 else "red", x["label"])

    def test_lines_stay_inside_their_sections_in_the_stated_order(self):
        seen = [x["section"] for x in self.fixed["lines"]]
        self.assertEqual(sorted(set(seen), key=seen.index), brief.SECTIONS)
        self.assertEqual(seen, sorted(seen, key=brief.SECTIONS.index))

    def test_today_figures_have_no_status_and_match_the_database(self):
        con = sqlite3.connect(FIXED)
        open_n = con.execute("SELECT COUNT(*) FROM work_orders WHERE status IN ('scheduled','in_progress')").fetchone()[0]
        con.close()
        self.assertEqual(self.fixed["today"][0]["value"], str(open_n))
        for t in self.fixed["today"]:
            self.assertNotIn("status", t)

    def test_nothing_says_planted(self):
        self.assertNotIn("planted", json.dumps(self.problem).lower())


class PlainRules(unittest.TestCase):
    def copy_db(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name) / "copy.sqlite"
        shutil.copyfile(FIXED, dest)
        return dest

    def build_after(self, sql):
        db = self.copy_db()
        con = sqlite3.connect(db)
        con.execute(sql)
        con.commit()
        con.close()
        return brief.build_brief(db)

    def line(self, b, start):
        return next(x for x in b["lines"] if x["label"].startswith(start))

    def test_a_job_open_exactly_14_days_is_still_green_and_15_days_is_red(self):
        edge = self.build_after("UPDATE work_orders SET opened_date = '2025-12-17' WHERE wo_id = (SELECT wo_id FROM work_orders WHERE status = 'scheduled' LIMIT 1)")
        self.assertEqual(self.line(edge, "Jobs open more than")["status"], "green")
        over = self.build_after("UPDATE work_orders SET opened_date = '2025-12-16' WHERE wo_id = (SELECT wo_id FROM work_orders WHERE status = 'scheduled' LIMIT 1)")
        x = self.line(over, "Jobs open more than")
        self.assertEqual((x["status"], x["found"]), ("red", 1))
        self.assertIn("opened 2025-12-16", x["detail"])

    def test_a_completed_job_is_never_counted_as_open_too_long(self):
        b = self.build_after("UPDATE work_orders SET opened_date = '2025-01-01' WHERE status = 'completed'")
        self.assertEqual(self.line(b, "Jobs open more than")["status"], "green")

    def test_a_recommendation_waiting_exactly_90_days_is_green_and_91_is_red(self):
        clear = "UPDATE service_recommendations SET status = 'quoted', quoted_date = '2025-12-01' WHERE status = 'not_quoted'"
        db = self.copy_db()
        c = sqlite3.connect(db)
        c.execute(clear)
        c.execute("UPDATE service_recommendations SET status = 'not_quoted', quoted_date = NULL, recommended_date = '2025-10-02' WHERE rec_id = (SELECT MIN(rec_id) FROM service_recommendations)")
        c.commit()
        self.assertEqual(self.line(brief.build_brief(db), "Recommendations")["status"], "green")  # 90 days
        c.execute("UPDATE service_recommendations SET recommended_date = '2025-10-01' WHERE status = 'not_quoted'")
        c.commit()
        c.close()
        x = self.line(brief.build_brief(db), "Recommendations")
        self.assertEqual((x["status"], x["found"]), ("red", 1))

    def test_a_data_line_turns_red_when_a_completed_job_loses_its_invoice(self):
        b = self.build_after("DELETE FROM invoices WHERE invoice_id = (SELECT invoice_id FROM invoices WHERE kind = 'work_order' ORDER BY invoice_id LIMIT 1)")
        self.assertEqual(self.line(b, "Completed jobs with no invoice")["status"], "red")
        self.assertEqual(b["summary"]["red_data"] >= 1, True)

    def test_exit_code_is_1_only_when_a_data_line_is_red(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(brief.main([str(FIXED)]), 0)
            self.assertEqual(brief.main([str(PROBLEM)]), 1)


if __name__ == "__main__":
    unittest.main()
