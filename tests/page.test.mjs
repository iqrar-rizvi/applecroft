// Page tests: the real page reads view_model.json and shows exactly what is in it.
// Run from the project folder after `npm ci` (it installs Playwright):
//   node --test tests/page.test.mjs
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const site = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "site");
const MODEL = JSON.parse(fs.readFileSync(path.join(site, "view_model.json"), "utf8"));
const TYPES = { ".html": "text/html", ".json": "application/json", ".woff2": "font/woff2", ".css": "text/css", ".js": "text/javascript", ".csv": "text/csv" };

let server, base, browser;
let override = null; // a changed copy of the model for the deliberate-break tests

before(async () => {
  server = http.createServer((req, res) => {
    const url = req.url.split("?")[0];
    if (url === "/view_model.json" && override) { res.setHeader("content-type", "application/json"); return res.end(JSON.stringify(override)); }
    let file = path.join(site, url === "/" ? "index.html" : url);
    if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, "index.html");
    if (!file.startsWith(site) || !fs.existsSync(file)) { res.statusCode = 404; return res.end("not found"); }
    res.setHeader("content-type", TYPES[path.extname(file)] || "text/plain");
    res.end(fs.readFileSync(file));
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${server.address().port}/`;
  browser = await chromium.launch();
});
after(async () => { await browser.close(); server.close(); });

async function open(hash = "", w = 1280) {
  const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base + hash);
  await page.waitForSelector("#app:not([hidden]), #err:not([hidden])");
  return { page, ctx, errors };
}
const byId = (id) => MODEL.checks.find((c) => c.id === id);

test("five role tabs, in order, and the arrow keys move through all of them", async () => {
  const { page, ctx } = await open("#ceo");
  const names = await page.locator("nav[role=tablist] button").allInnerTexts();
  assert.deepEqual(names, ["CEO", "Controller", "Service Manager", "Operations and Dispatch Lead", "Data Quality and Enablement Lead"]);
  await page.locator("#t-ceo").focus();
  for (let i = 0; i < 5; i++) await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("[role=tab][aria-selected=true]").innerText(), "CEO");
  await page.keyboard.press("ArrowLeft");
  assert.equal(await page.locator("[role=tab][aria-selected=true]").innerText(), "Data Quality and Enablement Lead");
  await ctx.close();
});

test("the status strip never clips its text, in either dataset, and the bracketed part is the smaller size", async () => {
  for (const w of [1240, 1280, 1440]) {
    for (const hash of ["#ceo&dark", "#ceo&dark&after"]) {
      const { page, ctx } = await open(hash, w);
      const m = await page.locator("#strip").evaluate((el) => ({ over: el.scrollWidth - el.clientWidth, h: Math.round(el.getBoundingClientRect().height), par: el.querySelector(".par") && getComputedStyle(el.querySelector(".par")).fontSize, main: getComputedStyle(el).fontSize }));
      assert.ok(m.over <= 0, `${w} ${hash}: text runs ${m.over}px past the strip`);
      // leave room for a different font renderer (CI runs on Linux): the text must fit with 40px to spare
      const slack = await page.locator("#strip").evaluate((el) => { const last = el.lastElementChild.getBoundingClientRect(); const box = el.getBoundingClientRect(); return Math.round(box.right - 14 - last.right) + (last.top - box.top > 30 ? -999 : 0); });
      assert.ok(slack >= 40, `${w} ${hash}: only ${slack}px to spare, so a wider font would wrap it`);
      assert.ok(m.h <= 60, `${w} ${hash}: strip is ${m.h}px tall`);
      if (hash.endsWith("after")) assert.ok(parseFloat(m.par) < parseFloat(m.main), "brackets are smaller than the strip text");
      await ctx.close();
    }
  }
});

test("the strip counts come from the model, in both datasets", async () => {
  const { page, ctx, errors } = await open("#ceo");
  const s = MODEL.summary;
  assert.match(await page.locator("#strip").innerText(), new RegExp(`${s.before.failed} of ${s.before.checks} checks failed`));
  await page.goto(base + "#ceo&after"); await page.reload();
  assert.match(await page.locator("#strip").innerText(), new RegExp(`all ${s.after.checks} checks passed`, "i"));
  assert.deepEqual(errors, []);
  await ctx.close();
});

for (const role of ["ceo", "controller", "sm", "ops", "dq"]) {
  test(`${role}: six cards, and every card selects its own proof`, async () => {
    const { page, ctx, errors } = await open("#" + role);
    const ids = MODEL.views[role].cards;
    assert.equal(await page.locator(".kpi").count(), 6);
    for (let i = 0; i < ids.length; i++) {
      await page.locator(".kpi").nth(i).click();
      const head = await page.locator("#proof h3").innerText();
      assert.ok(head.includes(byId(ids[i]).title), `${ids[i]}: ${head}`);
      assert.equal(await page.locator("code.chk").innerText(), byId(ids[i]).check_name);
    }
    assert.deepEqual(errors, []);
    await ctx.close();
  });
}

test("a fault card is red when it fails and green when it passes", async () => {
  const { page, ctx } = await open("#ceo");
  assert.ok(await page.locator(".kpi.bad").count() >= 3);
  await page.goto(base + "#ceo&after"); await page.reload();
  assert.equal(await page.locator(".kpi.bad").count(), 0);
  assert.ok(await page.locator(".kpi.good").count() >= 3);
  await ctx.close();
});

test("tie-out cards are green and their pill is green when the totals agree", async () => {
  const { page, ctx } = await open("#ceo");
  for (const name of ["Billed this year", "Collected this year", "Open balance"]) {
    const card = page.locator(".kpi", { hasText: name });
    assert.match(await card.getAttribute("class"), /good/);
    assert.match(await card.locator(".pl").getAttribute("class"), /good/);
  }
  await ctx.close();
});

test("the card, the Proof panel and the tie-out table never move when you switch", async () => {
  const boxes = [];
  for (const h of ["#ceo", "#ceo&after", "#controller", "#sm&after", "#ops", "#dq&after"]) {
    const { page, ctx } = await open(h, 1280);
    boxes.push(await page.evaluate(() => ["#strip", ".grid", "#proof"].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [s, Math.round(r.top), Math.round(r.height)].join(); }).join("|")));
    await ctx.close();
  }
  assert.equal(new Set(boxes).size, 1, boxes.join("\n"));
});

test("Copy puts the command for the dataset on the clipboard", async () => {
  const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(base + "#ceo");
  await page.click("#copy");
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "python check.py " + byId("revenue_leak").evidence.cli_db_before);
  await ctx.close();
});

test("the dashboard and the SOP page open inside the portfolio's header and left list, the same markup on both", async () => {
  const seen = [];
  for (const url of ["", "sops/"]) {
    const { page, ctx } = await open("");
    await page.goto(base + url);
    assert.equal(await page.locator("header.site a.brand").getAttribute("href"), "https://iqrar-rizvi.github.io/");
    assert.equal(await page.locator("header.site a.brand").innerText(), "Iqrar Rizvi");
    const icons = await page.locator(".hicons a, .hicons button#showmail").evaluateAll((els) => els.map((e) => e.getAttribute("title")));
    assert.deepEqual(icons.slice(1), ["LinkedIn", "Instagram", "X", "GitHub"]);
    assert.equal(await page.locator("#showmail").getAttribute("title"), "Email");
    const items = await page.locator(".rail a.item").evaluateAll((els) => els.map((e) => [e.textContent, e.getAttribute("href"), e.getAttribute("aria-current")]));
    assert.deepEqual(items.map((i) => i[0]), ["About Me", "Operations", "Enablement", "QA Automation", "Training", "Projects", "Art"]);
    assert.ok(items.every((i) => i[1].startsWith("https://iqrar-rizvi.github.io/#")), "every item goes to the portfolio");
    assert.deepEqual(items.filter((i) => i[2]).map((i) => i[0]), ["QA Automation"], "the card lives under QA Automation");
    const gh = page.locator("a#gh");
    assert.equal(await gh.getAttribute("href"), "https://github.com/iqrar-rizvi/applecroft");
    assert.equal(await page.locator("footer a").count(), 0);
    seen.push(await page.evaluate(() => document.querySelector("header.site").outerHTML + document.querySelector(".rail").outerHTML));
    await ctx.close();
  }
  assert.equal(seen[0], seen[1], "the header and the left list are identical on both pages");
});

test("the page measures like the portfolio: 1160 wide, the list 35px apart, the first button at the same height, 38px buttons", async () => {
  for (const url of ["", "sops/"]) {
    const { page, ctx } = await open("", 1600);
    await page.goto(base + url);
    const m = await page.evaluate(() => {
      const r = (s) => document.querySelector(s).getBoundingClientRect();
      const tops = [...document.querySelectorAll(".rail a.item")].map((e) => Math.round(e.getBoundingClientRect().top));
      return { layout: Math.round(r(".layout").width), hr: Math.round(r(".hr").width), brand: Math.round(r(".brand").left), rail: Math.round(r(".rail").left), content: Math.round(r(".content").left), crumb: Math.round(r(".crumb").top), btn: Math.round(r(".pb").height), pitch: tops.slice(1).map((t, i) => t - tops[i]) };
    });
    assert.equal(m.layout, 1160); assert.equal(m.hr, 1160);
    assert.equal(m.brand, m.rail, "the name and the list start at the same left edge, as on the portfolio");
    assert.equal(m.content - m.rail, 230, "the list is 190 wide with a 40 gap");
    assert.equal(m.crumb, 114, "the first row of buttons starts 114px from the top, like the portfolio's");
    assert.equal(m.btn, 38);
    assert.ok(m.pitch.every((p) => p >= 35 && p <= 36), m.pitch.join());
    await ctx.close();
  }
});

test("the tie-out rows never overlap: the green change sits under the label, the value on the right, and each row is the same height in both datasets", async () => {
  for (const w of [1280, 1440]) {
    const heights = [];
    for (const hash of ["#ceo&dark", "#ceo&dark&after"]) {
      const { page, ctx } = await open(hash, w);
      const rows = await page.locator(".rows > div").evaluateAll((els) => els.map((row) => {
        const [lab, ...rest] = [...row.children]; const val = rest[rest.length - 1], dl = rest[0];
        const box = (e) => e.getBoundingClientRect();
        const hit = (a, b) => a.width && a.height && b.width && b.height && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
        return { h: Math.round(box(row).height), overlap: [hit(box(lab), box(val)), hit(box(lab), box(dl)), hit(box(dl), box(val))].some(Boolean), clipped: [lab, val, dl].some((e) => e.scrollWidth > e.clientWidth + 1) };
      }));
      assert.ok(rows.length >= 4);
      for (const r of rows) { assert.equal(r.overlap, false, `${w} ${hash}: parts of a row overlap`); assert.equal(r.clipped, false, `${w} ${hash}: a part is clipped`); }
      heights.push(rows.map((r) => r.h).join());
      await ctx.close();
    }
    assert.equal(heights[0], heights[1], `row heights differ between raw and after at ${w}`);
  }
});

test("a Top button appears at the bottom of the dashboard and the SOP page, lines up with the last icon, and returns to the top", async () => {
  for (const url of ["", "sops/#sop-revenue-leak"]) {
    const { page, ctx } = await open("", 1280);
    await page.goto(base + url);
    await page.waitForSelector("#app:not([hidden]), article.sop:not([hidden])");
    const btn = page.locator("button.totop");
    assert.equal(await btn.count(), 1, url);
    assert.equal(await btn.evaluate((b) => getComputedStyle(b).visibility), "hidden", "hidden at the top of the page");
    await page.evaluate(() => scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
    await page.waitForFunction(() => document.querySelector("button.totop").classList.contains("on"));
    await btn.waitFor({ state: "visible" });
    await page.waitForTimeout(300); // the fade is 0.2s; measure after it
    assert.equal((await btn.innerText()).replace(/\s+/g, " ").trim(), "\u2191 Top");
    const a = await btn.boundingBox(), t = await page.locator("#theme").boundingBox();
    assert.ok(Math.abs((a.x + a.width) - (t.x + t.width)) <= 1, `right edges line up: ${a.x + a.width} vs ${t.x + t.width}`);
    const text = await page.locator("footer.site span").boundingBox();
    assert.ok(a.y + a.height <= text.y, "sits above the footer text, as on the portfolio");
    await btn.click();
    await page.waitForFunction(() => scrollY === 0, null, { timeout: 4000 });
    await ctx.close();
  }
});

test("the page always has a vertical scrollbar, so it never shifts sideways against the portfolio", async () => {
  const { page, ctx } = await open("", 1280);
  assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY), "scroll");
  await ctx.close();
});

test("the theme button uses the portfolio's key, so one choice covers both sites", async () => {
  const { page, ctx } = await open("#ceo&dark");
  await page.click("#theme");
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
  assert.equal(await page.evaluate(() => localStorage.getItem("theme")), "light");
  assert.equal(await page.evaluate(() => localStorage.getItem("ar-theme")), null);
  await page.goto(base + "sops/");
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light", "the other page follows");
  await ctx.close();
});

test("About opens, traps focus, closes on Escape and returns focus", async () => {
  const { page, ctx } = await open("#ceo");
  await page.click("#aboutBtn");
  assert.ok(await page.locator("#drawer").isVisible());
  await page.keyboard.press("Escape");
  assert.ok(!(await page.locator("#drawer").isVisible()));
  assert.equal(await page.evaluate(() => document.activeElement.id), "aboutBtn");
  await ctx.close();
});

test("no sideways scrolling at phone, laptop and desktop widths", async () => {
  for (const w of [390, 1024, 1440]) {
    for (const h of ["#ceo", "#controller&after", "#sm&after", "#ops", "#dq"]) {
      const { page, ctx } = await open(h, w);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `${w} ${h}`);
      await ctx.close();
    }
  }
});

test("no card text is clipped, for any role, either dataset, at laptop and desktop widths", async () => {
  for (const w of [1024, 1280, 1440]) {
    for (const role of ["ceo", "controller", "sm", "ops", "dq"]) {
      for (const after of ["", "&after"]) {
        const { page, ctx } = await open("#" + role + after, w);
        const clipped = await page.evaluate(() => [...document.querySelectorAll(".kpi, .kpi .num, .kpi .pl, .kpi .label")].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent.slice(0, 30) + " " + e.scrollWidth + ">" + e.clientWidth));
        assert.deepEqual(clipped, [], `${w} ${role}${after}`);
        await ctx.close();
      }
    }
  }
});

test("if the results file is missing the page says so instead of staying blank", async () => {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.route("**/view_model.json", (r) => r.fulfill({ status: 404, body: "no" }));
  await page.goto(base);
  await page.waitForSelector("#err:not([hidden])");
  assert.match(await page.locator("#err").innerText(), /could not be loaded/);
  assert.ok(await page.locator("#app").isHidden());
  await ctx.close();
});

test("a fault links to its runbook, which opens selected; a tie-out says no SOP is needed", async () => {
  const { page, ctx } = await open("#ceo");
  const link = page.locator(".sop a");
  assert.equal(await link.innerText(), byId("revenue_leak").enablement.sop_title);
  await link.click();
  await page.waitForURL("**/sops/#sop-revenue-leak");
  assert.equal(await page.locator("article.sop:not([hidden]) h1").innerText(), byId("revenue_leak").enablement.sop_title);
  assert.equal(await page.locator("article.sop:not([hidden])").count(), 1);
  assert.equal(await page.locator(".side a[aria-current=true]").getAttribute("href"), "#sop-revenue-leak");
  assert.match(await page.locator("article.sop:not([hidden])").innerText(), /completed_wo_without_invoice/);
  await page.goto(base + "#ceo"); await page.locator(".kpi", { hasText: "Billed this year" }).click();
  assert.match(await page.locator(".sop").innerText(), /No SOP needed/);
  await ctx.close();
});

const SLUGS = ["revenue-leak", "losing-contract", "aging-receivables", "hours-mismatch", "data-entry-gap"];

test("the SOP page: deep links select the right runbook, the sidebar switches, and a bad link falls back to the first", async () => {
  for (const slug of SLUGS) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + "sops/#sop-" + slug);
    assert.equal(await page.locator("article.sop:not([hidden])").getAttribute("id"), "sop-" + slug);
    assert.equal(await page.locator(".side a[aria-current=true]").getAttribute("href"), "#sop-" + slug);
    await ctx.close();
  }
  const { page, ctx } = await open("");
  await page.goto(base + "sops/#sop-nonsense");
  assert.equal(await page.locator("article.sop:not([hidden])").getAttribute("id"), "sop-revenue-leak");
  await page.locator(".side a[title=\"Enter time on the work order\"]").click();
  await page.waitForFunction(() => !document.querySelector("#sop-hours-mismatch").hidden);
  assert.equal(await page.locator("article.sop:not([hidden])").getAttribute("id"), "sop-hours-mismatch");
  await ctx.close();
});

test("the SOP page sits in the portfolio shell: buttons, theme, About, terminal with Copy, no sideways scroll", async () => {
  for (const w of [390, 1280, 1440]) {
    const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + "sops/#sop-aging-receivables");
    assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "SOPs");
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).fontFamily.includes("Roboto")), true);
    assert.equal(await page.locator(".crumb .pb", { hasText: "Dashboard" }).getAttribute("href"), "../index.html");
    const before = await page.evaluate(() => document.documentElement.dataset.theme);
    await page.click("#theme");
    assert.notEqual(await page.evaluate(() => document.documentElement.dataset.theme), before);
    await page.click("article.sop:not([hidden]) .copy");
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "python check.py <database>");
    await page.click("#aboutBtn");
    assert.ok(await page.locator("#drawer").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(!(await page.locator("#drawer").isVisible()));
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    const text = (await page.locator("main").innerText()).toLowerCase();
    assert.ok(!text.includes("planted") && !text.includes("real workflow"));
    await ctx.close();
  }
});

// Deliberate breaks: change the model on purpose and check the page follows it.
test("break: a fault that passes in the raw data shows a green card and one fewer failure", async () => {
  override = JSON.parse(JSON.stringify(MODEL));
  const c = override.checks.find((x) => x.id === "revenue_leak");
  c.before.status = "passed"; c.before.count = 0;
  override.summary.before.failed -= 1; override.summary.before.passed += 1;
  const { page, ctx } = await open("#ceo");
  assert.match(await page.locator("#strip").innerText(), new RegExp(`${MODEL.summary.before.failed - 1} of 10 checks failed`));
  assert.match(await page.locator(".kpi").first().getAttribute("class"), /good/);
  override = null;
  await ctx.close();
});

test("break: a tie-out that stops agreeing is shown as Unbalanced, never Balanced", async () => {
  override = JSON.parse(JSON.stringify(MODEL));
  override.checks.find((x) => x.id === "open_balance").before.status = "untied";
  const { page, ctx } = await open("#ceo");
  await page.locator(".kpi", { hasText: "Open balance" }).click();
  const chip = await page.locator(".proofhead .pl").innerText();
  assert.match(chip, /Unbalanced/);
  override = null;
  await ctx.close();
});

// ---- SOP polish pass (2026-12-27) ----
const ACCENT = { dark: "rgb(217, 119, 87)", light: "rgb(169, 77, 43)" };

test("the active SOP link is coral in both themes, and the other links are not", async () => {
  for (const theme of ["dark", "light"]) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + `sops/#sop-aging-receivables&${theme}`);
    const colour = (sel) => page.locator(sel).first().evaluate((e) => getComputedStyle(e).color);
    assert.equal(await colour(".side a[aria-current=true] span"), ACCENT[theme], theme);
    assert.notEqual(await colour(".side li a:not([aria-current]) span"), ACCENT[theme], theme);
    await ctx.close();
  }
});

