/* Equipment Age and Warranty Map logic. No page code here, so the same file runs in the browser and in the Node tests.
   For each piece of installed equipment: how old it is, when its warranty ends, and whether the customer should get a call.
   The warranty length for each kind of equipment is a mock rule (WARRANTY_YEARS), and "today" is the date the mock data stops (AS_OF).
   Everything here is mock. */
(function (root) {
  "use strict";

  var AS_OF = "2025-12-31";
  var WARRANTY_YEARS = { "furnace": 10, "boiler": 10, "heat pump": 10, "water heater": 6, "central air": 5, "split system": 5, "rooftop unit": 5, "make-up air unit": 5 };
  var STATUSES = [
    { id: "expired", label: "Expired" },
    { id: "d90", label: "Ends in 90 days" },
    { id: "d365", label: "Ends in 12 months" },
    { id: "covered", label: "Covered" }
  ];
  var BANDS = [
    { id: "0-4", label: "0 to 4 years", min: 0, max: 4 },
    { id: "5-9", label: "5 to 9 years", min: 5, max: 9 },
    { id: "10-14", label: "10 to 14 years", min: 10, max: 14 },
    { id: "15+", label: "15 years or more", min: 15, max: 999 }
  ];
  var OLD_YEARS = 15;

  function day(s) { var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ""); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) : NaN; }
  function between(a, b) { return Math.round((day(b) - day(a)) / 86400000); }
  function iso(ms) { return new Date(ms).toISOString().slice(0, 10); }
  // Years are added to the calendar date; 29 February in a year with no 29 February becomes 28 February.
  function addYears(s, n) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s), y = +m[1] + n, mo = +m[2], d = +m[3];
    var last = new Date(Date.UTC(y, mo, 0)).getUTCDate();
    return iso(Date.UTC(y, mo - 1, Math.min(d, last)));
  }
  // Whole years from the install date to the as-of date (the birthday rule).
  function ageYears(install, asOf) {
    var a = +install.slice(0, 4), b = +asOf.slice(0, 4), n = b - a;
    return install.slice(5) > asOf.slice(5) ? n - 1 : n;
  }

  function status(daysLeft) { return daysLeft < 0 ? "expired" : daysLeft <= 90 ? "d90" : daysLeft <= 365 ? "d365" : "covered"; }
  function band(age) { for (var i = 0; i < BANDS.length; i++) if (age >= BANDS[i].min && age <= BANDS[i].max) return BANDS[i].id; return null; }

  // Why to call, first reason that applies. Returns "" when there is none.
  function why(row) {
    if (row.status === "d90") return "Warranty ends in " + row.daysLeft + (row.daysLeft === 1 ? " day" : " days") + ": offer a check-up before it ends";
    if (row.status === "expired" && -row.daysLeft <= 365) return "Warranty ended " + (-row.daysLeft) + (row.daysLeft === -1 ? " day" : " days") + " ago: offer a service plan";
    if (row.age >= OLD_YEARS) return "Over " + OLD_YEARS + " years old: offer a replacement quote";
    return "";
  }

  /* items: [{ id, customer, city, type, make, model, install_date, last_service }]. Items with a bad date or an unknown kind are returned in `skipped` with the reason. */
  function build(items, asOf) {
    asOf = asOf || AS_OF;
    var rows = [], skipped = [];
    (items || []).forEach(function (it) {
      var years = WARRANTY_YEARS[String(it.type || "").toLowerCase()];
      if (isNaN(day(it.install_date))) { skipped.push({ id: it.id, reason: "The install date is missing or not written as YYYY-MM-DD" }); return; }
      if (years === undefined) { skipped.push({ id: it.id, reason: "No warranty rule for " + (it.type || "a blank type") }); return; }
      if (day(it.install_date) > day(asOf)) { skipped.push({ id: it.id, reason: "The install date is after " + asOf }); return; }
      var end = addYears(it.install_date, years), left = between(asOf, end), age = ageYears(it.install_date, asOf);
      var row = { id: it.id, customer: it.customer, city: it.city, type: it.type, make: it.make, model: it.model, install_date: it.install_date, last_service: it.last_service || "", years: years, age: age, band: band(age), warranty_end: end, daysLeft: left, status: status(left) };
      row.call = why(row);
      rows.push(row);
    });
    var matrix = {};
    BANDS.forEach(function (b) { matrix[b.id] = {}; STATUSES.forEach(function (s) { matrix[b.id][s.id] = 0; }); });
    var totals = {};
    STATUSES.forEach(function (s) { totals[s.id] = 0; });
    rows.forEach(function (r) { matrix[r.band][r.status]++; totals[r.status]++; });
    return { asOf: asOf, rows: rows, skipped: skipped, matrix: matrix, totals: totals, toCall: rows.filter(function (r) { return r.call; }).length };
  }

  // The call list: only rows with a reason, soonest warranty end first, then the oldest, then the id.
  function callList(rows) {
    return rows.filter(function (r) { return r.call; }).sort(function (a, b) { return a.warranty_end < b.warranty_end ? -1 : a.warranty_end > b.warranty_end ? 1 : b.age - a.age || (a.id < b.id ? -1 : 1); });
  }

  function filter(rows, f) {
    f = f || {};
    return rows.filter(function (r) {
      return (!f.status || r.status === f.status) && (!f.band || r.band === f.band) && (!f.type || r.type === f.type) && (!f.onlyCall || r.call);
    }).sort(function (a, b) { return a.warranty_end < b.warranty_end ? -1 : a.warranty_end > b.warranty_end ? 1 : a.id < b.id ? -1 : 1; });
  }

  function cell(v) { v = String(v == null ? "" : v); if (/^[=@+\-\t\r]/.test(v)) v = "'" + v; return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  var COLS = [["id", "Item"], ["customer", "Customer"], ["city", "City"], ["type", "Equipment"], ["make", "Make"], ["model", "Model"], ["install_date", "Installed"], ["age", "Age (years)"], ["warranty_end", "Warranty ends"], ["status", "Warranty"], ["last_service", "Last service"], ["call", "Why call"]];
  function toCSV(rows) {
    var label = {}; STATUSES.forEach(function (s) { label[s.id] = s.label; });
    return [COLS.map(function (c) { return c[1]; })].concat(rows.map(function (r) { return COLS.map(function (c) { return c[0] === "status" ? label[r.status] : r[c[0]]; }); })).map(function (r) { return r.map(cell).join(","); }).join("\n") + "\n";
  }

  root.EquipmentMap = { AS_OF: AS_OF, WARRANTY_YEARS: WARRANTY_YEARS, STATUSES: STATUSES, BANDS: BANDS, OLD_YEARS: OLD_YEARS, build: build, callList: callList, filter: filter, toCSV: toCSV, addYears: addYears, ageYears: ageYears, status: status, band: band, between: between, COLS: COLS };
  if (typeof module !== "undefined" && module.exports) module.exports = root.EquipmentMap;
})(typeof window !== "undefined" ? window : globalThis);
