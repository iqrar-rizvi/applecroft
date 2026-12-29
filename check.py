#!/usr/bin/env python3
"""Checks an Applecroft database for the five built-in problems, and ties the totals out.

    python check.py data/problem/applecroft_problem.sqlite
    python check.py data/fixed/applecroft_fixed.sqlite --json output/checks_fixed.json

Each problem check is an assertion with a count: the number found must equal the number expected
(always 0 on healthy data). A failing check prints "FAILED: N found". The tie-out checks compare a
report total with the database total. The exit code is 1 when any check fails.
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

HOURS_RATIO_LIMIT = 1.10  # travel time adds 2 to 6 percent. Above 10 percent needs an explanation.
OVERDUE_DAYS = 60


def cents(x):
    return round(float(x or 0) + 1e-9, 2)


def money(x):
    return f"${x:,.2f}"


def result(name, kind, found, expected, detail, problem_no=None, title="", values=None):
    r = {"name": name, "kind": kind, "problem_no": problem_no, "title": title, "status": "PASSED" if found == expected else "FAILED",
         "found": found, "expected": expected, "detail": detail}
    if values:
        r["values"] = values  # for a tie-out: the report total and the database total
    return r


def as_of(con):
    return con.execute("SELECT value FROM meta WHERE key = 'as_of'").fetchone()[0]


# ---- the five problem checks ----

def completed_wo_without_invoice(con):
    """Completed jobs that are not covered by a contract and have no invoice."""
    rows = con.execute("""SELECT w.wo_id, w.completed_date,
            COALESCE((SELECT SUM(l.hours * l.bill_rate) FROM wo_labour l WHERE l.wo_id = w.wo_id), 0) +
            COALESCE((SELECT SUM(m.quantity * m.unit_price) FROM wo_materials m WHERE m.wo_id = w.wo_id), 0) AS value
        FROM work_orders w
        WHERE w.status = 'completed' AND w.contract_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM invoices i WHERE i.wo_id = w.wo_id)
        ORDER BY w.wo_id""").fetchall()
    value = cents(sum(r[2] for r in rows))
    detail = f"{len(rows)} completed jobs have no invoice, worth {money(value)} before tax" + (f". First: {', '.join(r[0] for r in rows[:5])}" if rows else "")
    return result("completed_wo_without_invoice", "problem", len(rows), 0, detail, 1, "Revenue leak")


def contracts_cost_over_revenue(con):
    """Contracts whose labour and material cost to date is more than the contract invoices (before tax)."""
    rows = con.execute("""SELECT c.contract_id, c.plan, c.annual_price,
            COALESCE((SELECT SUM(l.hours * l.cost_rate) FROM wo_labour l JOIN work_orders w ON w.wo_id = l.wo_id WHERE w.contract_id = c.contract_id), 0) +
            COALESCE((SELECT SUM(m.quantity * m.unit_cost) FROM wo_materials m JOIN work_orders w ON w.wo_id = m.wo_id WHERE w.contract_id = c.contract_id), 0) AS cost,
            COALESCE((SELECT SUM(i.subtotal) FROM invoices i WHERE i.contract_id = c.contract_id), 0) AS revenue
        FROM service_contracts c ORDER BY c.contract_id""").fetchall()
    bad = [r for r in rows if cents(r[3]) > cents(r[4])]
    detail = "; ".join(f"{r[0]} ({r[1]}, priced at {money(r[2])} a year): cost {money(cents(r[3]))}, revenue {money(cents(r[4]))}, loss {money(cents(r[3] - r[4]))}" for r in bad)
    return result("contracts_cost_over_revenue", "problem", len(bad), 0, detail or f"all {len(rows)} contracts earn more than they cost", 2, "Losing contract")


def open_invoices(con):
    """Every invoice with what was billed, collected and is still open. The payments are summed first, so a part payment cannot repeat the invoice."""
    return con.execute("""SELECT i.invoice_id, i.customer_id, i.invoice_date, i.total, COALESCE(p.paid, 0) AS paid
        FROM invoices i LEFT JOIN (SELECT invoice_id, SUM(amount) AS paid FROM payments GROUP BY invoice_id) p ON p.invoice_id = i.invoice_id
        ORDER BY i.invoice_id""").fetchall()


def invoices_open_over_60_days(con):
    asof = as_of(con)
    days = con.execute("SELECT julianday(?)", (asof,)).fetchone()[0]
    late = []
    for inv_id, cust, d, total, paid in open_invoices(con):
        left = cents(total - paid)
        age = days - con.execute("SELECT julianday(?)", (d,)).fetchone()[0]
        if left > 0 and age > OVERDUE_DAYS:
            late.append((inv_id, left, paid > 0))
    part = [x for x in late if x[2]]
    open_total = cents(sum(x[1] for x in late))
    naive = cents(sum(x[1] for x in late if not x[2]))  # an overdue list that skips every invoice with any payment
    detail = (f"{len(late)} invoices are open after {OVERDUE_DAYS} days ({len(part)} with a part payment), {money(open_total)} still owed. "
              f"A list of unpaid invoices only shows {money(naive)}, so it misses {money(cents(open_total - naive))}") if late else f"no invoice is open after {OVERDUE_DAYS} days"
    return result("invoices_open_over_60_days", "problem", len(late), 0, detail, 3, "Aging receivables")


def hours_by_technician(con):
    return con.execute("""SELECT t.technician_id, t.name,
            COALESCE((SELECT SUM(hours) FROM time_records x WHERE x.technician_id = t.technician_id), 0),
            COALESCE((SELECT SUM(hours) FROM wo_labour l WHERE l.technician_id = t.technician_id), 0)
        FROM technicians t ORDER BY t.technician_id""").fetchall()


def payroll_hours_vs_labour_hours(con):
    rows = con.execute("""SELECT t.technician_id, t.name,
            COALESCE((SELECT SUM(regular_hours + overtime_hours) FROM payroll_pays p WHERE p.technician_id = t.technician_id), 0),
            COALESCE((SELECT SUM(hours) FROM wo_labour l WHERE l.technician_id = t.technician_id), 0)
        FROM technicians t ORDER BY t.technician_id""").fetchall()
    bad = [r for r in rows if r[3] and r[2] / r[3] > HOURS_RATIO_LIMIT]
    top = max((r[2] / r[3] for r in rows if r[3]), default=0)
    detail = "; ".join(f"{r[0]} {r[1]}: paid {r[2]:,.1f} hours, work orders show {r[3]:,.1f} ({(r[2] / r[3] - 1) * 100:.1f} percent more)" for r in bad)
    return result("payroll_hours_vs_labour_hours", "problem", len(bad), 0,
                  detail or f"every technician is within {(HOURS_RATIO_LIMIT - 1) * 100:.0f} percent (highest {(top - 1) * 100:.1f} percent, which is travel time)", 4, "Hours mismatch")


def completed_wo_missing_technician_or_item(con):
    rows = con.execute("""SELECT wo_id, technician_id IS NULL, service_item_id IS NULL FROM work_orders
        WHERE status = 'completed' AND (technician_id IS NULL OR service_item_id IS NULL) ORDER BY wo_id""").fetchall()
    no_tech = sum(1 for r in rows if r[1])
    no_item = sum(1 for r in rows if r[2])
    detail = f"{len(rows)} completed jobs are incomplete: {no_tech} with no technician, {no_item} with no service item" + (f". First: {', '.join(r[0] for r in rows[:5])}" if rows else "")
    return result("completed_wo_missing_technician_or_item", "problem", len(rows), 0, detail, 5, "Data entry gap")


# ---- the tie-outs: a report total must equal the database total ----

def statement_report(con):
    """A customer statement report, built the way a screen would: customer by customer."""
    out = {}
    for inv_id, cust, d, total, paid in open_invoices(con):
        r = out.setdefault(cust, {"billed": 0.0, "collected": 0.0})
        r["billed"] += total
        r["collected"] += paid
    return out


def tie(name, title, report, database, what, unit="money"):
    report, database = cents(report), cents(database)
    show = money if unit == "money" else (lambda x: f"{x:,.2f} hours")
    return result(name, "tie-out", 0 if report == database else 1, 0, f"{what[:1].upper() + what[1:]}: report {show(report)}, database {show(database)}" + ("" if report == database else f", difference {show(cents(report - database))}"),
                  None, title, {"report": report, "database": database})


def tie_outs(con):
    rep = statement_report(con)
    billed_db = con.execute("SELECT SUM(total) FROM invoices").fetchone()[0] or 0
    paid_db = con.execute("SELECT SUM(amount) FROM payments").fetchone()[0] or 0
    out = [
        tie("billed_ties_out", "Billed total", sum(r["billed"] for r in rep.values()), billed_db, "billed"),
        tie("collected_ties_out", "Collected total", sum(r["collected"] for r in rep.values()), paid_db, "collected"),
        tie("open_balance_ties_out", "Open balance", sum(r["billed"] - r["collected"] for r in rep.values()), billed_db - paid_db, "open balance"),
    ]
    # the trap: joining invoices straight to payments repeats an invoice that has two payments
    naive = con.execute("SELECT SUM(i.total) FROM invoices i JOIN payments p ON p.invoice_id = i.invoice_id").fetchone()[0] or 0
    out[0]["detail"] += f". A direct join of invoices to payments would report {money(cents(naive))}, off by {money(abs(cents(naive - billed_db)))}"
    hrs = con.execute("SELECT COALESCE(SUM(regular_hours + overtime_hours), 0) FROM payroll_pays").fetchone()[0]
    rec = con.execute("SELECT COALESCE(SUM(hours), 0) FROM time_records").fetchone()[0]
    out.append(tie("payroll_hours_tie_to_time_records", "Payroll hours", hrs, rec, "payroll hours against time records", "hours"))
    over = con.execute("""SELECT COUNT(*) FROM invoices i WHERE (SELECT COALESCE(SUM(amount), 0) FROM payments p WHERE p.invoice_id = i.invoice_id) > i.total + 0.005""").fetchone()[0]
    orphan = con.execute("SELECT COUNT(*) FROM payments p WHERE NOT EXISTS (SELECT 1 FROM invoices i WHERE i.invoice_id = p.invoice_id)").fetchone()[0]
    out.append(result("payments_match_invoices", "tie-out", over + orphan, 0, f"{over} invoices are paid more than their total, {orphan} payments belong to no invoice", None, "Payments match invoices"))
    return out


PROBLEM_CHECKS = [completed_wo_without_invoice, contracts_cost_over_revenue, invoices_open_over_60_days, payroll_hours_vs_labour_hours, completed_wo_missing_technician_or_item]


def run_checks(db_path):
    con = sqlite3.connect(db_path)
    try:
        checks = [f(con) for f in PROBLEM_CHECKS] + tie_outs(con)
        failed = sum(1 for c in checks if c["status"] == "FAILED")
        return {"database": Path(db_path).name, "as_of": as_of(con), "summary": {"checks": len(checks), "passed": len(checks) - failed, "failed": failed}, "checks": checks}
    finally:
        con.close()


def print_report(rep):
    print(f"Applecroft checks on {rep['database']} (data to {rep['as_of']})")
    for c in rep["checks"]:
        tag = "FAILED" if c["status"] == "FAILED" else "PASSED"
        if c["kind"] == "problem":
            line = f"{c['name']} == {c['expected']} -> " + (f"FAILED: {c['found']} found" if tag == "FAILED" else "PASSED")
        else:
            line = f"{c['name']} -> {tag}"
        print(f"  [{c['kind']:8}] {line}")
        print(f"             {c['detail']}")
    s = rep["summary"]
    print(f"{s['passed']} of {s['checks']} checks passed, {s['failed']} failed")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("database")
    ap.add_argument("--json", help="also write the results to this JSON file")
    args = ap.parse_args(argv)
    rep = run_checks(args.database)
    print_report(rep)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=2)
            f.write("\n")
        print(f"wrote {args.json}")
    return 1 if rep["summary"]["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
