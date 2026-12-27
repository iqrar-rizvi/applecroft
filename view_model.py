"""Builds output/view_model.json: one normalized record per check, for the interactive page.

The page shows only what is in this file, so the card, the strikethrough and the Proof
panel cannot drift apart. Every number comes from output/checks_problem.json and
output/checks_fixed.json; the words (labels, captions, causes, fixes) live in META below.

    python view_model.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"

# Words for each check. Cause and fix are short, illustrative versions of data/problems.json.
# unit: currency | count | percent | hours | differences
META = {
    "completed_wo_without_invoice": dict(
        id="revenue_leak", kind="fault", unit="currency", value_from="money", problem_no=1,
        roles={"ceo": ("Unbilled work", "Jobs never invoiced"),
               "sm": ("Done but not billed", "Completed, no invoice"),
               "dq": ("Revenue leak", "Fault 1 · missed at billing"),
               "controller": ("Unbilled work", "Completed, no invoice"),
               "ops": ("Done but not billed", "Closed jobs awaiting an invoice")},
        after_caption="All completed jobs invoiced", phrase=("now invoiced", "now invoiced"),
        reason="Every completed job now has an invoice.",
        cause="Closing a job on the tablet does not tell billing.", fix="Closing a job creates a draft invoice."),
    "contracts_cost_over_revenue": dict(
        id="losing_contract", kind="fault", unit="count", value_from="count", problem_no=2,
        roles={"ceo": ("Contracts losing money", "Cost above what it earns"),
               "sm": ("Contracts over the plan", "Cost above what it earns"),
               "dq": ("Losing contract", "Fault 2 · cost never compared"),
               "ops": ("Contracts over the plan", "Visits cost more than planned")},
        after_caption="Every contract covers its cost", phrase=("contract repriced", "contracts repriced"),
        reason="The contract is repriced to cover its cost.",
        cause="Priced for four visits; the building needed monthly ones.", fix="Quarterly margin report, and reprice at renewal."),
    "invoices_open_over_60_days": dict(
        id="aging_receivables", kind="fault", unit="currency", value_from="money", problem_no=3,
        roles={"ceo": ("Owed over 60 days", "Invoices open past 60 days"),
               "dq": ("Aging receivables", "Fault 3 · balance hidden"),
               "controller": ("Owed over 60 days", "Invoices open past 60 days")},
        after_caption="No invoice open past 60 days", phrase=("cleared", "cleared"),
        reason="Overdue invoices are paid.",
        cause="Part payments hid the open balance in the overdue report.", fix="Report billed minus collected; remind at 30, 45 and 60 days."),
    "payroll_hours_vs_labour_hours": dict(
        id="hours_mismatch", kind="fault", unit="percent", value_from="percent", problem_no=4,
        roles={"sm": ("Hours above work orders", "Paid against work-order hours"),
               "dq": ("Hours mismatch", "Fault 4 · paper tickets"),
               "ops": ("Hours above work orders", "Paid against work-order hours")},
        after_caption="Paid hours match work orders", phrase=("reconciled", "reconciled"),
        reason="Paid hours match work-order hours.",
        cause="Paper-ticket hours reached payroll but no work order.", fix="Enter time on the work order; a supervisor reviews gaps."),
    "completed_wo_missing_technician_or_item": dict(
        id="data_entry_gap", kind="fault", unit="count", value_from="count", problem_no=5,
        roles={"sm": ("Jobs closed incomplete", "No technician or no item"),
               "dq": ("Data entry gap", "Fault 5 · fields left blank"),
               "ops": ("Jobs closed incomplete", "No technician or no item")},
        after_caption="Every closed job is complete", phrase=("record completed", "records completed"),
        reason="Technician and service item are filled in.",
        cause="The close-out screen allowed two blank fields.", fix="The two fields become required to close a job."),
    "billed_ties_out": dict(
        id="billed_total", kind="tie_out", unit="currency", value_from="report",
        roles={"ceo": ("Billed this year", "Ties to the database"),
               "controller": ("Billed this year", "Ties to the database"),
               "ops": ("Work billed this year", "Ties to the database")},
        after_caption="Ties to the database", phrase=("more billed", "more billed"),
        reason="Missing invoices are recorded, so billed goes up."),
    "collected_ties_out": dict(
        id="collected_total", kind="tie_out", unit="currency", value_from="report",
        roles={"ceo": ("Collected this year", "Ties to the database"),
               "controller": ("Collected this year", "Ties to the database")},
        after_caption="Ties to the database", phrase=("more collected", "more collected"),
        reason="Overdue payments are recorded, so collected goes up."),
    "open_balance_ties_out": dict(
        id="open_balance", kind="tie_out", unit="currency", value_from="report",
        roles={"ceo": ("Open balance", "Ties to the database"),
               "controller": ("Open balance", "Ties to the database")},
        after_caption="Ties to the database", phrase=("less owed", "less owed"),
        reason="Overdue invoices were cleared, so less is owed. The totals still tie to the database."),
    "payroll_hours_tie_to_time_records": dict(
        id="payroll_hours", kind="tie_out", unit="hours", value_from="report",
        roles={"sm": ("Payroll hours", "Ties to the time records"),
               "ops": ("Payroll hours", "Ties to the time records")},
        after_caption="Ties to the time records", phrase=("less paid", "less paid"),
        reason="Paid hours without a work order are gone."),
    "payments_match_invoices": dict(
        id="payments_match", kind="tie_out", unit="differences", value_from="none",
        roles={"sm": ("Payments match invoices", "Every payment has an invoice"),
               "controller": ("Payments match invoices", "Every payment has an invoice")},
        after_caption="Every payment has an invoice", phrase=("fewer", "fewer"),
        reason="Nothing paid is out of line with an invoice."),
}
VIEWS = {
    "ceo": dict(heading="What the CEO sees", sub="Money billed, money collected, and where it is slipping away.",
                cards=["revenue_leak", "aging_receivables", "losing_contract", "billed_total", "collected_total", "open_balance"]),
    "sm": dict(heading="What the Service Manager sees", sub="Who did the work, and whether the records match the pay.",
               cards=["hours_mismatch", "data_entry_gap", "revenue_leak", "losing_contract", "payroll_hours", "payments_match"]),
    "controller": dict(heading="What the Controller sees", sub="Whether the books agree with the database, and where cash is stuck.",
                       cards=["billed_total", "collected_total", "open_balance", "payments_match", "aging_receivables", "revenue_leak"]),
    "ops": dict(heading="What the Operations and Dispatch Lead sees", sub="Whether the work, the hours and the pay line up.",
                cards=["hours_mismatch", "payroll_hours", "data_entry_gap", "revenue_leak", "losing_contract", "billed_total"]),
    "dq": dict(heading="What the Data Quality and Enablement Lead sees",
               sub="Each fault, its illustrative cause, and the fix.",
               cards=["revenue_leak", "losing_contract", "aging_receivables", "hours_mismatch", "data_entry_gap", "tie_outs_all"]),
}
ROLE_ORDER = ["ceo", "controller", "sm", "ops", "dq"]


def money_in(text):
    m = re.search(r"\$([\d,]+(?:\.\d\d)?)", text)
    return float(m.group(1).replace(",", "")) if m else None


def side(check, meta):
    """One side (before or after) of a check, in one shape."""
    ok = check["status"] == "PASSED"
    if meta["kind"] == "tie_out":
        status = "tied" if ok else "untied"
    else:
        status = "passed" if ok else "failed"
    src = meta["value_from"]
    if src == "report":
        value = check["values"]["report"]
    elif src == "money":
        value = 0.0 if check["found"] == 0 else money_in(check["detail"])
    elif src == "percent":
        m = re.search(r"\(([\d.]+) percent more\)", check["detail"])
        value = 0.0 if check["found"] == 0 else float(m.group(1))
    elif src == "count":
        value = float(check["found"])
    else:
        value = float(check["found"])
    return {"status": status, "count": check["found"], "value": round(value, 2), "summary": check["detail"]}


def phrase(unit, before, after, words):
    d = after - before
    a = abs(d)
    if unit == "currency":
        num = f"${round(a):,}"
    elif unit == "percent":
        num = f"{a:.1f} points"
    elif unit == "hours":
        num = f"{a:,.0f} hours"
    else:
        num = f"{int(round(a))}"
    word = words[0] if abs(round(a)) == 1 else words[1]
    return f"{num} {word}"


def period_label(as_of):
    """A plain label for the twelve months that end on as_of."""
    import datetime
    d = datetime.date.fromisoformat(as_of)
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    if (d.month, d.day) == (12, 31):
        return f"January to December {d.year}"
    start = d.replace(year=d.year - 1, day=1) + datetime.timedelta(days=32)
    start = start.replace(day=1)
    return f"{months[start.month - 1]} {start.year} to {months[d.month - 1]} {d.year}"


SOPS = {  # check name -> SOP file (sops/<slug>.md, one runbook on sops/index.html, linked as sops/#sop-<slug>)
    "completed_wo_without_invoice": "revenue-leak",
    "contracts_cost_over_revenue": "losing-contract",
    "invoices_open_over_60_days": "aging-receivables",
    "payroll_hours_vs_labour_hours": "hours-mismatch",
    "completed_wo_missing_technician_or_item": "data-entry-gap",
}


def sop_title(slug):
    first = (ROOT / "sops" / f"{slug}.md").read_text(encoding="utf-8").splitlines()[0]
    return first.lstrip("# ").strip()


def build():
    prob = json.loads((OUT / "checks_problem.json").read_text(encoding="utf-8"))
    fixd = json.loads((OUT / "checks_fixed.json").read_text(encoding="utf-8"))
    pb = {c["name"]: c for c in prob["checks"]}
    fx = {c["name"]: c for c in fixd["checks"]}
    checks = []
    for name, meta in META.items():
        b, a = side(pb[name], meta), side(fx[name], meta)
        first = re.search(r"First: (.+)$", pb[name]["detail"])
        samples = [s.strip() for s in first.group(1).split(",")] if first else []
        b["caption"] = meta["roles"][next(iter(meta["roles"]))][1] if meta["roles"] else pb[name]["title"]
        a["caption"] = meta["after_caption"]
        item = {
            "id": meta["id"], "kind": meta["kind"], "check_name": name, "title": pb[name]["title"], "unit": meta["unit"],
            "roles": {r: {"label": l, "caption": c} for r, (l, c) in meta["roles"].items()},
            "before": b, "after": a,
            "delta": {"summary": phrase(meta["unit"], b["value"], a["value"], meta["phrase"]) if b["value"] != a["value"] else "Unchanged",
                      "reason": meta["reason"]},
            "evidence": {"samples": samples, "cli_db_before": f"data/problem/{prob['database']}", "cli_db_after": f"data/fixed/{fixd['database']}"},
        }
        if meta["kind"] == "fault":
            item["enablement"] = {"cause_illustrative": meta["cause"], "fix_illustrative": meta["fix"], "sop_status": "written",
                                  "sop_title": sop_title(SOPS[name]), "sop_path": f"sops/#sop-{SOPS[name]}"}
            item["problem_no"] = meta["problem_no"]
        else:
            item["enablement"] = {"cause_illustrative": None, "fix_illustrative": "Keep the monthly tie-out in the close routine.", "sop_status": "not_needed"}
        checks.append(item)
    ties = [c for c in checks if c["kind"] == "tie_out"]
    group = {
        "id": "tie_outs_all", "kind": "tie_out_group", "check_name": "all five tie-out checks", "title": "Totals tie out", "unit": "checks",
        "roles": {"dq": {"label": "Totals that tie out", "caption": "All five agree"}},
        "before": {"status": "tied" if all(c["before"]["status"] == "tied" for c in ties) else "untied",
                   "count": sum(c["before"]["status"] == "tied" for c in ties), "value": sum(c["before"]["status"] == "tied" for c in ties),
                   "caption": "All five agree", "summary": "Billed, collected, open balance, payroll hours and payments all agree with the database."},
        "after": {"status": "tied" if all(c["after"]["status"] == "tied" for c in ties) else "untied",
                  "count": sum(c["after"]["status"] == "tied" for c in ties), "value": sum(c["after"]["status"] == "tied" for c in ties),
                  "caption": "All five agree", "summary": "Billed, collected, open balance, payroll hours and payments all agree with the database."},
        "delta": {"summary": "Unchanged", "reason": "The totals agree in both datasets."},
        "evidence": {"samples": [], "cli_db_before": f"data/problem/{prob['database']}", "cli_db_after": f"data/fixed/{fixd['database']}"},
        "enablement": {"cause_illustrative": None, "fix_illustrative": "Keep the monthly tie-out in the close routine.", "sop_status": "not_needed"},
    }
    checks.append(group)
    model = {
        "company": json.loads((ROOT / "data" / "problems.json").read_text(encoding="utf-8"))["company"],
        "as_of": prob["as_of"], "period": period_label(prob["as_of"]),
        "summary": {"before": prob["summary"], "after": fixd["summary"]},
        "views": VIEWS, "role_order": ROLE_ORDER,
        "tie_out_ids": [c["id"] for c in ties],
        "fault_ids": [c["id"] for c in checks if c["kind"] == "fault"],
        "checks": checks,
    }
    return model


if __name__ == "__main__":
    model = build()
    (OUT / "view_model.json").write_text(json.dumps(model, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT / "view_model.json", len(model["checks"]), "checks")
