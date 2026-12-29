// Page tests for the Contract Renewal Tracker (site/renewals/index.html), in a real browser.
//   node --test tests/renewals.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { startServer, site } from "./serve_helper.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const data = (v) => JSON.parse(fs.readFileSync(path.join(site, "..", "output", `renewals_${v}.json`), "utf8"));

let server, base, browser;
before(async () => { ({ server, base } = await startServer()); browser = await chromium.launch(); });
after(async () => { await browser.close(); server.close(); });

async function open(url, w = 1280) {
  const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base + url);
  return { page, ctx, errors };
}
const shown = (page, v) => page.locator(`#panel-${v} tbody tr[data-status]:not([hidden])`).count();

test("the fixed panel lists all 55 contracts, balanced, with the money at risk and no billing flag", async () => {
  const { page, ctx, errors } = await open("renewals/");
  const t = data("fixed");
  assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Renewals");
  assert.equal(await page.locator("h1").count(), 1);
  assert.equal(await shown(page, "fixed"), 55);
  assert.equal(await page.locator("#count-fixed").innerText(), "Showing 55 of 55 contracts.");
  assert.ok((await page.locator("#panel-fixed .rn-figs").innerText()).includes("$29,378.40"));
  assert.equal(await page.locator("#panel-fixed .st.bad").count(), 0);
  assert.equal(await page.locator("#panel-fixed .st.ok").count(), t.tie_outs.length);
  for (const s of await page.locator("#panel-fixed .st").all()) assert.match(await s.innerText(), /Balanced|Unbalanced/);
  assert.ok(!(await page.locator("#panel-fixed").innerText()).includes("Billing date differs"));
  assert.ok(!(await page.locator("#panel-problem").isVisible()));
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("the problem panel shows one unbalanced tie-out and flags the four seeded billing dates", async () => {
  const { page, ctx } = await open("renewals/#problem");
  assert.ok(await page.locator("#panel-problem").isVisible());
  assert.equal(await page.locator("#panel-problem .st.bad").count(), 1);
  assert.match(await page.locator("#panel-problem .st.bad").innerText(), /Unbalanced/);
  const flagged = page.locator("#panel-problem td.flag", { hasText: "Billing date differs from renewal date" });
  assert.equal(await flagged.count(), 4);
  const text = await page.locator("#panel-problem").innerText();
  for (const id of ["SC003", "SC010", "SC019", "SC030"]) assert.ok(text.includes(id), id);
  assert.ok(!text.toLowerCase().includes("planted"));
  await ctx.close();
});

test("the status filter and the flagged-only box narrow the rows and say how many are shown", async () => {
  const { page, ctx } = await open("renewals/");
  const t = data("fixed");
  await page.selectOption("#st-fixed", "declined");
  assert.equal(await shown(page, "fixed"), t.counts.declined);
  assert.equal(await page.locator("#count-fixed").innerText(), `Showing ${t.counts.declined} of 55 contracts.`);
  for (const r of await page.locator("#panel-fixed tbody tr[data-status]:not([hidden]) td:nth-child(8)").all()) assert.equal(await r.innerText(), "Declined");
  await page.selectOption("#st-fixed", "all");
  await page.check("#only-fixed");
  assert.equal(await shown(page, "fixed"), t.flagged);
  await page.selectOption("#st-fixed", "renewed");
  assert.equal(await shown(page, "fixed"), 0);
  assert.equal(await page.locator("#count-fixed").innerText(), "Showing 0 of 55 contracts.");
  await ctx.close();
});

test("the rows are in decision-date order, every flag says so in words, and the CSV links match the rows", async () => {
  const { page, ctx } = await open("renewals/#problem");
  const dates = await page.locator("#panel-problem tbody tr[data-status] td:nth-child(5)").allInnerTexts();
  assert.deepEqual(dates, [...dates].sort());
  const flagCells = await page.locator("#panel-problem tbody tr[data-status]").evaluateAll((trs) => trs.map((tr) => [tr.dataset.flag, tr.querySelector("td.flag").innerText]));
  for (const [f, text] of flagCells) assert.equal(f === "1", text.length > 0);
  assert.equal(await page.locator("a[download]").count(), 2);
  const csv = fs.readFileSync(path.join(site, "renewals", "renewals_problem.csv"), "utf8").trim().split("\n");
  assert.equal(csv.length, 56);
  await ctx.close();
});

test("switching data, the address and the filter work together; narrow screens do not scroll sideways; About closes with Escape", async () => {
  const { page, ctx } = await open("renewals/");
  await page.click("#b-problem");
  assert.equal(new URL(page.url()).hash, "#problem");
  await page.selectOption("#st-problem", "renewed");
  assert.ok((await shown(page, "problem")) > 0);
  await page.evaluate(() => { location.hash = "#fixed"; });
  await page.waitForFunction(() => !document.querySelector("#panel-fixed").hidden);
  assert.equal(await shown(page, "fixed"), 55);
  await ctx.close();
  for (const w of [390, 1280]) {
    const m = await open("renewals/", w);
    for (const id of ["#b-fixed", "#b-problem", "#st-fixed"]) assert.ok((await m.page.locator(id).boundingBox()).height >= 44, id);
    assert.equal(await m.page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    await m.page.click("#aboutBtn");
    assert.ok(await m.page.locator("#drawer").isVisible());
    await m.page.keyboard.press("Escape");
    assert.ok(!(await m.page.locator("#drawer").isVisible()));
    await m.ctx.close();
  }
});
