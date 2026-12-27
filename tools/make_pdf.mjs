// Prints output/applecroft_report.html to a PDF with Chromium (Playwright).
//   node tools/make_pdf.mjs <in.html> <out.pdf>      (after `npm ci`)
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const [, , input, output] = process.argv;
let chromium;
try { ({ chromium } = require("playwright")); }
catch { console.log("Playwright not found: open " + input + " in a browser and print it to PDF."); process.exit(0); }

const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(path.resolve(input)).href);
await page.evaluate(() => document.fonts.ready);
await page.pdf({ path: output, format: "Letter", printBackground: true, preferCSSPageSize: true });
await browser.close();
console.log("wrote " + output);