test("the five runbook pills sit on one row with short labels and the full title as the tooltip and name", async () => {
  const want = [["1", "Invoice", "Invoice every completed job"], ["2", "Margins", "Review contract margins every quarter"], ["3", "Overdue", "Follow up every open balance"], ["4", "Time entry", "Enter time on the work order"], ["5", "Close-out", "Close a job with all fields"]];
  for (const w of [1280, 1440]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + "sops/");
    const pills = await page.locator(".side li a").evaluateAll((els) => els.map((e) => [e.querySelector("b").textContent, e.querySelector("span").textContent, e.title, e.getAttribute("aria-label"), Math.round(e.getBoundingClientRect().top)]));
    assert.deepEqual(pills.map((p) => p.slice(0, 3)), want, `width ${w}`);
    assert.deepEqual(pills.map((p) => p[3]), want.map((x) => x[0] + " " + x[2]));
    assert.equal(new Set(pills.map((p) => p[4])).size, 1, `one row at ${w}`);
    await ctx.close();
  }
});

test("on a phone the pill row scrolls sideways inside itself and the page does not", async () => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(base + "sops/#sop-data-entry-gap");
  const m = await page.locator(".side ul").evaluate((u) => ({ scroll: u.scrollWidth, shown: u.clientWidth, tops: new Set([...u.querySelectorAll("a")].map((a) => Math.round(a.getBoundingClientRect().top))).size }));
  assert.ok(m.scroll > m.shown, "the row is wider than the screen, so it scrolls");
  assert.equal(m.tops, 1, "still one row, never stacked");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
  // the row scrolls smoothly, so wait for it to arrive
  await page.waitForFunction(() => { const r = document.querySelector(".side a[aria-current=true]").getBoundingClientRect(); return r.left >= -1 && r.right <= innerWidth + 1; }, null, { timeout: 3000 });
  await ctx.close();
});

