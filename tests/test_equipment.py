"""The equipment map's data file against the database, and its counts worked out a second way (SQLite date arithmetic, not the page's JavaScript)."""
import json
import re
import sqlite3
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YEARS = {"furnace": 10, "boiler": 10, "heat pump": 10, "water heater": 6, "central air": 5, "split system": 5, "rooftop unit": 5, "make-up air unit": 5}
AS_OF = re.search(r'var AS_OF = "([\d-]+)"', (ROOT / "site" / "equipment" / "logic.js").read_text(encoding="utf-8")).group(1)


class EquipmentData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = json.loads((ROOT / "site" / "equipment" / "equipment.json").read_text(encoding="utf-8"))
        cls.con = sqlite3.connect(ROOT / "data" / "fixed" / "applecroft_fixed.sqlite")

    def test_one_row_for_each_service_item_with_its_install_date(self):
        db = dict(self.con.execute("SELECT service_item_id, install_date FROM service_items"))
        self.assertEqual({i["id"]: i["install_date"] for i in self.items}, db)
        self.assertEqual(len(self.items), 296)

    def test_no_install_date_is_29_february(self):
        # SQLite and the page differ on where a leap-day install ends (1 March against 28 February), so the second way of counting needs there to be none
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM service_items WHERE install_date LIKE '%-02-29'").fetchone()[0], 0)

    def test_every_kind_of_equipment_has_a_warranty_rule(self):
        kinds = {r[0] for r in self.con.execute("SELECT DISTINCT item_type FROM service_items")}
        self.assertEqual(kinds, set(YEARS))

    def counts(self, override=None):
        out = {"expired": 0, "d90": 0, "d365": 0, "covered": 0}
        for sid, item_type, install in self.con.execute("SELECT service_item_id, item_type, install_date FROM service_items"):
            if override and sid in override:
                install = override[sid]
            end = self.con.execute("SELECT date(?, ?)", (install, f"+{YEARS[item_type]} years")).fetchone()[0]
            left = self.con.execute("SELECT CAST(julianday(?) - julianday(?) AS INTEGER)", (end, AS_OF)).fetchone()[0]
            out["expired" if left < 0 else "d90" if left <= 90 else "d365" if left <= 365 else "covered"] += 1
        return out

    def test_the_status_counts_worked_out_in_sql_match_the_page(self):
        self.assertEqual(self.counts(), {"expired": 196, "d90": 4, "d365": 10, "covered": 86})

    def test_a_break_is_seen_and_put_back(self):
        # one old furnace given a new install date moves exactly one item from Expired to Covered; with no change the counts return
        sid = self.con.execute("SELECT service_item_id FROM service_items WHERE item_type = 'furnace' AND install_date < '2012-01-01' LIMIT 1").fetchone()[0]
        self.assertEqual(self.counts({sid: "2025-06-01"}), {"expired": 195, "d90": 4, "d365": 10, "covered": 87})
        self.assertEqual(self.counts(), {"expired": 196, "d90": 4, "d365": 10, "covered": 86})

    def test_last_service_is_the_latest_completed_job_on_that_item(self):
        for i in self.items[:60]:
            row = self.con.execute("SELECT MAX(completed_date) FROM work_orders WHERE service_item_id = ? AND status = 'completed'", (i["id"],)).fetchone()[0]
            self.assertEqual(i["last_service"], row or "")


if __name__ == "__main__":
    unittest.main()
