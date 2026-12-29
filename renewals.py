#!/usr/bin/env python3
"""The contract renewal tracker: contracts by decision date, revenue at risk, who owns each, and a flag when dates and billing disagree.

    python renewals.py data/fixed/applecroft_fixed.sqlite
    python renewals.py data/problem/applecroft_problem.sqlite --json output/renewals_problem.json

The module has two jobs. add_renewals() builds the made-up contract_renewals table from the clean business
(own random stream, SEED + 3, so no older row changes). seed_mistakes() moves four billing dates, by fixed position, in the
problem copy only. build_tracker() reads a database and returns the tracker with its tie-outs.
The exit code is 1 when any tie-out does not match. Everything here is made up.
"""
import argparse
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

TABLE = "contract_renewals"
SCHEMA = """CREATE TABLE contract_renewals (
        renewal_id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES service_contracts(contract_id), owner TEXT NOT NULL,
        decision_by TEXT NOT NULL, renewal_start TEXT NOT NULL, billing_start TEXT NOT NULL, new_annual_price REAL NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('renewed','quote_sent','not_contacted','declined')))"""
COLUMNS = ["renewal_id", "contract_id", "owner", "decision_by", "renewal_start", "billing_start", "new_annual_price", "status"]

OWNERS = ["Hana Moreau", "Luis Ortega", "Priya Nair", "Tom Beaulieu"]
LEAD_DAYS = {"Commercial Plus": 60, "Commercial Standard": 60, "Comfort": 45, "Basic": 30}  # how long before the term ends the decision is due
STATUS_WORDS = {"renewed": "Renewed", "quote_sent": "Quote Sent", "not_contacted": "Not Contacted", "declined": "Declined"}
AT_RISK = ("quote_sent", "not_contacted")  # the money that has not been secured yet: the renewal price of a quote that is out or not started
# the four billing dates moved in the problem copy only: (position in the list of renewed or quoted contracts, new billing start)
SEEDED_BILLING = [(2, "2026-02-01"), (9, "2026-02-01"), (17, "2025-12-15"), (26, "2026-01-15")]


def cents(x):
    return round(float(x or 0) + 1e-9, 2)


def add_renewals(T, rng):
    """Adds contract_renewals to T in place: one row per contract, billing starting on the renewal date."""
    rows = []
    for n, c in enumerate(sorted(T["service_contracts"], key=lambda c: c["contract_id"]), 1):
        end = date.fromisoformat(c["end_date"])
        start = end + timedelta(days=1)
        decision = end - timedelta(days=LEAD_DAYS[c["plan"]] + rng.choice([0, 7, 14]))
        roll = rng.random()
        status = "renewed" if roll < 0.62 else "quote_sent" if roll < 0.82 else "not_contacted" if roll < 0.92 else "declined"
        price = round(c["annual_price"] * rng.choice([1.0, 1.0, 1.03, 1.05]) + 1e-9, 2)
        rows.append({"renewal_id": f"REN{n:04d}", "contract_id": c["contract_id"], "owner": rng.choice(OWNERS), "decision_by": decision.isoformat(),
                     "renewal_start": start.isoformat(), "billing_start": start.isoformat(), "new_annual_price": price, "status": status})
    T[TABLE] = rows
    return T


def seed_mistakes(T):
    """Moves four billing start dates away from the renewal date. Which rows is fixed by position, so the answer is the same every build."""
    live = [r for r in T[TABLE] if r["status"] in ("renewed", "quote_sent")]
    moved = []
    for pos, when in SEEDED_BILLING:
        live[pos]["billing_start"] = when
        moved.append(live[pos]["renewal_id"])
    return moved


def tie(label, report, database):
    return {"label": label, "report": report, "database": database, "ok": report == database}


def one(con, sql, args=()):
    return con.execute(sql, args).fetchone()[0]


def flags_for(status, decision_by, renewal_start, billing_start, as_of):
    out = []
    if billing_start != renewal_start:
        out.append("Billing date differs from renewal date")
    if status == "not_contacted" and decision_by < as_of:
        out.append("Decision date passed, not contacted")
    return out