test("each runbook ends with Previous and Next links that carry the full titles, and the ends have only one", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const order = ["revenue-leak", "losing-contract", "aging-receivables", "hours-mismatch", "data-entry-gap"];
  const titles = ["Invoice every completed job", "Review contract margins every quarter", "Follow up every open balance", "Enter time on the work order", "Close a job with all fields"];
  for (let i = 0; i < order.length; i++) {
    await page.goto(base + "sops/#sop-" + order[i]);
    const nav = page.locator("article.sop:not([hidden]) .step-nav");
    const pv = nav.locator("a.pv"), nx = nav.locator("a.nx");
    assert.equal(await pv.count(), i ? 1 : 0, order[i]);
    assert.equal(await nx.count(), i < 4 ? 1 : 0, order[i]);
    if (i) assert.equal((await pv.innerText()).trim(), `\u2190 ${i} ${titles[i - 1]}`);
    if (i < 4) assert.equal((await nx.innerText()).trim(), `${i + 2} ${titles[i + 1]} \u2192`);
  }
  await page.goto(base + "sops/#sop-aging-receivables");
  await page.locator("article.sop:not([hidden]) .step-nav a.nx").click();
  await page.waitForFunction(() => document.querySelector("article.sop:not([hidden])").id === "sop-hours-mismatch", null, { timeout: 3000 });
  await ctx.close();
});

