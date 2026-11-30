"""``entropytrade cis1990-eval`` actions."""

import argparse
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from entropytrade.course_eval.cases import EVAL_ROOT


def _traces(results: Path, where: list[str], group_by: str) -> int:
    """Search saved trace spans: filter by field=value, then aggregate latency/tokens/cost."""
    filters = [item.split("=", 1) for item in where]
    if any(len(f) != 2 for f in filters):
        raise SystemExit("--where takes field=value")
    keys = [k for k in group_by.split(",") if k]
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for line in (results / "spans.jsonl").read_text().splitlines():
        span = json.loads(line)
        if all(str(span.get(field)) == value for field, value in filters):
            groups[tuple(str(span.get(k)) for k in keys)].append(span)
    print("\t".join([*keys, "spans", "mean_ms", "max_ms", "input_tok", "output_tok", "cost_usd"]))
    for group, spans in sorted(groups.items()):
        latencies = [s["latency_ms"] for s in spans if s.get("latency_ms") is not None]
        print(
            "\t".join(
                [
                    *group,
                    str(len(spans)),
                    f"{mean(latencies):.0f}" if latencies else "-",
                    f"{max(latencies):.0f}" if latencies else "-",
                    str(sum(s.get("input_tokens") or 0 for s in spans)),
                    str(sum(s.get("output_tokens") or 0 for s in spans)),
                    f"{sum(float(s.get('cost_usd') or 0) for s in spans):.5f}",
                ]
            )
        )
    return 0


def main(args: argparse.Namespace) -> int:
    from entropytrade.course_eval.report import markdown, summarize
    from entropytrade.course_eval.runner import QuotaExhaustedError, Runner, freeze_manifest

    results: Path = args.results
    if args.action == "freeze":
        path = EVAL_ROOT / "FROZEN.json"
        path.write_text(
            json.dumps(
                {"frozen_at": datetime.now(UTC).isoformat(), "files": freeze_manifest()},
                indent=2,
            )
            + "\n"
        )
        print(f"Wrote {path}")
        return 0
    if args.action == "traces":
        return _traces(results, args.where, args.group_by)
    if args.action == "run":
        from decimal import Decimal

        from entropytrade.course_eval.budget import BudgetError, SpendBudget

        budget = None
        if args.budget_usd is not None:
            budget = SpendBudget(
                args.budget_ledger or results / "spend-ledger.jsonl", Decimal(args.budget_usd)
            )
            print(f"Spend budget ${budget.limit}; already recorded ${budget.spent()}")
        runner = Runner(results, repo=Path.cwd(), min_interval=args.min_interval, budget=budget)
        try:
            runner.run_plan(args.plan, limit=args.limit)
        except QuotaExhaustedError as exc:
            print(f"Daily provider quota exhausted ({exc}). Re-run the same command to resume.")
            return 3
        except BudgetError as exc:
            print(f"Stopped by the spend budget: {exc}. Completed records are kept.")
            return 4
    summary = summarize(results)
    (results / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    (results / "summary.md").write_text(markdown(summary))
    print(markdown(summary))
    return 0
