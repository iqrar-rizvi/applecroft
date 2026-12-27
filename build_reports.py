#!/usr/bin/env python3
"""Builds the Excel workbook and the print report from the page's data model.

    python build_reports.py

Writes, into output/:
  applecroft_results.xlsx   Summary, Checks, Totals and Faults sheets (needs openpyxl)
  applecroft_report.html    the print layout of the same results
  applecroft_report.pdf     the PDF, when Node and Playwright are available (see tools/make_pdf.mjs)

Everything comes from output/view_model.json, the same file the page reads, so the page, the
workbook and the PDF cannot disagree. Run check.py and view_model.py first (the README shows how).
"""
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
STATUS_WORD = {"failed": "Failed", "passed": "Passed", "tied": "Balanced", "untied": "Unbalanced"}
UNIT_FORMAT = {"currency": '"$"#,##0.00', "percent": '0.0"%"', "hours": '#,##0.00" hours"', "count": "0", "differences": "0", "checks": "0"}


def load_model(path=None):
    return json.loads(Path(path or OUT / "view_model.json").read_text(encoding="utf-8"))


def rows_of(model):
    """The ten real checks (not the roll-up card), faults first, as flat dictionaries."""
    out = []
    for c in model["checks"]:
        if c["kind"] == "tie_out_group":
            continue
        en = c["enablement"]
        out.append({
            "kind": "Fault" if c["kind"] == "fault" else "Total",
            "title": c["title"], "check": c["check_name"], "unit": c["unit"],
            "b_status": STATUS_WORD[c["before"]["status"]], "a_status": STATUS_WORD[c["after"]["status"]],
            "b_count": c["before"]["count"], "a_count": c["after"]["count"],
            "b_value": c["before"]["value"], "a_value": c["after"]["value"],
            "change": c["delta"]["summary"], "reason": c["delta"]["reason"],
            "b_detail": c["before"]["summary"], "a_detail": c["after"]["summary"],
            "cause": en.get("cause_illustrative") or "", "fix": en.get("fix_illustrative") or "",
            "sop": en.get("sop_title") or "No SOP needed",
            "no": c.get("problem_no"),
        })
    return out


