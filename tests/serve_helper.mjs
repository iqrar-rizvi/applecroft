// A tiny static server for the page tests of the newer pages. It serves site/ on a free port.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const site = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "site");
const TYPES = { ".html": "text/html", ".json": "application/json", ".woff2": "font/woff2", ".css": "text/css", ".js": "text/javascript", ".csv": "text/csv" };

export async function startServer() {
  const server = http.createServer((req, res) => {
    const url = req.url.split("?")[0];
    let file = path.join(site, url === "/" ? "index.html" : url);
    if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, "index.html");
    if (!file.startsWith(site) || !fs.existsSync(file)) { res.statusCode = 404; return res.end("not found"); }
    res.setHeader("content-type", TYPES[path.extname(file)] || "text/plain");
    res.end(fs.readFileSync(file));
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  return { server, base: `http://127.0.0.1:${server.address().port}/` };
}
