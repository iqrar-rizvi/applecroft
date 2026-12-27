# Close a job with every field filled in

**Fault 5: Data entry gap.** Completed jobs with no technician or no service item. Illustrative cause: the close-out screen lets the job be saved with those two fields blank, and they are not marked as required.

**Owner:** Dispatch. **When:** every time a job is closed; the exception list is reviewed weekly.

## Purpose

Keep every finished job complete, so it can be billed, costed and reported on without chasing missing details.

## Before you start

- Both fields (technician and service item) are required to close a job. If the screen still lets you save without them, tell whoever looks after the system.

## Steps

1. Before closing a job, pick the technician who did the work.
2. Pick the service item (the equipment) from the customer's list. Do not type it free-hand.
3. If the equipment is not on the list, add it to the customer first, then pick it.
4. Close the job.
5. Each week, open the list of completed jobs with no technician or no service item and correct them.

## How to know it worked

Run the check. The count must be 0.

```
python check.py <database>
```

`completed_wo_missing_technician_or_item` should read PASSED. If it fails, the detail line says how many jobs have no technician and how many have no service item, with the first few job numbers.

## If it fails

- Jobs that cannot be completed because the technician is unknown go to the Service Manager.
- A new blank appearing after the fields became required means the rule is being bypassed. Raise it straight away.

## Related

Fault 1, Revenue leak: an incomplete job is harder to invoice.