test("the checklist uses plain dots, not form-like boxes, and the footer note is on every runbook", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  for (const slug of SLUGS) {
    await page.goto(base + "sops/#sop-" + slug);
    const dot = await page.locator("article.sop:not([hidden]) .checklist li").first().evaluate((e) => { const s = getComputedStyle(e, "::before"); return [s.width, s.height, s.borderTopWidth, s.borderRadius]; });
    assert.deepEqual(dot, ["6px", "6px", "0px", "50%"], slug);
    assert.equal(await page.locator("footer.note").isVisible(), true, slug);
    assert.match(await page.locator("footer.note").innerText(), /Sample company with generated records, made for a portfolio\. Causes and workflows are illustrative\./, slug);
  }
  await ctx.close();
});

test("each runbook shows the expected result under the command, Copy still copies only the command, and the footer says what it is for", async () => {
  const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  for (const slug of SLUGS) {
    await page.goto(base + "sops/#sop-" + slug);
    const art = page.locator("article.sop:not([hidden])");
    assert.match(await art.locator("pre.cmd .ex").innerText(), /^# Expected: [a-z0-9_]+ == 0 -> PASSED$/, slug);
    await art.locator(".copy").click();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "python check.py <database>", slug);
    assert.equal(await art.locator(".copy").innerText(), "Copied ✓", slug);
    await page.waitForFunction((s) => document.querySelector(`#sop-${s} .copy`).textContent === "Copy", slug, { timeout: 3000 });
    assert.deepEqual(await art.locator(".foot h2").allInnerTexts(), ["Escalation & exceptions", "Related"], slug);
  }
  await ctx.close();
});

