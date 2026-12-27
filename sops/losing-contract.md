# Review contract margins every quarter

**Fault 2: Losing contract.** One service contract costs more to serve than it brings in. Illustrative cause: the plan was priced for four visits a year, but the building needed monthly visits and emergency calls, and nobody compared cost with revenue.

**Owner:** Service Manager, with the Controller. **When:** once a quarter, and again before each renewal.

## Purpose

Catch a contract that loses money while there is still time to bill the extra visits or reprice it.

## Before you start

- Labour and material cost to date for each contract.
- Contract revenue to date, before tax.
- The visits the plan allows and the visits actually made.

## Steps

1. Run the contract margin report for the quarter.
2. List every contract whose cost to date is above its revenue.
3. For each one, compare the visits made with the visits in the plan.
4. Bill visits over the plan where the contract allows it.
5. If the contract still loses money, add it to the renewal list with a new price that covers its cost.
6. The Service Manager and the Controller sign off the list and file it.

## How to know it worked

Run the check. The count must be 0.

```
python check.py <database>
```

`contracts_cost_over_revenue` should read PASSED. A contract that appears is one whose cost is above what it earns.

## Escalation & exceptions

- A contract losing money for two quarters in a row is repriced at the next renewal, or the plan is changed.
- If the customer will not accept a new price, the Service Manager decides whether to keep serving it.

## Related

Fault 1, Revenue leak: unbilled visits make a contract look worse than it is, so clear those first.
