// Logic tests for the Equipment Age and Warranty Map (site/equipment/logic.js). No browser needed.
//   node --test tests/equipment.logic.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
await import(pathToFileURL(path.join(root, "site", "equipment", "logic.js")).href);
const E = globalThis.EquipmentMap;
const items = JSON.parse(fs.readFileSync(path.join(root, "site", "equipment", "equipment.json"), "utf8"));
const one = (type, install, asOf = "2025-12-31") => E.build([{ id: "X", customer: "A", city: "B", type, make: "M", model: "1", install_date: install, last_service: "" }], asOf).rows[0];

test("EM-01 adding years keeps the day, and 29 February in a year with none becomes 28 February", () => {
  assert.equal(E.addYears("2015-06-17", 10), "2025-06-17");
  assert.equal(E.addYears("2016-02-29", 5), "2021-02-28");
  assert.equal(E.addYears("2016-02-29", 4), "2020-02-29");
});

test("EM-02 age is whole years from the install date, counted on the anniversary", () => {
  assert.equal(E.ageYears("2020-12-31", "2025-12-31"), 5, "on the fifth anniversary");
  assert.equal(E.ageYears("2021-01-01", "2025-12-31"), 4, "one day short of five");
  assert.equal(E.ageYears("2024-12-15", "2025-12-31"), 1);
  assert.equal(E.ageYears("2005-01-01", "2025-12-31"), 20);
});

test("EM-03 warranty status at its edges: 0 to 90 days left is Ends in 90 days, 91 to 365 is Ends in 12 months, a day past the end is Expired", () => {
  for (const [left, want] of [[-1, "expired"], [0, "d90"], [90, "d90"], [91, "d365"], [365, "d365"], [366, "covered"]]) assert.equal(E.status(left), want, `${left} days`);
  // the same edges through real dates: a 5-year central air unit installed so the warranty ends N days after 2025-12-31
  const install = (n) => E.addYears(new Date(Date.UTC(2025, 11, 31) + n * 86400000).toISOString().slice(0, 10), -5);
  for (const [n, want] of [[-1, "expired"], [0, "d90"], [90, "d90"], [91, "d365"], [365, "d365"], [366, "covered"]]) assert.equal(one("central air", install(n)).status, want, `ends in ${n}`);
});

test("EM-04 age bands: 0 to 4, 5 to 9, 10 to 14 and 15 or more, with the edges in the right band", () => {
  for (const [age, want] of [[0, "0-4"], [4, "0-4"], [5, "5-9"], [9, "5-9"], [10, "10-14"], [14, "10-14"], [15, "15+"], [30, "15+"]]) assert.equal(E.band(age), want, `age ${age}`);
});

test("EM-05 why call: the first reason that applies; a warranty that ended 365 days ago is still a call, 366 is not; 15 years old is a call, 14 is not", () => {
  assert.equal(one("central air", "2020-12-31").call, "Warranty ends in 0 days: offer a check-up before it ends");
  assert.equal(one("central air", "2020-12-30").call, "Warranty ended 1 day ago: offer a service plan");
  assert.equal(one("central air", "2020-12-31").status, "d90");
  assert.match(one("furnace", "2015-12-30").call, /^Warranty ended 1 day ago/, "a furnace is 10 years, so this one lapsed yesterday and is 10 years old");
  const a = one("central air", "2019-12-31");      // ended 2024-12-31: exactly 365 days ago
  assert.equal(a.daysLeft, -365);
  assert.match(a.call, /ended 365 days ago/);
  assert.equal(one("central air", "2019-12-30").call, "", "366 days ago and only 6 years old: no reason");
  assert.equal(one("central air", "2010-12-31").call, "Over 15 years old: offer a replacement quote");
  assert.equal(one("central air", "2011-01-01").call, "", "14 years old and long expired");
  assert.equal(one("furnace", "2025-06-01").call, "");
});

test("EM-06 on the mock data: 296 items, none skipped, and the counts are exactly these", () => {
  const m = E.build(items);
  assert.equal(m.rows.length, 296);
  assert.equal(m.skipped.length, 0);
  assert.deepEqual(m.totals, { expired: 196, d90: 4, d365: 10, covered: 86 });
  assert.deepEqual(m.matrix, { "0-4": { expired: 0, d90: 0, d365: 6, covered: 60 }, "5-9": { expired: 26, d90: 4, d365: 4, covered: 26 }, "10-14": { expired: 81, d90: 0, d365: 0, covered: 0 }, "15+": { expired: 89, d90: 0, d365: 0, covered: 0 } });
  assert.equal(m.toCall, 99);
  assert.equal(m.rows.length, Object.values(m.totals).reduce((a, b) => a + b, 0), "every item is in exactly one status");
});

