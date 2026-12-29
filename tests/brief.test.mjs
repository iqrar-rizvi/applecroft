// Page tests for the Morning Brief (site/brief/index.html), in a real browser.
//   node --test tests/brief.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { startServer, site } from "./serve_helper.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const out = (v) => JSON.parse(fs.readFileSync(path.join(site, "..", "output", `brief_${v}.json`), "utf8"));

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

test("the brief shows every line of the fixed data with Green or Red in words, and the problem data is hidden until chosen", async () => {
  const { page, ctx, errors } = await open("brief/");
  assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Morning Brief");
  assert.equal(await page.locator("h1").count(), 1);
  const fixed = out("fixed");
  assert.equal(await page.locator("#panel-fixed ul.bl li").count(), fixed.lines.length);
  assert.ok(!(await page.locator("#panel-problem").isVisible()));
  assert.equal(await page.locator("#panel-fixed .bf-head").innerText(), "Fixed data: " + fixed.headline);
  assert.deepEqual(await page.locator("#panel-fixed section h2").allInnerTexts(), ["Open Jobs", "Money", "Hours", "Data Gaps", "Follow-Ups"]);
  // never colour alone: every status says Green or Red
  for (const s of await page.locator("#panel-fixed .st").all()) assert.match(await s.innerText(), /Green|Red/);
  assert.equal(await page.locator("#panel-fixed .st.bad").count(), fixed.summary.red_data + fixed.summary.red_work);
  assert.equal(await page.locator("#panel-fixed .st.ok").count(), fixed.summary.green);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("choosing Problem Data swaps the panel, marks the button pressed, and the address remembers it", async () => {
  const { page, ctx } = await open("brief/");
  assert.equal(await page.locator("#b-fixed").getAttribute("aria-pressed"), "true");
  await page.click("#b-problem");
  assert.ok(await page.locator("#panel-problem").isVisible());
  assert.ok(!(await page.locator("#panel-fixed").isVisible()));
  assert.equal(await page.locator("#b-problem").getAttribute("aria-pressed"), "true");
  const problem = out("problem");
  assert.equal(await page.locator("#panel-problem .st.bad").count(), problem.summary.red_data + problem.summary.red_work);
  assert.equal(new URL(page.url()).hash, "#problem");
  await page.click("#b-fixed");
  assert.ok(await page.locator("#panel-fixed").isVisible());
  await ctx.close();
  const direct = await open("brief/#problem");
  assert.ok(await direct.page.locator("#panel-problem").isVisible());
  await direct.ctx.close();
});

test("the problem data names the seeded faults, in words, with a first example", async () => {
  const { page, ctx } = await open("brief/#problem");
  const text = await page.locator("#panel-problem").innerText();
  for (const s of ["14 completed jobs have no invoice", "SC047", "T07 Beth Kowalski", "6 with no technician, 5 with no service item", "2 of 15 tie-outs"]) assert.ok(text.includes(s), s);
  assert.ok(!text.toLowerCase().includes("planted"));
  await ctx.close();
});

test("buttons are 44px high, the page does not scroll sideways, and About opens and closes with Escape", async () => {
  for (const w of [390, 1280]) {
    const { page, ctx } = await open("brief/", w);
    for (const id of ["#b-fixed", "#b-problem"]) assert.ok((await page.locator(id).boundingBox()).height >= 44, id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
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

test("the Green and Red words keep a contrast of at least 4.5 to 1 against the page in both themes", async () => {
  const { page, ctx } = await open("brief/#problem");
  for (const theme of ["light", "dark"]) {
    await page.evaluate((t) => document.documentElement.setAttribute("data-theme", t), theme);
    const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    for (const sel of [".st.ok", ".st.bad"]) {
      const c = await page.locator("#panel-problem " + sel).first().evaluate((el) => getComputedStyle(el).color);
      assert.ok(ratio(c, bg) >= 4.5, `${theme} ${sel}: ${c} on ${bg} is ${ratio(c, bg).toFixed(2)}`);
    }
  }
  await ctx.close();
});

test("changing the address from #problem to #fixed on the same page swaps the panel back", async () => {
  const { page, ctx } = await open("brief/#problem");
  assert.ok(await page.locator("#panel-problem").isVisible());
  await page.evaluate(() => { location.hash = "#fixed"; });
  await page.waitForFunction(() => document.querySelector("#panel-fixed") && !document.querySelector("#panel-fixed").hidden);
  assert.equal(await page.locator("#b-fixed").getAttribute("aria-pressed"), "true");
  await ctx.close();
});
