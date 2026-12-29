// Page tests for the Print-Form Previewer (site/printform/index.html), in a real browser.
//   node --test tests/printform.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import { startServer } from "./serve_helper.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
let server, base, browser;
before(async () => { ({ server, base } = await startServer()); browser = await chromium.launch(); });
after(async () => { await browser.close(); server.close(); });

async function open(w = 1280, permissions = []) {
  const ctx = await browser.newContext({ viewport: { width: w, height: 900 }, permissions, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base + "printform/");
  await page.waitForSelector("#summary");
  return { page, ctx, errors };
}
const results = (page) => page.locator("#out tbody tr").evaluateAll((trs) => trs.map((tr) => [tr.dataset.rule, tr.querySelector("td.res").innerText]));
const failIds = async (page) => (await results(page)).filter(([, t]) => t.includes("Fail")).map(([id]) => id);

test("the page opens on the clean work order: nine rules, all Pass or Not Applicable in words, one page with the real lines", async () => {
  const { page, ctx, errors } = await open();
  assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Print Preview");
  assert.equal(await page.locator("h1").count(), 1);
  assert.equal(await page.locator("#summary").innerText(), "All 9 rules passed.");
  const rs = await results(page);
  assert.equal(rs.length, 9);
  for (const [, t] of rs) assert.match(t, /Pass|Fail|Not Applicable/);
  assert.equal(await page.locator("figure").count(), 1);
  assert.ok((await page.locator("pre.sheet").innerText()).includes("Drive belt"));
  assert.match(await page.locator("figcaption").innerText(), /Page 1 of 1/);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("Load a Sample goes through the six samples in order, and each shows the rules it should fail", async () => {
  const { page, ctx } = await open();
  const want = [["invoice", ["missing", "cut", "date", "totals", "unused"]], ["contract_letter", ["missing", "date", "money", "unused"]], ["work_order", ["pages"]], ["invoice", []], ["contract_letter", []], ["work_order", []]];
  for (const [tpl, fails] of want) {
    await page.click("#sample");
    assert.equal(await page.locator("#tpl").inputValue(), tpl);
    assert.deepEqual(await failIds(page), fails);
  }
  assert.equal(await page.locator("figure").count(), 1); // back at the clean work order
  for (let i = 0; i < 3; i++) await page.click("#sample");
  assert.equal(await page.locator("figure").count(), 2, "the long work order spills onto page 2");
  assert.match(await page.locator("figcaption").last().innerText(), /Page 2 of 2/);
  await ctx.close();
});

test("editing the template or the data and pressing Preview Form updates the checklist", async () => {
  const { page, ctx } = await open();
  await page.fill("#tmpl", "Hello {{name!:6}} {{when|date}}");
  await page.fill("#data", '{"name": "Alexandria", "when": "03/04/2025"}');
  await page.click("#run");
  assert.deepEqual(await failIds(page), ["cut", "date"]);
  assert.equal(await page.locator("pre.sheet").innerText(), "Hello Alexa\u2026 03/04/2025");
  await page.fill("#data", "{not json");
  await page.click("#run");
  assert.match(await page.locator("#summary").innerText(), /could not be previewed/);
  assert.match(await page.locator("#out").innerText(), /not valid JSON/);
  assert.equal(await page.locator("figure").count(), 0);
  await page.fill("#tmpl", "{{open");
  await page.fill("#data", "{}");
  await page.click("#run");
  assert.match(await page.locator("#out").innerText(), /Line 1: a \{ or \} has no partner/);
  await ctx.close();
});

test("choosing a template from the list fills both boxes, and the checklist and sheet follow", async () => {
  const { page, ctx } = await open();
  await page.selectOption("#tpl", "invoice");
  assert.ok((await page.locator("#tmpl").inputValue()).includes("INVOICE"));
  assert.ok((await page.locator("#data").inputValue()).includes("INV00064"));
  assert.deepEqual(await failIds(page), []); // the clean invoice
  assert.equal(await page.locator("#summary").innerText(), "All 9 rules passed.");
  await page.selectOption("#tpl", "contract_letter");
  assert.ok((await page.locator("#tmpl").inputValue()).includes("{{customer!}}"));
  assert.ok(!(await page.locator("#tmpl").inputValue()).includes("custmer"));
  assert.deepEqual(await failIds(page), []); // the clean letter, not the one with the typo
  await ctx.close();
});

test("if the samples file cannot be loaded the page says so and still previews what is typed", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.route("**/printform/samples.json", (r) => r.fulfill({ status: 404, body: "no" }));
  await page.goto(base + "printform/");
  await page.waitForSelector("#out .err");
  assert.match(await page.locator("#out .err").innerText(), /samples could not be loaded/);
  await page.fill("#tmpl", "Hi {{a}}");
  await page.fill("#data", '{"a": "there"}');
  await page.click("#run");
  assert.equal(await page.locator("pre.sheet").innerText(), "Hi there");
  await ctx.close();
});

test("the checklist downloads as text with every rule and the count", async () => {
  const { page, ctx } = await open();
  await page.click("#sample");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dl")]);
  assert.equal(dl.suggestedFilename(), "print-form-checklist.txt");
  const text = fs.readFileSync(await dl.path(), "utf8");
  assert.match(text, /^Print Form Check/);
  assert.match(text, /Fail  Every placeholder has data/);
  assert.match(text, /5 of 9 rules failed\./);
  await ctx.close();
});

test("buttons are 44px high, nothing scrolls the page sideways at a phone width, the sheet scrolls inside itself, and About closes with Escape", async () => {
  for (const w of [390, 1280]) {
    const { page, ctx } = await open(w);
    for (const id of ["#run", "#sample", "#dl", "#tpl"]) assert.ok((await page.locator(id).boundingBox()).height >= 44, id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    assert.equal(await page.locator("pre.sheet").first().getAttribute("tabindex"), "0");
    await page.click("#aboutBtn");
    assert.ok(await page.locator("#drawer").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(!(await page.locator("#drawer").isVisible()));
    await ctx.close();
  }
});

function lum(rgb) {
  const [r, g, b] = rgb.match(/[\d.]+/g).slice(0, 3).map((v) => { v = Number(v) / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("Pass and Fail words keep a contrast of 4.5 to 1 in both themes, and the sheet stays dark text on white in both", async () => {
  const { page, ctx } = await open();
  await page.click("#sample");
  for (const theme of ["light", "dark"]) {
    await page.evaluate((t) => document.documentElement.setAttribute("data-theme", t), theme);
    const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    for (const sel of ["td.res.pass", "td.res.fail"]) {
      const c = await page.locator("#out " + sel).first().evaluate((el) => getComputedStyle(el).color);
      assert.ok(ratio(c, bg) >= 4.5, `${theme} ${sel}: ${c} on ${bg} is ${ratio(c, bg).toFixed(2)}`);
    }
    const s = await page.locator("pre.sheet").first().evaluate((el) => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]);
    assert.ok(ratio(s[0], s[1]) >= 7, `${theme} sheet`);
  }
  await ctx.close();
});