test("EM-07 items that cannot be placed are skipped with the reason, never counted: a bad date, an unknown kind, an install date after the as-of date", () => {
  const m = E.build([{ id: "A", type: "furnace", install_date: "31/12/2020" }, { id: "B", type: "jacuzzi", install_date: "2020-01-01" }, { id: "C", type: "furnace", install_date: "2026-01-01" }, { id: "D", type: "Furnace", install_date: "2020-01-01" }]);
  assert.deepEqual(m.skipped.map((s) => s.id), ["A", "B", "C"]);
  assert.match(m.skipped[1].reason, /No warranty rule for jacuzzi/);
  assert.equal(m.rows.length, 1, "the type is matched without regard to capitals");
});

test("EM-08 the call list holds only rows with a reason, soonest warranty end first, then older first, then by item", () => {
  const list = E.callList(E.build(items).rows);
  assert.equal(list.length, 99);
  for (let i = 1; i < list.length; i++) assert.ok(list[i - 1].warranty_end <= list[i].warranty_end, `row ${i}`);
  assert.ok(list.every((r) => r.call));
  assert.equal(list[0].warranty_end, E.build(items).rows.filter((r) => r.call).map((r) => r.warranty_end).sort()[0]);
});

test("EM-09 filters combine: warranty, age, equipment and only-call; the list is always in warranty-end order", () => {
  const rows = E.build(items).rows;
  assert.equal(E.filter(rows, { status: "d90" }).length, 4);
  assert.equal(E.filter(rows, { band: "15+" }).length, 89);
  assert.equal(E.filter(rows, { band: "5-9", status: "expired" }).length, 26);
  assert.equal(E.filter(rows, { onlyCall: true }).length, 99);
  assert.equal(E.filter(rows, { type: "furnace" }).length, rows.filter((r) => r.type === "furnace").length);
  assert.equal(E.filter(rows, { status: "covered", band: "15+" }).length, 0);
  assert.equal(E.filter(rows, {}).length, 296);
  const l = E.filter(rows, {});
  for (let i = 1; i < l.length; i++) assert.ok(l[i - 1].warranty_end <= l[i].warranty_end);
});

test("EM-10 the download holds exactly the rows given, with a header and readable status words, and a name that would run as a formula in Excel is written as text", () => {
  const rows = E.filter(E.build(items).rows, { status: "d90" });
  const lines = E.toCSV(rows).trim().split("\n");
  assert.equal(lines.length, 1 + 4);
  assert.equal(lines[0], "Item,Customer,City,Equipment,Make,Model,Installed,Age (years),Warranty ends,Warranty,Last service,Why call");
  assert.ok(lines[1].includes(",Ends in 90 days,"));
  const odd = E.build([{ id: "Z", customer: "=cmd|' /C calc'!A0", city: "Ottawa, ON", type: "furnace", make: "M", model: "1", install_date: "2020-01-01", last_service: "" }]);
  assert.ok(E.toCSV(odd.rows).includes("'=cmd|"));
  assert.ok(E.toCSV(odd.rows).includes('"Ottawa, ON"'));
});

test("EM-11 the same items always give the same map, in any input order", () => {
  const a = JSON.stringify(E.build(items).matrix);
  assert.equal(JSON.stringify(E.build([...items].reverse()).matrix), a);
});

test("EM-12 deliberate break: move one install date and exactly one count moves; put it back and the totals return", () => {
  const edit = (i, d) => items.map((x, n) => (n === i ? { ...x, install_date: d } : x));
  const base = E.build(items).totals;
  const k = items.findIndex((x) => x.type === "furnace" && x.install_date < "2012-01-01");
  assert.equal(E.build(edit(k, "2025-06-01")).totals.covered, base.covered + 1, "a new install is Covered");
  assert.equal(E.build(edit(k, "2025-06-01")).totals.expired, base.expired - 1);
  assert.deepEqual(E.build(edit(k, items[k].install_date)).totals, base);
});
