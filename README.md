# Applecroft Heating and Cooling

A mock heating and cooling company with a year of mock data, five built-in problems, and a script that finds them.

Everything here is synthetic. The company, its software (ServiceLedger), the people, the customers and every number are mock. The causes and fixes written next to each problem are **illustrative**: they show how a problem like this could happen, not what happened anywhere real.

**[Open the page →](https://iqrar-rizvi.github.io/applecroft/)** · **[Print preview →](https://iqrar-rizvi.github.io/applecroft/printform/)** · **[Billing check →](https://iqrar-rizvi.github.io/applecroft/billing-check/)** · **[Equipment map →](https://iqrar-rizvi.github.io/applecroft/equipment/)** · **[Renewals →](https://iqrar-rizvi.github.io/applecroft/renewals/)** · **[Morning brief →](https://iqrar-rizvi.github.io/applecroft/brief/)** · **[SOP notes →](https://iqrar-rizvi.github.io/applecroft/sops/)** · **[Portfolio →](https://iqrar-rizvi.github.io/#qa)**

The page has five role views over one set of checks, five SOP notes, and Excel and PDF versions of the results.

Built with Claude (an AI assistant) and reviewed by me. All rights reserved.

## Start here

- **What it is:** A mock heating and cooling company with five built-in data faults, and the checks that find them.
- **Open first:** [the live page](https://iqrar-rizvi.github.io/applecroft/)
- **Run it:** `python serve.py`, then open http://localhost:8000

## What is in the data

About 12 months (2025-01-01 to 2025-12-31). The data builds the same way every time (fixed random seed).

| Table | What it holds | Rows |
|---|---|---:|
| customers | 100 homes and 50 businesses | 150 |
| service_items | equipment at a customer: furnaces, rooftop units, boilers | 296 |
| technicians | field staff | 12 |
| service_contracts | yearly maintenance plans, billed monthly | 55 |
| work_orders | jobs: status, technician, equipment, dates | 2,449 |
| wo_labour | hours on each job, with cost and billing rate | 2,456 |
| wo_materials | parts and equipment on each job, with cost and price | 5,775 |
| invoices | job invoices and monthly contract invoices (13 percent tax) | 2,872 |
| payments | money received, some in two parts | 2,927 |
| payroll_pays | pay twice a month, hours and gross pay | 273 |
| time_records | job time and travel time, per technician per day | 4,912 |
| service_recommendations | repairs a technician recommended at the end of a job, and whether anyone quoted them | 182 |
| wo_comments | what technicians wrote on the jobs they closed | 1,091 |
| wo_discounts | discounts taken off job prices, with the list price and the reason | 140 |
| contract_visits | each maintenance visit a contract includes, and whether it happened | 141 |
| contract_renewals | the renewal of each contract: decision date, owner, billing start, status | 55 |

Two versions of the same business:

- **problem** has the five problems built in.
- **fixed** has them repaired. Every check passes here.

## How to run

You need Python 3.12. Nothing else to install.

```
python generate.py                                   # builds data/problem and data/fixed (SQLite and CSV)
python check.py data/problem/applecroft_problem.sqlite --json output/checks_problem.json
python check.py data/fixed/applecroft_fixed.sqlite --json output/checks_fixed.json
python reports.py data/fixed/applecroft_fixed.sqlite --json output/reports_fixed.json   # the report library, with tie-outs
python reports.py data/problem/applecroft_problem.sqlite --json output/reports_problem.json || true   # exits 1: two tie-outs do not balance here
python brief.py data/fixed/applecroft_fixed.sqlite --json output/brief_fixed.json   # the morning brief: green and red lines
python brief.py data/problem/applecroft_problem.sqlite --json output/brief_problem.json || true   # exits 1: six data lines are red
python renewals.py data/fixed/applecroft_fixed.sqlite --json output/renewals_fixed.json   # the renewal tracker, with tie-outs
python renewals.py data/problem/applecroft_problem.sqlite --json output/renewals_problem.json || true   # exits 1: four billing dates differ
python reportcheck.py examples/unquoted_stale.csv examples/unquoted.sql --db data/fixed/applecroft_fixed.sqlite   # exits 1: four differences
python -m unittest discover -s tests                 # 116 tests, about 30 seconds
python build_site.py                                 # rebuilds output/view_model.json and copies it to site/
python serve.py                                      # then open http://localhost:8000
python build_reports.py                              # Excel workbook, print report and PDF in output/ (Excel needs openpyxl)
```

Page tests (they open the page in a real browser, so they need Playwright: run `npm ci` once, then):

```
npm test                            # 144 browser and logic tests (page, crosscheck, brief, renewals, print form, billing check and equipment map)
```

`check.py` prints a summary and writes a JSON file for the later page (name, status, found, expected, detail). It exits with 1 when any check fails.

## The five problems

Each one is built in a known number of times, so a check can be proven right.

| # | Problem | The check | Built in | What the check finds on the problem data |
|---|---|---|---:|---|
| 1 | **Revenue leak**: jobs finished but never invoiced | `completed_wo_without_invoice == 0` | 14 | 14 completed jobs, $13,844.06 before tax |
| 2 | **Losing contract**: costs more to serve than it earns | `contracts_cost_over_revenue == 0` | 1 | SC047: cost $5,769.58, revenue $3,600.00 |
| 3 | **Aging receivables**: invoices open after 60 days | `invoices_open_over_60_days == 0` | 23 | 23 invoices (8 part-paid), $25,151.22 owed. A list of unpaid invoices shows only $21,705.83 |
| 4 | **Hours mismatch**: paid for more hours than the jobs show | `payroll_hours_vs_labour_hours == 0` | 1 | T07: 18.0 percent more. Everyone else is within 5 percent (travel time) |
| 5 | **Data entry gap**: jobs closed with no technician or no service item | `completed_wo_missing_technician_or_item == 0` | 11 | 6 with no technician, 5 with no service item |

The illustrative cause and the enablement fix for each are in [data/problems.json](data/problems.json):

| # | Illustrative root cause | Enablement fix |
|---|---|---|
| 1 | Dispatch closes the job on the tablet, but nothing tells billing. Invoices are raised by hand from a weekly list. | Closing a job creates a draft invoice. Billing works a daily list of completed jobs with no invoice. |
| 2 | The plan was priced for four visits a year, but the building has three rooftop units and needed monthly visits and emergency calls. Nobody compared cost with revenue. | A contract margin report runs every quarter. Visits over the plan are billed, and the contract is repriced at renewal. |
| 3 | Part payments were entered but nobody followed up on the balance. The overdue report only listed invoices with no payment at all. | The overdue report uses the open balance (billed minus collected). Reminders go out at 30, 45 and 60 days. |
| 4 | The technician kept paper tickets for some jobs and gave the hours to payroll, but the jobs were never entered on a work order. | Time is entered on the work order from the tablet. Payroll hours come from that time, and a supervisor reviews any gap each pay period. |
| 5 | The close-out screen lets the job be saved with those two fields blank, and they are not marked as required. | The two fields become required to close a job. A short training note shows how to pick the equipment from the customer's list. |

## The tie-out checks

These pass on both versions. They prove the totals can be trusted before anyone reads the problems.

| Check | What it proves |
|---|---|
| `billed_ties_out` | A customer-by-customer report adds up to the database total for billed |
| `collected_ties_out` | The same for collected |
| `open_balance_ties_out` | The same for the open balance (billed minus collected) |
| `payroll_hours_tie_to_time_records` | Hours paid equal hours recorded |
| `payments_match_invoices` | No payment without an invoice, no invoice paid twice over |

A quick calculation can go wrong here. If invoices are joined straight to payments, an invoice with two payments is counted twice. The billed tie-out shows how far off that would be.

## How the proof works

- The expected counts (14, 1, 23, 1, 11) are written into the tests by hand, not read from the generator. Change the generator and the tests still expect the right answer.
- Each check has a test that it fails on the problem data with exactly the built-in count, and passes on the fixed data.
- Each check also has a test that repairs or breaks one built-in item on purpose (invoice one leaked job, reprice the contract, pay one old invoice, and so on) and sees the count move by one.
- The tests also prove the data builds identically twice, both versions differ only where problems were built in, and the JSON has what the page needs.

## Files

```
generate.py            builds the data (seeded), builds in the problems
check.py               the checks, console summary, JSON output
view_model.py          turns the two check files into one model for the page (output/view_model.json)
build_site.py          copies that model to site/, builds the SOP pages and the Reports page
reportcheck.py         checks a report CSV against the SQL that should produce it
renewals.py            the contract renewal tracker and its table: builds contract_renewals, four built-in billing dates, tie-outs, JSON output
brief.py               the service-manager morning brief: one green or red line per check, console summary, JSON output
reports.py             the report library: four reports with tie-outs, console summary, JSON output
extras.py              the four extra tables (recommendations, comments, discounts, contract visits)
build_reports.py       writes output/applecroft_results.xlsx, applecroft_report.html and applecroft_report.pdf from the same model
tools/make_pdf.mjs     prints the report to PDF with Chromium (Playwright)
serve.py               serves site/ on this computer only
sops/                  five SOP notes in Markdown, one per fault (the source)
site/printform/       the Print-Form Previewer: index.html, logic.js (handwritten, also run by the tests), samples.json
site/billing-check/   the Billing Data Checker: index.html, logic.js (handwritten, also run by the tests), samples.json and samples/ (the Mixed and Clean Samples)
site/equipment/       the Equipment Age and Warranty Map: index.html, logic.js (handwritten, also run by the tests), equipment.json (built from the database)
site/                  index.html, view_model.json, fonts/, sops/index.html (the five runbooks on one page), reports/index.html and four CSV files, crosscheck/ (page, logic.js, samples)
tests/test_checks.py   25 tests: each check, with a deliberate break for each
tests/test_view_model.py  17 tests: the model matches the checks, the short cause and fix lines match problems.json, every fault has an SOP, broken checks show up
tests/test_reports.py  9 tests: the workbook and the print report match the model, with a deliberate break for each
tests/test_reportcheck.py  18 tests: each kind of difference and its reason, the stale example's four known findings, a read-only database, exit codes
tests/test_library.py  11 tests: each report's row count and tie-outs on both datasets, four deliberate breaks, the command line exit code
tests/printform.logic.test.mjs  20 tests: the nine rules, each built-in sample fails exactly the rules named, cut-off and page edges, the checklist text, the sample data against the database
tests/printform.test.mjs  8 browser tests: the clean form, all six samples, editing, the template list, the download, 44px buttons and phone width, contrast in both themes
tests/test_renewals.py  18 tests: one row per contract, the money at risk, the flag rule at its edges, the tie-outs, the four built-in billing dates, the builder run twice, six deliberate breaks
tests/billing.logic.test.mjs  14 tests: the reader, the four rules at their edges, both full datasets pass, the nine added mistakes, Not Applicable, deliberate breaks on the real data, the findings file
tests/billing.test.mjs  11 browser tests: the samples, files chosen by hand, two files of one kind, bad files, the download, 44px buttons and phone width, keyboard use, axe and contrast in both themes
tests/equipment.logic.test.mjs  12 tests: adding years, age, the status and band edges, why-call edges, the exact counts on the mock data, skipped items, the call list, filters, the download, a deliberate break
tests/test_equipment.py  6 tests: the data file against the database, every kind has a rule, the counts worked out a second way in SQL, no 29 February install, a deliberate break put back
tests/equipment.test.mjs  11 browser tests: the map, filtering from a cell, the tiles and selects, order, the download, a missing file, 44px targets and phone width, keyboard use, axe in both themes
tests/renewals.test.mjs  5 browser tests: 55 rows, one unbalanced tie-out on the problem data, the status filter, flagged-only, order, About, phone width
tests/test_brief.py     12 tests: every check has a line, green only at zero, the two plain rules at their edges, both datasets, four deliberate breaks
tests/brief.test.mjs   5 browser tests: Green and Red in words, the fixed and problem panels, 44px buttons, About, both themes
tests/crosscheck.test.mjs  16 tests: the CSV reader, export detection, the 11 built-in gaps, totals that tie out, the samples known mistakes, the download, and six review cases (ragged rows, odd ids, bad totals, status case, dates, formula cells)
tests/page.test.mjs    41 browser tests (six of them for the Reports page, the Cross-Checker and the page links): cards, SOP link and SOP page look, PDF, Proof panel, colours, Copy, About, widths, missing file, two deliberate breaks
mockup/                the design history (template.html and build.py); the page lives in site/
data/problem/          applecroft_problem.sqlite and csv/
data/fixed/            applecroft_fixed.sqlite and csv/
examples/              the sample report, a stale copy of it, and the query for the checker
data/problems.json     the five problems, with illustrative causes and fixes, and the built-in ids
output/                checks_problem.json, checks_fixed.json, reports_problem.json, reports_fixed.json
```

## SOP notes

Each fault has a one-page procedure in `sops/`: who does it, when, the steps, how to prove it worked by running the check, and when to escalate (Escalation & exceptions), with its Related links to the other runbooks. `build_site.py` turns them into one runbook page, `site/sops/index.html`. Both pages open inside the portfolio's page shell (`shell.py`: the same header with the name and icons, the same left list with QA Automation marked, and a row of buttons for Dashboard, SOPs, Reports, Cross-Check, the code and About), so a visitor who clicks the portfolio card stays in the same site. The shell and the theme choice (the same `theme` key the portfolio uses) are written to `site/shell.css` and `site/shell.js`, and the dashboard's copy of the markup sits between its shell markers, so `python build_site.py` keeps the two pages identical. The command is shown in a terminal window with a Copy button. Each runbook is linked as `sops/#sop-<slug>`, and the Proof panel links to the one for the selected fault, which opens already selected. A test fails if a fault has no SOP, or if an SOP stops naming its own check.

## The report library

`reports.py` holds the first four reports from a planned library of 18. Each one returns its rows and a list of **tie-outs**: a figure taken from the report rows, compared with the same figure taken straight from the database by a separate query.

| Report | Answers | Rows | Tie-outs |
|---|---|---:|---|
| Service Recommendations Not Yet Quoted | Which recommended repairs have no quote, and how long has each waited? | 50 ($76,719.50) | count, estimate total, no "not quoted" row with a quote date |
| Technician Comments Log | What did technicians write on closed jobs? | 1,091 | count, per-technician total, author is the job's technician, only completed jobs |
| Discounts Given | How much came off job prices, and why? | 140 ($21,994.14) | count, discount total, list price minus discount equals the invoice subtotal, every discounted job has an invoice |
| Contract Visit Schedule | For each contract, which visits are done, cancelled, missed or to come? | 55 contracts | contract count, done visits equal completed maintenance jobs, no visit tied to another contract's job, no contract short of visits |

All 15 tie-outs balance on the fixed data. On the problem data two do not: a comment whose author is not the job's technician, and a discounted job that has no invoice. Those are the built-in data-entry gap and revenue leak showing up in reports nobody built them for, which is what tie-outs are for. `python build_site.py` turns the results into `site/reports/index.html` (tie-out tables for both datasets, the first 12 rows, and a CSV download of every row).

The four extra tables come from `extras.py`, built from the clean business with their own random stream after the older tables, so no older row changed.

## Checking a report against its SQL

`reportcheck.py` takes a report export (CSV) and the SQL that should produce it, runs the query on the mock database (opened read-only; one SELECT only), and lists where they disagree.

```
python reportcheck.py examples/unquoted_stale.csv examples/unquoted.sql --db data/fixed/applecroft_fixed.sqlite
```

| Finding | Meaning |
|---|---|
| missing | in the query result but not in the report |
| extra | in the report but not in the query result |
| differs | same key, different value: the number differs by an amount, the text differs only in capitals or spacing, one side is blank, or different text |
| duplicate | the same key appears twice in the report |

Columns match by name (case and spacing ignored); rows match on `--key` (the first column by default; a comma list for a composite key). Numbers agree within half a cent. The exit code is 0 (match), 1 (differences) or 2 (could not check). `examples/` holds the Not Yet Quoted report exactly as the library writes it (`unquoted_good.csv`, which matches) and a stale copy with four mistakes added by hand (`unquoted_stale.csv`: one row dropped, one estimate $50 too high, one name in capitals, one mock row), which the tool finds. The Reports page shows that result.

## The cross-checker for finance staff

`site/crosscheck/` is a page for someone who has an export and needs to know which lines to chase. Pick a CSV file (it is read in the browser and never uploaded), and the page marks every line Pass or Fail against a few plain rules, says whether the file ties out to the totals you expect (type the line count or the total; blank skips it), and downloads only the failing lines with a reasons column.

| Export | Line rules | Totals it can tie to |
|---|---|---|
| Invoices | tax is 13 percent of the subtotal; total is subtotal plus tax; due date is not before the invoice date; invoice id appears once | lines; sum of total |
| Work orders | a completed job has a technician, a service item and a completed date that is not before it opened; work order id appears once | lines; completed jobs |
| Service contracts | annual price above zero; at least one visit; end date after start date; contract id appears once | lines; sum of annual price |

The export type is picked from the column names (change it if that is wrong). On the real problem export the work order rules find exactly the 11 built-in data entry gaps (6 no technician, 5 no service item); every line of the invoice and contract exports passes. **Load a Sample** cycles through three small files built by `build_site.py` (`site/crosscheck/samples/`): work orders from the problem data, 40 invoices with three mistakes added by hand (tax, total, due date; the total does not tie out), and 30 contracts with two mistakes. The rules live in `site/crosscheck/logic.js` with no libraries, and `tests/crosscheck.test.mjs` runs them without a browser.

## The service-manager morning brief

`site/brief/` is one page for the start of the day, and `python brief.py <database>` prints the same lines. Each line is a check that already exists (the ten in `check.py`, plus the tie-outs of the four reports) or one of two plain rules, and each is shown as Green or Red in words, never by colour alone. The page also shows three plain figures with no colour: open jobs, what customers still owe, and the date the data stops.

| Section | Lines | Kind |
|---|---|---|
| Open Jobs | jobs still scheduled or in progress more than 14 days after they were opened | work |
| Money | completed jobs with no invoice; contracts that cost more than they bring in; invoices open after 60 days; billed, collected and open-balance tie-outs; payments match invoices | data |
| Hours | paid hours close to job hours; payroll hours tie to time records | data |
| Data Gaps | completed jobs missing a technician or service item; the report library's tie-outs balance | data |
| Follow-Ups | recommendations with no quote after 90 days | work |

A **data** line says the records cannot be trusted; a **work** line says something needs chasing even though the records are fine. That is why the fixed data reads "11 of 11 data lines are green. 1 work line to chase." (40 recommendations worth $57,919.87 have waited more than 90 days) and the problem data reads "5 of 11 data lines are green, 6 red". The command exits 1 only when a data line is red. The two plain rules are tested at their edges: exactly 14 days open is green and 15 is red, exactly 90 days without a quote is green and 91 is red.

## The contract renewal tracker

`site/renewals/` and `python renewals.py <database>` list every service contract by the date its renewal must be decided, with the owner, the status, the annual price, renewal price, the revenue at risk and a flag. A new table, `contract_renewals` (one row per contract, built in `renewals.py` with its own random stream so no older row changed), holds the decision date, the owner, the renewal start, the billing start and the status. On the page the status filter and "Show only flagged rows" narrow the list and say how many rows are shown.

- **At risk** is the renewal price of contracts whose renewal is a sent quote or not started. Fixed data: $29,378.40 at the renewal price (13 quote sent, 5 not contacted). Three declined contracts are shown separately at their old price ($13,920.00).
- **Billing date differs from renewal date** is the data flag. The fixed data has none. The problem data has four billing dates moved on purpose (SC003, SC010, SC019 and SC030), and the tie-out "Billing start differs from the renewal date (should be 0)" reads 4 against 0.
- **Decision date passed, not contacted** is a work flag: five contracts in both datasets. It is not a data fault, so no tie-out depends on it.
- Six tie-outs run on each dataset: contracts listed, revenue at risk (report against a separate query), no contract without a renewal row, no renewal row without a contract, every renewal starts the day after its contract ends, and billing starts on the renewal date.

## The print-form previewer

`site/printform/` shows a form the way a printer would, then checks it. Pick a template (Work Order Sheet, Invoice, Contract Letter), or paste your own template text and sample data, and press Preview Form. Nothing is uploaded. A template is plain text with placeholders: `{{name}}`, `{{name!}}` required, `{{name:20}}` a field 20 characters wide, `{{name:>10}}` right-aligned, and the filters `|money`, `|date` and `|upper`. A line with only `{{#items}}` or `{{/items}}` repeats the lines between. The logic lives in `logic.js`, which the browser and the Node tests both run.

| Rule | Fails when |
|---|---|
| The template reads correctly | a `{` or `}` has no partner (a stray single or triple brace counts), a filter is unknown, a block is not closed or is nested, or the data is not one JSON object |
| Every placeholder has data | a placeholder names a field the data does not have, or a list is missing |
| Required fields are filled | a `!` field is empty or only spaces |
| Nothing is cut off | a value is longer than its field width (it prints cut off with an ellipsis) |
| Dates are written yyyy-mm-dd | a `|date` field or a field ending `_date` is not a real date in that form |
| Money is a number | a `|money` field holds words |
| The totals add up | lines, 13 percent tax and total disagree (Not Applicable when the form has no lines and subtotal) |
| The form fits on one page | the form is longer than 40 lines |
| Every data field is used | the data holds a field the template never uses |

The six samples are built by `build_site.py` from the fixed data (work order WO00001 and its invoice, whose lines add up to the invoice subtotal exactly, and contract SC001). Three are clean (a work order, an invoice and a contract letter, which the template list loads). The invoice carries five mistakes added by hand (no PO number, a customer name too long for its field, a due date written 02/02/2025, a total $5 too high, and a note no field uses). The contract letter carries four (a typo in a placeholder, a date written Dec 31, 2025, a price written in words, and the customer field that nothing uses). The long work order runs to 51 lines and needs two pages. A test fails if any of these stops being found.

## The billing data checker

`site/billing-check/` checks the exports of a service-billing system against four plain rules. Choose one to four CSV files (job materials, job labour, work orders, service contracts); each is recognized from its column names. The files are read in the browser and never uploaded. The rules live in `logic.js`, which the browser and the Node tests both run.

| Rule | Fails when |
|---|---|
| Codes hold only letters, digits and hyphens | an id or part number holds a space, a symbol, an underscore, an accented letter or an invisible character; a required code is blank (the optional ones, such as the contract on a work order, may be) |
| Quantities and hours are zero or more | a quantity or number of hours is negative, blank or not a number |
| Work is inside the dates of its contract | a completed job, or a labour line on a job under a contract, falls before the contract starts or after it ends (a job opened a few days early but finished inside the contract is fine) |
| Every line has its parent | a material or labour line names a work order that is not in the work orders file, or a work order names a contract that is not in the contracts file |

A rule with nothing to compare says Not Applicable and why, never Pass. On the full mock data (both versions, 10,735 lines) all four rules pass, so the checks do not raise false alarms; the five jobs opened a few days before their contract started are finished inside it. The page has two samples built by `build_site.py` from a slice of the fixed data (18 jobs, 85 lines): the Clean Sample passes everything, and the Mixed Sample has nine mistakes added by hand (a space and a symbol in part numbers, a non-breaking space in a work order id, a negative quantity, negative hours, a job completed after its contract ended, labour before it started, a material line with no work order, and a work order under a contract that does not exist). A test fails if any of them stops being found, and deliberate breaks on the real data move the count by exactly one.

## The equipment age and warranty map

`site/equipment/` shows the 296 pieces of installed equipment by age and by warranty end, as of 2025-12-31 (where the mock data stops), so the service team knows whom to call. `equipment.json` is built from the database; `logic.js` works out the rest.

- **Warranty length** is a mock rule for each kind of equipment (furnace, boiler and heat pump 10 years; water heater 6; central air, split system, rooftop and make-up air unit 5), counted from the install date.
- **Status** is Expired (the end has passed), Ends in 90 days (0 to 90 days left), Ends in 12 months (91 to 365) or Covered. On the mock data: 196 expired, 4 ends in 90 days, 10 ends in 12 months, 86 covered.
- **Why call** is the first reason that applies: the warranty ends in 90 days (offer a check-up), ended in the last 365 days (offer a service plan), or the equipment is 15 years old or more (offer a replacement quote). 99 of the 296 have a reason.
- The age-by-warranty map is a table of counts; each count is a button that filters the list below. The Download button saves exactly the rows shown, soonest warranty end first, with formula-safe cells.

The edges are tested (exactly 0, 90, 91, 365 and 366 days; a 29 February install; 365 and 366 days since the end; 14 and 15 years old), the counts are worked out a second way in SQL by `tests/test_equipment.py`, and a deliberate break moves exactly one item between statuses and is put back.

## Excel and PDF

`python build_reports.py` writes the results as an Excel workbook (Summary, Checks, Totals and Faults sheets, with live formulas for the totals and the change column, and red and green status cells) and as a three-page PDF. Both are built from the same `view_model.json` as the page.

## The page

`site/index.html` has five role tabs (CEO, Controller, Service Manager, Operations and Dispatch Lead, Data Quality and Enablement Lead), a Raw records / After cleanup switch, and a Proof panel that shows the check, its illustrative cause and fix, the five tie-out totals and the command to run it yourself. Every number on it is read from `view_model.json`, so a card, its strike-through and its Proof cannot disagree.

## Next

All five planned roles are built.