test("Related references are links to the other runbooks, and the owner wording names a role", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(base + "sops/#sop-data-entry-gap");
  const link = page.locator("article.sop:not([hidden]) .foot a");
  assert.equal(await link.innerText(), "Fault 1, Revenue leak");
  assert.equal(await link.getAttribute("href"), "#sop-revenue-leak");
  await link.click();
  await page.waitForFunction(() => !document.querySelector("#sop-revenue-leak").hidden);
  assert.equal(await page.locator(".side a[aria-current=true]").getAttribute("href"), "#sop-revenue-leak");
  const all = await page.locator("main").evaluate((m) => m.textContent);
  assert.doesNotMatch(all, /whoever looks after/i);
  assert.match(all, /System Admin/);
  // every Fault N reference in a Related block is a link that lands on a real runbook
  for (const slug of SLUGS) {
    await page.goto(base + "sops/#sop-" + slug);
    const refs = await page.locator("article.sop:not([hidden]) .foot div:last-child").evaluate((d) => ({ text: (d.textContent.match(/Fault \d/g) || []).length, links: [...d.querySelectorAll("a")].map((a) => a.getAttribute("href")) }));
    assert.equal(refs.links.length, refs.text, slug);
    for (const href of refs.links) assert.equal(await page.locator(`article${href}`).count(), 1, slug + " -> " + href);
  }
  await ctx.close();
});