def build_tracker(db_path):
    con = sqlite3.connect(db_path)
    try:
        as_of = one(con, "SELECT value FROM meta WHERE key = 'as_of'")
        raw = con.execute("""SELECT r.contract_id, cu.name, c.plan, r.owner, r.decision_by, r.renewal_start, r.billing_start, r.status, c.annual_price, r.new_annual_price
            FROM contract_renewals r JOIN service_contracts c ON c.contract_id = r.contract_id JOIN customers cu ON cu.customer_id = c.customer_id
            ORDER BY r.decision_by, r.contract_id""").fetchall()
        rows, flagged, risk, lost = [], 0, 0.0, 0.0
        for cid, name, plan, owner, decision, rstart, bstart, status, price, new_price in raw:
            fl = flags_for(status, decision, rstart, bstart, as_of)
            at_risk = new_price if status in AT_RISK else 0.0
            risk += at_risk
            lost += price if status == "declined" else 0.0
            flagged += 1 if fl else 0
            rows.append([cid, name, plan, owner, decision, rstart, bstart, STATUS_WORDS[status], price, new_price, at_risk, "; ".join(fl)])
        billing_off = sum(1 for r in rows if r[6] != r[5])
        ties = [
            tie("Contracts listed", len(rows), one(con, "SELECT COUNT(*) FROM service_contracts")),
            tie("Revenue at risk (dollars)", cents(risk), cents(one(con, """SELECT SUM(r.new_annual_price) FROM contract_renewals r
                JOIN service_contracts c ON c.contract_id = r.contract_id WHERE r.status IN ('quote_sent', 'not_contacted')"""))),
            tie("Contracts with no renewal row (should be 0)", one(con, "SELECT COUNT(*) FROM service_contracts c WHERE NOT EXISTS (SELECT 1 FROM contract_renewals r WHERE r.contract_id = c.contract_id)"), 0),
            tie("Renewal rows that belong to no contract (should be 0)", one(con, "SELECT COUNT(*) FROM contract_renewals r WHERE NOT EXISTS (SELECT 1 FROM service_contracts c WHERE c.contract_id = r.contract_id)"), 0),
            tie("Renewals that do not start the day after the contract ends (should be 0)",
                one(con, "SELECT COUNT(*) FROM contract_renewals r JOIN service_contracts c ON c.contract_id = r.contract_id WHERE r.renewal_start != date(c.end_date, '+1 day')"), 0),
            tie("Billing start differs from the renewal date (should be 0)", billing_off, 0),
        ]
        counts = {k: sum(1 for r in rows if r[7] == v) for k, v in STATUS_WORDS.items()}
        summary = (f"{len(rows)} contracts renew from {min(r[5] for r in rows) if rows else 'n/a'}; ${cents(risk):,.2f} is at risk "
                   f"({counts['quote_sent']} quote sent, {counts['not_contacted']} not contacted); {counts['declined']} declined (${cents(lost):,.2f}); {flagged} flagged.")
        return {"id": "contract_renewals", "title": "Contract Renewal Tracker", "as_of": as_of,
                "question": "Which contracts renew next, who owns each, how much revenue is not secured yet, and where do the renewal date and the billing date disagree?",
                "columns": ["Contract", "Customer", "Plan", "Owner", "Decide By", "Renewal Starts", "Billing Starts", "Status", "Annual Price ($)", "Renewal Price ($)", "At Risk ($)", "Flag"],
                "rows": rows, "tie_outs": ties, "summary": summary, "counts": counts, "at_risk": cents(risk), "lost": cents(lost), "flagged": flagged}
    finally:
        con.close()


def balanced(t):
    return all(x["ok"] for x in t["tie_outs"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--json", help="write the tracker to this file")
    args = ap.parse_args(argv)
    t = build_tracker(args.db)
    print(f"{t['title']}: {len(t['rows'])} rows. {t['summary']}")
    for x in t["tie_outs"]:
        print(f"  {'BALANCED  ' if x['ok'] else 'UNBALANCED'} {x['label']}: report {x['report']}, database {x['database']}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(t, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if balanced(t) else 1


if __name__ == "__main__":
    sys.exit(main())
