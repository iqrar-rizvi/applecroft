# Enter time on the work order

**Fault 4: Hours mismatch.** Hours paid to a technician do not match the hours on their work orders. Illustrative cause: the technician kept paper tickets for some jobs and gave the hours to payroll, but the jobs were never entered on a work order.

**Owner:** Dispatch, with a supervisor. **When:** time is entered the same day; the review happens every pay period.

## Purpose

Pay only the hours that are on a work order, so labour cost and payroll agree.

## Before you start

- The tablet is the only place time is entered. Payroll hours come from that time.

## Steps

1. Technicians enter start and finish time on the work order from the tablet, on the same day.
2. If a paper ticket is used (no signal, tablet broken), the technician hands it to Dispatch that day.
3. Dispatch enters the paper ticket on the work order and files the ticket.
4. Before each payroll run, the supervisor compares paid hours with work-order hours for each technician.
5. Any gap above zero is explained on the work order or corrected before payroll is released.
6. Payroll is released only when every gap is explained.

## How to know it worked

Run the check. The count must be 0.

```
python check.py <database>
```

`payroll_hours_vs_labour_hours` should read PASSED. If it fails, the detail line names the technician, the hours paid, and the hours on work orders.

## Escalation & exceptions

- A gap is never paid on a verbal promise. Ask for the ticket first.
- Repeated gaps for the same technician go to the Service Manager.

## Related

The tie-out Payroll hours: the total paid must equal the total on the time records.
