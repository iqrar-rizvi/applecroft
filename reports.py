#!/usr/bin/env python3
"""The Applecroft report library: the first four reports, each tied out to the database.

    python reports.py data/fixed/applecroft_fixed.sqlite
    python reports.py data/problem/applecroft_problem.sqlite --json output/reports_problem.json

Each report returns its rows and a list of tie-outs. A tie-out compares a figure taken from the report
rows with the same figure taken straight from the database by a separate query. The exit code is 1 when
any tie-out does not match. Everything here is made up.
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path


def cents(x):
    return round(float(x or 0) + 1e-9, 2)


def one(con, sql, args=()):
    return con.execute(sql, args).fetchone()[0]


def tie(label, report, database):
    return {"label": label, "report": report, "database": database, "ok": report == database}


def as_of(con):
    return one(con, "SELECT value FROM meta WHERE key = 'as_of'")


# ---- 1. service recommendations not yet quoted ----

def recommendations_not_quoted(con):
    rows = con.execute("""SELECT r.rec_id, r.wo_id, c.name, i.item_type || ' (' || i.make || ')', r.recommended_date, r.description, r.estimate_amount,
            CAST(julianday(?) - julianday(r.recommended_date) AS INTEGER)
        FROM service_recommendations r JOIN work_orders w ON w.wo_id = r.wo_id JOIN customers c ON c.customer_id = w.customer_id
        JOIN service_items i ON i.service_item_id = r.service_item_id
        WHERE r.status = 'not_quoted' ORDER BY r.recommended_date, r.rec_id""", (as_of(con),)).fetchall()
    ties = [
        tie("Recommendations listed", len(rows), one(con, "SELECT COUNT(*) FROM service_recommendations WHERE status = 'not_quoted'")),
        tie("Estimate total (dollars)", cents(sum(r[6] for r in rows)), cents(one(con, "SELECT SUM(estimate_amount) FROM service_recommendations WHERE status = 'not_quoted'"))),
        tie("Not-quoted rows that have a quote date (should be 0)", one(con, "SELECT COUNT(*) FROM service_recommendations WHERE status = 'not_quoted' AND quoted_date IS NOT NULL"), 0),
    ]
    old = sum(1 for r in rows if r[7] > 90)
    return {"id": "recommendations_not_quoted", "title": "Service Recommendations Not Yet Quoted",
            "question": "Which jobs ended with a recommended repair that nobody has quoted yet, and how long has each waited?",
            "columns": ["Recommendation", "Job", "Customer", "Equipment", "Recommended", "What was recommended", "Estimate ($)", "Days waiting"],
            "rows": [list(r) for r in rows], "tie_outs": ties,
            "summary": f"{len(rows)} recommendations worth ${cents(sum(r[6] for r in rows)):,.2f} have no quote; {old} have waited more than 90 days."}


# ---- 2. technician comments log ----

def technician_comments(con):
    rows = con.execute("""SELECT m.comment_date, m.wo_id, t.name, c.name, m.comment
        FROM wo_comments m JOIN work_orders w ON w.wo_id = m.wo_id JOIN technicians t ON t.technician_id = m.technician_id
        JOIN customers c ON c.customer_id = w.customer_id ORDER BY m.comment_date, m.comment_id""").fetchall()
    per_tech = con.execute("""SELECT t.name, COUNT(*) FROM wo_comments m JOIN technicians t ON t.technician_id = m.technician_id GROUP BY t.name ORDER BY 2 DESC, 1""").fetchall()
    ties = [
        tie("Comments listed", len(rows), one(con, "SELECT COUNT(*) FROM wo_comments")),
        tie("Comments added up by technician", sum(n for _, n in per_tech), len(rows)),
        tie("Comments written by someone other than the job's technician (should be 0)",
            one(con, "SELECT COUNT(*) FROM wo_comments m JOIN work_orders w ON w.wo_id = m.wo_id WHERE w.technician_id IS NOT m.technician_id"), 0),
        tie("Comments on jobs that are not completed (should be 0)",
            one(con, "SELECT COUNT(*) FROM wo_comments m JOIN work_orders w ON w.wo_id = m.wo_id WHERE w.status != 'completed'"), 0),
    ]
    top = per_tech[0] if per_tech else ("nobody", 0)
    return {"id": "technician_comments", "title": "Technician Comments Log",
            "question": "What did technicians write on the jobs they closed, in date order, so the office can follow up?",
            "columns": ["Date", "Job", "Technician", "Customer", "Comment"], "rows": [list(r) for r in rows], "tie_outs": ties,
            "summary": f"{len(rows)} comments from {len(per_tech)} technicians; {top[0]} wrote the most ({top[1]})."}


# ---- 3. discounts given ----

def discounts_given(con):
    rows = con.execute("""SELECT d.discount_id, d.wo_id, c.name, d.reason, d.list_subtotal, d.discount_amount,
            ROUND(100.0 * d.discount_amount / NULLIF(d.list_subtotal, 0), 1), (SELECT SUM(i.subtotal) FROM invoices i WHERE i.wo_id = d.wo_id)
        FROM wo_discounts d JOIN work_orders w ON w.wo_id = d.wo_id JOIN customers c ON c.customer_id = w.customer_id
        ORDER BY d.wo_id""").fetchall()
    with_invoice = [r for r in rows if r[7] is not None]
    by_reason = {}
    for r in rows:
        by_reason.setdefault(r[3], [0, 0.0])
        by_reason[r[3]][0] += 1
        by_reason[r[3]][1] += r[5]
    ties = [
        tie("Discounts listed", len(rows), one(con, "SELECT COUNT(*) FROM wo_discounts")),
        tie("Discount total (dollars)", cents(sum(r[5] for r in rows)), cents(one(con, "SELECT SUM(discount_amount) FROM wo_discounts"))),
        tie("List price minus discount equals the invoice subtotal (dollars)", cents(sum(r[4] - r[5] for r in with_invoice)),
            cents(one(con, "SELECT SUM(i.subtotal) FROM invoices i WHERE i.wo_id IN (SELECT wo_id FROM wo_discounts)"))),
        tie("Discounted jobs with no invoice (should be 0)", len(rows) - len(with_invoice), 0),
    ]
    total = cents(sum(r[5] for r in rows))
    biggest = max(by_reason.items(), key=lambda kv: kv[1][1])[0] if by_reason else "none"
    return {"id": "discounts_given", "title": "Discounts Given",
            "question": "How much was taken off job prices, for which reasons, and does every discount match an invoice?",
            "columns": ["Discount", "Job", "Customer", "Reason", "List price ($)", "Discount ($)", "Percent (%)"],
            "rows": [list(r[:7]) for r in rows], "tie_outs": ties,
            "by_reason": [{"reason": k, "count": v[0], "amount": cents(v[1])} for k, v in sorted(by_reason.items())],
            "summary": f"{len(rows)} discounts worth ${total:,.2f}; the most money went to \"{biggest}\"."}


# ---- 4. contract visit schedule ----

def contract_visit_schedule(con):
    rows = con.execute("""SELECT c.contract_id, cu.name, c.plan, c.visits_included, COUNT(v.visit_id),
            SUM(v.status = 'done'), SUM(v.status = 'cancelled'), SUM(v.status = 'missed'), SUM(v.status = 'scheduled'),
            MIN(CASE WHEN v.status = 'scheduled' THEN v.scheduled_date END)
        FROM service_contracts c JOIN customers cu ON cu.customer_id = c.customer_id LEFT JOIN contract_visits v ON v.contract_id = c.contract_id
        GROUP BY c.contract_id ORDER BY c.contract_id""").fetchall()
    short = [r for r in rows if r[4] < r[3]]
    done = sum(r[5] or 0 for r in rows)
    ties = [
        tie("Contracts listed", len(rows), one(con, "SELECT COUNT(*) FROM service_contracts")),
        tie("Visits done equal completed contract maintenance jobs", done,
            one(con, "SELECT COUNT(*) FROM work_orders WHERE contract_id IS NOT NULL AND wo_type = 'maintenance' AND status = 'completed'")),
        tie("Visits tied to a job from a different contract (should be 0)",
            one(con, "SELECT COUNT(*) FROM contract_visits v JOIN work_orders w ON w.wo_id = v.wo_id WHERE w.contract_id IS NOT v.contract_id"), 0),
        tie("Contracts with fewer visits scheduled than they include (should be 0)", len(short), 0),
    ]
    missed = sum(r[7] or 0 for r in rows)
    return {"id": "contract_visit_schedule", "title": "Contract Visit Schedule",
            "question": "For each maintenance contract, how many visits are included, done, cancelled, missed or still to come?",
            "columns": ["Contract", "Customer", "Plan", "Included", "Scheduled", "Done", "Cancelled", "Missed", "To come", "Next visit"],
            "rows": [[r[0], r[1], r[2], r[3], r[4], r[5] or 0, r[6] or 0, r[7] or 0, r[8] or 0, r[9] or ""] for r in rows], "tie_outs": ties,
            "summary": f"{len(rows)} contracts, {done} visits done, {missed} missed."}


LIBRARY = [recommendations_not_quoted, technician_comments, discounts_given, contract_visit_schedule]


def build_library(db_path):
    con = sqlite3.connect(db_path)
    try:
        return {"as_of": as_of(con), "reports": [fn(con) for fn in LIBRARY]}
    finally:
        con.close()


def balanced(library):
    return all(t["ok"] for r in library["reports"] for t in r["tie_outs"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--json", help="write the library to this file")
    args = ap.parse_args(argv)
    lib = build_library(args.db)
    for r in lib["reports"]:
        print(f"{r['title']}: {len(r['rows'])} rows. {r['summary']}")
        for t in r["tie_outs"]:
            print(f"  {'BALANCED  ' if t['ok'] else 'UNBALANCED'} {t['label']}: report {t['report']}, database {t['database']}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(lib, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if balanced(lib) else 1


if __name__ == "__main__":
    sys.exit(main())
