// Page tests for the Billing Data Checker (site/billing-check/index.html), in a real browser.
//   node --test tests/billing.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { startServer, site } from "./serve_helper.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const AxeBuilder = require("@axe-core/playwright").default;
let server, base, browser;
before(async () => { ({ server, base } = await startServer()); browser = await chromium.launch(); });
after(async () => { await browser.close(); server.close(); });

async function open(w = 1280) {
  const ctx = await browser.newContext({ viewport: { width: w, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [], sent = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (q) => { const u = new URL(q.url()); if (u.origin !== new URL(base).origin) sent.push(q.url()); if (q.method() !== "GET") sent.push(q.method() + q.url()); });
  await page.goto(base + "billing-check/");
  return { page, ctx, errors, sent };
}
const rules = (page) => page.locator("details.rule").evaluateAll((ds) => ds.map((d) => [d.dataset.rule, d.dataset.state, d.querySelectorAll("tbody tr").length]));
const sample = (name) => path.join(site, "billing-check", "samples", "mixed", name);

test("the page opens waiting for files, with the page button marked and one h1", async () => {
  const { page, ctx, errors } = await open();
  assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Billing Check");
  assert.equal(await page.locator("h1").innerText(), "Billing Data Checker");
  assert.equal(await page.locator("h1").count(), 1);
  assert.match(await page.locator("#out").innerText(), /Load a sample, or choose your own files/);
  assert.equal(await page.locator("#dl").isDisabled(), true);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("the Mixed Sample shows four Fail rules with 3, 2, 2 and 2 findings, each finding naming its file, line, column, value and reason", async () => {
  const { page, ctx } = await open();
  await page.click("#sample");
  await page.waitForSelector("#summary");
  assert.equal(await page.locator("#summary").innerText(), "9 findings in 85 lines.");
  assert.deepEqual(await rules(page), [["codes", "fail", 3], ["quantity", "fail", 2], ["dates", "fail", 2], ["orphans", "fail", 2]]);
  assert.match(await page.locator("#loaded").innerText(), /Job materials \(37 lines\), Job labour \(18 lines\), Work orders \(18 lines\), Service contracts \(12 lines\)/);
  const first = await page.locator("details[data-rule=codes] tbody tr").first().innerText();
  assert.match(first, /Job materials\s+4\s+part_no\s+DUC-TP\u2423\s+Holds a space/, "a space is shown as a visible mark");
  for (const d of await page.locator("details.rule").all()) assert.ok(await d.evaluate((e) => e.open), "a failing rule opens by itself");
  await ctx.close();
});

test("the Clean Sample passes all four rules in words, and nothing can be downloaded", async () => {
  const { page, ctx } = await open();
  await page.click("#clean");
  await page.waitForSelector("#summary");
  assert.equal(await page.locator("#summary").innerText(), "No findings in 85 lines.");
  assert.deepEqual(await rules(page), [["codes", "pass", 0], ["quantity", "pass", 0], ["dates", "pass", 0], ["orphans", "pass", 0]]);
  assert.equal((await page.locator("summary .st").allInnerTexts()).map((t) => t.replace(/\s+/g, " ")).join("|"), "\u2713 Pass|\u2713 Pass|\u2713 Pass|\u2713 Pass");
  assert.equal(await page.locator("#dl").isDisabled(), true);
  await ctx.close();
});

test("choosing files finds each export by its columns; with only the materials file the date and parent rules say Not Applicable and why", async () => {
  const { page, ctx, sent } = await open();
  await page.setInputFiles("#files", [sample("wo_materials.csv")]);
  await page.waitForSelector("#summary");
  assert.deepEqual((await rules(page)).map((r) => r[1]), ["fail", "fail", "na", "na"]);
  assert.match(await page.locator("details[data-rule=dates]").evaluate((e) => e.textContent), /Needs the work orders and the contracts files/);
  await page.setInputFiles("#files", ["wo_materials.csv", "wo_labour.csv", "work_orders.csv", "service_contracts.csv"].map(sample));
  await page.waitForFunction(() => document.querySelector("#summary").innerText.startsWith("9 findings"));
  assert.deepEqual(sent, [], "nothing leaves the page");
  await ctx.close();
});

test("a file that is empty or is not one of the four exports is named in a message, and the rest still load", async () => {
  const { page, ctx } = await open();
  await page.setInputFiles("#files", [{ name: "notes.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") }, { name: "empty.csv", mimeType: "text/csv", buffer: Buffer.from("") }, { name: "work_orders.csv", mimeType: "text/csv", buffer: fs.readFileSync(sample("work_orders.csv")) }]);
  await page.waitForSelector("#summary");
  const t = await page.locator("#out").innerText();
  assert.match(t, /notes\.csv was not recognized/);
  assert.match(t, /empty\.csv is empty/);
  assert.match(t, /Loaded: Work orders \(18 lines\)/);
  await ctx.close();
});

test("two files of the same kind: the first is used and the second is named as ignored, so no files are dropped without a word", async () => {
  const { page, ctx } = await open();
  const wo = fs.readFileSync(sample("work_orders.csv"));
  await page.setInputFiles("#files", [{ name: "orders_a.csv", mimeType: "text/csv", buffer: wo }, { name: "orders_b.csv", mimeType: "text/csv", buffer: wo }]);
  await page.waitForSelector("#summary");
  const t = await page.locator("#out").innerText();
  assert.match(t, /orders_b\.csv was ignored: a work orders file is already loaded/);
  assert.match(t, /Loaded: Work orders \(18 lines\)\./);
  await ctx.close();
});

test("Download Findings saves every finding with its rule", async () => {
  const { page, ctx } = await open();
  await page.click("#sample");
  await page.waitForSelector("#summary");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dl")]);
  assert.equal(dl.suggestedFilename(), "billing-findings.csv");
  const lines = fs.readFileSync(await dl.path(), "utf8").trim().split("\n");
  assert.equal(lines[0], "rule,file,line,column,value,reason");
  assert.equal(lines.length, 10);
  assert.ok(lines.some((l) => l.startsWith("orphans,Job materials,") && l.includes("WO99999")));
  await ctx.close();
});

test("if the samples cannot be loaded the page says so", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.route("**/billing-check/samples.json", (r) => r.fulfill({ status: 404, body: "no" }));
  await page.goto(base + "billing-check/");
  await page.click("#sample");
  await page.waitForSelector("#out .err");
  assert.match(await page.locator("#out .err").innerText(), /The sample could not be loaded/);
  await ctx.close();
});

test("buttons are 44px high, nothing scrolls the page sideways at a phone width, tables scroll inside themselves, and About closes with Escape", async () => {
  for (const w of [390, 1280]) {
    const { page, ctx } = await open(w);
    await page.click("#sample");
    await page.waitForSelector("#summary");
    for (const id of ["#sample", "#clean", "#files"]) assert.ok((await page.locator(id).boundingBox()).height >= 44, id);
    for (const s of await page.locator("details.rule > summary").all()) assert.ok((await s.boundingBox()).height >= 44, "rule summary");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    assert.equal(await page.locator(".wrap").first().getAttribute("tabindex"), "0");
    await page.click("#aboutBtn");
    assert.ok(await page.locator("#drawer").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(!(await page.locator("#drawer").isVisible()));
    await ctx.close();
  }
});

test("a keyboard user can open the Mixed Sample with Enter, and the rule headings open and close with the keyboard", async () => {
  const { page, ctx } = await open();
  await page.focus("#sample");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#summary");
  await page.focus("details[data-rule=codes] > summary");
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("details[data-rule=codes]").evaluate((e) => e.open), false);
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("details[data-rule=codes]").evaluate((e) => e.open), true);
  await ctx.close();
});

function lum(rgb) {
  const [r, g, b] = rgb.match(/[\d.]+/g).slice(0, 3).map((v) => { v = Number(v) / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("no accessibility violations in either theme, with findings and without, and Pass and Fail words keep 4.5 to 1", async () => {
  const { page, ctx } = await open();
  for (const id of ["#sample", "#clean"]) {
    await page.click(id);
    await page.waitForSelector("#summary");
    for (const theme of ["light", "dark"]) {
      await page.evaluate((t) => document.documentElement.setAttribute("data-theme", t), theme);
      const r = await new AxeBuilder({ page }).analyze();
      assert.deepEqual(r.violations.map((v) => `${v.id}: ${v.nodes[0].html.slice(0, 80)}`), [], `${theme} ${id}`);
      const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      for (const sel of [".st.ok", ".st.bad"]) {
        if (!(await page.locator("#out " + sel).count())) continue;
        const c = await page.locator("#out " + sel).first().evaluate((el) => getComputedStyle(el).color);
        assert.ok(ratio(c, bg) >= 4.5, `${theme} ${sel}: ${ratio(c, bg).toFixed(2)}`);
      }
    }
  }
  await ctx.close();
});
