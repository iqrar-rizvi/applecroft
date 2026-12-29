// Logic tests for the Print-Form Previewer (site/printform/logic.js). No browser needed.
//   node --test tests/printform.logic.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
await import(pathToFileURL(path.join(root, "site", "printform", "logic.js")).href);
const P = globalThis.PrintForm;
const lib = JSON.parse(fs.readFileSync(path.join(root, "site", "printform", "samples.json"), "utf8"));
const run = (t, d) => P.run(t, typeof d === "string" ? d : JSON.stringify(d));
const failing = (r) => r.rules.filter((x) => x.status === "fail").map((x) => x.id);
const sample = (id) => { const s = lib.samples.find((x) => x.id === id); return run(s.template_text || lib.templates[s.template].text, s.data); };

test("the clean work order passes every rule and prints on one page", () => {
  const r = sample("work_order_clean");
  assert.deepEqual(failing(r), []);
  assert.equal(r.pages.length, 1);
  assert.equal(r.rules.find((x) => x.id === "totals").status, "na");
  assert.ok(r.pages[0].join("\n").includes("Drive belt"));
});

test("each seeded sample fails exactly the rules named, no more", () => {
  assert.deepEqual(failing(sample("invoice_seeded")), ["missing", "cut", "date", "totals", "unused"]);
  assert.deepEqual(failing(sample("letter_seeded")), ["missing", "date", "money", "unused"]);
  assert.deepEqual(failing(sample("work_order_long")), ["pages"]);
});

test("the invoice mistakes are described with the line and the value", () => {
  const r = sample("invoice_seeded");
  const by = Object.fromEntries(r.rules.map((x) => [x.id, x.detail.join(" ")]));
  assert.match(by.missing, /po_number/);
  assert.match(by.cut, /customer is 54 characters but the field holds 24/);
  assert.match(by.date, /due_date is "02\/02\/2025"/);
  assert.match(by.totals, /total says 887\.80 but subtotal plus tax is 882\.80/);
  assert.match(by.unused, /internal_note/);
});

test("a long value is printed cut off with an ellipsis, a short one is padded, and the right-aligned one ends at the edge", () => {
  const r = run("[{{a:5}}][{{b:5}}][{{c:>5}}]", { a: "abcdefgh", b: "ab", c: "12" });
  assert.equal(r.pages[0][0], "[abcd\u2026][ab   ][   12]");
  assert.deepEqual(failing(r), ["cut"]);
  assert.deepEqual(failing(run("{{a:5}}", { a: "abcde" })), []); // exactly the width fits
  assert.deepEqual(failing(run("{{a:5}}", { a: "abcdef" })), ["cut"]); // one over does not
});

test("a form that is exactly one page long passes and one line more needs a second page", () => {
  const rows = (n) => ({ items: Array.from({ length: n }, () => ({ d: "x" })) });
  const t = "{{#items}}\n{{d}}\n{{/items}}";
  assert.deepEqual(failing(run(t, rows(P.LINES_PER_PAGE))), []);
  const over = run(t, rows(P.LINES_PER_PAGE + 1));
  assert.deepEqual(failing(over), ["pages"]);
  assert.equal(over.pages.length, 2);
  assert.equal(over.pages[1].length, 1);
});

test("a page holds 40 lines, written here by hand, and the long sample is 52 lines on two pages", () => {
  assert.equal(P.LINES_PER_PAGE, 40);
  const r = sample("work_order_long");
  assert.equal(r.lineCount, 52);
  assert.deepEqual(r.pages.map((p) => p.length), [40, 12]);
});

test("a required field that is empty or only spaces fails, a filled one passes", () => {
  assert.deepEqual(failing(run("{{n!}}", { n: "" })), ["required"]);
  assert.deepEqual(failing(run("{{n!}}", { n: "   " })), ["required"]);
  assert.deepEqual(failing(run("{{n!}}", { n: "Ada" })), []);
  assert.deepEqual(failing(run("{{n}}", { n: "" })), []); // not required
});

test("dates: only a real yyyy-mm-dd passes, whatever the field is called when it ends in _date", () => {
  assert.deepEqual(failing(run("{{when|date}}", { when: "2025-02-28" })), []);
  for (const bad of ["2025-02-30", "02/03/2025", "2025-2-3", "March 1"]) assert.deepEqual(failing(run("{{when|date}}", { when: bad })), ["date"], bad);
  assert.deepEqual(failing(run("{{due_date}}", { due_date: "tomorrow" })), ["date"]);
  assert.ok(P.isDate("2024-02-29") && !P.isDate("2025-02-29"));
});