test("the header chips and the metadata strip: sample wording, a visible arrow, and the same row height when Owner wraps", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const tops = [];
  for (const slug of SLUGS) {
    await page.goto(base + "sops/#sop-" + slug);
    assert.equal(await page.locator("article.sop:not([hidden]) .pl.prov").innerText(), "Sample workflow");
    const arrow = await page.locator("article.sop:not([hidden]) .pl.delta .arrow").evaluate((e) => getComputedStyle(e).fontWeight);
    assert.equal(arrow, "700");
    // every label (dt) and every value (dd) starts at the same height inside the strip
    tops.push(await page.locator("article.sop:not([hidden]) .meta").evaluate((m) => {
      const rel = (e) => Math.round(e.getBoundingClientRect().top - m.getBoundingClientRect().top);
      return { dt: new Set([...m.querySelectorAll("dt")].map(rel)).size, dd: new Set([...m.querySelectorAll("dd")].map(rel)).size, chip: m.querySelector("code.chk").className };
    }));
  }
  for (const t of tops) { assert.equal(t.dt, 1); assert.equal(t.dd, 1); assert.equal(t.chip, "chk"); }
  await ctx.close();
});

test("the Reports page: four reports, tie-outs balance on fixed data and show two unbalanced on problem data, CSV links, no sideways scroll", async () => {
  for (const w of [390, 1280]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + "reports/");
    assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Reports");
    assert.equal(await page.locator(".crumb .pb", { hasText: "Dashboard" }).getAttribute("href"), "../index.html");
    assert.equal(await page.locator("h1").count(), 1);
    assert.deepEqual(await page.locator("section.rep:not(#report-vs-sql) h2").allInnerTexts(),
      ["Service Recommendations Not Yet Quoted", "Technician Comments Log", "Discounts Given", "Contract Visit Schedule"]);
    const lib = (v) => JSON.parse(fs.readFileSync(path.join(site, "..", "output", `reports_${v}.json`), "utf8")).reports.flatMap((r) => r.tie_outs);
    const bad = lib("problem").filter((t) => !t.ok).length;
    assert.equal(bad, 2, "two tie-outs are unbalanced on the problem data");
    assert.equal(await page.locator(".st.bad").count(), bad);
    assert.equal(await page.locator(".st.ok").count(), lib("fixed").length + lib("problem").length - bad);
    // never colour alone: every status has words
    for (const s of await page.locator(".st").all()) assert.match(await s.innerText(), /Balanced|Unbalanced/);
    assert.equal(await page.locator("a[download]").count(), 4);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    await page.click("#aboutBtn");
    assert.ok(await page.locator("#drawer").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(!(await page.locator("#drawer").isVisible()));
    const text = (await page.locator("main").innerText()).toLowerCase();
    assert.ok(!text.includes("planted"));
    await ctx.close();
  }
});

