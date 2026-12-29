"""Four extra tables for the report library: recommendations, technician comments, discounts and contract visits.

They are built from the clean business with their own random stream (SEED + 2), after the clean data and
before the five problems are seeded, so adding them changes none of the rows that existed before.
Everything here is made up.
"""
from datetime import date, timedelta

AS_OF = date(2025, 12, 31)

TABLES = ["service_recommendations", "wo_comments", "wo_discounts", "contract_visits"]

SCHEMA = {
    "service_recommendations": """CREATE TABLE service_recommendations (
        rec_id TEXT PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(wo_id), service_item_id TEXT NOT NULL REFERENCES service_items(service_item_id),
        recommended_date TEXT NOT NULL, description TEXT NOT NULL, estimate_amount REAL NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('not_quoted','quoted','approved','declined')), quoted_date TEXT)""",
    "wo_comments": """CREATE TABLE wo_comments (
        comment_id TEXT PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(wo_id), technician_id TEXT NOT NULL REFERENCES technicians(technician_id),
        comment_date TEXT NOT NULL, comment TEXT NOT NULL)""",
    "wo_discounts": """CREATE TABLE wo_discounts (
        discount_id TEXT PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(wo_id), reason TEXT NOT NULL,
        list_subtotal REAL NOT NULL, discount_amount REAL NOT NULL)""",
    "contract_visits": """CREATE TABLE contract_visits (
        visit_id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES service_contracts(contract_id), slot INTEGER NOT NULL,
        scheduled_date TEXT NOT NULL, wo_id TEXT REFERENCES work_orders(wo_id),
        status TEXT NOT NULL CHECK (status IN ('done','scheduled','missed','cancelled')))""",
}

COLUMNS = {
    "service_recommendations": ["rec_id", "wo_id", "service_item_id", "recommended_date", "description", "estimate_amount", "status", "quoted_date"],
    "wo_comments": ["comment_id", "wo_id", "technician_id", "comment_date", "comment"],
    "wo_discounts": ["discount_id", "wo_id", "reason", "list_subtotal", "discount_amount"],
    "contract_visits": ["visit_id", "contract_id", "slot", "scheduled_date", "wo_id", "status"],
}

RECOMMENDATIONS = [("Replace the heat exchanger", 2800, 5200), ("Replace the run capacitor and contactor", 180, 420), ("Replace the blower motor", 650, 1400),
                   ("Clean the evaporator coil", 220, 480), ("Replace the flame sensor and igniter", 190, 380), ("Add a condensate safety switch", 140, 260),
                   ("Replace the thermostat with a Wi-Fi model", 260, 520), ("Seal and rebalance the supply ducts", 480, 1250), ("Replace the furnace", 4800, 8900)]
COMMENTS = ["Customer asked for a quote on a new unit.", "Filter was very dirty; showed the customer how to change it.", "Unit is near the end of its life; mentioned replacement options.",
            "Needed a part that was not on the truck; second visit booked.", "Gate code needed; customer will leave it in the notes.", "Noisy blower; recommended a motor check next visit.",
            "Thermostat battery low; replaced it at no charge.", "Customer was not home; neighbour let us in with their permission.", "Found a small refrigerant leak; told the customer the cost to repair.",
            "Everything checked out; next tune-up due in the fall.", "Condensate line was blocked; cleared it and tested the drain.", "Customer wants an evening slot next time."]
REASONS = ["Loyalty discount", "Price match", "Goodwill", "Seasonal promotion"]


def money(x):
    return round(float(x) + 1e-9, 2)


def pad(prefix, n, width):
    return f"{prefix}{n:0{width}d}"


def add_extras(T, rng):
    """Adds the four tables to T in place."""
    wo = {w["wo_id"]: w for w in T["work_orders"]}
    done = [w for w in T["work_orders"] if w["status"] == "completed"]
    inv_by_wo = {i["wo_id"]: i for i in T["invoices"] if i["wo_id"]}

    recs = []
    for w in done:
        if w["wo_type"] in ("repair", "maintenance") and w["service_item_id"] and rng.random() < 0.10:
            desc, lo, hi = rng.choice(RECOMMENDATIONS)
            roll = rng.random()
            status = "not_quoted" if roll < 0.35 else "quoted" if roll < 0.60 else "approved" if roll < 0.82 else "declined"
            rd = date.fromisoformat(w["completed_date"])
            quoted = None if status == "not_quoted" else min(rd + timedelta(days=rng.randint(1, 12)), AS_OF)
            recs.append({"rec_id": "", "wo_id": w["wo_id"], "service_item_id": w["service_item_id"], "recommended_date": w["completed_date"], "description": desc,
                         "estimate_amount": money(rng.uniform(lo, hi)), "status": status, "quoted_date": quoted.isoformat() if quoted else None})
    recs.sort(key=lambda r: (r["recommended_date"], r["wo_id"]))
    for n, r in enumerate(recs, 1):
        r["rec_id"] = pad("REC", n, 4)
    T["service_recommendations"] = recs

    comments = []
    for w in done:
        if w["technician_id"] and rng.random() < 0.35:
            for _ in range(rng.choice([1, 1, 2])):
                comments.append({"comment_id": "", "wo_id": w["wo_id"], "technician_id": w["technician_id"], "comment_date": w["completed_date"], "comment": rng.choice(COMMENTS)})
    comments.sort(key=lambda c: (c["comment_date"], c["wo_id"]))
    for n, c in enumerate(comments, 1):
        c["comment_id"] = pad("CMT", n, 5)
    T["wo_comments"] = comments

    discounts = []
    for w in done:
        inv = inv_by_wo.get(w["wo_id"])
        if inv and rng.random() < 0.07:
            pct = rng.choice([0.05, 0.10, 0.15])
            list_subtotal = money(inv["subtotal"] / (1 - pct))
            discounts.append({"discount_id": "", "wo_id": w["wo_id"], "reason": rng.choice(REASONS), "list_subtotal": list_subtotal,
                              "discount_amount": money(list_subtotal - inv["subtotal"])})
    discounts.sort(key=lambda d: d["wo_id"])
    for n, d in enumerate(discounts, 1):
        d["discount_id"] = pad("DSC", n, 4)
    T["wo_discounts"] = discounts

    visits = []
    for c in T["service_contracts"]:
        mine = sorted((w for w in T["work_orders"] if w["contract_id"] == c["contract_id"] and w["wo_type"] == "maintenance"), key=lambda w: (w["opened_date"], w["wo_id"]))
        slots = max(c["visits_included"], len(mine))
        start, end = date.fromisoformat(c["start_date"]), date.fromisoformat(c["end_date"])
        span = (end - start).days
        for i in range(slots):
            when = start + timedelta(days=round(span * (i + 0.5) / slots))
            w = mine[i] if i < len(mine) else None
            if w:
                status = {"completed": "done", "cancelled": "cancelled"}.get(w["status"], "scheduled")
            else:
                status = "missed" if when <= AS_OF else "scheduled"
            visits.append({"visit_id": "", "contract_id": c["contract_id"], "slot": i + 1, "scheduled_date": when.isoformat(), "wo_id": w["wo_id"] if w else None, "status": status})
    for n, v in enumerate(visits, 1):
        v["visit_id"] = pad("VIS", n, 4)
    T["contract_visits"] = visits
    return T
