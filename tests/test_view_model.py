"""Proves the page's data model says exactly what the checks found, and that a broken check shows up in it.

Run from the project folder:   python -I -m unittest discover -s tests
The model is built from output/checks_problem.json and output/checks_fixed.json (run check.py with
--json on each database first, as the README shows). The deliberate-break tests copy those two files
into a temporary folder, change one result on purpose, rebuild the model and check it follows.
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import view_model  # noqa: E402

PROBLEMS = json.loads((ROOT / "data" / "problems.json").read_text(encoding="utf-8"))
FAULT_CHECKS = [p["check"] for p in PROBLEMS["problems"]]


def stems(text):
    """Words of five letters or more, cut to their first five letters, so repriced matches reprice."""
    return {w[:5] for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 5}


def overlap(short, full):
    s = stems(short)
    return len(s & stems(full)) / len(s)


class ModelFromTheChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = view_model.build()
        cls.by_id = {c["id"]: c for c in cls.model["checks"]}
        cls.by_check = {c["check_name"]: c for c in cls.model["checks"]}

    def test_every_fault_fails_before_with_the_seeded_count_and_passes_after(self):
        for p in PROBLEMS["problems"]:
            c = self.by_check[p["check"]]
            with self.subTest(check=p["check"]):
                self.assertEqual(c["before"]["status"], "failed")
                self.assertEqual(c["before"]["count"], p["seeded_count"])
                self.assertEqual(c["after"]["status"], "passed")
                self.assertEqual(c["after"]["count"], 0)

    def test_every_tie_out_is_tied_in_both_datasets(self):
        for tid in self.model["tie_out_ids"]:
            with self.subTest(tie_out=tid):
                self.assertEqual(self.by_id[tid]["before"]["status"], "tied")
                self.assertEqual(self.by_id[tid]["after"]["status"], "tied")

    def test_the_summary_counts_match_the_per_check_statuses(self):
        s = self.model["summary"]
        failed = sum(c["before"]["status"] == "failed" for c in self.model["checks"])
        self.assertEqual(s["before"]["failed"], failed)
        self.assertEqual(s["before"]["passed"] + s["before"]["failed"], 10)
        self.assertEqual(s["after"]["failed"], 0)

    def test_the_sample_ids_are_the_first_seeded_ones(self):
        seeded = PROBLEMS["seeded"]
        self.assertEqual(self.by_id["revenue_leak"]["evidence"]["samples"], sorted(seeded["revenue_leak"])[:5])
        self.assertEqual(self.by_id["data_entry_gap"]["evidence"]["samples"], sorted(seeded["data_entry_gap"])[:5])

    def test_the_short_cause_and_fix_lines_still_say_what_problems_json_says(self):
        # The page shows hand-shortened lines, so exact words can differ. At least half of the long
        # words in a short line must appear (by first five letters) in the full text, so a line
        # rewritten to say something else makes this fail.
        for p in PROBLEMS["problems"]:
            enable = self.by_check[p["check"]]["enablement"]
            with self.subTest(check=p["check"], part="cause"):
                self.assertGreaterEqual(overlap(enable["cause_illustrative"], p["illustrative_root_cause"]), 0.5)
            with self.subTest(check=p["check"], part="fix"):
                self.assertGreaterEqual(overlap(enable["fix_illustrative"], p["enablement_fix"]), 0.5)

    def test_every_card_in_every_view_exists_and_each_view_has_six(self):
        for role, view in self.model["views"].items():
            with self.subTest(role=role):
                self.assertEqual(len(view["cards"]), 6)
                for cid in view["cards"]:
                    self.assertIn(cid, self.by_id)
                    self.assertIn(role, self.by_id[cid]["roles"])

    def test_the_changed_cards_say_how_much_changed(self):
        for c in self.model["checks"]:
            with self.subTest(card=c["id"]):
                if c["before"]["value"] != c["after"]["value"]:
                    self.assertRegex(c["delta"]["summary"], r"\d")
                else:
                    self.assertEqual(c["delta"]["summary"], "Unchanged")

    def test_the_command_points_at_a_database_that_exists(self):
        for c in self.model["checks"]:
            for key in ("cli_db_before", "cli_db_after"):
                self.assertTrue((ROOT / c["evidence"][key]).exists(), c["evidence"][key])

    def test_no_real_company_or_banned_word_appears_in_the_model(self):
        text = json.dumps(self.model).lower()
        for word in ("planted", "cedar ridge", "cedar_ridge"):
            self.assertNotIn(word, text)


def view_model_problem():
    return json.loads((view_model.OUT / "checks_problem.json").read_text(encoding="utf-8"))


class SopNotes(unittest.TestCase):
    """Each fault has a written SOP that names its own check, and the page can link to it."""

    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, "-I", str(ROOT / "build_site.py")], check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
        cls.model = json.loads((ROOT / "site" / "view_model.json").read_text(encoding="utf-8"))

    def test_every_fault_has_an_sop_that_names_its_check_and_fault_number(self):
        for p in PROBLEMS["problems"]:
            card = next(c for c in self.model["checks"] if c["check_name"] == p["check"])
            slug = card["enablement"]["sop_path"].split("#sop-")[1]
            md = (ROOT / "sops" / f"{slug}.md").read_text(encoding="utf-8")
            with self.subTest(check=p["check"]):
                self.assertIn(p["check"], md)
                self.assertIn(f"**Fault {p['no']}: {p['name']}.**", md)
                for heading in ("## Purpose", "## Steps", "## How to know it worked", "## Escalation & exceptions"):
                    self.assertIn(heading, md)
                self.assertEqual(card["enablement"]["sop_status"], "written")

    def test_every_runbook_is_in_the_sop_page_and_every_link_points_at_one(self):
        page = (ROOT / "site" / "sops" / "index.html").read_text(encoding="utf-8")
        for card in self.model["checks"]:
            if card["kind"] == "fault":
                en = card["enablement"]
                with self.subTest(sop=en["sop_path"]):
                    self.assertTrue(en["sop_path"].startswith("sops/#sop-"))
                    anchor = en["sop_path"].split("#")[1]
                    self.assertEqual(page.count(f'id="{anchor}"'), 1)
                    self.assertEqual(page.count(f'<li><a href="#{anchor}" title='), 1)  # one pill in the row; Related and Previous or Next links are extra
                    self.assertIn(en["sop_title"], page)
                    self.assertIn(f"{card['before']['count']} found", page)

    def test_the_sop_page_says_illustrative_and_never_claims_real_workflows(self):
        page = (ROOT / "site" / "sops" / "index.html").read_text(encoding="utf-8").lower()
        self.assertIn("sample workflow", page)
        self.assertIn("illustrative", page)
        self.assertNotIn("real workflow", page)

    def test_tie_outs_need_no_sop(self):
        for card in self.model["checks"]:
            if card["kind"] != "fault":
                self.assertEqual(card["enablement"]["sop_status"], "not_needed")

    def test_the_sops_use_no_banned_words(self):
        for md in (ROOT / "sops").glob("*.md"):
            text = md.read_text(encoding="utf-8").lower()
            for word in ("planted", "cedar ridge"):
                self.assertNotIn(word, text, md.name)


class DeliberateBreaks(unittest.TestCase):
    """Change one check result on purpose and see the model notice."""

    def build_with(self, change):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name)
        for name in ("checks_problem.json", "checks_fixed.json"):
            data = json.loads((view_model.OUT / name).read_text(encoding="utf-8"))
            change(name, data)
            (out / name).write_text(json.dumps(data), encoding="utf-8")
        old = view_model.OUT
        view_model.OUT = out
        try:
            return view_model.build()
        finally:
            view_model.OUT = old

    def test_a_fault_left_in_the_fixed_data_shows_as_failed_after_cleanup(self):
        for check in FAULT_CHECKS:
            def change(name, data, check=check):
                if name == "checks_fixed.json":
                    broken = next(c for c in view_model_problem()["checks"] if c["name"] == check)
                    data["checks"] = [broken if c["name"] == check else c for c in data["checks"]]
            with self.subTest(check=check):
                model = self.build_with(change)
                card = next(c for c in model["checks"] if c["check_name"] == check)
                self.assertEqual(card["after"]["status"], "failed")
                self.assertGreater(card["after"]["count"], 0)

    def test_a_tie_out_that_stops_agreeing_shows_as_untied(self):
        for tie in [c["check_name"] for c in view_model.build()["checks"] if c["kind"] == "tie_out"]:
            def change(name, data, tie=tie):
                if name == "checks_problem.json":
                    for c in data["checks"]:
                        if c["name"] == tie:
                            c["status"], c["found"] = "FAILED", 1
            with self.subTest(tie_out=tie):
                model = self.build_with(change)
                card = next(c for c in model["checks"] if c["check_name"] == tie)
                self.assertEqual(card["before"]["status"], "untied")
                group = next(c for c in model["checks"] if c["id"] == "tie_outs_all")
                self.assertEqual(group["before"]["status"], "untied")

    def test_a_fault_that_is_already_clean_in_the_problem_data_shows_as_passed_before(self):
        def change(name, data):
            if name == "checks_problem.json":
                for c in data["checks"]:
                    if c["name"] == "completed_wo_without_invoice":
                        c["status"], c["found"] = "PASSED", 0
        model = self.build_with(change)
        card = next(c for c in model["checks"] if c["id"] == "revenue_leak")
        self.assertEqual(card["before"]["status"], "passed")


if __name__ == "__main__":
    unittest.main()
