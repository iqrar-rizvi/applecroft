/* Cross-checker logic: parse a CSV export, check every line against a few rules, and compare the file with the totals it should tie to.
   No libraries, nothing is sent anywhere. Used by the page and by tests/crosscheck.test.mjs. */
(function (root) {
  "use strict";

  function parseCSV(text) {
    var rows = [], row = [], cell = "", q = false, i = 0;
    text = String(text).replace(/^\uFEFF/, "");
    for (; i < text.length; i++) {
      var c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c;
      } else if (c === '"') q = true;
      else if (c === ",") { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(cell); cell = ""; rows.push(row); row = [];
      } else cell += c;
    }
    if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
    return rows.filter(function (r) { return r.some(function (v) { return v.trim() !== ""; }); });
  }

  // A cell that starts with = @ or a sign followed by something that is not a number would run as a formula in Excel: a leading ' keeps it text.
  function safe(v) { return /^[=@]/.test(v) || (/^[+-]/.test(v) && !NUM.test(v)) ? "'" + v : v; }
  function csvCell(v) { v = String(v == null ? "" : v); v = safe(v); return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  function toCSV(header, rows) { return [header].concat(rows).map(function (r) { return r.map(csvCell).join(","); }).join("\n") + "\n"; }

  var NUM = /^[+-]?\$?(?:(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d*)(?:\.\d+)?|0?\.\d+)$/;
  function num(v) { v = String(v == null ? "" : v).trim(); return NUM.test(v) ? parseFloat(v.replace(/[,$]/g, "")) : null; }
  function close(a, b) { return Math.abs(a - b) <= 0.0101; }
  function isDate(v) { return /^\d{4}-\d{2}-\d{2}$/.test(v) && !isNaN(Date.parse(v + "T00:00:00Z")); }
  function status(v) { return String(v == null ? "" : v).trim().toLowerCase(); }
  function blank(v) { return v == null || String(v).trim() === ""; }
  function round2(x) { return Math.round((x + 1e-9) * 100) / 100; }
  function money(x) { return x.toLocaleString("en-CA", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

  /* A rule set: the columns it needs, a rule for each line, and the totals the file should tie to. */
  var RULESETS = {
    invoices: {
      label: "Invoices",
      needs: ["invoice_id", "invoice_date", "due_date", "subtotal", "tax", "total"],
      rules: function (r) {
        var out = [], s = num(r.subtotal), t = num(r.tax), g = num(r.total);
        if (s === null || t === null || g === null) return ["A subtotal, tax or total is missing or is not a number"];
        if (!close(t, round2(s * 0.13))) out.push("Tax should be 13 percent of the subtotal (" + money(round2(s * 0.13)) + ", not " + money(t) + ")");
        if (!close(g, s + t)) out.push("Total should be subtotal plus tax (" + money(round2(s + t)) + ", not " + money(g) + ")");
        if (!isDate(r.invoice_date) || !isDate(r.due_date)) out.push("The invoice date or due date is missing or not written as YYYY-MM-DD");
        else if (r.due_date < r.invoice_date) out.push("Due date is before the invoice date");
        return out;
      },
      unique: "invoice_id",
      controls: [
        { id: "lines", label: "Lines in the export", compute: function (rows) { return rows.length; } },
        { id: "total", label: "Sum of Total ($)", compute: function (rows) { return round2(rows.reduce(function (a, r) { return a + (num(r.total) || 0); }, 0)); } }
      ]
    },
    work_orders: {
      label: "Work Orders",
      needs: ["wo_id", "status", "technician_id", "service_item_id", "opened_date", "completed_date"],
      rules: function (r) {
        var out = [];
        if (status(r.status) === "completed") {
          if (blank(r.technician_id)) out.push("Completed job has no technician");
          if (blank(r.service_item_id)) out.push("Completed job has no service item");
          if (!isDate(r.completed_date) || !isDate(r.opened_date)) out.push("The opened or completed date is missing or not written as YYYY-MM-DD");
          else if (r.completed_date < r.opened_date) out.push("Completed before it was opened");
        }
        return out;
      },
      unique: "wo_id",
      controls: [
        { id: "lines", label: "Lines in the export", compute: function (rows) { return rows.length; } },
        { id: "completed", label: "Completed jobs", compute: function (rows) { return rows.filter(function (r) { return status(r.status) === "completed"; }).length; } }
      ]
    },
    contracts: {
      label: "Service Contracts",
      needs: ["contract_id", "start_date", "end_date", "annual_price", "visits_included"],
      rules: function (r) {
        var out = [], p = num(r.annual_price), v = num(r.visits_included);
        if (p === null || p <= 0) out.push("Annual price must be more than zero");
        if (v === null || v < 1) out.push("A contract must include at least one visit");
        if (!isDate(r.start_date) || !isDate(r.end_date)) out.push("The start or end date is missing or not written as YYYY-MM-DD");
        else if (r.end_date <= r.start_date) out.push("End date must be after the start date");
        return out;
      },
      unique: "contract_id",
      controls: [
        { id: "lines", label: "Lines in the export", compute: function (rows) { return rows.length; } },
        { id: "price", label: "Sum of Annual Price ($)", compute: function (rows) { return round2(rows.reduce(function (a, r) { return a + (num(r.annual_price) || 0); }, 0)); } }
      ]
    }
  };

  function norm(h) { return String(h).trim().toLowerCase().replace(/\s+/g, "_"); }

  function detect(header) {
    var cols = header.map(norm), best = null;
    Object.keys(RULESETS).forEach(function (k) {
      if (RULESETS[k].needs.every(function (n) { return cols.indexOf(n) > -1; })) best = best || k;
    });
    return best;
  }

  /* Returns {ok, error?, lines:[{n, row, reasons}], red, green, controls:[{id,label,expected,actual,ok}], redCSV} */
  function run(kind, header, body, expected) {
    var rs = RULESETS[kind];
    if (!rs) return { ok: false, error: "Choose what this export is." };
    var cols = header.map(norm), missing = rs.needs.filter(function (n) { return cols.indexOf(n) < 0; });
    if (missing.length) return { ok: false, error: "This file is missing the column" + (missing.length > 1 ? "s " : " ") + missing.join(", ") + "." };
    body = body.map(function (r) { var p = r.slice(0, header.length); while (p.length < header.length) p.push(""); return p; });  // every row is as wide as the header
    var objs = body.map(function (r) { var o = {}; cols.forEach(function (c, i) { o[c] = r[i]; }); return o; });
    var seen = new Map(), lines = objs.map(function (o, i) {
      var reasons = rs.rules(o), id = o[rs.unique];
      if (blank(id)) reasons.push("The " + rs.unique + " is blank");
      else if (seen.has(id)) reasons.push("The same " + rs.unique + " appears again (first on line " + seen.get(id) + ")");
      else seen.set(id, i + 2);
      return { n: i + 2, row: body[i], reasons: reasons };
    });
    var red = lines.filter(function (l) { return l.reasons.length; });
    var controls = rs.controls.map(function (c) {
      var actual = c.compute(objs), typed = expected && expected[c.id] !== undefined ? String(expected[c.id]).trim() : "";
      if (typed === "") return { id: c.id, label: c.label, actual: actual, expected: null, ok: null };
      var exp = num(typed);
      if (exp === null) return { id: c.id, label: c.label, actual: actual, expected: null, typed: typed, ok: false, note: "\u201c" + typed + "\u201d is not a number" };
      return { id: c.id, label: c.label, actual: actual, expected: exp, ok: close(actual, exp) };
    });
    var redRows = red.map(function (l) { return l.row.concat([l.reasons.join("; ")]); });
    return { ok: true, lines: lines, red: red.length, green: lines.length - red.length, controls: controls, redCSV: toCSV(header.concat(["reasons"]), redRows) };
  }

  root.CrossCheck = { parseCSV: parseCSV, toCSV: toCSV, run: run, detect: detect, RULESETS: RULESETS, num: num };
  if (typeof module !== "undefined" && module.exports) module.exports = root.CrossCheck;
})(typeof window !== "undefined" ? window : globalThis);