test("every page links to all the others: Dashboard, SOPs, Reports, Cross-Check, Morning Brief, Renewals, Print Preview, Billing Check and Equipment Map", async () => {
  const all = { Dashboard: "index.html", SOPs: "sops/", Reports: "reports/", "Cross-Check": "crosscheck/", "Morning Brief": "brief/", Renewals: "renewals/", "Print Preview": "printform/", "Billing Check": "billing-check/", "Equipment Map": "equipment/" };
  const dirs = { Dashboard: "", SOPs: "sops/", Reports: "reports/", "Cross-Check": "crosscheck/", "Morning Brief": "brief/", Renewals: "renewals/", "Print Preview": "printform/", "Billing Check": "billing-check/", "Equipment Map": "equipment/" };
  for (const here of Object.keys(all)) {
    const hrefs = Object.fromEntries(Object.entries(all).filter(([n]) => n !== here).map(([n, h]) => [n, here === "Dashboard" ? h : n === "Dashboard" ? "../index.html" : "../" + h]));
    const url = dirs[here];
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(base + url);
    assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), here);
    for (const [name, href] of Object.entries(hrefs)) assert.equal(await page.locator(".crumb .pb", { hasText: name }).first().getAttribute("href"), href, `${here} -> ${name}`);
    await ctx.close();
  }
});

test("the report CSV downloads match the page's row counts", async () => {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.goto(base + "reports/");
  const fixed = JSON.parse(fs.readFileSync(path.join(site, "..", "output", "reports_fixed.json"), "utf8")).reports;
  assert.deepEqual(fixed.map((r) => r.rows.length), [50, 1091, 140, 55]);
  for (const r of fixed) {
    const res = await page.request.get(base + `reports/${r.id}.csv`);
    assert.equal(res.status(), 200);
    const body = (await res.text()).trim();
    assert.ok(body.startsWith(r.columns.join(",")) || body.startsWith(`"${r.columns[0]}`), r.id);
    assert.equal(body.split("\n").length - 1 >= r.rows.length, true, r.id);
  }
  await ctx.close();
});

