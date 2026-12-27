# Invoice every completed job

**Fault 1: Revenue leak.** Completed jobs that were never invoiced. Illustrative cause: dispatch closes the job on the tablet, but nothing tells billing.

**Owner:** Billing. **When:** every working day, before noon.

## Purpose

Make sure no job is finished without an invoice, so work that is done is work that is billed.

## Before you start

- You can see the list of completed jobs with no invoice (the report behind the check `completed_wo_without_invoice`).
- Closing a job already creates a draft invoice. If a draft is missing, that is the fault, so note the job number.

## Steps

1. Open the daily list of completed jobs with no invoice.
2. For each job, open the draft invoice. If there is no draft, create one from the work order.
3. Check the lines against the work order: labour hours, parts and the service item.
4. If hours or parts are missing, ask Dispatch to correct the work order. Do not invoice a guess.
5. Issue the invoice and mark the job as billed.
6. When the list is empty, record the date and your initials in the billing log.

## How to know it worked

Run the check on the live database. The count must be 0.

```
python check.py <database>
```

The line `completed_wo_without_invoice` should read PASSED. A count above 0 means a job was closed and never reached billing.

## If it fails

- A job on the list for more than two days goes to the Service Manager.
- Three or more missing drafts in one week means the close-job step is not creating them. Raise it with whoever looks after the system.

## Related

Fault 5, Data entry gap: a job with no technician or service item often cannot be invoiced cleanly.
