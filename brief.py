#!/usr/bin/env python3
"""The service-manager morning brief: one page of lines, each green or red, built only from checks and reports that already exist.

    python brief.py data/fixed/applecroft_fixed.sqlite
    python brief.py data/problem/applecroft_problem.sqlite --json output/brief_problem.json

Every line is one check from check.py, one tie-out group from reports.py, or one plain rule over the same
database (two rules: jobs left open too long, recommendations nobody quoted). A line is green when its
count is zero. Two kinds of line exist, and the brief keeps them apart: a data line says the records
cannot be trusted, a work line says something needs chasing even though the records are fine.
The exit code is 1 when any data line is red. Everything here is made up.
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

import check
import reports

OPEN_JOB_DAYS = 14  # a job still scheduled or in progress this long after it was opened needs a call
QUOTE_DAYS = 90  # a recommendation waiting this long without a quote has gone cold

# (check name, section). The order here is the order on the page.
CHECK_LINES = [
    ("completed_wo_without_invoice", "Money"), ("contracts_cost_over_revenue", "Money"), ("invoices_open_over_60_days", "Money"),
    ("billed_ties_out", "Money"), ("collected_ties_out", "Money"), ("open_balance_ties_out", "Money"), ("payments_match_invoices", "Money"),
    ("payroll_hours_vs_labour_hours", "Hours"), ("payroll_hours_tie_to_time_records", "Hours"),
    ("completed_wo_missing_technician_or_item", "Data Gaps"),
]
SECTIONS = ["Open Jobs", "Money", "Hours", "Data Gaps", "Follow-Ups"]
PLAIN = {  # the line titles a service manager reads, one per check
    "completed_wo_without_invoice": "Completed jobs with no invoice",
    "contracts_cost_over_revenue": "Contracts that cost more than they bring in",
    "invoices_open_over_60_days": "Invoices still open after 60 days",
    "billed_ties_out": "Billed total ties to the database",
    "collected_ties_out": "Collected total ties to the database",
    "open_balance_ties_out": "Open balance ties to the database",
    "payments_match_invoices": "Payments match their invoices",
    "payroll_hours_vs_labour_hours": "Paid hours stay close to job hours",
    "payroll_hours_tie_to_time_records": "Payroll hours tie to time records",
    "completed_wo_missing_technician_or_item": "Completed jobs missing a technician or a service item",
}


def line(section, kind, label, found, detail, source):
    return {"section": section, "kind": kind, "label": label, "status": "green" if found == 0 else "red", "found": found, "detail": detail, "source": source}


def open_jobs_line(con):
    asof = check.as_of(con)
    rows = con.execute("""SELECT wo_id, opened_date, CAST(julianday(?) - julianday(opened_date) AS INTEGER) FROM work_orders
        WHERE status IN ('scheduled', 'in_progress') AND julianday(?) - julianday(opened_date) > ? ORDER BY opened_date, wo_id""", (asof, asof, OPEN_JOB_DAYS)).fetchall()
    detail = (f"{len(rows)} jobs have been open more than {OPEN_JOB_DAYS} days. Oldest: {rows[0][0]}, opened {rows[0][1]}." if rows
              else f"No job has been open more than {OPEN_JOB_DAYS} days.")
    return line("Open Jobs", "work", f"Jobs open more than {OPEN_JOB_DAYS} days", len(rows), detail, "plain rule on work_orders")


def quote_line(con):
    asof = check.as_of(con)
    rows = con.execute("""SELECT rec_id, estimate_amount FROM service_recommendations WHERE status = 'not_quoted'
        AND julianday(?) - julianday(recommended_date) > ? ORDER BY rec_id""", (asof, QUOTE_DAYS)).fetchall()
    worth = check.cents(sum(r[1] for r in rows))
    detail = (f"{len(rows)} recommendations worth {check.money(worth)} have waited more than {QUOTE_DAYS} days with no quote." if rows
              else f"Every recommendation has a quote within {QUOTE_DAYS} days.")
    return line("Follow-Ups", "work", f"Recommendations with no quote after {QUOTE_DAYS} days", len(rows), detail, "reports.py: Service Recommendations Not Yet Quoted")


def library_line(con, db_path):
    lib = reports.build_library(db_path)
    ties = [t for r in lib["reports"] for t in r["tie_outs"]]
    off = [t for t in ties if not t["ok"]]
    detail = (f"{len(off)} of {len(ties)} tie-outs in the four reports do not match: " + "; ".join(t["label"] for t in off[:3]) + ("." if len(off) <= 3 else "; and more.")
              if off else f"All {len(ties)} tie-outs in the four reports match the database.")
    return line("Data Gaps", "data", "Report library tie-outs balance", len(off), detail, "reports.py: all four reports")


def today(con):
    """The plain figures at the top: not checks, so they have no colour."""
    open_n = con.execute("SELECT COUNT(*) FROM work_orders WHERE status IN ('scheduled', 'in_progress')").fetchone()[0]
    prog = con.execute("SELECT COUNT(*) FROM work_orders WHERE status = 'in_progress'").fetchone()[0]
    owed = con.execute("""SELECT COALESCE(SUM(i.total), 0) - COALESCE((SELECT SUM(amount) FROM payments), 0) FROM invoices i""").fetchone()[0]
    return [{"label": "Open jobs", "value": str(open_n), "note": f"{prog} in progress, {open_n - prog} scheduled"},
            {"label": "Still owed by customers", "value": check.money(check.cents(owed)), "note": "billed minus collected, all invoices"},
            {"label": "Data as of", "value": check.as_of(con), "note": "the last day in the made-up records"}]


def build_brief(db_path):
    con = sqlite3.connect(db_path)
    try:
        by_name = {c["name"]: c for c in check.run_checks(db_path)["checks"]}
        lines = [open_jobs_line(con)]
        for name, section in CHECK_LINES:
            c = by_name[name]
            lines.append(line(section, "data", PLAIN[name], c["found"], c["detail"], f"check.py: {name}"))
        lines += [library_line(con, db_path), quote_line(con)]
        order = {s: i for i, s in enumerate(SECTIONS)}
        lines.sort(key=lambda x: order[x["section"]])  # stable: the order above is kept inside each section
        red_data = sum(1 for x in lines if x["kind"] == "data" and x["status"] == "red")
        red_work = sum(1 for x in lines if x["kind"] == "work" and x["status"] == "red")
        data_n = sum(1 for x in lines if x["kind"] == "data")
        headline = (f"{data_n - red_data} of {data_n} data lines are green" + (f", {red_data} red" if red_data else "")
                    + f". {red_work} work line{'s' if red_work != 1 else ''} to chase.")
        return {"as_of": check.as_of(con), "headline": headline, "today": today(con), "sections": SECTIONS, "lines": lines,
                "summary": {"lines": len(lines), "red_data": red_data, "red_work": red_work, "green": sum(1 for x in lines if x["status"] == "green")}}
    finally:
        con.close()


def print_brief(b):
    print(f"Morning brief, data to {b['as_of']}. {b['headline']}")
    for t in b["today"]:
        print(f"  {t['label']}: {t['value']} ({t['note']})")
    for s in b["sections"]:
        print(s)
        for x in (x for x in b["lines"] if x["section"] == s):
            print(f"  {'GREEN' if x['status'] == 'green' else 'RED  '} [{x['kind']}] {x['label']}: {x['detail']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--json", help="write the brief to this file")
    args = ap.parse_args(argv)
    b = build_brief(args.db)
    print_brief(b)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if b["summary"]["red_data"] else 0


if __name__ == "__main__":
    sys.exit(main())
