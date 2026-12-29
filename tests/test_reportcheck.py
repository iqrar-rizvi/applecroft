"""Proves the report-versus-SQL checker finds each kind of difference, with the right reason, and cannot change the database.

    python -m unittest discover -s tests -v

The expected findings are written here by hand. The stale example was made with four known mistakes:
one row dropped (REC0010), one estimate raised by 50 dollars (REC0036), one equipment name in capitals (REC0076)
and one made-up row added (REC9999).
"""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate  # noqa: E402
import reportcheck  # noqa: E402

TMP = None
EX = ROOT / "examples"


def setUpModule():
    global TMP
    TMP = Path(tempfile.mkdtemp(prefix="applecroft-rc-"))
    generate.build(TMP / "data")


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def db():
    return TMP / "data" / "fixed" / "applecroft_fixed.sqlite"


def write_csv(name, header, rows):
    p = TMP / name
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    return p


def sql(name, text):
    p = TMP / name
    p.write_text(text, encoding="utf-8")
    return p


class Examples(unittest.TestCase):
    def test_the_good_example_matches(self):
        r = reportcheck.check(EX / "unquoted_good.csv", EX / "unquoted.sql", db())
        self.assertTrue(r["matches"])
        self.assertEqual((r["report_rows"], r["query_rows"]), (50, 50))

    def test_the_stale_example_has_exactly_the_four_known_differences(self):
        r = reportcheck.check(EX / "unquoted_stale.csv", EX / "unquoted.sql", db())
        self.assertEqual(r["counts"], {"missing": 1, "extra": 1, "differs": 2, "duplicate": 0})
        by = {(f["kind"], f["key"][0]): f for f in r["findings"]}
        self.assertEqual(set(by), {("missing", "REC0010"), ("extra", "REC9999"), ("differs", "REC0036"), ("differs", "REC0076")})
        self.assertIn("differs by 50.00", by[("differs", "REC0036")]["reason"])
        self.assertEqual(by[("differs", "REC0036")]["column"], "Estimate ($)")
        self.assertEqual(by[("differs", "REC0076")]["reason"], "same text apart from capital letters or spacing")
        self.assertEqual(by[("extra", "REC9999")]["line"], 51)

    def test_the_example_files_are_the_a608_report_rows(self):
        lib = json.loads((ROOT / "output" / "reports_fixed.json").read_text(encoding="utf-8"))
        rep = [x for x in lib["reports"] if x["id"] == "recommendations_not_quoted"][0]
        with open(EX / "unquoted_good.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], rep["columns"][:7])
        self.assertEqual([r[0] for r in rows[1:]], [r[0] for r in rep["rows"]])


class Comparison(unittest.TestCase):
    SQL = 'SELECT technician_id AS "Id", name AS "Name", hourly_wage AS "Wage" FROM technicians ORDER BY technician_id'

    def good_rows(self):
        import sqlite3
        return [[a, b, c] for a, b, c in sqlite3.connect(db()).execute(self.SQL)]

    def run_check(self, rows, header=("Id", "Name", "Wage"), **kw):
        return reportcheck.check(write_csv("r.csv", header, rows), sql("q.sql", self.SQL), db(), **kw)

    def test_columns_match_by_name_in_any_order_and_money_with_a_dollar_sign_matches(self):
        rows = [[a, b.upper(), f"${c:,.2f}"] for a, b, c in self.good_rows()]
        r = self.run_check([[row[2], row[0], row[1]] for row in rows], header=("wage", " ID ", "NAME"), key=["id"])
        self.assertEqual([f["kind"] for f in r["findings"]], ["differs"] * 12)  # the names are in capitals
        self.assertTrue(all(f["reason"] == "same text apart from capital letters or spacing" for f in r["findings"]))
        self.assertEqual(r["counts"]["differs"], 12)

    def test_money_agrees_within_half_a_cent_and_not_beyond(self):
        rows = self.good_rows()
        rows[0][2] = round(rows[0][2] + 0.004, 3)
        self.assertTrue(self.run_check(rows)["matches"])
        rows[0][2] = rows[0][2] + 0.02
        r = self.run_check(rows)
        self.assertEqual([(f["kind"], f["column"]) for f in r["findings"]], [("differs", "Wage")])

    def test_a_duplicate_key_in_the_report_is_reported_once_and_not_compared_twice(self):
        rows = self.good_rows()
        rows.append(list(rows[2]))
        r = self.run_check(rows)
        self.assertEqual(r["counts"], {"missing": 0, "extra": 0, "differs": 0, "duplicate": 1})
        self.assertIn("first on line 4", r["findings"][0]["reason"])

    def test_a_blank_where_the_query_has_a_value_is_called_blank(self):
        rows = self.good_rows()
        rows[1][1] = ""
        r = self.run_check(rows)
        self.assertEqual(r["findings"][0]["reason"], "one side is blank")

    def test_a_two_column_key(self):
        sqltext = "SELECT customer_id AS c, service_item_id AS s, item_type AS t FROM service_items ORDER BY 2"
        import sqlite3
        rows = [list(r) for r in sqlite3.connect(db()).execute(sqltext)]
        rows[5][2] = "changed"
        p = write_csv("k.csv", ("c", "s", "t"), rows)
        r = reportcheck.check(p, sql("k.sql", sqltext), db(), key=["c", "s"])
        self.assertEqual(r["counts"]["differs"], 1)
        self.assertEqual(r["findings"][0]["key"], [rows[5][0], rows[5][1]])

    def test_columns_only_on_one_side_are_listed_not_compared(self):
        rows = [[a, b, c, "x"] for a, b, c in self.good_rows()]
        r = self.run_check(rows, header=("Id", "Name", "Wage", "Notes"))
        self.assertTrue(r["matches"])
        self.assertEqual(r["only_in_report"], ["Notes"])


class Safety(unittest.TestCase):
    def sha(self):
        return hashlib.sha256(db().read_bytes()).hexdigest()

    def test_only_one_select_is_accepted_and_the_database_never_changes(self):
        before = self.sha()
        report = write_csv("s.csv", ("a",), [["1"]])
        for bad in ("DELETE FROM customers", "DROP TABLE customers", "SELECT 1; DELETE FROM customers", "UPDATE customers SET name = 'x'", "PRAGMA writable_schema = 1"):
            with self.assertRaises(reportcheck.CheckError, msg=bad):
                reportcheck.check(report, sql("bad.sql", bad), db(), key=["a"])
        self.assertEqual(self.sha(), before)

    def test_a_with_query_is_accepted(self):
        report = write_csv("w.csv", ("n",), [["150"]])
        r = reportcheck.check(report, sql("w.sql", "WITH t AS (SELECT COUNT(*) AS n FROM customers) SELECT n FROM t"), db(), key=["n"])
        self.assertTrue(r["matches"])

    def test_a_missing_key_column_is_a_clear_error(self):
        with self.assertRaises(reportcheck.CheckError):
            reportcheck.check(EX / "unquoted_good.csv", EX / "unquoted.sql", db(), key=["Nope"])

    def test_a_bad_query_is_a_clear_error(self):
        with self.assertRaises(reportcheck.CheckError):
            reportcheck.check(EX / "unquoted_good.csv", sql("e.sql", "SELECT nothing FROM nowhere"), db())


class CommandLine(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "reportcheck.py"), *map(str, args)], capture_output=True, text=True)

    def test_exit_codes_and_output(self):
        ok = self.run_cli(EX / "unquoted_good.csv", EX / "unquoted.sql", "--db", db())
        self.assertEqual((ok.returncode, "MATCH" in ok.stdout), (0, True), ok.stderr)
        out = TMP / "out.json"
        bad = self.run_cli(EX / "unquoted_stale.csv", EX / "unquoted.sql", "--db", db(), "--json", out)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("DIFFERENT: 1 missing, 1 extra, 2 differing values, 0 duplicates.", bad.stdout)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["counts"]["differs"], 2)
        err = self.run_cli(EX / "unquoted_good.csv", EX / "unquoted.sql", "--db", TMP / "no-such.sqlite")
        self.assertEqual(err.returncode, 2)
        self.assertIn("Could not check", err.stderr)


