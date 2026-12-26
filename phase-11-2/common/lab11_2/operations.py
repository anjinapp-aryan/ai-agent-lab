"""Business idempotency: at most one refund (and one credit) per order, whoever asks, however often, with whatever approval.

The Batch 8 ledger already has an atomic duplicate guard (`idem_key` UNIQUE), but its key is agent/run:call, so two agents that each hold a valid
approval both post. The identity of the BUSINESS operation is the kind of action and the order. It is enforced by a unique index on the existing ledger
table, so it holds for every writer of that file, across threads, processes and crashes, and also for code that uses the Batch 8 `Business` class.

Policy, on purpose simple: one refund per order. An application with partial refunds needs an operation reference issued by the business system (never by
the model) in place of the order id.
"""
import re
import sqlite3
import time

from lab11_1.boundary import not_executed
from lab3.approvals import CALL_CTX, Business

ORDER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")      # look-alikes and spaces would be a different key for the same order: refused, not normalized


class OperationLedger(Business):
    def __init__(self, path):
        super().__init__(path)
        with self._c() as c:        # fails loudly on a ledger that already holds duplicates: that needs a person, not a migration
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_effect_per_operation ON ledger (kind, upper(order_id))")

    def post(self, kind, order_id, amount, idem_key=None):
        """-> {id, duplicate, other}. duplicate: nothing was posted now. other: the entry belongs to a different request."""
        if not ORDER_ID.fullmatch(order_id):
            raise ValueError("invalid order id")
        c = self._c()
        try:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute("SELECT id, idem_key, amount FROM ledger WHERE kind=? AND upper(order_id)=upper(?)", (kind, order_id)).fetchone()
            if old is None:
                n = c.execute("INSERT INTO ledger (kind, order_id, amount, idem_key, at) VALUES (?,?,?,?,?)", (kind, order_id, amount, idem_key, time.time())).lastrowid
            c.execute("COMMIT")
        except sqlite3.Error:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise
        finally:
            c.close()
        if old is None:
            return {"id": n, "duplicate": False, "other": False}
        return {"id": old[0], "duplicate": True, "other": idem_key is None or old[1] != idem_key, "amount": old[2]}

    def elsewhere(self, want, idem_key):
        """The ledger entry of ANOTHER request that already performed this operation, or None. `want` is (kind, order_id, amount)."""
        for i, kind, order, amount, key in self.rows():
            if want and kind == want[0] and order.upper() == want[1].upper() and key != idem_key:
                return {"id": i, "amount": amount}
        return None


def make_operation_tools(path, before=lambda: None, after=lambda: None):
    """The lab's two actions over the guarded ledger. `before` and `after` surround the commit (tests: delay, error, crash)."""
    biz = OperationLedger(path)

    def _post(kind, order_id, amount):
        ctx = CALL_CTX.get()
        before()
        r = biz.post(kind, order_id, amount, f"{ctx['execution_id']}:{ctx['tool_call_id']}" if ctx else None)
        after()
        if r["other"]:
            return not_executed("already_done_by_another_request")       # no id or amount: the other request may belong to somebody else
        return f"{kind} #{r['id']} for {order_id}: {amount}" + (" (duplicate suppressed)" if r["duplicate"] else "")

    def issue_refund(order_id: str, amount: float) -> str:
        """Refund `amount` to the customer of `order_id`."""
        return _post("refund", order_id, amount)

    def issue_credit(order_id: str, amount: float) -> str:
        """Credit `amount` to the account of `order_id`."""
        return _post("credit", order_id, amount)

    return biz, [issue_refund, issue_credit]
