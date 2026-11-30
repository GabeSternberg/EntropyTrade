"""A hard, fail-closed client-side spend budget for paid evaluation runs.

Every provider attempt is checked *before* it starts: the recorded spend plus a worst-case
per-attempt reserve must stay within the budget. The reserve follows from the per-run limits
in ``run_research`` (150k input / 24k output tokens, checked after each response, so at most
one extra request of <=~40k input / 8,192 output tokens): about $0.14 at
$0.30/M input and $2.50/M output, rounded up to $0.25. After each attempt its priced cost is
appended to a JSON-lines ledger. The run stops (fails closed) when the ledger cannot be read,
when an attempt that made requests has no price, or when an attempt costs more than the
reserve. Costs are list-price estimates from provider-reported usage; the provider's bill is
authoritative and Google Cloud budgets only alert, so they cannot replace this check.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

RESERVE_PER_ATTEMPT = Decimal("0.25")


class BudgetError(RuntimeError):
    """The spend budget would be exceeded or cannot be enforced; nothing more is sent."""


class SpendBudget:
    def __init__(self, ledger: Path, limit: Decimal) -> None:
        if not limit.is_finite() or limit <= 0:
            raise BudgetError("budget must be a positive amount")
        self.ledger = ledger
        self.limit = limit

    def spent(self) -> Decimal:
        if not self.ledger.exists():
            return Decimal(0)
        total = Decimal(0)
        try:
            for line in self.ledger.read_text().splitlines():
                entry = json.loads(line)
                cost = Decimal(str(entry["cost_usd"]))
                if not cost.is_finite() or cost < 0:
                    raise BudgetError("ledger contains an invalid cost")
                total += cost
        except (OSError, ValueError, KeyError, InvalidOperation) as exc:
            raise BudgetError(f"spend ledger cannot be read ({type(exc).__name__})") from exc
        return total

    def check(self) -> Decimal:
        """Refuse to start an attempt that could take total spend past the limit."""
        spent = self.spent()
        if spent + RESERVE_PER_ATTEMPT > self.limit:
            raise BudgetError(
                f"budget stop: spent ${spent} + reserve ${RESERVE_PER_ATTEMPT} would exceed "
                f"${self.limit}"
            )
        return spent

    def record(self, entry: dict[str, Any]) -> None:
        cost = entry.get("cost_usd")
        requests = int(entry.get("requests") or 0)
        priced = cost is not None and Decimal(str(cost)).is_finite()
        row = {
            **entry,
            "cost_usd": str(cost if priced else RESERVE_PER_ATTEMPT),
            "priced": priced,
            "at": datetime.now(UTC).isoformat(),
        }
        with self.ledger.open("a") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        if requests and not priced:
            raise BudgetError("an attempt made provider requests without a price; stopping")
        if priced and Decimal(str(cost)) > RESERVE_PER_ATTEMPT:
            raise BudgetError(f"attempt cost ${cost} exceeded the per-attempt reserve; stopping")
