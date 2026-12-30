/* Billing Data Checker logic: four plain rules over the exports of a service-billing system, with no libraries and nothing sent anywhere.
   Used by the page and by tests/billing.test.mjs. The exports are the Applecroft tables: job materials, job labour, work orders and service contracts.
     codes    a code (an id or a part number) holds a character it should not: a space, a symbol, an invisible or non-English letter
     quantity a quantity or a number of hours that is negative, or not a number
     dates    work done outside the dates of the contract it was done under
     orphans  a job line whose work order is not in the work orders file, or a work order whose contract is not in the contracts file
   Everything here is mock. */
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

  function norm(h) { return String(h).trim().toLowerCase().replace(/\s+/g, "_"); }
  function blank(v) { return v == null || String(v).trim() === ""; }
  var NUM = /^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/;
  function isDate(v) { return /^\d{4}-\d{2}-\d{2}$/.test(v) && !isNaN(Date.parse(v + "T00:00:00Z")) && new Date(v + "T00:00:00Z").toISOString().slice(0, 10) === v; }

  /* The four exports, found by their column names. codes: the columns that hold a code; optional ones may be blank. */
  var TABLES = {
    materials: { label: "Job materials", file: "wo_materials", needs: ["material_id", "wo_id", "part_no", "quantity"], codes: ["material_id", "wo_id", "part_no"], optional: [], qty: "quantity", key: "material_id" },
    labour: { label: "Job labour", file: "wo_labour", needs: ["labour_id", "wo_id", "work_date", "hours"], codes: ["labour_id", "wo_id", "technician_id"], optional: ["technician_id"], qty: "hours", key: "labour_id" },
    work_orders: { label: "Work orders", file: "work_orders", needs: ["wo_id", "contract_id", "opened_date", "completed_date", "status"], codes: ["wo_id", "customer_id", "service_item_id", "technician_id", "contract_id"], optional: ["service_item_id", "technician_id", "contract_id"], key: "wo_id" },
    contracts: { label: "Service contracts", file: "service_contracts", needs: ["contract_id", "start_date", "end_date"], codes: ["contract_id", "customer_id"], optional: [], key: "contract_id" }
  };
  var RULES = [
    { id: "codes", label: "Codes hold only letters, digits and hyphens", needs: [] },
    { id: "quantity", label: "Quantities and hours are zero or more", needs: [] },
    { id: "dates", label: "Work is inside the dates of its contract", needs: ["work_orders", "contracts"] },
    { id: "orphans", label: "Every line has its parent", needs: [] }
  ];

  function detect(header) {
    var cols = header.map(norm), found = null;
    Object.keys(TABLES).forEach(function (k) {
      if (!found && TABLES[k].needs.every(function (n) { return cols.indexOf(n) > -1; })) found = k;
    });
    return found;
  }

  // What is wrong with a code, in words (or "" when it is fine). Spaces at the ends and inside, symbols and look-alike letters are all caught.
  function strayWhy(v) {
    if (/^[A-Za-z0-9-]+$/.test(v)) return "";
    var ch = [];
    String(v).split("").forEach(function (c) {
      if (/[A-Za-z0-9-]/.test(c) || ch.some(function (x) { return x.c === c; })) return;
      var code = c.charCodeAt(0), name = c === " " ? "a space" : c === "\u00a0" ? "a non-breaking space" : code < 32 || code === 127 ? "a control character" : code > 126 ? "the character " + c + " (U+" + ("0000" + code.toString(16).toUpperCase()).slice(-4) + ")" : "the symbol " + c;
      ch.push({ c: c, name: name });
    });
    return "Holds " + ch.map(function (x) { return x.name; }).join(", ");
  }

  function objectsOf(t) {
    var cols = t.header.map(norm);
    return t.body.map(function (r, i) {
      var o = { _line: i + 2 };
      cols.forEach(function (c, j) { o[c] = r[j] === undefined ? "" : r[j]; });
      return o;
    });
  }

  /* tables: { materials?, labour?, work_orders?, contracts? }, each { header, body }. Returns the four rules with their findings. */
  function run(tables) {
    var have = Object.keys(TABLES).filter(function (k) { return tables[k]; });
    var rows = {};
    have.forEach(function (k) { rows[k] = objectsOf(tables[k]); });
    var f = { codes: [], quantity: [], dates: [], orphans: [] };
    function add(rule, table, o, column, reason) { f[rule].push({ table: TABLES[table].label, line: o._line, column: column, value: o[column], reason: reason }); }

    have.forEach(function (k) {
      var T = TABLES[k];
      rows[k].forEach(function (o) {
        T.codes.forEach(function (c) {
          if (!(c in o)) return;
          if (blank(o[c]) && T.optional.indexOf(c) > -1) return;
          if (blank(o[c])) { add("codes", k, o, c, "The code is blank"); return; }
          var why = strayWhy(o[c]);
          if (why) add("codes", k, o, c, why);
        });
        if (T.qty) {
          var v = o[T.qty];
          if (blank(v) || !NUM.test(String(v).trim())) add("quantity", k, o, T.qty, "Not a number");
          else if (parseFloat(v) < 0) add("quantity", k, o, T.qty, "Negative: " + String(v).trim());
        }
      });
    });

    var wos = rows.work_orders ? new Map(rows.work_orders.map(function (o) { return [o.wo_id.trim(), o]; })) : null;
    var cons = rows.contracts ? new Map(rows.contracts.map(function (o) { return [o.contract_id.trim(), o]; })) : null;

    // orphans: a line whose work order is missing, a work order whose contract is missing
    ["materials", "labour"].forEach(function (k) {
      if (!rows[k] || !wos) return;
      rows[k].forEach(function (o) { if (!blank(o.wo_id) && !wos.has(o.wo_id.trim())) add("orphans", k, o, "wo_id", "No work order " + o.wo_id.trim() + " in the work orders file"); });
    });
    if (rows.work_orders && cons) rows.work_orders.forEach(function (o) { if (!blank(o.contract_id) && !cons.has(o.contract_id.trim())) add("orphans", "work_orders", o, "contract_id", "No contract " + o.contract_id.trim() + " in the contracts file"); });

    // dates: work done (a completed job's completed date, a labour line's work date) must fall between the contract's start and end
    function inside(o, day, column, contractId, table) {
      var c = cons.get(contractId);
      if (!c) return;
      if (!isDate(day)) { add("dates", table, o, column, "The date is not written as YYYY-MM-DD"); return; }
      if (!isDate(c.start_date) || !isDate(c.end_date)) return;
      if (day < c.start_date) add("dates", table, o, column, "Before contract " + contractId + " starts on " + c.start_date);
      else if (day > c.end_date) add("dates", table, o, column, "After contract " + contractId + " ends on " + c.end_date);
    }
    if (rows.work_orders && cons) {
      rows.work_orders.forEach(function (o) {
        if (blank(o.contract_id) || String(o.status).trim().toLowerCase() !== "completed") return;
        inside(o, String(o.completed_date).trim(), "completed_date", o.contract_id.trim(), "work_orders");
      });
      if (rows.labour && wos) rows.labour.forEach(function (o) {
        var w = wos.get(String(o.wo_id).trim());
        if (w && !blank(w.contract_id)) inside(o, String(o.work_date).trim(), "work_date", w.contract_id.trim(), "labour");
      });
    }

    var rules = RULES.map(function (r) {
      var missing = r.needs.filter(function (n) { return !tables[n]; });
      var na = missing.length > 0;
      if (r.id === "orphans") na = !((rows.materials || rows.labour) && wos) && !(rows.work_orders && cons);
      if (r.id === "quantity") na = !(rows.materials || rows.labour);
      if (r.id === "codes") na = have.length === 0;
      var why = "";
      if (na) why = r.id === "dates" ? "Needs the work orders and the contracts files." : r.id === "orphans" ? "Needs a job lines file with the work orders file, or the work orders with the contracts file." : r.id === "quantity" ? "Needs the job materials or the job labour file." : "Load at least one file.";
      return { id: r.id, label: r.label, state: na ? "na" : f[r.id].length ? "fail" : "pass", why: why, findings: na ? [] : f[r.id] };
    });
    var total = rules.reduce(function (a, r) { return a + r.findings.length; }, 0);
    var rowsChecked = have.reduce(function (a, k) { return a + rows[k].length; }, 0);
    return { loaded: have.map(function (k) { return { id: k, label: TABLES[k].label, rows: rows[k].length }; }), rules: rules, total: total, rowsChecked: rowsChecked, csv: toCSV(rules) };
  }

  function csvCell(v) { v = String(v == null ? "" : v); if (/^[\t\r]/.test(v) || (/^[=@+\-]/.test(v) && !NUM.test(v))) v = "'" + v; return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  function toCSV(rules) {
    var out = [["rule", "file", "line", "column", "value", "reason"]];
    rules.forEach(function (r) { r.findings.forEach(function (x) { out.push([r.id, x.table, x.line, x.column, x.value, x.reason]); }); });
    return out.map(function (r) { return r.map(csvCell).join(","); }).join("\n") + "\n";
  }

  root.BillingCheck = { parseCSV: parseCSV, detect: detect, run: run, strayWhy: strayWhy, TABLES: TABLES, RULES: RULES };
  if (typeof module !== "undefined" && module.exports) module.exports = root.BillingCheck;
})(typeof window !== "undefined" ? window : globalThis);
