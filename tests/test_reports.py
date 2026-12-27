"""Proves the Excel workbook and the print report say what the page's data model says.

Needs openpyxl (the workbook is the only part of the project that does). Run from the project folder:
    python -I -m unittest discover -s tests
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build_reports  # noqa: E402

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None


@unittest.skipIf(openpyxl is None, "openpyxl is not installed")
class Workbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = build_reports.load_model()

    def workbook(self, model):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "r.xlsx"
        build_reports.write_xlsx(model, path)
        return openpyxl.load_workbook(path)

    def test_the_sheets_and_the_ten_check_rows_are_there(self):
        wb = self.workbook(self.model)
        self.assertEqual(wb.sheetnames, ["Summary", "Checks", "Totals", "Faults"])
        self.assertEqual(wb["Checks"].max_row, 11)
        self.assertEqual(wb["Totals"].max_row, 6)
        self.assertEqual(wb["Faults"].max_row, 6)

    def test_every_status_and_count_matches_the_model(self):
        ws = self.workbook(self.model)["Checks"]
        by_name = {c["check_name"]: c for c in self.model["checks"]}
        for row in ws.iter_rows(min_row=2, values_only=True):
            c = by_name[row[2]]
            with self.subTest(check=row[2]):
                self.assertEqual(row[5], build_reports.STATUS_WORD[c["before"]["status"]])
                self.assertEqual(row[9], build_reports.STATUS_WORD[c["after"]["status"]])
                self.assertEqual(row[6], c["before"]["count"])
                self.assertEqual(row[7], c["before"]["value"])
                self.assertEqual(row[11], c["after"]["value"])

    def test_the_change_column_and_summary_are_live_formulas(self):
        wb = self.workbook(self.model)
        self.assertEqual(wb["Checks"]["M2"].value, "=L2-H2")
        self.assertTrue(str(wb["Summary"]["B8"].value).startswith("=COUNTIF(Checks!F2:F11"))

    def test_the_faults_sheet_carries_cause_fix_and_sop(self):
        ws = self.workbook(self.model)["Faults"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            self.assertTrue(row[5] and row[6] and row[7], row)

    def test_break_a_status_in_the_model_and_the_workbook_follows(self):
        broken = copy.deepcopy(self.model)
        next(c for c in broken["checks"] if c["id"] == "revenue_leak")["after"]["status"] = "failed"
        ws = self.workbook(broken)["Checks"]
        self.assertEqual(ws["J2"].value, "Failed")


class PrintReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = build_reports.load_model()
        cls.html = build_reports.report_html(cls.model)

    def test_every_check_and_fault_is_in_the_report(self):
        for c in self.model["checks"]:
            if c["kind"] != "tie_out_group":
                self.assertIn(c["check_name"], self.html)
        for n in range(1, 6):
            self.assertIn(f"Fault {n}:", self.html)

    def test_the_headline_counts_come_from_the_model(self):
        s = self.model["summary"]
        self.assertIn(f"{s['before']['failed']} of {s['before']['checks']} checks failed", self.html)

    def test_no_banned_words(self):
        for word in ("planted", "cedar ridge"):
            self.assertNotIn(word, self.html.lower())

    def test_break_a_status_and_the_report_follows(self):
        broken = copy.deepcopy(self.model)
        next(c for c in broken["checks"] if c["id"] == "billed_total")["before"]["status"] = "untied"
        self.assertIn("Unbalanced", build_reports.report_html(broken))


if __name__ == "__main__":
    unittest.main()
