// Logic tests for the Billing Data Checker (site/billing-check/logic.js). No browser needed.
//   node --test tests/billing.logic.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
await import(pathToFileURL(path.join(root, "site", "billing-check", "logic.js")).href);
const B = globalThis.BillingCheck;
const read = (file) => B.parseCSV(fs.readFileSync(file, "utf8"));
const tablesFrom = (dir) => Object.fromEntries(Object.entries(B.TABLES).map(([k, T]) => { const r = read(path.join(dir, `${T.file}.csv`)); return [k, { header: r[0], body: r.slice(1) }]; }));
const real = (v) => tablesFrom(path.join(root, "data", v, "csv"));
const sample = (id) => tablesFrom(path.join(root, "site", "billing-check", "samples", id));
const counts = (r) => Object.fromEntries(r.rules.map((x) => [x.id, x.findings.length]));
const states = (r) => Object.fromEntries(r.rules.map((x) => [x.id, x.state]));
const T = (header, ...rows) => ({ header, body: rows });
const MT = ["material_id", "wo_id", "part_no", "quantity"];
const WO = ["wo_id", "contract_id", "opened_date", "completed_date", "status"];
const CT = ["contract_id", "start_date", "end_date"];
const LB = ["labour_id", "wo_id", "work_date", "hours", "technician_id"];

test("BC-01 the CSV reader handles quotes, commas and line breaks in a cell, Windows line ends, a BOM and blank lines", () => {
  assert.deepEqual(B.parseCSV('\uFEFFa,b\r\n1,"x, y"\r\n\r\n"l\nb","say ""hi"""\r\n'), [["a", "b"], ["1", "x, y"], ["l\nb", 'say "hi"']]);
});

test("BC-02 each export is recognised from its column names, and an unknown one is not", () => {
  for (const [k, T2] of Object.entries(B.TABLES)) assert.equal(B.detect(read(path.join(root, "data", "fixed", "csv", `${T2.file}.csv`))[0]), k);
  assert.equal(B.detect(["Material ID", "WO ID", "Part No", "Quantity"]), "materials", "capitals and spaces are ignored");
  assert.equal(B.detect(["a", "b"]), null);
});

test("BC-03 on the full mock data, both versions, all four rules pass over 10,735 lines (the checks do not cry wolf)", () => {
  for (const v of ["fixed", "problem"]) {
    const r = B.run(real(v));
    assert.deepEqual(states(r), { codes: "pass", quantity: "pass", dates: "pass", orphans: "pass" }, v);
    assert.equal(r.rowsChecked, 10735, v);
    assert.equal(r.total, 0);
  }
});

test("BC-04 the Mixed Sample has exactly the nine mistakes added by hand, in the right places and with the right words", () => {
  const r = B.run(sample("mixed"));
  assert.deepEqual(counts(r), { codes: 3, quantity: 2, dates: 2, orphans: 2 });
  assert.equal(r.total, 9);
  const f = Object.fromEntries(r.rules.map((x) => [x.id, x.findings.map((y) => `${y.table}|${y.column}|${y.reason}`)]));
  assert.deepEqual(f.codes, ["Job materials|part_no|Holds a space", "Job materials|part_no|Holds the symbol #", "Work orders|wo_id|Holds a non-breaking space"]);
  assert.deepEqual(f.quantity.map((x) => x.split("|").slice(0, 2).join("|")), ["Job materials|quantity", "Job labour|hours"]);
  assert.match(f.dates[0], /^Work orders\|completed_date\|After contract SC\d+ ends on 2025-12-31$/);
  assert.match(f.dates[1], /^Job labour\|work_date\|Before contract SC\d+ starts on 2025-01-01$/);
  assert.deepEqual(f.orphans, ["Job materials|wo_id|No work order WO99999 in the work orders file", "Work orders|contract_id|No contract SC999 in the contracts file"]);
});

test("BC-05 the Clean Sample, the same slice with nothing added, passes every rule", () => {
  const r = B.run(sample("clean"));
  assert.deepEqual(states(r), { codes: "pass", quantity: "pass", dates: "pass", orphans: "pass" });
  assert.equal(r.rowsChecked, 85);
});

