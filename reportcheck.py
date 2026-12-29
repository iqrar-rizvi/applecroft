#!/usr/bin/env python3
"""Checks a report export against the SQL that should produce it, and says line by line where they disagree.

    python reportcheck.py examples/unquoted_stale.csv examples/unquoted.sql --db data/fixed/applecroft_fixed.sqlite --key Recommendation
    python reportcheck.py report.csv query.sql --db data/fixed/applecroft_fixed.sqlite --json output/reportcheck.json

The query runs on a made-up SQLite database opened read-only; only one SELECT (or WITH ... SELECT) is accepted.
Columns are matched by name, ignoring case and spacing. Rows are matched by the key column or columns
(--key, the first column by default). Each difference gets a reason:

    missing   in the query result but not in the report
    extra     in the report but not in the query result
    differs   same key, different value (a number, or text)
    duplicate the same key appears more than once in the report

Numbers are equal when they agree to within half a cent. Exit code: 0 = they agree, 1 = differences, 2 = could not run.
"""
import argparse
import csv
import json
import re
import sqlite3
import sys
from pathlib import Path

TOLERANCE = 0.005
# A number: optional sign and dollar sign, then digits (with proper thousands commas, or none) and an optional decimal part.
# Codes with a leading zero (007) are text, so they are never matched to 7.
NUMBER = re.compile(r"^[+-]?\$?(?:(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d*)(?:\.\d+)?|0?\.\d+)$")


class CheckError(Exception):
    pass


def norm_name(name):
    return re.sub(r"\s+", " ", str(name)).strip().casefold()


