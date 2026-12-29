"""Proves the contract renewal tracker: one row per contract, the money at risk, the flags, the tie-outs, and what changes in the problem data.

Run from the project folder:
    python -I -m unittest discover -s tests
"""
import contextlib
import datetime
import io
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate  # noqa: E402
import renewals  # noqa: E402

FIXED = ROOT / "data" / "fixed" / "applecroft_fixed.sqlite"
PROBLEM = ROOT / "data" / "problem" / "applecroft_problem.sqlite"


def failing(t):
    return [x["label"] for x in t["tie_outs"] if not x["ok"]]


class Tracker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixed = renewals.build_tracker(FIXED)
        cls.problem = renewals.build_tracker(PROBLEM)

    def test_one_row_per_contract_in_both_datasets_sorted_by_decision_date(self):
        for t in (self.fixed, self.problem):
            self.assertEqual(len(t["rows"]), 55)
            self.assertEqual(len({r[0] for r in t["rows"]}), 55)
            dates = [r[4] for r in t["rows"]]
            self.assertEqual(dates, sorted(dates))

    def test_every_contract_renews_the_day_after_it_ends_and_has_one_of_four_owners(self):
        for t in (self.fixed, self.problem):
            for r in t["rows"]:
                self.assertEqual(r[5], "2026-01-01", r[0])
                self.assertIn(r[3], renewals.OWNERS, r[0])
        self.assertEqual({r[3] for r in self.fixed["rows"]}, set(renewals.OWNERS))

    def test_the_money_at_risk_and_declined_match_the_hand_added_figures(self):
        self.assertEqual(self.fixed["at_risk"], 29378.40)
        self.assertEqual(self.fixed["lost"], 13920.00)
        self.assertEqual(self.fixed["counts"], {"renewed": 34, "quote_sent": 13, "not_contacted": 5, "declined": 3})
        self.assertEqual(sum(r[10] for r in self.fixed["rows"]), 29378.40)
        for r in self.fixed["rows"]:
            self.assertEqual(r[10], r[9] if r[7] in ("Quote Sent", "Not Contacted") else 0.0, r[0])  # the renewal price, not the old price

    def test_fixed_data_balances_and_has_no_billing_disagreement(self):
        self.assertEqual(failing(self.fixed), [])
        self.assertFalse([r for r in self.fixed["rows"] if "Billing date differs" in r[11]])
        self.assertEqual(self.fixed["flagged"], 5)  # the five contracts nobody has contacted after their decision date

    def test_problem_data_shows_exactly_the_four_seeded_billing_dates(self):
        self.assertEqual(failing(self.problem), ["Billing start differs from the renewal date (should be 0)"])
        off = sorted(r[0] for r in self.problem["rows"] if "Billing date differs" in r[11])
        self.assertEqual(off, ["SC003", "SC010", "SC019", "SC030"])
        got = {r[0]: r[6] for r in self.problem["rows"] if r[0] in off}
        self.assertEqual(got, {"SC003": "2026-02-01", "SC010": "2026-02-01", "SC019": "2025-12-15", "SC030": "2026-01-15"})
        self.assertEqual(self.problem["tie_outs"][-1]["report"], 4)

    def test_flag_rule_at_its_edges(self):
        f = renewals.flags_for
        self.assertEqual(f("not_contacted", "2025-12-30", "2026-01-01", "2026-01-01", "2025-12-31"), ["Decision date passed, not contacted"])
        self.assertEqual(f("not_contacted", "2025-12-31", "2026-01-01", "2026-01-01", "2025-12-31"), [])  # due today is not late
        self.assertEqual(f("quote_sent", "2025-11-01", "2026-01-01", "2026-01-01", "2025-12-31"), [])  # a quote is out, so it is not "not contacted"
        self.assertEqual(f("renewed", "2025-11-01", "2026-01-01", "2026-01-02", "2025-12-31"), ["Billing date differs from renewal date"])
        self.assertEqual(len(f("not_contacted", "2025-11-01", "2026-01-01", "2026-02-01", "2025-12-31")), 2)

    def test_exit_code_is_1_only_when_a_tie_out_is_off(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(renewals.main([str(FIXED)]), 0)
            self.assertEqual(renewals.main([str(PROBLEM)]), 1)

    def test_nothing_says_planted(self):
        self.assertNotIn("planted", repr(self.problem).lower())


class Breaks(unittest.TestCase):
    def build_after(self, sql):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "copy.sqlite"
        shutil.copyfile(FIXED, db)
        con = sqlite3.connect(db)
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute(sql)
        con.commit()
        con.close()
        return renewals.build_tracker(db)

    def test_a_missing_renewal_row_is_caught_twice(self):
        t = self.build_after("DELETE FROM contract_renewals WHERE renewal_id = 'REN0001'")
        self.assertEqual(len(t["rows"]), 54)
        self.assertEqual(set(failing(t)), {"Contracts listed", "Contracts with no renewal row (should be 0)"})

    def test_a_renewal_that_starts_on_the_wrong_day_is_caught(self):
        t = self.build_after("UPDATE contract_renewals SET renewal_start = '2026-01-05', billing_start = '2026-01-05' WHERE renewal_id = 'REN0002'")
        self.assertEqual(failing(t), ["Renewals that do not start the day after the contract ends (should be 0)"])

    def test_a_renewal_for_a_contract_that_does_not_exist_is_caught(self):
        t = self.build_after("UPDATE contract_renewals SET contract_id = 'SC999' WHERE renewal_id = 'REN0003'")
        self.assertIn("Renewal rows that belong to no contract (should be 0)", failing(t))

    def test_moving_one_billing_date_turns_the_flag_on_for_that_row_only(self):
        t = self.build_after("UPDATE contract_renewals SET billing_start = '2026-03-01' WHERE renewal_id = 'REN0004'")
        flagged = [r[0] for r in t["rows"] if "Billing date differs" in r[11]]
        self.assertEqual(flagged, ["SC004"])
        self.assertEqual(t["tie_outs"][-1]["report"], 1)

    def test_a_repriced_renewal_changes_the_money_at_risk_by_the_difference(self):
        before = renewals.build_tracker(FIXED)
        open_one = next(r for r in before["rows"] if r[7] == "Quote Sent")
        t = self.build_after(f"UPDATE contract_renewals SET new_annual_price = new_annual_price + 100 WHERE contract_id = '{open_one[0]}'")
        self.assertEqual(t["at_risk"], round(before["at_risk"] + 100, 2))
        self.assertEqual(failing(t), [])

    def test_a_contract_that_renews_stops_counting_as_at_risk(self):
        before = renewals.build_tracker(FIXED)
        open_one = next(r for r in before["rows"] if r[7] == "Quote Sent")
        t = self.build_after(f"UPDATE contract_renewals SET status = 'renewed' WHERE contract_id = '{open_one[0]}'")
        self.assertEqual(t["at_risk"], round(before["at_risk"] - open_one[9], 2))
        self.assertEqual(failing(t), [])  # report and database moved together


class Built(unittest.TestCase):
    """The data builder itself: built twice into a temporary folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with contextlib.redirect_stdout(io.StringIO()):
            cls.clean, cls.problem, _ = generate.build(Path(cls.tmp.name) / "a")
            cls.again, _, _ = generate.build(Path(cls.tmp.name) / "b")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_renewal_starts_the_day_after_its_contract_ends(self):
        end = {c["contract_id"]: c["end_date"] for c in self.clean["service_contracts"]}
        for r in self.clean["contract_renewals"]:
            self.assertEqual(r["renewal_start"], str(datetime.date.fromisoformat(end[r["contract_id"]]) + datetime.timedelta(days=1)), r["contract_id"])
            self.assertEqual(r["billing_start"], r["renewal_start"])

    def test_building_twice_gives_the_same_renewals(self):
        self.assertEqual(self.clean["contract_renewals"], self.again["contract_renewals"])

    def test_the_problem_copy_differs_only_in_four_billing_dates(self):
        diffs = [(a["renewal_id"], a["billing_start"], b["billing_start"]) for a, b in zip(self.clean["contract_renewals"], self.problem["contract_renewals"]) if a != b]
        self.assertEqual(len(diffs), 4)
        by_id = {r["renewal_id"]: r["contract_id"] for r in self.clean["contract_renewals"]}
        self.assertEqual(sorted(by_id[d[0]] for d in diffs), ["SC003", "SC010", "SC019", "SC030"])  # the answer is written here by hand
        for a, b in zip(self.clean["contract_renewals"], self.problem["contract_renewals"]):
            self.assertEqual({k: v for k, v in a.items() if k != "billing_start"}, {k: v for k, v in b.items() if k != "billing_start"})

    def test_adding_the_table_changed_no_older_table_size(self):
        self.assertEqual((len(self.clean["customers"]), len(self.clean["technicians"]), len(self.clean["service_contracts"])), (150, 12, 55))
        self.assertEqual(len(self.clean["contract_renewals"]), len(self.clean["service_contracts"]))


if __name__ == "__main__":
    unittest.main()
