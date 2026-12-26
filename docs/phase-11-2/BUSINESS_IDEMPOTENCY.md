# Business idempotency

**Problem.** The duplicate key was `agent/run:call`. Two agents that each held a valid approval could both refund the same order.

**Now.** The ledger accepts one refund and one credit per order, whoever asks.

## How

`phase-11-2/common/lab11_2/operations.py` extends the Batch 8 ledger with one unique index:

```sql
CREATE UNIQUE INDEX one_effect_per_operation ON ledger (kind, upper(order_id))
```

- **Identity of the operation:** kind and order. Not the agent, not the approval, not the amount: with the amount in the key, 5.00 and 5.01 would both be paid.
- **Atomic:** the check and the entry are one transaction, and the index would refuse a second entry even without the check.
- **Durable:** it lives in the ledger, so there is no second store that could disagree after a crash.
- **For every writer:** the original Batch 8 class gets a database error on the same file.
- **Clear answer:** the second request ends as `rejected`, "already done by another request; nothing was done again". The model gets the same as a structured result. Neither shows the other entry.

Order ids must match `[A-Za-z0-9][A-Za-z0-9_-]*` (64 characters). Look-alikes and spaces are refused rather than treated as a new order.

## Results

| Scenario | Ledger | Shown to the second requester |
|---|---|---|
| Two agents, two approvals, one after the other | 1 | rejected |
| Two agents at the same moment, one per framework | 1 | rejected |
| Five simultaneous requests of one user | 1 | four rejected |
| 16 threads, 4 processes directly on the ledger | 1 | |
| Timeout after the commit, new approved request | 1 | rejected |
| Timeout before the commit, new approved request | 1 | completed; the first request then reads "rejected" |
| Cancelled first attempt continues after the second succeeded | 1 | the late entry is refused |
| Process killed after the commit, new process, new approval | 1 | rejected |
| Process killed before the commit, new process, new approval | 1 | completed |
| Another order | 2 | completed |

## Limits

- **One refund per order is this lab's policy.** Partial refunds need an operation reference from the business system.
- A ledger that already contains duplicates is refused at start and needs a person.
- One host, sqlite. A remote payment system needs the same key sent to it.
- The tools of earlier phases still use the unguarded ledger, so their recorded results stay reproducible. **New work must use `make_operation_tools`**. The Phase 7 demo and its older tests use the Batch 8 tools.
