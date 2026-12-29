#!/usr/bin/env python3
"""Builds the Applecroft Heating and Cooling dataset.

Everything here is made up. A fixed random seed means the data builds the same way every time.

    python generate.py            builds data/problem and data/fixed

The "fixed" dataset is the clean business. The "problem" dataset is the same business with five
problems seeded in it, each with a known, exact count (see SEEDED and data/problems.json).
"""
import argparse
import copy
import csv
import json
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import extras  # noqa: E402
import renewals  # noqa: E402

SEED = 20250101
START = date(2025, 1, 1)
AS_OF = date(2025, 12, 31)  # the day the data stops
TAX = 0.13
BILL_RATE = 125.0  # dollars an hour charged to customers
BURDEN = 1.25  # cost of an hour of labour is the wage times this

# The answer key: how many of each problem is seeded.
SEEDED = {
    "revenue_leak": 14,  # completed jobs with no invoice
    "losing_contract": 1,  # contracts that cost more than they bring in
    "aged_receivables": 23,  # invoices open for more than 60 days ...
    "aged_partial": 8,  # ... of which this many have a part payment
    "hours_mismatch": 1,  # technicians whose payroll hours run well above their work order hours
    "data_entry_gap": 11,  # completed jobs with no technician or no service item ...
    "no_technician": 6,
    "no_service_item": 5,
}

TABLES = [
    "meta", "customers", "service_items", "technicians", "service_contracts", "work_orders",
    "wo_labour", "wo_materials", "invoices", "payments", "payroll_pays", "time_records",
] + extras.TABLES + [renewals.TABLE]

