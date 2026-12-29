/* Print-Form Previewer logic. No page code here, so the same file runs in the browser and in the Node tests.
   A template is plain text with placeholders:
     {{name}}            the value, as written
     {{name!}}           required: it must not be empty
     {{name:20}}         a field 20 characters wide (a longer value is cut off, a shorter one is padded)
     {{name:>10}}        right-aligned in 10 characters
     {{name|money}}      two decimals; {{name|date}} must be yyyy-mm-dd; {{name|upper}} capitals
   A line holding only {{#items}} starts a repeated block; a line holding only {{/items}} ends it.
   Everything here is made up. */
(function (root) {
  'use strict';
  var LINES_PER_PAGE = 40;
  var TAX_RATE = 0.13;
  var TOKEN = /\{\{([^{}]*)\}\}/g;
  var SPEC = /^\s*(#|\/)?\s*([A-Za-z_][A-Za-z0-9_.]*)\s*(!)?\s*(?::\s*(>)?\s*(\d+))?\s*(?:\|\s*([A-Za-z]+))?\s*$/;
  var FILTERS = { money: 1, date: 1, upper: 1 };
  var RULES = [
    ['syntax', 'The template reads correctly'],
    ['missing', 'Every placeholder has data'],
    ['required', 'Required fields are filled'],
    ['cut', 'Nothing is cut off'],
    ['date', 'Dates are written yyyy-mm-dd'],
    ['money', 'Money is a number'],
    ['totals', 'The totals add up'],
    ['pages', 'The form fits on one page'],
    ['unused', 'Every data field is used']
  ];

  function num(v) { return (typeof v === 'number' && isFinite(v)) || (typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v.trim())); }
  function isDate(s) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
    var d = new Date(s + 'T00:00:00Z');
    return !isNaN(d) && d.toISOString().slice(0, 10) === s;
  }
  function cents(x) { return Math.round(x * 100 + 1e-9) / 100; }

  function parseTemplate(text) {
    var errors = [], nodes = [], open = null;
    String(text).replace(/\r?\n$/, '').split(/\r?\n/).forEach(function (raw, i) {
      var n = i + 1, line = raw;
      var stripped = line.replace(TOKEN, '');
      if (/[{}]/.test(stripped)) { errors.push('Line ' + n + ': a { or } has no partner.'); }
      var parts = [], last = 0, m, marker = null;
      TOKEN.lastIndex = 0;
      while ((m = TOKEN.exec(line)) !== null) {
        var s = SPEC.exec(m[1]);
        if (!s) { errors.push('Line ' + n + ': cannot read the placeholder {{' + m[1].trim() + '}}.'); continue; }
        if (s[6] && !FILTERS[s[6].toLowerCase()]) { errors.push('Line ' + n + ': {{' + m[1].trim() + '}} uses an unknown filter "' + s[6] + '". Use money, date or upper.'); continue; }
        if (s[1]) {
          if (line.trim() !== m[0]) { errors.push('Line ' + n + ': {{' + (s[1] === '#' ? '#' : '/') + s[2] + '}} must be alone on its line.'); continue; }
          marker = { kind: s[1], name: s[2] };
          continue;
        }
        if (m.index > last) parts.push({ text: line.slice(last, m.index) });
        parts.push({ field: s[2], required: !!s[3], right: !!s[4], width: s[5] ? parseInt(s[5], 10) : null, filter: s[6] ? s[6].toLowerCase() : null, raw: m[0] });
        last = m.index + m[0].length;
      }
      if (marker) {
        if (marker.kind === '#') {
          if (open) { errors.push('Line ' + n + ': blocks cannot be nested; {{#' + open.name + '}} is still open.'); return; }
          open = { type: 'block', name: marker.name, start: n, lines: [] };
          nodes.push(open);
        } else {
          if (!open || open.name !== marker.name) { errors.push('Line ' + n + ': {{/' + marker.name + '}} closes a block that was not opened.'); return; }
          open = null;
        }
        return;
      }
      if (last < line.length) parts.push({ text: line.slice(last) });
      var node = { type: 'line', n: n, parts: parts };
      if (open) open.lines.push(node); else nodes.push(node);
    });
    if (open) errors.push('Line ' + open.start + ': {{#' + open.name + '}} is never closed.');
    return { nodes: nodes, errors: errors };
  }

  function parseData(text) {
    var d;
    try { d = JSON.parse(text); } catch (e) { return { ok: false, error: 'The data is not valid JSON: ' + e.message }; }
    if (!d || typeof d !== 'object' || Array.isArray(d)) return { ok: false, error: 'The data must be one JSON object, for example {"customer": "A. Name"}.' };
    return { ok: true, data: d };
  }

  function lookup(path, scopes) {
    for (var s = 0; s < scopes.length; s++) {
      var cur = scopes[s], ok = true, keys = path.split('.');
      for (var k = 0; k < keys.length; k++) {
        if (cur !== null && typeof cur === 'object' && Object.prototype.hasOwnProperty.call(cur, keys[k])) cur = cur[keys[k]]; else { ok = false; break; }
      }
      if (ok) return { found: true, value: cur, scope: s };
    }
    return { found: false };
  }

  function run(templateText, dataText) {
    var rules = RULES.map(function (r) { return { id: r[0], label: r[1], status: 'pass', detail: [] }; });
    var R = {}; rules.forEach(function (r) { R[r.id] = r; });
    function fail(id, msg) { R[id].status = 'fail'; if (R[id].detail.indexOf(msg) < 0) R[id].detail.push(msg); }
    var t = parseTemplate(templateText), d = parseData(dataText);
    if (t.errors.length || !d.ok) {
      t.errors.forEach(function (e) { fail('syntax', e); });
      if (!d.ok) fail('syntax', d.error);
      rules.forEach(function (r) { if (r.id !== 'syntax') { r.status = 'na'; r.detail = ['Not checked until the template and the data both read.']; } });
      return { ok: false, rules: rules, pages: [], lineCount: 0, failed: 1 };
    }
    var data = d.data, used = {}, lines = [];

    function field(p, scopes, n) {
      var f = lookup(p.field, scopes), text;
      if (f.found && f.scope === scopes.length - 1) used[p.field.split('.')[0]] = true;  // only a value that came from the data itself, not from a row, counts as used
      if (!f.found) { fail('missing', 'Line ' + n + ': {{' + p.field + '}} has no value in the data.'); return '[' + p.field + '?]'; }
      var v = f.value;
      text = v === null || v === undefined ? '' : String(v);
      if (p.required && text.trim() === '') fail('required', 'Line ' + n + ': ' + p.field + ' is required but empty.');
      if (p.filter === 'money' && text !== '') {
        if (num(v)) text = Number(v).toFixed(2); else fail('money', 'Line ' + n + ': ' + p.field + ' is "' + text + '", which is not a number.');
      } else if (p.filter === 'upper') text = text.toUpperCase();
      if ((p.filter === 'date' || /_date$/.test(p.field)) && text !== '' && !isDate(text)) fail('date', 'Line ' + n + ': ' + p.field + ' is "' + text + '"; write it as yyyy-mm-dd.');
      if (p.width) {
        if (text.length > p.width) {
          fail('cut', 'Line ' + n + ': ' + p.field + ' is ' + text.length + ' characters but the field holds ' + p.width + ', so it prints as "' + text.slice(0, p.width - 1) + '\u2026".');
          text = text.slice(0, p.width - 1) + '\u2026';
        }
        text = p.right ? text.padStart(p.width) : text.padEnd(p.width);
      }
      return text;
    }
    function renderLine(node, scopes) {
      return node.parts.map(function (p) { return p.field ? field(p, scopes, node.n) : p.text; }).join('').replace(/\s+$/, '');
    }
    t.nodes.forEach(function (node) {
      if (node.type === 'line') { lines.push(renderLine(node, [data])); return; }
      used[node.name] = true;
      var f = lookup(node.name, [data]);
      if (!f.found) { fail('missing', 'Line ' + node.start + ': the list ' + node.name + ' is not in the data.'); return; }
      if (!Array.isArray(f.value)) { fail('missing', 'Line ' + node.start + ': ' + node.name + ' must be a list of rows.'); return; }
      f.value.forEach(function (row) { node.lines.forEach(function (ln) { lines.push(renderLine(ln, [row, data])); }); });
    });

    // totals: only when the data holds lines and a subtotal
    var items = Array.isArray(data.items) ? data.items : null;
    if (items && 'subtotal' in data && num(data.subtotal)) {
      var sum = cents(items.reduce(function (a, r) { return a + (num(r.qty) && num(r.price) ? Number(r.qty) * Number(r.price) : 0); }, 0));
      var sub = Number(data.subtotal);
      items.forEach(function (r, i) { if (!(num(r.qty) && num(r.price))) fail('totals', 'Row ' + (i + 1) + ' of items: qty or price is not a number, so it cannot be added up.'); });
      if (Math.abs(sum - sub) > 0.005) fail('totals', 'The lines add up to ' + sum.toFixed(2) + ' but the subtotal says ' + sub.toFixed(2) + '.');
      if ('tax' in data && num(data.tax) && Math.abs(Number(data.tax) - cents(sub * TAX_RATE)) > 0.011) fail('totals', 'Tax is ' + Number(data.tax).toFixed(2) + ' but 13 percent of the subtotal is ' + cents(sub * TAX_RATE).toFixed(2) + '.');
      if ('total' in data && num(data.total) && 'tax' in data && num(data.tax) && Math.abs(Number(data.total) - cents(sub + Number(data.tax))) > 0.005) fail('totals', 'The total says ' + Number(data.total).toFixed(2) + ' but subtotal plus tax is ' + cents(sub + Number(data.tax)).toFixed(2) + '.');
    } else if (items && 'subtotal' in data) { fail('totals', 'The subtotal is "' + data.subtotal + '", which is not a number.');
    } else { R.totals.status = 'na'; R.totals.detail = ['This form has no lines and subtotal to add up.']; }

    var pages = [];
    for (var i = 0; i < lines.length; i += LINES_PER_PAGE) pages.push(lines.slice(i, i + LINES_PER_PAGE));
    if (!pages.length) pages.push([]);
    if (pages.length > 1) fail('pages', 'The form is ' + lines.length + ' lines and a page holds ' + LINES_PER_PAGE + ', so it needs ' + pages.length + ' pages.');
    Object.keys(data).forEach(function (k) { if (!used[k]) fail('unused', 'The data field ' + k + ' is not used by the template.'); });

    var failed = rules.filter(function (r) { return r.status === 'fail'; }).length;
    return { ok: true, rules: rules, pages: pages, lineCount: lines.length, failed: failed };
  }

  function toText(result) {
    var out = ['Print Form Check', ''];
    result.rules.forEach(function (r) {
      out.push((r.status === 'pass' ? 'Pass' : r.status === 'fail' ? 'Fail' : 'Not Applicable') + '  ' + r.label);
      r.detail.forEach(function (d) { if (r.status === 'fail') out.push('      ' + d); });
    });
    out.push('', result.failed + ' of ' + result.rules.length + ' rules failed.');
    return out.join('\n') + '\n';
  }

  root.PrintForm = { LINES_PER_PAGE: LINES_PER_PAGE, TAX_RATE: TAX_RATE, RULES: RULES, parseTemplate: parseTemplate, parseData: parseData, run: run, toText: toText, isDate: isDate };
})(typeof globalThis !== 'undefined' ? globalThis : this);