def write_xlsx(model, path):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    rows = rows_of(model)
    wb = Workbook()
    head_fill, head_font = PatternFill("solid", fgColor="2B2F36"), Font(bold=True, color="FFFFFF")
    bad = PatternFill("solid", bgColor="F8D7D3", fgColor="F8D7D3")
    good = PatternFill("solid", bgColor="D6EEDC", fgColor="D6EEDC")

    def sheet_header(ws, headers, widths):
        ws.append(headers)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
            ws.cell(1, i).fill, ws.cell(1, i).font = head_fill, head_font
            ws.cell(1, i).alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"

    def colour_status(ws, col, last):
        rng = f"{col}2:{col}{last}"
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Failed"'], fill=bad))
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Unbalanced"'], fill=bad))
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Passed"'], fill=good))
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Balanced"'], fill=good))

    # Summary
    ws = wb.active
    ws.title = "Summary"
    s = model["summary"]
    ws["A1"] = model["company"]
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"], ws["B2"] = "Period", model["period"]
    ws["A3"], ws["B3"] = "Data", "Generated sample records. Root causes are illustrative."
    for col, text in (("B", "Raw records"), ("C", "After cleanup")):
        ws[f"{col}5"], ws[f"{col}5"].font = text, head_font
        ws[f"{col}5"].fill = head_fill
    ws["A5"], ws["A5"].font, ws["A5"].fill = "Checks", head_font, head_fill
    # live formulas that count the Checks sheet, so the numbers can be traced
    n = len(rows) + 1
    ws["A6"], ws["B6"], ws["C6"] = "Total", f"=COUNTA(Checks!C2:C{n})", f"=COUNTA(Checks!C2:C{n})"
    ws["A7"], ws["B7"], ws["C7"] = "Passed or balanced", f'=COUNTIF(Checks!F2:F{n},"Passed")+COUNTIF(Checks!F2:F{n},"Balanced")', f'=COUNTIF(Checks!J2:J{n},"Passed")+COUNTIF(Checks!J2:J{n},"Balanced")'
    ws["A8"], ws["B8"], ws["C8"] = "Failed or unbalanced", f'=COUNTIF(Checks!F2:F{n},"Failed")+COUNTIF(Checks!F2:F{n},"Unbalanced")', f'=COUNTIF(Checks!J2:J{n},"Failed")+COUNTIF(Checks!J2:J{n},"Unbalanced")'
    ws["A10"] = "Each Checks row can be re-run with: python check.py <database>"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 24, 46, 18

    # Checks
    ws = wb.create_sheet("Checks")
    sheet_header(ws, ["Type", "Fault no.", "Check", "What it looks at", "Unit", "Raw records: status", "Raw records: found", "Raw records: value",
                      "", "After cleanup: status", "After cleanup: found", "After cleanup: value", "Change", "What changed", "Raw records: detail"],
                 [8, 9, 38, 22, 11, 14, 10, 16, 2, 14, 10, 16, 14, 14, 60])
    for r in rows:
        ws.append([r["kind"], r["no"], r["check"], r["title"], r["unit"], r["b_status"], r["b_count"], r["b_value"], None,
                   r["a_status"], r["a_count"], r["a_value"], None, r["change"], r["b_detail"]])
        i = ws.max_row
        ws.cell(i, 13).value = f"=L{i}-H{i}"
        for col in (8, 12, 13):
            ws.cell(i, col).number_format = UNIT_FORMAT.get(r["unit"], "General")
        ws.cell(i, 15).alignment = Alignment(wrap_text=True, vertical="top")
    colour_status(ws, "F", ws.max_row)
    colour_status(ws, "J", ws.max_row)
    ws.auto_filter.ref = f"A1:O{ws.max_row}"

    # Totals
    ws = wb.create_sheet("Totals")
    sheet_header(ws, ["Total", "Raw records", "After cleanup", "Change", "Status (raw)", "Status (after)", "Why it moved"], [28, 18, 18, 18, 16, 16, 60])
    for r in rows:
        if r["kind"] != "Total":
            continue
        ws.append([r["title"], r["b_value"], r["a_value"], None, r["b_status"], r["a_status"], r["reason"]])
        i = ws.max_row
        ws.cell(i, 4).value = f"=C{i}-B{i}"
        for col in (2, 3, 4):
            ws.cell(i, col).number_format = UNIT_FORMAT.get(r["unit"], "General")
    colour_status(ws, "E", ws.max_row)
    colour_status(ws, "F", ws.max_row)

    # Faults
    ws = wb.create_sheet("Faults")
    sheet_header(ws, ["No.", "Fault", "Check", "Raw records found", "After cleanup found", "Illustrative cause", "Illustrative fix", "SOP note"], [6, 22, 38, 12, 12, 52, 52, 36])
    for r in sorted((x for x in rows if x["kind"] == "Fault"), key=lambda x: x["no"]):
        ws.append([r["no"], r["title"], r["check"], r["b_count"], r["a_count"], r["cause"], r["fix"], r["sop"]])
        for col in (6, 7):
            ws.cell(ws.max_row, col).alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)


def money_or(unit, v):
    return {"currency": f"${v:,.2f}", "percent": f"{v:.1f}%", "hours": f"{v:,.2f} hours", "differences": f"{int(v)} differences"}.get(unit, f"{v:g}")