test("BC-06 codes: letters, digits and hyphens pass; a space at either end or inside, a symbol, an underscore, an accented letter and a control character fail and are named; an optional code may be blank, a required one may not", () => {
  assert.equal(B.strayWhy("BLT-04"), "");
  assert.equal(B.strayWhy(" BLT-04"), "Holds a space");
  assert.equal(B.strayWhy("BLT 04"), "Holds a space");
  assert.equal(B.strayWhy("BLT_04"), "Holds the symbol _");
  assert.equal(B.strayWhy("CAF\u00c9-1"), "Holds the character \u00c9 (U+00C9)");
  assert.equal(B.strayWhy("A\u0007B"), "Holds a control character");
  assert.equal(B.strayWhy("A# #?"), "Holds the symbol #, a space, the symbol ?");
  const r = B.run({ work_orders: T(WO, ["WO1", "", "2025-02-01", "2025-02-02", "completed"], ["", "", "2025-02-01", "2025-02-02", "completed"]) });
  assert.deepEqual(r.rules[0].findings.map((x) => [x.line, x.column, x.reason]), [[3, "wo_id", "The code is blank"]]);
});

test("BC-07 quantity: zero and decimals pass, a negative number, text and a blank fail; hours are checked the same way", () => {
  const rows = [["M1", "W1", "A-1", "0"], ["M2", "W1", "A-1", "2.5"], ["M3", "W1", "A-1", "-0.5"], ["M4", "W1", "A-1", "two"], ["M5", "W1", "A-1", ""]];
  const r = B.run({ materials: T(MT, ...rows), labour: T(LB, ["L1", "W1", "2025-02-01", "-1", "T01"], ["L2", "W1", "2025-02-01", "8", ""]) });
  assert.deepEqual(r.rules[1].findings.map((x) => [x.table, x.line, x.reason]), [["Job materials", 4, "Negative: -0.5"], ["Job materials", 5, "Not a number"], ["Job materials", 6, "Not a number"], ["Job labour", 2, "Negative: -1"]]);
});

test("BC-08 dates: work completed on the first or last day of the contract is inside; the day before and the day after are outside; a job opened before the contract but finished inside is fine; jobs not completed or with no contract are ignored", () => {
  const ct = T(CT, ["SC1", "2025-01-01", "2025-12-31"]);
  const wo = T(WO,
    ["A", "SC1", "2024-12-30", "2025-01-01", "completed"], // opened early, finished on day 1: fine
    ["B", "SC1", "2025-12-30", "2025-12-31", "completed"], // last day: fine
    ["C", "SC1", "2024-12-30", "2024-12-31", "completed"], // day before: outside
    ["D", "SC1", "2025-12-31", "2026-01-01", "completed"], // day after: outside
    ["E", "SC1", "2025-06-01", "2026-03-03", "scheduled"], // not completed: ignored
    ["F", "", "2025-06-01", "2030-01-01", "completed"],    // no contract: ignored
    ["G", "SC1", "2025-06-01", "01/02/2025", "completed"]); // not a date
  const r = B.run({ work_orders: wo, contracts: ct });
  assert.deepEqual(r.rules[2].findings.map((x) => [x.line, x.reason]), [[4, "Before contract SC1 starts on 2025-01-01"], [5, "After contract SC1 ends on 2025-12-31"], [8, "The date is not written as YYYY-MM-DD"]]);
});

test("BC-09 dates: a labour line is checked against the contract of its work order", () => {
  const r = B.run({ labour: T(LB, ["L1", "A", "2024-06-01", "1", "T"], ["L2", "A", "2025-06-01", "1", "T"], ["L3", "NOCONTRACT", "2020-01-01", "1", "T"]), work_orders: T(WO, ["A", "SC1", "2025-01-02", "2025-06-01", "completed"], ["NOCONTRACT", "", "2025-01-02", "2025-06-01", "completed"]), contracts: T(CT, ["SC1", "2025-01-01", "2025-12-31"]) });
  assert.deepEqual(r.rules[2].findings.map((x) => [x.table, x.line]), [["Job labour", 2]]);
});