SCHEMA = {
    "meta": "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "customers": """CREATE TABLE customers (
        customer_id TEXT PRIMARY KEY, name TEXT NOT NULL, customer_type TEXT NOT NULL CHECK (customer_type IN ('residential','commercial')),
        city TEXT NOT NULL, customer_since TEXT NOT NULL)""",
    "technicians": """CREATE TABLE technicians (
        technician_id TEXT PRIMARY KEY, name TEXT NOT NULL, hire_date TEXT NOT NULL, hourly_wage REAL NOT NULL)""",
    "service_items": """CREATE TABLE service_items (
        service_item_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id),
        item_type TEXT NOT NULL, make TEXT NOT NULL, model TEXT NOT NULL, install_date TEXT NOT NULL)""",
    "service_contracts": """CREATE TABLE service_contracts (
        contract_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id),
        plan TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, annual_price REAL NOT NULL, visits_included INTEGER NOT NULL)""",
    "work_orders": """CREATE TABLE work_orders (
        wo_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id),
        service_item_id TEXT REFERENCES service_items(service_item_id), technician_id TEXT REFERENCES technicians(technician_id),
        contract_id TEXT REFERENCES service_contracts(contract_id), wo_type TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('scheduled','in_progress','completed','cancelled')),
        opened_date TEXT NOT NULL, completed_date TEXT, summary TEXT NOT NULL)""",
    "wo_labour": """CREATE TABLE wo_labour (
        labour_id TEXT PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(wo_id), technician_id TEXT REFERENCES technicians(technician_id),
        work_date TEXT NOT NULL, hours REAL NOT NULL, cost_rate REAL NOT NULL, bill_rate REAL NOT NULL)""",
    "wo_materials": """CREATE TABLE wo_materials (
        material_id TEXT PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(wo_id),
        line_type TEXT NOT NULL CHECK (line_type IN ('material','equipment')), part_no TEXT NOT NULL, description TEXT NOT NULL,
        quantity REAL NOT NULL, unit_cost REAL NOT NULL, unit_price REAL NOT NULL)""",
    "invoices": """CREATE TABLE invoices (
        invoice_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id),
        wo_id TEXT REFERENCES work_orders(wo_id), contract_id TEXT REFERENCES service_contracts(contract_id),
        kind TEXT NOT NULL CHECK (kind IN ('work_order','contract')), invoice_date TEXT NOT NULL, due_date TEXT NOT NULL,
        subtotal REAL NOT NULL, tax REAL NOT NULL, total REAL NOT NULL)""",
    "payments": """CREATE TABLE payments (
        payment_id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoices(invoice_id),
        payment_date TEXT NOT NULL, amount REAL NOT NULL, method TEXT NOT NULL)""",
    "payroll_pays": """CREATE TABLE payroll_pays (
        pay_id TEXT PRIMARY KEY, technician_id TEXT NOT NULL REFERENCES technicians(technician_id),
        period_start TEXT NOT NULL, period_end TEXT NOT NULL, regular_hours REAL NOT NULL, overtime_hours REAL NOT NULL,
        hourly_wage REAL NOT NULL, gross_pay REAL NOT NULL)""",
    "time_records": """CREATE TABLE time_records (
        time_id TEXT PRIMARY KEY, technician_id TEXT NOT NULL REFERENCES technicians(technician_id), work_date TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('job','travel')), wo_id TEXT REFERENCES work_orders(wo_id), hours REAL NOT NULL)""",
}

COLUMNS = {
    "meta": ["key", "value"],
    "customers": ["customer_id", "name", "customer_type", "city", "customer_since"],
    "technicians": ["technician_id", "name", "hire_date", "hourly_wage"],
    "service_items": ["service_item_id", "customer_id", "item_type", "make", "model", "install_date"],
    "service_contracts": ["contract_id", "customer_id", "plan", "start_date", "end_date", "annual_price", "visits_included"],
    "work_orders": ["wo_id", "customer_id", "service_item_id", "technician_id", "contract_id", "wo_type", "status", "opened_date", "completed_date", "summary"],
    "wo_labour": ["labour_id", "wo_id", "technician_id", "work_date", "hours", "cost_rate", "bill_rate"],
    "wo_materials": ["material_id", "wo_id", "line_type", "part_no", "description", "quantity", "unit_cost", "unit_price"],
    "invoices": ["invoice_id", "customer_id", "wo_id", "contract_id", "kind", "invoice_date", "due_date", "subtotal", "tax", "total"],
    "payments": ["payment_id", "invoice_id", "payment_date", "amount", "method"],
    "payroll_pays": ["pay_id", "technician_id", "period_start", "period_end", "regular_hours", "overtime_hours", "hourly_wage", "gross_pay"],
    "time_records": ["time_id", "technician_id", "work_date", "kind", "wo_id", "hours"],
}

# One line per problem: what it looks like, an illustrative cause, and the enablement fix.
PROBLEMS = [
    {
        "no": 1, "name": "Revenue leak", "check": "completed_wo_without_invoice", "seeded_count": SEEDED["revenue_leak"],
        "anomaly": "Completed jobs that were never invoiced.",
        "illustrative_root_cause": "Dispatch closes the job on the tablet, but nothing tells billing. Invoices are raised by hand from a weekly list.",
        "enablement_fix": "Closing a job creates a draft invoice automatically. Billing works a daily list of completed jobs with no invoice.",
    },
    {
        "no": 2, "name": "Losing contract", "check": "contracts_cost_over_revenue", "seeded_count": SEEDED["losing_contract"],
        "anomaly": "One service contract costs more to serve than it brings in.",
        "illustrative_root_cause": "The plan was priced for four visits a year, but the building has three rooftop units and needed monthly visits and emergency calls. Nobody compared cost with revenue.",
        "enablement_fix": "A contract margin report runs every quarter. Visits over the plan are billed, and the contract is repriced at renewal.",
    },
    {
        "no": 3, "name": "Aging receivables", "check": "invoices_open_over_60_days", "seeded_count": SEEDED["aged_receivables"],
        "anomaly": "Invoices still open after 60 days, some with a part payment.",
        "illustrative_root_cause": "Part payments were entered against the invoice but nobody followed up on the balance. The overdue report only listed invoices with no payment at all.",
        "enablement_fix": "The overdue report uses the open balance (billed minus collected), and reminders go out at 30, 45 and 60 days.",
    },
    {
        "no": 4, "name": "Hours mismatch", "check": "payroll_hours_vs_labour_hours", "seeded_count": SEEDED["hours_mismatch"],
        "anomaly": "One technician is paid for about 18 percent more hours than the work orders show.",
        "illustrative_root_cause": "The technician kept paper tickets for some jobs and gave the hours to payroll, but the jobs were never entered on a work order.",
        "enablement_fix": "Time is entered on the work order from the tablet. Payroll hours come from that time, and a supervisor reviews any gap each pay period.",
    },
    {
        "no": 5, "name": "Data entry gap", "check": "completed_wo_missing_technician_or_item", "seeded_count": SEEDED["data_entry_gap"],
        "anomaly": "Jobs were closed with no technician or no service item.",
        "illustrative_root_cause": "The close-out screen lets the job be saved with those two fields blank, and the field is not marked as required.",
        "enablement_fix": "The two fields become required to close a job, and a short training note shows how to pick the equipment from the customer's list.",
    },
]

FIRST = ["Aiden", "Beth", "Carlos", "Dana", "Elias", "Farah", "Gordon", "Hannah", "Ibrahim", "Jules", "Kayla", "Liam", "Mina", "Noel", "Olivia", "Pedro", "Quinn", "Rosa", "Sam", "Tara", "Umar", "Vera", "Wes", "Yara", "Zane"]
LAST = ["Abbott", "Bishop", "Cardinal", "Dubois", "Ellison", "Fraser", "Grant", "Hughes", "Ionescu", "Jansen", "Kowalski", "Lavoie", "Mercer", "Nolan", "Okafor", "Patel", "Quigley", "Rowe", "Santos", "Tremblay", "Underhill", "Voss", "Walsh", "Yamada"]
STREETS = ["Harbour", "Pine", "Elm", "Maple", "Birch", "Cedar", "Lakeview", "Ridge", "Mill", "Station", "Orchard", "Quarry", "Heron", "Fairway", "Bayview", "Granite"]
COMM_KINDS = ["Dental Office", "Apartments", "Bakery", "Medical Clinic", "Warehouse", "Church Hall", "Daycare", "Hardware Store", "Office Block", "Restaurant", "Seniors Residence", "School Annex"]
CITIES = ["Applecroft", "Millbrook", "Harbourton", "Stonefield", "Lakeshore Heights", "Pinehurst"]
ITEM_TYPES_RES = ["furnace", "central air", "heat pump", "boiler", "water heater"]
ITEM_TYPES_COM = ["rooftop unit", "boiler", "split system", "make-up air unit", "furnace"]
MAKES = ["Northfield", "Lakeshore", "Ridgeline", "Birchwood"]
JOB_TEXT = {
    "repair": ["No heat", "No cooling", "Strange noise from the unit", "Unit keeps shutting off", "Water leak at the unit", "Thermostat not responding"],
    "maintenance": ["Seasonal tune-up", "Filter change and inspection", "Yearly service visit"],
    "emergency": ["Emergency call: no heat", "Emergency call: unit down", "After-hours leak"],
    "install": ["Replace unit", "New installation"],
}
PARTS = [  # part number, description, cost
    ("FLT-16", "Air filter 16 inch", 9.5), ("FLT-20", "Air filter 20 inch", 12.0), ("CAP-45", "Run capacitor", 24.0),
    ("IGN-01", "Hot surface igniter", 38.0), ("MTR-B1", "Blower motor", 185.0), ("CTR-02", "Contactor", 31.0),
    ("TST-WF", "Wi-Fi thermostat", 96.0), ("PMP-CD", "Condensate pump", 58.0), ("VLV-GS", "Gas valve", 142.0),
    ("BLT-04", "Drive belt", 17.0), ("REF-R4", "Refrigerant, per kg", 46.0), ("SNS-FL", "Flame sensor", 22.0),
    ("TRN-24", "Transformer 24 volt", 29.0), ("DUC-TP", "Duct tape and sealant kit", 14.0),
]
CONSUMABLES = [p for p in PARTS if p[0] in ("FLT-16", "FLT-20", "BLT-04", "SNS-FL", "DUC-TP", "CAP-45")]
EQUIPMENT = {  # item type, description, cost
    "furnace": ("EQP-FUR", "Gas furnace, high efficiency", 2400.0), "central air": ("EQP-CAC", "Central air conditioner", 2100.0),
    "heat pump": ("EQP-HPM", "Air source heat pump", 3300.0), "boiler": ("EQP-BOI", "Boiler", 3900.0),
    "water heater": ("EQP-WH", "Water heater", 1100.0), "rooftop unit": ("EQP-RTU", "Rooftop unit", 7200.0),
    "split system": ("EQP-SPL", "Ductless split system", 3100.0), "make-up air unit": ("EQP-MAU", "Make-up air unit", 5400.0),
}
PLANS = {  # name: (price, visits). The price is well above the cost of the visits.
    "Basic": (480.0, 1), "Comfort": (720.0, 2), "Commercial Standard": (3600.0, 4), "Commercial Plus": (9600.0, 16),
}
LOSING_PLAN_PRICE = 3600.0  # what the underpriced contract is sold for in the problem data


def quarter(x):
    return round(x * 4) / 4


def money(x):
    return round(x + 1e-9, 2)


def iso(d):
    return d.isoformat()


def pad(prefix, n, width):
    return f"{prefix}{n:0{width}d}"


SCHEMA.update(extras.SCHEMA)
COLUMNS.update(extras.COLUMNS)
SCHEMA[renewals.TABLE] = renewals.SCHEMA
COLUMNS[renewals.TABLE] = renewals.COLUMNS


def build_clean(rng):
    """The clean business: every check passes."""
    T = {name: [] for name in TABLES}
    T["meta"] = [{"key": "company", "value": "Applecroft Heating and Cooling"}, {"key": "erp", "value": "ServiceLedger"},
                 {"key": "as_of", "value": iso(AS_OF)}, {"key": "period_start", "value": iso(START)},
                 {"key": "data", "value": "synthetic: every name, number and date is made up"}]

    # technicians
    names = rng.sample([f"{f} {l}" for f in FIRST for l in LAST], 12)
    hires = [date(2019, 3, 1), date(2020, 6, 15), date(2021, 2, 1), date(2021, 9, 7), date(2022, 4, 4), date(2022, 11, 14),
             date(2023, 1, 9), date(2023, 5, 29), date(2023, 10, 2), date(2024, 3, 11), date(2025, 3, 3), date(2025, 6, 16)]
    for i in range(12):
        T["technicians"].append({"technician_id": pad("T", i + 1, 2), "name": names[i], "hire_date": iso(hires[i]), "hourly_wage": round(rng.uniform(31, 44), 2)})
    tech_by_id = {t["technician_id"]: t for t in T["technicians"]}
    travel_factor = {t["technician_id"]: rng.uniform(0.02, 0.05) for t in T["technicians"]}

    # customers and service items
    used = set()
    for i in range(150):
        commercial = i % 3 == 2  # 50 commercial, 100 residential
        while True:
            name = f"{rng.choice(STREETS)} {rng.choice(COMM_KINDS)}" if commercial else f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        T["customers"].append({"customer_id": pad("C", i + 1, 3), "name": name, "customer_type": "commercial" if commercial else "residential",
                               "city": rng.choice(CITIES), "customer_since": iso(date(rng.randint(2012, 2024), rng.randint(1, 12), rng.randint(1, 28)))})
    items_of = {}
    n_item = 0
    for c in T["customers"]:
        com = c["customer_type"] == "commercial"
        for _ in range(rng.randint(2, 4) if com else rng.randint(1, 2)):
            n_item += 1
            kind = rng.choice(ITEM_TYPES_COM if com else ITEM_TYPES_RES)
            T["service_items"].append({"service_item_id": pad("SI", n_item, 4), "customer_id": c["customer_id"], "item_type": kind, "make": rng.choice(MAKES),
                                       "model": f"{rng.choice('ABCDEFGH')}{rng.randint(20, 99)}", "install_date": iso(date(rng.randint(2005, 2024), rng.randint(1, 12), rng.randint(1, 28)))})
            items_of.setdefault(c["customer_id"], []).append(T["service_items"][-1])
    cust = {c["customer_id"]: c for c in T["customers"]}

    # service contracts: 35 residential, 20 commercial. One commercial customer gets the heavy plan.
    res_ids = [c["customer_id"] for c in T["customers"] if c["customer_type"] == "residential"]
    com_ids = [c["customer_id"] for c in T["customers"] if c["customer_type"] == "commercial"]
    contract_customers = rng.sample(res_ids, 35) + rng.sample(com_ids, 20)
    heavy_customer = sorted(set(contract_customers) & set(com_ids))[6]
    for k, cid in enumerate(contract_customers):
        plan = "Commercial Plus" if cid == heavy_customer else ("Commercial Standard" if cid in com_ids else rng.choice(["Basic", "Comfort"]))
        price, visits = PLANS[plan]
        T["service_contracts"].append({"contract_id": pad("SC", k + 1, 3), "customer_id": cid, "plan": plan, "start_date": iso(START), "end_date": iso(date(2025, 12, 31)),
                                       "annual_price": price, "visits_included": visits})
    heavy_contract = next(c["contract_id"] for c in T["service_contracts"] if c["customer_id"] == heavy_customer)

    # job specs: what happened, before ids are handed out
    jobs = []

    def available(d):
        return [t["technician_id"] for t in T["technicians"] if date.fromisoformat(t["hire_date"]) <= d]

    def spec(cid, d, wo_type, contract=None):
        item = rng.choice(items_of[cid])
        jobs.append({"customer": cid, "item": item, "date": d, "type": wo_type, "contract": contract})

    for c in contract_customers:
        con = next(x for x in T["service_contracts"] if x["customer_id"] == c)
        n = con["visits_included"]
        for v in range(n):
            spec(c, START + timedelta(days=int(v * 360 / n) + rng.randint(0, 20)), "maintenance", con["contract_id"])
        if con["contract_id"] == heavy_contract:  # emergency calls the plan also covers
            for _ in range(5):
                spec(c, START + timedelta(days=rng.randint(10, 350)), "emergency", con["contract_id"])
    for c in T["customers"]:
        com = c["customer_type"] == "commercial"
        for _ in range(rng.randint(25, 60) if com else rng.randint(1, 4)):
            r = rng.random()
            wo_type = "repair" if r < 0.5 else "maintenance" if r < 0.75 else "emergency" if r < 0.9 else "install"
            if com and wo_type == "install" and rng.random() < 0.6:
                wo_type = "repair"
            spec(c["customer_id"], START + timedelta(days=rng.randint(0, 364)), wo_type)
    jobs.sort(key=lambda j: (j["date"], j["customer"], j["type"]))

    def build_lines(wo_id, job, techs):
        com = cust[job["customer"]]["customer_type"] == "commercial"
        base = {"maintenance": (1.5, 3.0), "repair": (1.0, 5.0), "emergency": (2.0, 6.0), "install": (6.0, 14.0)}[job["type"]]
        hours = quarter(rng.uniform(*base) * (1.4 if com and job["type"] != "install" else 1.0))
        lines = []
        for tid in techs:
            lines.append({"technician_id": tid, "hours": max(hours, 0.5)})
        mats = []
        if job["type"] == "install":
            part, desc, cost = EQUIPMENT.get(job["item"]["item_type"], EQUIPMENT["furnace"])
            mats.append(("equipment", part, desc, 1.0, cost * rng.uniform(0.95, 1.1)))
        for _ in range(rng.randint(1, 3) if job["type"] == "maintenance" else rng.randint(1, 4) if job["type"] != "install" else rng.randint(3, 6)):
            part, desc, cost = rng.choice(CONSUMABLES if job["type"] == "maintenance" else PARTS)  # a tune-up uses filters and belts, not motors
            mats.append(("material", part, desc, float(rng.randint(1, 3)), cost * rng.uniform(0.95, 1.1)))
        return lines, mats

    # ids, work orders, labour, materials, time
    n_lab = n_mat = n_time = 0
    for k, job in enumerate(jobs):
        wo_id = pad("WO", k + 1, 5)
        d = job["date"]
        late = d > AS_OF - timedelta(days=6)
        r = rng.random()
        status = "cancelled" if r < 0.03 else ("scheduled" if rng.random() < 0.5 else "in_progress") if late and r < 0.55 else "completed"
        techs_pool = available(d)
        lead = rng.choice(techs_pool)
        techs = [lead] + ([rng.choice([t for t in techs_pool if t != lead])] if job["type"] == "install" else [])
        done = iso(d) if status == "completed" else None
        T["work_orders"].append({"wo_id": wo_id, "customer_id": job["customer"], "service_item_id": job["item"]["service_item_id"], "technician_id": lead,
                                 "contract_id": job["contract"], "wo_type": job["type"], "status": status, "opened_date": iso(d - timedelta(days=rng.randint(0, 5))),
                                 "completed_date": done, "summary": rng.choice(JOB_TEXT[job["type"]])})
        if status != "completed":
            continue
        lines, mats = build_lines(wo_id, job, techs)
        sub = 0.0
        for ln in lines:
            n_lab += 1
            wage = tech_by_id[ln["technician_id"]]["hourly_wage"]
            T["wo_labour"].append({"labour_id": pad("LB", n_lab, 5), "wo_id": wo_id, "technician_id": ln["technician_id"], "work_date": iso(d),
                                   "hours": ln["hours"], "cost_rate": money(wage * BURDEN), "bill_rate": BILL_RATE})
            sub += ln["hours"] * BILL_RATE
            n_time += 1
            T["time_records"].append({"time_id": pad("TR", n_time, 5), "technician_id": ln["technician_id"], "work_date": iso(d), "kind": "job", "wo_id": wo_id, "hours": ln["hours"]})
            trav = round(ln["hours"] * travel_factor[ln["technician_id"]] * rng.uniform(0.5, 1.5), 2)
            if trav > 0:
                n_time += 1
                T["time_records"].append({"time_id": pad("TR", n_time, 5), "technician_id": ln["technician_id"], "work_date": iso(d), "kind": "travel", "wo_id": wo_id, "hours": trav})
        for line_type, part, desc, qty, cost in mats:
            n_mat += 1
            cost = money(cost)
            price = money(cost * rng.uniform(1.4, 1.8))
            T["wo_materials"].append({"material_id": pad("MT", n_mat, 5), "wo_id": wo_id, "line_type": line_type, "part_no": part, "description": desc,
                                      "quantity": qty, "unit_cost": cost, "unit_price": price})
            sub += qty * price
        job["subtotal"] = money(sub)
        job["wo_id"] = wo_id

    # invoices: one per completed job that is not covered by a contract, and 12 instalments per contract
    n_inv = 0

    def add_invoice(cid, wo_id, contract, kind, d, subtotal):
        nonlocal n_inv
        n_inv += 1
        tax = money(subtotal * TAX)
        T["invoices"].append({"invoice_id": pad("INV", n_inv, 5), "customer_id": cid, "wo_id": wo_id, "contract_id": contract, "kind": kind, "invoice_date": iso(d),
                              "due_date": iso(d + timedelta(days=30)), "subtotal": subtotal, "tax": tax, "total": money(subtotal + tax)})

    for job in jobs:
        if job.get("wo_id") and not job["contract"]:
            add_invoice(job["customer"], job["wo_id"], None, "work_order", min(job["date"] + timedelta(days=rng.randint(0, 3)), AS_OF), job["subtotal"])
    for con in T["service_contracts"]:
        monthly = money(con["annual_price"] / 12)
        for m in range(1, 13):
            add_invoice(con["customer_id"], None, con["contract_id"], "contract", date(2025, m, 1), monthly)
    T["invoices"].sort(key=lambda i: (i["invoice_date"], i["invoice_id"]))
    for n, inv in enumerate(T["invoices"], 1):
        inv["invoice_id"] = pad("INV", n, 5)

    # payments: most customers pay inside 55 days. Some pay in two parts. Whatever has not arrived by the last day is still open.
    n_pay = 0
    for inv in T["invoices"]:
        com = cust[inv["customer_id"]]["customer_type"] == "commercial"
        d0 = date.fromisoformat(inv["invoice_date"])
        first = rng.randint(15, 40) if com else rng.randint(3, 25)
        parts = [(first, inv["total"])]
        if rng.random() < 0.08:
            share = money(inv["total"] * rng.uniform(0.3, 0.7))
            parts = [(first, share), (min(first + rng.randint(5, 15), 55), money(inv["total"] - share))]
        for delay, amount in parts:
            pd = d0 + timedelta(days=delay)
            if pd > AS_OF:
                continue
            n_pay += 1
            T["payments"].append({"payment_id": pad("PAY", n_pay, 5), "invoice_id": inv["invoice_id"], "payment_date": iso(pd), "amount": amount,
                                  "method": rng.choice(["cheque", "e-transfer", "card", "e-transfer"])})

    # payroll: twice a month, from the time records
    n_pp = 0
    periods = []
    for m in range(1, 13):
        last = (date(2025, m % 12 + 1, 1) if m < 12 else date(2026, 1, 1)) - timedelta(days=1)
        periods += [(date(2025, m, 1), date(2025, m, 15)), (date(2025, m, 16), last)]
    T["payroll_pays"] = payroll_rows(T["time_records"], T["technicians"], periods)
    return T, {"heavy_contract": heavy_contract, "travel_factor": travel_factor, "periods": periods}


def payroll_rows(time_records, technicians, periods):
    wage = {t["technician_id"]: t["hourly_wage"] for t in technicians}
    rows = []
    n = 0
    for s, e in periods:
        hrs = {}
        for tr in time_records:
            if s <= date.fromisoformat(tr["work_date"]) <= e:
                hrs[tr["technician_id"]] = hrs.get(tr["technician_id"], 0.0) + tr["hours"]
        for tid in sorted(hrs):
            h = round(hrs[tid], 2)
            reg, ot = min(h, 88.0), round(max(h - 88.0, 0.0), 2)
            n += 1
            rows.append({"pay_id": pad("PP", n, 4), "technician_id": tid, "period_start": iso(s), "period_end": iso(e), "regular_hours": reg, "overtime_hours": ot,
                         "hourly_wage": wage[tid], "gross_pay": money(reg * wage[tid] + ot * wage[tid] * 1.5)})
    return rows


def seed_problems(clean, aux, rng):
    """Copies the clean data and seeds the five problems. Returns the problem data and the seeded ids."""
    T = copy.deepcopy(clean)
    wo = {w["wo_id"]: w for w in T["work_orders"]}
    inv_by_wo = {i["wo_id"]: i for i in T["invoices"] if i["wo_id"]}
    seeded = {}
    taken_wo, taken_inv = set(), set()

    # 3. aging receivables: wipe or shrink the payments on invoices that are old enough
    old = [i for i in T["invoices"] if i["kind"] == "work_order" and i["invoice_date"] <= iso(AS_OF - timedelta(days=90))]
    pick = sorted(rng.sample(old, SEEDED["aged_receivables"]), key=lambda i: i["invoice_id"])
    partial = {i["invoice_id"] for i in pick[: SEEDED["aged_partial"]]}
    pick_ids = {i["invoice_id"] for i in pick}
    kept = [p for p in T["payments"] if p["invoice_id"] not in pick_ids]
    last = max(int(p["payment_id"][3:]) for p in T["payments"])
    for inv in pick:
        if inv["invoice_id"] in partial:
            last += 1
            kept.append({"payment_id": pad("PAY", last, 5), "invoice_id": inv["invoice_id"], "payment_date": iso(date.fromisoformat(inv["invoice_date"]) + timedelta(days=20)),
                         "amount": money(inv["total"] * rng.uniform(0.3, 0.7)), "method": "cheque"})
    T["payments"] = sorted(kept, key=lambda p: p["payment_id"])
    taken_inv |= pick_ids
    taken_wo |= {i["wo_id"] for i in pick}
    seeded["aged_receivables"] = sorted(pick_ids)
    seeded["aged_partial"] = sorted(partial)

    # 1. revenue leak: completed, not on a contract, invoice removed
    tech_ok = [w for w in T["work_orders"] if w["status"] == "completed" and not w["contract_id"] and w["wo_id"] in inv_by_wo and w["wo_id"] not in taken_wo
               and w["wo_type"] in ("repair", "maintenance", "emergency")]
    leak = sorted(rng.sample(tech_ok, SEEDED["revenue_leak"]), key=lambda w: w["wo_id"])
    leak_inv = {inv_by_wo[w["wo_id"]]["invoice_id"] for w in leak}
    T["invoices"] = [i for i in T["invoices"] if i["invoice_id"] not in leak_inv]
    T["payments"] = [p for p in T["payments"] if p["invoice_id"] not in leak_inv]
    taken_wo |= {w["wo_id"] for w in leak}
    seeded["revenue_leak"] = [w["wo_id"] for w in leak]

    # 5. data entry gap: closed jobs with the technician or the service item left blank
    hours_tech = "T07"  # the technician with the hours mismatch: keep the gap away from them
    pool = [w for w in T["work_orders"] if w["status"] == "completed" and not w["contract_id"] and w["wo_id"] not in taken_wo
            and w["wo_type"] in ("repair", "maintenance") and w["technician_id"] != hours_tech]
    gap = rng.sample(pool, SEEDED["data_entry_gap"])
    no_tech, no_item = gap[: SEEDED["no_technician"]], gap[SEEDED["no_technician"]:]
    ids_no_tech = {w["wo_id"] for w in no_tech}
    for w in no_tech:
        w["technician_id"] = None
    for ln in T["wo_labour"]:
        if ln["wo_id"] in ids_no_tech:
            ln["technician_id"] = None
    for w in no_item:
        w["service_item_id"] = None
    seeded["data_entry_gap"] = sorted(w["wo_id"] for w in gap)
    seeded["no_technician"] = sorted(ids_no_tech)
    seeded["no_service_item"] = sorted(w["wo_id"] for w in no_item)

    # 2. losing contract: priced far too low, so the instalments (and payments) shrink
    con = next(c for c in T["service_contracts"] if c["contract_id"] == aux["heavy_contract"])
    con["annual_price"] = LOSING_PLAN_PRICE
    monthly = money(LOSING_PLAN_PRICE / 12)
    for inv in T["invoices"]:
        if inv["contract_id"] == con["contract_id"]:
            old_total = inv["total"]
            inv["subtotal"], inv["tax"] = monthly, money(monthly * TAX)
            inv["total"] = money(monthly + inv["tax"])
            pays = [p for p in T["payments"] if p["invoice_id"] == inv["invoice_id"]]
            paid_in_full = abs(sum(p["amount"] for p in pays) - old_total) < 0.005
            for p in pays:
                p["amount"] = money(p["amount"] * inv["total"] / old_total)
            if pays and paid_in_full:
                pays[-1]["amount"] = money(inv["total"] - sum(p["amount"] for p in pays[:-1]))
    seeded["losing_contract"] = [con["contract_id"]]

    # 4. hours mismatch: paid time that is not on any work order, about 18 percent of this technician's labour hours
    labour = sum(ln["hours"] for ln in T["wo_labour"] if ln["technician_id"] == hours_tech)
    paid = sum(t["hours"] for t in T["time_records"] if t["technician_id"] == hours_tech)
    extra = 1.18 * labour - paid
    n_time = max(int(t["time_id"][2:]) for t in T["time_records"])
    days = sorted(rng.sample(range(0, 364), 60))
    each = round(extra / len(days), 2)
    for d in days:
        n_time += 1
        T["time_records"].append({"time_id": pad("TR", n_time, 5), "technician_id": hours_tech, "work_date": iso(START + timedelta(days=d)), "kind": "job", "wo_id": None, "hours": each})
    T["payroll_pays"] = payroll_rows(T["time_records"], T["technicians"], aux["periods"])
    seeded["hours_mismatch"] = [hours_tech]
    return T, seeded


def write_db(path, T):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    for name in TABLES:
        con.execute(SCHEMA[name])
        cols = COLUMNS[name]
        con.executemany(f"INSERT INTO {name} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [[r[c] for c in cols] for r in T[name]])
    con.commit()
    con.close()


def write_csv(folder, T):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(COLUMNS[name])
            for r in T[name]:
                w.writerow(["" if r[c] is None else r[c] for c in COLUMNS[name]])


def build(out):
    out = Path(out)
    clean, aux = build_clean(random.Random(SEED))
    extras.add_extras(clean, random.Random(SEED + 2))
    renewals.add_renewals(clean, random.Random(SEED + 3))
    problem, seeded = seed_problems(clean, aux, random.Random(SEED + 1))
    renewals.seed_mistakes(problem)
    write_db(out / "problem" / "applecroft_problem.sqlite", problem)
    write_db(out / "fixed" / "applecroft_fixed.sqlite", clean)
    write_csv(out / "problem" / "csv", problem)
    write_csv(out / "fixed" / "csv", clean)
    with open(out / "problems.json", "w", encoding="utf-8") as f:
        json.dump({"company": "Applecroft Heating and Cooling", "erp": "ServiceLedger", "data": "synthetic", "root_causes": "illustrative",
                   "problems": PROBLEMS, "seeded": seeded, "seeded_counts": SEEDED}, f, indent=2)
        f.write("\n")
    return clean, problem, seeded


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(Path(__file__).parent / "data"))
    args = ap.parse_args()
    clean, problem, seeded = build(args.out)
    print(f"built {args.out}: problem and fixed datasets, {len(clean['work_orders'])} work orders, {len(clean['invoices'])} invoices")
    for k, v in SEEDED.items():
        print(f"  seeded {k}: {v}")