test("the Reports page shows the report-versus-SQL example: the command copies, the four known differences are listed", async () => {
  const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(base + "reports/");
  const sec = page.locator("#report-vs-sql");
  const result = await sec.locator("[aria-label='Result of the check'] pre").innerText();
  assert.match(result, /DIFFERENT: 1 missing, 1 extra, 2 differing values, 0 duplicates\./);
  for (const k of ["REC0010", "REC0036", "REC0076", "REC9999"]) assert.ok(result.includes(k), k);
  await sec.locator(".copy").click();
  await page.waitForFunction(() => document.querySelector("#report-vs-sql .copy").textContent === "Copied \u2713", null, { timeout: 3000 });
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "python reportcheck.py examples/unquoted_stale.csv examples/unquoted.sql --db data/fixed/applecroft_fixed.sqlite");
  await ctx.close();
});

test("the Cross-Checker page: a sample loads, lines are marked Pass or Fail in words, totals say Balanced or Unbalanced, red lines download, nothing overflows", async () => {
  for (const w of [390, 1280]) {
    const ctx = await browser.newContext({ acceptDownloads: true, viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    const requests = [];
    page.on("request", (r) => requests.push(r.method() + " " + r.url()));
    await page.goto(base + "crosscheck/");
    assert.equal(await page.locator(".crumb .pb[aria-current=page]").innerText(), "Cross-Check");
    assert.equal(await page.locator("h1").count(), 1);
    assert.equal(await page.locator("#dl").isDisabled(), true, "nothing to download before a check");
    // sample 1: work orders from the problem data (the 11 seeded gaps)
    await page.click("#sample");
    await page.locator("#summary").waitFor();
    assert.match(await page.locator("#summary").innerText(), /^\d+ lines checked: \d+ Pass, 11 Fail\.$/);
    assert.equal(await page.locator("#kind").inputValue(), "work_orders");
    assert.equal(await page.locator(".st.ok").count(), 2, "both totals balance");
    assert.equal(await page.locator("#lines tbody tr").count(), 11, "only the failing lines show at first");
    for (const c of await page.locator("#lines td.fail, #lines td.pass").all()) assert.match(await c.innerText(), /Fail|Pass/);
    await page.uncheck("#onlyred");
    assert.ok((await page.locator("#lines tbody tr").count()) > 11);
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dl")]);
    assert.equal(dl.suggestedFilename(), "red-lines.csv");
    const body = fs.readFileSync(await dl.path(), "utf8").trim().split("\n");
    assert.equal(body.length, 12);
    assert.ok(body[0].endsWith(",reasons"));
    // sample 2: invoices, with an unbalanced total
    await page.click("#sample");
    await page.locator("#summary").filter({ hasText: "40 lines checked: 37 Pass, 3 Fail." }).waitFor();
    assert.equal(await page.locator(".st.bad").count(), 1);
    assert.match(await page.locator(".st.bad").innerText(), /Unbalanced/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `width ${w}`);
    assert.deepEqual(requests.filter((r) => !r.startsWith("GET ")), [], "nothing is sent anywhere");
    await ctx.close();
  }
});

test("the Cross-Checker reads a chosen file in the browser, and says so plainly when the columns are wrong or the file is empty", async () => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(base + "crosscheck/");
  await page.setInputFiles("#file", path.join(site, "..", "data", "problem", "csv", "work_orders.csv"));
  await page.locator("#summary").filter({ hasText: "2449 lines checked: 2438 Pass, 11 Fail." }).waitFor();
  await page.setInputFiles("#file", { name: "x.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") });
  await page.locator("#out .err").filter({ hasText: "Choose what this export is" }).waitFor();
  await page.selectOption("#kind", "invoices");
  await page.click("#run");
  assert.match(await page.locator("#out .err").innerText(), /missing the columns invoice_id/);
  await page.setInputFiles("#file", { name: "e.csv", mimeType: "text/csv", buffer: Buffer.from("") });
  await page.locator("#out .err").filter({ hasText: "That file is empty." }).waitFor();
  await ctx.close();
});