test("money: numbers and numeric text print with two decimals, words fail", () => {
  assert.equal(run("{{p|money}}", { p: 5 }).pages[0][0], "5.00");
  assert.equal(run("{{p|money}}", { p: "480" }).pages[0][0], "480.00");
  assert.deepEqual(failing(run("{{p|money}}", { p: "five" })), ["money"]);
  assert.deepEqual(failing(run("{{p|money}}", { p: "" })), []);
});

test("totals: lines, 13 percent tax and total are each checked, and a form without them is not applicable", () => {
  const ok = { items: [{ qty: 2, price: 10 }, { qty: 1, price: 5.5 }], subtotal: 25.5, tax: 3.32, total: 28.82 };
  const t = "{{#items}}\n{{qty}}\n{{/items}}\n{{subtotal}}{{tax}}{{total}}";
  assert.deepEqual(failing(run(t, ok)), []);
  assert.deepEqual(failing(run(t, { ...ok, subtotal: 25 })), ["totals"]);
  assert.deepEqual(failing(run(t, { ...ok, tax: 4 })), ["totals"]);
  assert.deepEqual(failing(run(t, { ...ok, total: 30 })), ["totals"]);
  assert.equal(run("{{a}}", { a: 1 }).rules.find((x) => x.id === "totals").status, "na");
});

test("template mistakes are named by line and stop the preview, and the other rules say they were not checked", () => {
  for (const [text, want] of [["{{a", /Line 1: a \{\{ or \}\} has no partner/], ["{{a|shout}}", /unknown filter "shout"/], ["{{#items}}\n{{x}}", /never closed/],
    ["{{/items}}", /closes a block that was not opened/], ["{{#a}}\n{{#b}}\n{{/b}}\n{{/a}}", /cannot be nested/], ["x {{#items}}", /must be alone on its line/], ["{{ 1bad }}", /cannot read the placeholder/]]) {
    const r = run(text, { items: [], a: [], b: [] });
    assert.equal(r.ok, false, text);
    assert.match(r.rules[0].detail.join(" "), want, text);
    assert.equal(r.rules[1].status, "na");
    assert.deepEqual(r.pages, []);
  }
});

test("the data must be one JSON object", () => {
  for (const bad of ["{", "[1,2]", "42", "null"]) { const r = run("{{a}}", bad); assert.equal(r.ok, false, bad); assert.equal(r.rules[0].status, "fail"); }
});

test("a list that is missing or is not a list is reported, and an empty list prints no rows", () => {
  assert.deepEqual(failing(run("{{#items}}\n{{d}}\n{{/items}}", { other: 1 })).slice(0, 1), ["missing"]);
  assert.deepEqual(failing(run("{{#items}}\n{{d}}\n{{/items}}", { items: "text" })).slice(0, 1), ["missing"]);
  const r = run("top\n{{#items}}\n{{d}}\n{{/items}}\nbottom", { items: [] });
  assert.deepEqual(r.pages[0], ["top", "bottom"]);
  assert.deepEqual(failing(r), []);
});

test("the sample data is the database: the invoice lines add up to the invoice in the fixed data, and nothing says planted", () => {
  const [head, ...rows] = fs.readFileSync(path.join(root, "data", "fixed", "csv", "invoices.csv"), "utf8").trim().split("\n").map((l) => l.split(","));
  const row = rows.find((r) => r[head.indexOf("invoice_id")] === "INV00064");
  const inv = { subtotal: Number(row[head.indexOf("subtotal")]), total: Number(row[head.indexOf("total")]) };
  const good = lib.samples.find((s) => s.id === "work_order_clean").data;
  const sum = Math.round(good.items.reduce((a, r) => a + r.qty * r.price, 0) * 100) / 100;
  assert.equal(sum, inv.subtotal);
  const bad = lib.samples.find((s) => s.id === "invoice_seeded").data;
  assert.equal(bad.subtotal, inv.subtotal);
  assert.equal(bad.total, Math.round((inv.total + 5) * 100) / 100);
  assert.ok(!JSON.stringify(lib).toLowerCase().includes("planted"));
});

test("the checklist text names every rule with Pass, Fail or Not Applicable and ends with a count", () => {
  const text = P.toText(sample("invoice_seeded"));
  assert.match(text, /^Print Form Check/);
  assert.equal((text.match(/^(Pass|Fail|Not Applicable)  /gm) || []).length, 9);
  assert.match(text, /5 of 9 rules failed\.\n$/);
});