test("BC-10 orphans: a line whose work order is missing, a work order whose contract is missing; ids are compared after the spaces are trimmed, and a blank contract is not an orphan", () => {
  const r = B.run({ materials: T(MT, ["M1", "W1", "A-1", "1"], ["M2", "W1 ", "A-1", "1"], ["M3", "W9", "A-1", "1"]), work_orders: T(WO, ["W1", "SC1", "2025-02-01", "2025-02-02", "completed"], ["W2", "", "2025-02-01", "2025-02-02", "completed"], ["W3", "SC7", "2025-02-01", "2025-02-02", "completed"]), contracts: T(CT, ["SC1", "2025-01-01", "2025-12-31"]) });
  assert.deepEqual(r.rules[3].findings.map((x) => [x.table, x.line, x.value]), [["Job materials", 4, "W9"], ["Work orders", 4, "SC7"]]);
  assert.equal(r.rules[0].findings.length, 1, "the trailing space is a code finding, not a second orphan");
});

test("BC-11 a rule that has nothing to compare is Not Applicable with its reason, never a pass", () => {
  const only = B.run({ materials: T(MT, ["M1", "W1", "A-1", "1"]) });
  assert.deepEqual(states(only), { codes: "pass", quantity: "pass", dates: "na", orphans: "na" });
  assert.match(only.rules[2].why, /work orders and the contracts/);
  const two = B.run({ work_orders: T(WO, ["W1", "SC1", "2025-02-01", "2025-02-02", "completed"]), contracts: T(CT, ["SC1", "2025-01-01", "2025-12-31"]) });
  assert.deepEqual(states(two), { codes: "pass", quantity: "na", dates: "pass", orphans: "pass" });
  assert.deepEqual(states(B.run({})), { codes: "na", quantity: "na", dates: "na", orphans: "na" });
});

test("BC-12 deliberate breaks on the real data: damage one value in each rule's territory and the count moves by exactly one, then put it back", () => {
  const base = real("problem");
  const withEdit = (table, col, line, value) => {
    const t = structuredClone(base);
    const ix = t[table].header.indexOf(col);
    t[table].body[line][ix] = value;
    return B.run(t);
  };
  assert.equal(B.run(base).total, 0);
  assert.deepEqual(counts(withEdit("materials", "part_no", 10, "BLT-04 ")), { codes: 1, quantity: 0, dates: 0, orphans: 0 });
  assert.deepEqual(counts(withEdit("materials", "quantity", 10, "-1")), { codes: 0, quantity: 1, dates: 0, orphans: 0 });
  assert.deepEqual(counts(withEdit("labour", "hours", 10, "-3")), { codes: 0, quantity: 1, dates: 0, orphans: 0 });
  assert.deepEqual(counts(withEdit("materials", "wo_id", 10, "WO99999")), { codes: 0, quantity: 0, dates: 0, orphans: 1 });
  const completed = base.work_orders.body.findIndex((r) => r[base.work_orders.header.indexOf("contract_id")] && r[base.work_orders.header.indexOf("status")] === "completed");
  assert.deepEqual(counts(withEdit("work_orders", "completed_date", completed, "2026-02-01")), { codes: 0, quantity: 0, dates: 1, orphans: 0 });
  assert.equal(B.run(base).total, 0, "the data is back as it was");
});

test("BC-13 the findings file lists every finding with its rule, and a value that would run as a formula in Excel is written as text", () => {
  const r = B.run({ materials: T(MT, ["M1", "W1", "=SUM(1)", "1"]) });
  const lines = r.csv.trim().split("\n");
  assert.equal(lines[0], "rule,file,line,column,value,reason");
  assert.equal(lines[1], `codes,Job materials,2,part_no,'=SUM(1),"Holds the symbol =, the symbol (, the symbol )"`);
  assert.equal(B.run(sample("clean")).csv, "rule,file,line,column,value,reason\n");
});

test("BC-14 a value that starts with a tab or a carriage return, or a sign that is not a plain number, is written as text in the findings file", () => {
  for (const [v, want] of [["\t=1", "'\t=1"], ["+1+cmd", "'+1+cmd"], ["@x", "'@x"]]) {
    const r = B.run({ materials: T(MT, ["M1", "W1", v, "1"]) });
    assert.ok(r.csv.includes(`,${want},`), JSON.stringify(v));
  }
});
