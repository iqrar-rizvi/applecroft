// Page tests for the Equipment Age and Warranty Map (site/equipment/index.html), in a real browser.
//   node --test tests/equipment.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import { startServer } from "./serve_helper.mjs";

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
  page.on("request", (q) => { if (new URL(q.url()).origin !== new URL(base).origin) sent.push(q.url()); if (q.method() !== "GET") sent.push(q.method() + q.url()); });
  await page.goto(base + "equipment/");
  await page.waitForSelector("#out table");
  return { page, ctx, errors, sent };
}
const summary = (page) => page.locator("#summary").innerText();
const rowCount = (page) => page.locator("#out tbody tr").count();

test("the page opens on all 296 items: four status counts, a four-by-four map and the rule table", async () => {
  const { page, ctx, errors } = await open();
  assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Equipment Map");
  assert.equal(await page.locator("h1").count(), 1);
  assert.deepEqual(await page.locator(".tile").evaluateAll((t) => t.map((x) => x.innerText.replace(/\n/g, " "))), ["196 Expired", "4 Ends in 90 days", "10 Ends in 12 months", "86 Covered"]);
  assert.equal(await page.locator("#mapbody tr").count(), 4);
  assert.deepEqual(await page.locator("#mapbody tr").first().locator("td button").allInnerTexts(), ["0", "0", "6", "60", "66"]);
  assert.equal(await summary(page), "296 items shown of 296. 99 of 296 have a reason to call.");
  assert.equal(await page.locator("#asof").innerText(), "2025-12-31");
  assert.equal(await page.locator("#rules tbody tr").count(), 8);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("a map cell filters the list to exactly its count, says so, and pressing it again clears the filter", async () => {
  const { page, ctx } = await open();
  await page.click('#mapbody button[data-band="5-9"][data-status="d90"]');
  assert.equal(await rowCount(page), 4);
  assert.match(await summary(page), /^4 items shown: ends in 90 days, aged 5 to 9 years\./);
  assert.equal(await page.locator('#mapbody button[data-band="5-9"][data-status="d90"]').getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#fband").inputValue(), "5-9");
  await page.click('#mapbody button[data-band="5-9"][data-status="d90"]');
  assert.equal(await rowCount(page), 296);
  await ctx.close();
});

test("the tiles, the selects and the only-call box narrow the list; Reset Filters brings everything back", async () => {
  const { page, ctx } = await open();
  await page.click('.tile[data-status="expired"]');
  assert.equal(await rowCount(page), 196);
  await page.check("#fcall");
  const n = await rowCount(page);
  assert.ok(n > 0 && n < 196);
  assert.match(await summary(page), /expired, with a reason to call/);
  await page.selectOption("#ftype", "furnace");
  assert.ok((await rowCount(page)) < n);
  await page.click("#reset");
  assert.equal(await rowCount(page), 296);
  assert.equal(await page.locator("#fcall").isChecked(), false);
  await page.selectOption("#fstatus", "covered");
  await page.selectOption("#fband", "15+");
  assert.equal(await page.locator("#out").innerText(), "No equipment matches these filters.");
  assert.equal(await page.locator("#dl").isDisabled(), true);
  await ctx.close();
});

test("the list is in warranty-end order, shows a reason only where there is one, and uses words for the status", async () => {
  const { page, ctx } = await open();
  await page.click('.tile[data-status="d90"]');
  const rows = await page.locator("#out tbody tr").evaluateAll((trs) => trs.map((tr) => [...tr.children].map((c) => c.innerText)));
  assert.equal(rows.length, 4);
  for (const r of rows) { assert.equal(r[6], "Ends in 90 days"); assert.match(r[8], /^Warranty ends in \d+ days?: offer a check-up before it ends$/); }
  const ends = rows.map((r) => r[5]);
  assert.deepEqual(ends, [...ends].sort());
  await ctx.close();
});

test("Download Call List saves exactly the rows shown, in the same order, with a header", async () => {
  const { page, ctx, sent } = await open();
  await page.check("#fcall");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dl")]);
  assert.equal(dl.suggestedFilename(), "equipment-call-list.csv");
  const lines = fs.readFileSync(await dl.path(), "utf8").trim().split("\n");
  assert.equal(lines.length, 1 + 99);
  assert.ok(lines[0].startsWith("Item,Customer,City,Equipment"));
  assert.ok(lines.slice(1).every((l) => /Warranty|Over 15/.test(l)));
  assert.deepEqual(sent, []);
  await ctx.close();
});

test("if the equipment file cannot be loaded the page says so and the download stays off", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.route("**/equipment/equipment.json", (r) => r.fulfill({ status: 404, body: "no" }));
  await page.goto(base + "equipment/");
  await page.waitForSelector("#summary.err");
  assert.equal(await page.locator("#summary").innerText(), "The equipment list could not be loaded.");
  assert.equal(await page.locator("#dl").isDisabled(), true);
  await ctx.close();
});

test("buttons, selects and map cells are 44px high, nothing scrolls the page sideways at a phone width, and About closes with Escape", async () => {
  for (const w of [390, 1280]) {
    const { page, ctx } = await open(w);
    for (const id of ["#dl", "#reset", "#fstatus", "#fband", "#ftype"]) assert.ok((await page.locator(id).boundingBox()).height >= 44, id);
    for (const b of await page.locator("#mapbody button").all()) assert.ok((await b.boundingBox()).height >= 44, "map cell");
    for (const b of await page.locator(".tile").all()) assert.ok((await b.boundingBox()).height >= 44, "tile");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    await page.click("#aboutBtn");
    assert.ok(await page.locator("#drawer").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(!(await page.locator("#drawer").isVisible()));
    await ctx.close();
  }
});

test("a keyboard user can filter from the map and download with Enter", async () => {
  const { page, ctx } = await open();
  await page.focus('#mapbody button[data-band="10-14"][data-status="expired"]');
  await page.keyboard.press("Enter");
  assert.equal(await rowCount(page), 81);
  await page.focus("#dl");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.keyboard.press("Enter")]);
  assert.equal(fs.readFileSync(await dl.path(), "utf8").trim().split("\n").length, 82);
  await ctx.close();
});

test("focus stays on the button just pressed, so a keyboard user does not lose their place after each filter", async () => {
  const { page, ctx } = await open();
  await page.focus('.tile[data-status="expired"]');
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.status + "|" + document.activeElement.className), "expired|tile");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.status), "d90");
  await page.focus('#mapbody button[data-band="5-9"][data-status="d90"]');
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.band + "|" + document.activeElement.dataset.status), "5-9|d90");
  await ctx.close();
});

test("the warranty and age selects both narrow the list and neither undoes the other", async () => {
  const { page, ctx } = await open();
  await page.selectOption("#fstatus", "expired");
  await page.selectOption("#fband", "15+");
  assert.equal(await rowCount(page), 89);
  await page.selectOption("#fstatus", "");
  assert.equal(await page.locator("#fband").inputValue(), "15+");
  assert.equal(await rowCount(page), 89);
  await ctx.close();
});

test("no accessibility violations in either theme, unfiltered and filtered, at desktop and phone width", async () => {
  for (const w of [1280, 390]) {
    const { page, ctx } = await open(w);
    for (const filtered of [false, true]) {
      if (filtered) await page.click('#mapbody button[data-band="5-9"][data-status="expired"]');
      for (const theme of ["light", "dark"]) {
        await page.evaluate((t) => document.documentElement.setAttribute("data-theme", t), theme);
        const r = await new AxeBuilder({ page }).analyze();
        assert.deepEqual(r.violations.map((v) => `${v.id}: ${v.nodes[0].html.slice(0, 80)}`), [], `${theme} ${w} ${filtered}`);
      }
    }
    await ctx.close();
  }
});