def norm_text(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def to_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not NUMBER.match(text):
        return None
    return float(text.replace(",", "").replace("$", ""))


def read_report(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        raise CheckError(f"{path} is empty")
    header = rows[0]
    body = [r + [""] * (len(header) - len(r)) for r in rows[1:] if any(c.strip() for c in r)]  # pad short rows, skip blank lines
    return header, body


def run_query(db, sql_text):
    sql = re.sub(r"(?s)^(?:\s+|--[^\n]*(?:\n|$)|/\*.*?\*/)+", "", sql_text).strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", sql):
        raise CheckError("only a SELECT (or WITH ... SELECT) query is accepted")
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise CheckError(f"cannot open the database: {e}")
    try:
        cur = con.execute(sql)
        return [d[0] for d in cur.description], cur.fetchall()
    except sqlite3.Error as e:
        raise CheckError(f"the query failed: {e}")
    finally:
        con.close()


def same(a, b):
    na, nb = to_number(a), to_number(b)
    if na is not None and nb is not None:
        return abs(na - nb) <= TOLERANCE
    return ("" if a is None else str(a)) == ("" if b is None else str(b))


def explain(report_value, query_value):
    nr, nq = to_number(report_value), to_number(query_value)
    if nr is not None and nq is not None:
        return f"the number differs by {abs(nr - nq):,.2f} (report {nr:,.2f}, query {nq:,.2f})"
    if norm_text(report_value) == norm_text("" if query_value is None else query_value):
        return "same text apart from capital letters or spacing"
    if (report_value in ("", None)) != (query_value in ("", None)):
        return "one side is blank"
    return "different text"


def compare(report_header, report_rows, query_header, query_rows, key):
    rcols = {norm_name(c): i for i, c in enumerate(report_header)}
    qcols = {norm_name(c): i for i, c in enumerate(query_header)}
    keys = [norm_name(k) for k in (key or [report_header[0]])]
    for k in keys:
        if k not in rcols or k not in qcols:
            raise CheckError(f"key column '{k}' must be in both the report and the query result")
    shared = [c for c in qcols if c in rcols and c not in keys]
    only_report = [report_header[i] for c, i in rcols.items() if c not in qcols]
    only_query = [query_header[i] for c, i in qcols.items() if c not in rcols]

    def keyof(row, cols):
        return tuple(norm_text(row[cols[k]]) for k in keys)

    def shown(row, cols):
        return [str(row[cols[k]]) for k in keys]

    findings = []
    seen = {}
    for n, row in enumerate(report_rows, 2):  # row 1 of the file is the header
        k = keyof(row, rcols)
        if k in seen:
            findings.append({"kind": "duplicate", "key": shown(row, rcols), "line": n, "reason": f"the same key appears again (first on line {seen[k][0]})"})
            continue
        seen[k] = (n, row)
    qmap = {}
    for row in query_rows:
        if keyof(row, qcols) in qmap:
            raise CheckError(f"the query returns the key {shown(row, qcols)} more than once: choose a --key that is unique")
        qmap[keyof(row, qcols)] = row
    for k, row in qmap.items():
        if k not in seen:
            findings.append({"kind": "missing", "key": shown(row, qcols), "reason": "in the query result but not in the report"})
    for k, (n, row) in seen.items():
        if k not in qmap:
            findings.append({"kind": "extra", "key": shown(row, rcols), "line": n, "reason": "in the report but not in the query result"})
            continue
        for c in shared:
            rv, qv = row[rcols[c]], qmap[k][qcols[c]]
            if not same(rv, qv):
                findings.append({"kind": "differs", "key": shown(row, rcols), "line": n, "column": report_header[rcols[c]], "report": rv,
                                 "query": "" if qv is None else qv, "reason": explain(rv, qv)})
    counts = {kind: sum(1 for f in findings if f["kind"] == kind) for kind in ("missing", "extra", "differs", "duplicate")}
    return {"report_rows": len(report_rows), "query_rows": len(query_rows), "compared_columns": [report_header[rcols[c]] for c in shared],
            "only_in_report": only_report, "only_in_query": only_query, "findings": findings, "counts": counts, "matches": not findings}


def check(report_path, sql_path, db, key=None):
    header, rows = read_report(report_path)
    qh, qr = run_query(db, Path(sql_path).read_text(encoding="utf-8"))
    result = compare(header, rows, qh, qr, key)
    result.update({"report": str(report_path), "query": str(sql_path)})
    return result


def render(result):
    lines = [f"Report: {result['report_rows']} rows. Query: {result['query_rows']} rows. Compared columns: {', '.join(result['compared_columns']) or 'none'}."]
    for label, cols in (("Only in the report (not compared)", result["only_in_report"]), ("Only in the query (not compared)", result["only_in_query"])):
        if cols:
            lines.append(f"{label}: {', '.join(cols)}")
    if result["matches"]:
        lines.append("MATCH: the report agrees with the query on every row and column.")
        return "\n".join(lines)
    c = result["counts"]
    lines.append(f"DIFFERENT: {c['missing']} missing, {c['extra']} extra, {c['differs']} differing values, {c['duplicate']} duplicates.")
    for f in result["findings"]:
        where = f" (line {f['line']})" if "line" in f else ""
        if f["kind"] == "differs":
            lines.append(f"  differs  {', '.join(f['key'])}{where}: {f['column']} is {f['report']!r} in the report and {f['query']!r} in the query: {f['reason']}")
        else:
            lines.append(f"  {f['kind']:<8} {', '.join(f['key'])}{where}: {f['reason']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report", help="the report export, as a CSV file with a header row")
    ap.add_argument("query", help="a file holding the SQL that should produce the report")
    ap.add_argument("--db", required=True, help="the SQLite database to run the query on")
    ap.add_argument("--key", help="the column or columns that identify a row, separated by commas (default: the first column)")
    ap.add_argument("--json", help="write the result to this file")
    args = ap.parse_args(argv)
    try:
        result = check(args.report, args.query, args.db, args.key.split(",") if args.key else None)
    except (CheckError, OSError) as e:
        print(f"Could not check: {e}", file=sys.stderr)
        return 2
    print(render(result))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if result["matches"] else 1


if __name__ == "__main__":
    sys.exit(main())