def report_html(model):
    rows = rows_of(model)
    s = model["summary"]
    e = html.escape

    def pill(word):
        cls = "ok" if word in ("Passed", "Balanced") else "no"
        return f'<span class="pill {cls}">{"✓" if cls == "ok" else "✕"} {word}</span>'

    table = "".join(
        f"<tr><td>{e(r['title'])}<br><small>{e(r['check'])}</small></td><td>{pill(r['b_status'])}</td><td class=n>{e(money_or(r['unit'], r['b_value']))}</td>"
        f"<td>{pill(r['a_status'])}</td><td class=n>{e(money_or(r['unit'], r['a_value']))}</td><td>{e(r['change'])}</td></tr>"
        for r in rows)
    faults = "".join(
        f"<section class=fault><h3>Fault {r['no']}: {e(r['title'])}</h3><p><b>Found:</b> {e(r['b_detail'])}</p>"
        f"<p><b>Illustrative cause:</b> {e(r['cause'])}</p><p><b>Fix:</b> {e(r['fix'])}</p><p><b>SOP:</b> {e(r['sop'])}</p>"
        f"<p><b>Check it yourself:</b> <code>python check.py &lt;database&gt;</code></p></section>"
        for r in sorted((x for x in rows if x["kind"] == "Fault"), key=lambda x: x["no"]))
    font = "../site/fonts/roboto.woff2"  # relative to output/, so the report has no machine paths in it
    return f"""<!DOCTYPE html>
<html lang="en-CA"><head><meta charset="utf-8"><title>{e(model['company'])}: results</title>
<style>
@font-face{{font-family:Roboto;font-weight:100 900;src:url({font}) format("woff2")}}
@page{{size:Letter;margin:16mm 14mm}}
body{{font:10.5pt/1.5 Roboto,Arial,sans-serif;color:#14161a;margin:0}}
h1{{font-size:20pt;margin:0 0 2pt}}h2{{font-size:13pt;margin:16pt 0 6pt}}h3{{font-size:11pt;margin:0 0 4pt}}
.sub{{color:#444b56;margin:0 0 10pt}}
.strip{{border:1px solid #a3200f;background:#f8e6e3;border-radius:6pt;padding:6pt 10pt;margin:8pt 0}}
.strip.good{{border-color:#14663a;background:#e3f2e8}}
table{{border-collapse:collapse;width:100%;font-size:9pt}}th,td{{border-bottom:1px solid #d3cfc8;padding:4pt 6pt;text-align:left;vertical-align:top}}
th{{background:#2b2f36;color:#fff}}td.n{{text-align:right;white-space:nowrap}}small{{color:#565d68}}
tr{{break-inside:avoid}}
.pill{{display:inline-block;border-radius:10pt;padding:0 6pt;font-size:8.5pt;font-weight:500;white-space:nowrap;border:1px solid}}
.pill.ok{{color:#14663a;border-color:#14663a;background:#e3f2e8}}.pill.no{{color:#a3200f;border-color:#a3200f;background:#f8e6e3}}
.fault{{break-inside:avoid;border:1px solid #d3cfc8;border-radius:6pt;padding:8pt 10pt;margin:0 0 8pt}}.fault p{{margin:0 0 3pt}}
code{{font-family:Consolas,monospace;background:#f4f2ee;border-radius:3pt;padding:0 3pt}}
.limits li{{margin:0 0 3pt}}footer{{margin-top:14pt;color:#565d68;font-size:8.5pt}}
</style></head><body>
<h1>{e(model['company'])}</h1>
<p class="sub">{e(model['period'])} · generated sample records · root causes are illustrative</p>
<div class="strip"><b>Raw records:</b> {s['before']['failed']} of {s['before']['checks']} checks failed, {s['before']['passed']} passed. &nbsp; <b>After cleanup:</b> all {s['after']['checks']} checks pass.</div>
<h2>The ten checks, before and after</h2>
<table><tr><th>Check</th><th>Raw records</th><th></th><th>After cleanup</th><th></th><th>Change</th></tr>{table}</table>
<h2>The five seeded faults</h2>{faults}
<h2>How to read this</h2>
<ul class="limits"><li><b>Fault checks</b> count the records that break a rule. A count above zero is Failed.</li>
<li><b>Totals</b> compare a report total with the same total from the database. A match is Balanced.</li>
<li><b>Limits:</b> one fictional company and one year, faults seeded on purpose, so this shows the method, not a hit rate on unknown problems. After cleanup the records are corrected, not deleted, which is why totals move.</li></ul>
<footer>Every number comes from a check you can run: python check.py &lt;database&gt;.</footer>
</body></html>
"""


def main():
    model = load_model()
    OUT.mkdir(exist_ok=True)
    write_xlsx(model, OUT / "applecroft_results.xlsx")
    print("wrote", OUT / "applecroft_results.xlsx")
    (OUT / "applecroft_report.html").write_text(report_html(model), encoding="utf-8")
    print("wrote", OUT / "applecroft_report.html")
    node = shutil.which("node")
    env = dict(os.environ)
    if node:
        done = subprocess.run([node, str(ROOT / "tools" / "make_pdf.mjs"), str(OUT / "applecroft_report.html"), str(OUT / "applecroft_report.pdf")],
                              cwd=ROOT, env=env, capture_output=True, text=True)
        print(done.stdout.strip() or done.stderr.strip().splitlines()[-1:] or "pdf step finished")
    else:
        print("Node not found: open output/applecroft_report.html in a browser and print it to PDF.")


if __name__ == "__main__":
    main()