if __name__ == "__main__":
    unittest.main()


class Review(unittest.TestCase):
    """Cases found in code review: ragged rows, comments in the query, repeated query keys, codes that look like numbers."""
    SQL = 'SELECT technician_id AS "Id", name AS "Name" FROM technicians ORDER BY technician_id'

    def rows(self):
        import sqlite3
        return [[a, b] for a, b in sqlite3.connect(db()).execute(self.SQL)]

    def test_short_and_blank_rows_do_not_crash_and_are_reported(self):
        rows = self.rows()
        rows[3] = [rows[3][0]]
        p = write_csv("ragged.csv", ("Id", "Name"), rows + [[], ["Total", ""]])
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n")
        r = reportcheck.check(p, sql("q.sql", self.SQL), db())
        kinds = sorted((f["kind"], f["key"][0]) for f in r["findings"])
        self.assertEqual(kinds, [("differs", rows[3][0]), ("extra", "Total")])

    def test_a_query_that_starts_with_comments_and_has_a_semicolon_in_a_string_runs(self):
        text = "-- not yet quoted\n/* one more */\nSELECT 'a;b' AS \"Id\" FROM technicians LIMIT 1;"
        p = write_csv("c.csv", ("Id",), [["a;b"]])
        self.assertTrue(reportcheck.check(p, sql("c.sql", text), db())["matches"])

    def test_a_query_that_repeats_a_key_asks_for_a_unique_key(self):
        p = write_csv("d.csv", ("Type",), [["x"]])
        with self.assertRaisesRegex(reportcheck.CheckError, "more than once"):
            reportcheck.check(p, sql("d.sql", 'SELECT customer_type AS "Type" FROM customers'), db())

    def test_codes_with_leading_zeros_and_odd_commas_are_text_not_numbers(self):
        self.assertFalse(reportcheck.same("007", "7"))
        self.assertFalse(reportcheck.same("1,5", "15"))
        self.assertIsNone(reportcheck.to_number("nan"))
        self.assertIsNone(reportcheck.to_number("inf"))
        self.assertTrue(reportcheck.same("$1,234.50", 1234.5))
        self.assertTrue(reportcheck.same("0.5", ".5"))
