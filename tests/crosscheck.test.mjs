// Logic tests for the Cross-Checker (site/crosscheck/logic.js). No browser needed.
//   node --test tests/crosscheck.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
await import(pathToFileURL(path.join(root, "site", "crosscheck", "logic.js")).href);
const C = globalThis.CrossCheck;
const csv = (version, name) => C.parseCSV(fs.readFileSync(path.join(root, "data", version, "csv", `${name}.csv`), "utf8"));
const sample = (name) => C.parseCSV(fs.readFileSync(path.join(root, "site", "crosscheck", "samples", name), "utf8"));
const check = (rows, kind, expected = {}) => C.run(kind || C.detect(rows[0]), rows[0], rows.slice(1), expected);

test("the CSV reader handles quotes, commas and line breaks inside a cell, Windows line ends, a BOM and blank lines", () => {
  const rows = C.parseCSV('\uFEFFa,b,c\r\n1,"x, y",3\r\n\r\n"line\nbreak","say ""hi""",\r\n');
  assert.deepEqual(rows, [["a", "b", "c"], ["1", "x, y", "3"], ["line\nbreak", 'say "hi"', ""]]);
});

test("the export is recognised from its column names", () => {
  assert.equal(C.detect(csv("fixed", "invoices")[0]), "invoices");
  assert.equal(C.detect(csv("fixed", "work_orders")[0]), "work_orders");
  assert.equal(C.detect(csv("fixed", "service_contracts")[0]), "contracts");
  assert.equal(C.detect(["Invoice ID", "Invoice Date", "Due Date", "Subtotal", "Tax", "Total"]), "invoices", "capitals and spaces are ignored");
  assert.equal(C.detect(["a", "b"]), null);
});

test("work orders: the problem data has exactly the 11 seeded gaps (6 without a technician, 5 without a service item); the fixed data has none", () => {
  const p = check(csv("problem", "work_orders"));
  assert.equal(p.lines.length, 2449);
  assert.equal(p.red, 11);
  assert.equal(p.lines.filter((l) => l.reasons.includes("Completed job has no technician")).length, 6);
  assert.equal(p.lines.filter((l) => l.reasons.includes("Completed job has no service item")).length, 5);
  assert.equal(check(csv("fixed", "work_orders")).red, 0);
});

test("invoices, contracts: every line of the real exports passes", () => {
  for (const v of ["fixed", "problem"]) {
    assert.equal(check(csv(v, "invoices")).red, 0, `${v} invoices`);
    assert.equal(check(csv(v, "service_contracts")).red, 0, `${v} contracts`);
  }
});

test("the totals tie out: balanced when they match, unbalanced when they do not, not checked when left blank", () => {
  const rows = csv("fixed", "invoices");
  const sum = Math.round(rows.slice(1).reduce((a, r) => a + parseFloat(r[rows[0].indexOf("total")]), 0) * 100) / 100;
  const ok = check(rows, "invoices", { lines: "2872", total: String(sum) });
  assert.deepEqual(ok.controls.map((c) => c.ok), [true, true]);
  const bad = check(rows, "invoices", { lines: "2871", total: String(sum + 1) });
  assert.deepEqual(bad.controls.map((c) => c.ok), [false, false]);
  const none = check(rows, "invoices", { lines: "", total: "" });
  assert.deepEqual(none.controls.map((c) => c.ok), [null, null]);
});

test("the invoice sample has exactly the three mistakes added by hand, and its total does not tie out", () => {
  const meta = JSON.parse(fs.readFileSync(path.join(root, "site", "crosscheck", "samples.json"), "utf8")).find((s) => s.id === "invoices");
  const r = check(sample("invoices_sample.csv"), "invoices", meta.expected);
  assert.equal(r.red, 3);
  assert.match(r.lines.find((l) => l.n === 6).reasons[0], /^Tax should be 13 percent of the subtotal/);
  assert.match(r.lines.find((l) => l.n === 13).reasons[0], /^Total should be subtotal plus tax/);
  assert.deepEqual(r.lines.find((l) => l.n === 21).reasons, ["Due date is before the invoice date"]);
  assert.deepEqual(r.controls.map((c) => c.ok), [true, false]);
});

test("the contract sample has exactly two failing lines; the work order sample has the 11 gaps and balances", () => {
  const meta = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(root, "site", "crosscheck", "samples.json"), "utf8")).map((s) => [s.id, s.expected]));
  const c = check(sample("contracts_sample.csv"), "contracts", meta.contracts);
  assert.deepEqual(c.lines.filter((l) => l.reasons.length).map((l) => l.n), [8, 19]);
  const w = check(sample("work_orders_sample.csv"), "work_orders", meta.work_orders);
  assert.equal(w.red, 11);
  assert.deepEqual(w.controls.map((c) => c.ok), [true, true]);
});

