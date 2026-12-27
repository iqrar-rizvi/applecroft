# Follow up every open balance

**Fault 3: Aging receivables.** Invoices open for more than 60 days. Illustrative cause: part payments were entered against the invoice, but nobody followed up on the balance, and the overdue report only listed invoices with no payment at all.

**Owner:** Billing. **When:** weekly, with reminders going out at 30, 45 and 60 days.

## Purpose

Collect what customers owe, including invoices that have been partly paid.

## Before you start

- The overdue report must use the open balance: billed minus collected. A report that only lists invoices with no payment hides part-paid invoices.

## Steps

1. Run the overdue report and sort it by days open.
2. Send the first reminder at 30 days, the second at 45 days and the third at 60 days.
3. For a part-paid invoice, quote the amount still owed, not the original total.
4. Record every contact (date, who, what was promised) on the invoice.
5. At 60 days, call the customer. If no payment date is promised, pass it to the Controller.
6. When a payment arrives, record it against the invoice the same day.

## How to know it worked

Run the check. The count must be 0.

```
python check.py <database>
```

`invoices_open_over_60_days` should read PASSED. If it fails, the detail line shows how many invoices are open and how much a list of unpaid invoices alone would miss.

## Escalation & exceptions

- An invoice open past 60 days with no promised date goes to the Controller.
- If the report total and the database total differ, stop and fix the report before sending reminders.

## Related

The tie-out Open balance: the report and the database must agree on what is owed.