test("a repeated id, a missing number and a missing column are each reported plainly", () => {
  const h = ["invoice_id", "invoice_date", "due_date", "subtotal", "tax", "total"];
  const r = check([h, ["I1", "2025-01-01", "2025-01-31", "100", "13", "113"], ["I1", "2025-01-01", "2025-01-31", "100", "13", "113"], ["I2", "2025-01-01", "2025-01-31", "", "13", "113"]], "invoices");
  assert.equal(r.red, 2);
  assert.match(r.lines[1].reasons[0], /^The same invoice_id appears again \(first on line 2\)/);
  assert.equal(r.lines[2].reasons[0], "A subtotal, tax or total is missing or is not a number");
  const e = check([["invoice_id", "total"], ["I1", "1"]], "invoices");
  assert.equal(e.ok, false);
  assert.match(e.error, /missing the columns invoice_date, due_date, subtotal, tax/);
  assert.equal(C.run("nope", h, [], {}).ok, false);
});

test("the red-lines download has the original columns, a reasons column, only the failing lines, and quotes what needs quotes", () => {
  const r = check(csv("problem", "work_orders"));
  const back = C.parseCSV(r.redCSV);
  assert.equal(back.length, 12);
  assert.equal(back[0].at(-1), "reasons");
  assert.equal(back[0].length, csv("problem", "work_orders")[0].length + 1);
  assert.ok(back.slice(1).every((row) => /^Completed job has no /.test(row.at(-1))));
  const tricky = C.toCSV(["a", "b"], [['x,"y"', "line\nbreak"]]);
  assert.deepEqual(C.parseCSV(tricky), [["a", "b"], ['x,"y"', "line\nbreak"]]);
});

test("numbers: dollar signs and thousands commas are read, codes with a leading zero and odd commas are not numbers", () => {
  assert.equal(C.num("$1,234.50"), 1234.5);
  assert.equal(C.num("007"), null);
  assert.equal(C.num("1,5"), null);
  assert.equal(C.num("nan"), null);
  assert.equal(C.num(""), null);
});

// Found in code review.
const WO = ["wo_id", "status", "technician_id", "service_item_id", "opened_date", "completed_date"];

test("a short row is padded and an overlong row is cut to the header, so the download columns line up and nothing says undefined", () => {
  const r = check([WO, ["W1", "completed", "T01"], ["W2", "completed", "T01", "I1", "2025-01-01", "2025-01-02", "extra", "cells"]], "work_orders");
  assert.deepEqual(r.lines[0].row, ["W1", "completed", "T01", "", "", ""]);
  assert.equal(r.lines[1].row.length, 6);
  assert.deepEqual(r.lines[1].reasons, []);
  assert.equal(C.parseCSV(r.redCSV)[1].length, 7);
});

test("ids named like object properties are not repeats, and blank ids are reported as blank, not as repeats", () => {
  const ok = ["W", "completed", "T", "I", "2025-01-01", "2025-01-02"];
  const r = check([WO, ["constructor", ...ok.slice(1)], ["__proto__", ...ok.slice(1)], ["", ...ok.slice(1)], ["", ...ok.slice(1)], ["W9", ...ok.slice(1)], ["W9", ...ok.slice(1)]], "work_orders");
  assert.deepEqual(r.lines.map((l) => l.reasons), [[], [], ["The wo_id is blank"], ["The wo_id is blank"], [], ["The same wo_id appears again (first on line 6)"]]);
});

test("an expected total that is not a number is flagged, never silently skipped", () => {
  const rows = [WO, ["W1", "completed", "T", "I", "2025-01-01", "2025-01-02"]];
  const r = check(rows, "work_orders", { lines: "6103,79", completed: "" });
  assert.deepEqual(r.controls.map((c) => c.ok), [false, null]);
  assert.match(r.controls[0].note, /6103,79.*is not a number/);
});

test("the status is read without regard to capital letters or spaces, in the rule and in the completed-jobs total", () => {
  const r = check([WO, ["W1", " Completed ", "", "I", "2025-01-01", "2025-01-02"]], "work_orders");
  assert.deepEqual(r.lines[0].reasons, ["Completed job has no technician"]);
  assert.equal(r.controls[1].actual, 1);
});

test("dates must be written YYYY-MM-DD: a blank or other format gets its own reason instead of a wrong before-or-after verdict", () => {
  const h = ["invoice_id", "invoice_date", "due_date", "subtotal", "tax", "total"];
  const r = check([h, ["I1", "2025-01-15", "", "100", "13", "113"], ["I2", "2025-01-15", "02/01/2025", "100", "13", "113"], ["I3", "2025-01-15", "2025-02-01", "100", "13", "113"]], "invoices");
  assert.deepEqual(r.lines.map((l) => l.reasons.length), [1, 1, 0]);
  assert.match(r.lines[0].reasons[0], /missing or not written as YYYY-MM-DD/);
  assert.match(r.lines[1].reasons[0], /missing or not written as YYYY-MM-DD/);
});

test("the download keeps a cell that could run as a formula in Excel as text", () => {
  const out = C.parseCSV(C.toCSV(["a"], [["=HYPERLINK(1)"], ["@x"], ["+1+1"], ["-5"], ["-5.50"], ["plain"]]));
  assert.deepEqual(out.map((r) => r[0]), ["a", "'=HYPERLINK(1)", "'@x", "'+1+1", "-5", "-5.50", "plain"]);
});
