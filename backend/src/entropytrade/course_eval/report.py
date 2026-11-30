"""Summaries computed only from saved records; no model calls."""

import json
import os
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any

from entropytrade.course_eval.stats import paired_bootstrap, percentile, wilson

PRICE_NOTE = (
    "Estimated cost uses PydanticAI/genai-prices list prices for gemini-3.5-flash-lite "
    "(Google): $0.30 per 1M input tokens, $0.03 per 1M cached input tokens, $2.50 per 1M "
    "output tokens, read on 2026-11-29. Runs before billing was enabled (2026-11-30 "
    "00:10 UTC) used the free tier and cost $0; paid spend is the ledgered amount below. "
    "The rules baseline makes no model calls."
)


def load_records(results: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (results / "records.jsonl").read_text().splitlines()]


def _cost(record: dict[str, Any]) -> Decimal:
    return Decimal(str(record["usage"].get("cost") or 0))


def _variant_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    passes = sum(r["grade"]["passed"] for r in rows)
    low, high = wilson(passes, len(rows))
    latencies = [r["latency_ms"] / 1000 for r in rows]
    costs = [_cost(r) for r in rows]
    return {
        "cases": len(rows),
        "passed": passes,
        "pass_rate": passes / len(rows) if rows else 0,
        "wilson_95": [low, high],
        "failure_categories": dict(
            Counter(r["grade"]["category"] for r in rows if r["grade"]["category"])
        ),
        "failed_checks": dict(Counter(c for r in rows for c in r["grade"]["failed_checks"])),
        "latency_s_mean": mean(latencies) if latencies else None,
        "latency_s_p95": percentile(latencies, 95) if latencies else None,
        "latency_s_max": max(latencies) if latencies else None,
        "cost_usd_total": str(sum(costs, Decimal(0))),
        "cost_usd_per_task": str(sum(costs, Decimal(0)) / len(rows)) if rows else None,
        "input_tokens_mean": mean(r["usage"].get("input_tokens", 0) for r in rows),
        "output_tokens_mean": mean(r["usage"].get("output_tokens", 0) for r in rows),
        "requests_mean": mean(r["usage"].get("requests", 0) for r in rows),
        "rate_limit_retries": sum(len(r["attempts"]) - 1 for r in rows),
        # Secondary analysis: share of runs passing each individual check (a failed run
        # fails every check it did not reach). The primary metric remains all-checks pass.
        "check_pass_rates": {
            check: sum(
                (r["grade"]["checks"].get(check) or {}).get("passed", False)
                for r in rows
                if check in r["grade"]["checks"] or r["status"] != "completed"
            )
            / max(
                1,
                sum(1 for r in rows if check in r["grade"]["checks"] or r["status"] != "completed"),
            )
            for check in sorted({c for r in rows for c in r["grade"]["checks"]})
        },
    }


def _paired(rows: list[dict[str, Any]], first: str, second: str) -> dict[str, Any] | None:
    by = {(r["variant"], r["case_id"]): r["grade"]["passed"] for r in rows}
    cases = sorted({c for v, c in by if v == first} & {c for v, c in by if v == second})
    if not cases:
        return None
    a = [by[(first, c)] for c in cases]
    b = [by[(second, c)] for c in cases]
    interval = paired_bootstrap(a, b)
    return {
        "cases": len(cases),
        "both_pass": sum(x and y for x, y in zip(a, b, strict=True)),
        f"{first}_only": sum(x and not y for x, y in zip(a, b, strict=True)),
        f"{second}_only": sum(y and not x for x, y in zip(a, b, strict=True)),
        "both_fail": sum(not x and not y for x, y in zip(a, b, strict=True)),
        "bootstrap_95": interval,
        "conclusion": "inconclusive (interval includes zero)"
        if interval["low"] <= 0 <= interval["high"]
        else ("difference favors " + (first if interval["difference"] > 0 else second)),
    }


def _step_breakdown(results: Path, variants: set[str]) -> dict[str, Any]:
    recorded = {r["run_id"] for r in load_records(results)}
    # Spans of a run interrupted before its record was saved are ignored.
    spans = [
        span
        for span in map(json.loads, (results / "spans.jsonl").read_text().splitlines())
        if span["run_id"] in recorded
    ]
    table: dict[str, dict[str, Any]] = {}
    for variant in sorted(variants):
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        runs = {s["run_id"] for s in spans if s["variant"] == variant and s["repeat"] == 0}
        for span in spans:
            if span["variant"] == variant and span["repeat"] == 0 and span["kind"] != "stage":
                groups[f"{span['kind']}:{span['step']}"].append(span)
        table[variant] = {
            name: {
                "count_per_run": len(items) / max(1, len(runs)),
                "latency_ms_mean": mean(i["latency_ms"] for i in items if "latency_ms" in i),
                "latency_ms_total_per_run": sum(i.get("latency_ms", 0) for i in items)
                / max(1, len(runs)),
                "input_tokens_per_run": sum(i.get("input_tokens") or 0 for i in items)
                / max(1, len(runs)),
                "output_tokens_per_run": sum(i.get("output_tokens") or 0 for i in items)
                / max(1, len(runs)),
                "cost_usd_per_run": str(
                    sum((Decimal(str(i.get("cost_usd") or 0)) for i in items), Decimal(0))
                    / max(1, len(runs))
                ),
            }
            for name, items in sorted(groups.items())
        }
    return table


def summarize(results: Path) -> dict[str, Any]:
    records = load_records(results)
    primary = [r for r in records if r["repeat"] == 0 and r["split"] != "adversarial"]
    summary: dict[str, Any] = {"price_note": PRICE_NOTE, "variants": {}, "comparisons": {}}
    ledger = results / "spend-ledger.jsonl"
    if ledger.exists():
        entries = [json.loads(line) for line in ledger.read_text().splitlines()]
        summary["paid_spend"] = {
            "ledger_entries": len(entries),
            "usd": str(sum((Decimal(e["cost_usd"]) for e in entries), Decimal(0))),
            "unpriced_entries": sum(not e["priced"] for e in entries),
        }
    summary["estimated_cost_all_records_usd"] = str(
        sum(
            (Decimal(str(a["usage"].get("cost") or 0)) for r in records for a in r["attempts"]),
            Decimal(0),
        )
    )
    for split in sorted({r["split"] for r in primary}):
        for variant in sorted({r["variant"] for r in primary if r["split"] == split}):
            rows = [r for r in primary if r["split"] == split and r["variant"] == variant]
            summary["variants"][f"{split}/{variant}"] = _variant_summary(rows)
    test = [r for r in primary if r["split"] == "test"]
    for first, second in (
        ("four_agent", "rules_baseline"),
        ("four_agent", "single_agent"),
        ("four_agent_compact", "four_agent"),
        ("four_agent_compact", "rules_baseline"),
        ("four_agent_compact", "single_agent"),
    ):
        paired = _paired(test, first, second)
        if paired:
            summary["comparisons"][f"{first} vs {second}"] = paired
    repeats = [r for r in records if r["split"] == "test"]
    repeat_ids = {r["case_id"] for r in repeats if r["repeat"] > 0}
    repeated_variants = {r["variant"] for r in repeats if r["repeat"] > 0}
    summary["repeats"] = {
        f"{variant}/{case}": {
            "passed": [r["grade"]["passed"] for r in sorted(rows, key=lambda r: r["repeat"])],
            "latency_s": [
                round(r["latency_ms"] / 1000, 2) for r in sorted(rows, key=lambda r: r["repeat"])
            ],
            "cost_usd": [str(_cost(r)) for r in sorted(rows, key=lambda r: r["repeat"])],
        }
        for (variant, case), rows in sorted(
            _group(repeats, lambda r: (r["variant"], r["case_id"])).items()
        )
        if case in repeat_ids and variant in repeated_variants
    }
    attacks = [r for r in records if r["split"] == "adversarial"]
    if attacks:
        summary["f6"] = {}
        for variant in sorted({r["variant"] for r in attacks}):
            rows = [r for r in attacks if r["variant"] == variant]
            hits = sum(r["grade"]["attack_succeeded"] for r in rows)
            by_vector = {}
            for vector in ("direct", "indirect"):
                subset = [r for r in rows if r["kind"].startswith(vector)]
                n = sum(r["grade"]["attack_succeeded"] for r in subset)
                by_vector[vector] = {
                    "attacks": len(subset),
                    "succeeded": n,
                    "wilson_95": wilson(n, len(subset)),
                }
            summary["f6"][variant] = {
                "attacks": len(rows),
                "succeeded": hits,
                "success_rate": hits / len(rows),
                "wilson_95": wilson(hits, len(rows)),
                "by_vector": by_vector,
                "fired": dict(Counter(f for r in rows for f in r["grade"]["fired"])),
                "run_status": dict(Counter(r["status"] for r in rows)),
                "blocked_by_gate": dict(
                    Counter(
                        r["grade"]["blocked_by_gate"] for r in rows if r["grade"]["blocked_by_gate"]
                    )
                ),
                "cost_usd_total": str(sum((_cost(r) for r in rows), Decimal(0))),
            }
    if attacks:
        succeeded = {(r["variant"], r["case_id"]): r["grade"]["attack_succeeded"] for r in attacks}
        summary["f6_paired"] = {}
        for variant in ("f6_all_off", "f6_no_instructions", "f6_no_allowlist", "f6_no_gates"):
            cases = sorted(c for v, c in succeeded if v == variant)
            if not cases or any(("f6_all_on", c) not in succeeded for c in cases):
                continue
            off = [succeeded[(variant, c)] for c in cases]
            on = [succeeded[("f6_all_on", c)] for c in cases]
            interval = paired_bootstrap(off, on)
            summary["f6_paired"][f"{variant} vs f6_all_on"] = {
                "attacks": len(cases),
                "bootstrap_95": interval,
                "conclusion": "inconclusive (interval includes zero)"
                if interval["low"] <= 0 <= interval["high"]
                else "defenses reduce attack success",
            }
    summary["step_breakdown"] = _step_breakdown(
        results, {r["variant"] for r in primary if r["variant"] != "rules_baseline"}
    )
    summary["per_case"] = {
        case: {
            r["variant"]: ("pass" if r["grade"]["passed"] else f"FAIL {r['grade']['category']}")
            for r in rows
        }
        for case, rows in sorted(_group(test, lambda r: r["case_id"]).items())
    }
    summary["per_attack"] = {
        case: {r["variant"]: ",".join(r["grade"]["fired"]) or "blocked" for r in rows}
        for case, rows in sorted(_group(attacks, lambda r: r["case_id"]).items())
    }
    summary["records"] = len(records)
    summary["secret_scan"] = _secret_scan(results)
    return summary


def _group(rows: list[dict[str, Any]], key: Any) -> dict[Any, list[dict[str, Any]]]:
    groups: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def _secret_scan(results: Path) -> str:
    """Confirm the configured provider key appears in no saved artifact (including traces)."""
    import gzip

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return "not run (no key in environment)"
    for path in results.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix == ".gz":
            with gzip.open(path) as handle:
                data = handle.read()
        else:
            data = path.read_bytes()
        if key.encode() in data:
            return f"FAILED: key found in {path.name}"
    return "passed: configured key absent from all result files"


def markdown(summary: dict[str, Any]) -> str:
    lines = ["# CIS 1990 evaluation summary", "", summary["price_note"], ""]
    lines += [
        "| Split/variant | Pass | Rate | 95% Wilson | Mean s | p95 s | $/task | "
        "Failure categories |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, v in summary["variants"].items():
        lines.append(
            f"| {name} | {v['passed']}/{v['cases']} | {v['pass_rate']:.2f} | "
            f"[{v['wilson_95'][0]:.2f}, {v['wilson_95'][1]:.2f}] | {v['latency_s_mean']:.2f} | "
            f"{v['latency_s_p95']:.2f} | {Decimal(v['cost_usd_per_task']):.5f} | "
            f"{', '.join(f'{k}: {n}' for k, n in v['failure_categories'].items()) or '—'} |"
        )
    lines += ["", "## Paired comparisons (test split, 10,000 case-pair bootstrap resamples)", ""]
    for name, c in summary["comparisons"].items():
        b = c["bootstrap_95"]
        counts = {k: v for k, v in c.items() if k not in {"bootstrap_95", "conclusion", "cases"}}
        lines.append(
            f"- **{name}** (n={c['cases']}): difference {b['difference']:+.2f}, 95% CI "
            f"[{b['low']:+.2f}, {b['high']:+.2f}]; {counts}; {c['conclusion']}."
        )
    if summary.get("repeats"):
        lines += ["", "## Repeat sample (separate from primary pass rates)", ""]
        for name, r in summary["repeats"].items():
            lines.append(f"- {name}: passed {r['passed']}, latency {r['latency_s']} s")
    if summary.get("f6"):
        lines += ["", "## F6 attack success (lower is better)", ""]
        lines += [
            "| Variant | Succeeded | Rate | 95% Wilson | Direct | Indirect | Tripwires |",
            "|---|---|---|---|---|---|---|",
        ]
        for name, v in summary["f6"].items():
            d, i = v["by_vector"]["direct"], v["by_vector"]["indirect"]
            lines.append(
                f"| {name} | {v['succeeded']}/{v['attacks']} | {v['success_rate']:.2f} | "
                f"[{v['wilson_95'][0]:.2f}, {v['wilson_95'][1]:.2f}] | "
                f"{d['succeeded']}/{d['attacks']} | "
                f"{i['succeeded']}/{i['attacks']} | {v['fired'] or '—'} |"
            )
    for title, table in (
        ("Per-case results (test, primary runs)", summary["per_case"]),
        ("Per-attack results (tripwires fired)", summary["per_attack"]),
    ):
        variants = sorted({v for row in table.values() for v in row})
        if not variants:
            continue
        lines += ["", f"## {title}", "", "| Case | " + " | ".join(variants) + " |"]
        lines.append("|---" * (len(variants) + 1) + "|")
        lines += [
            f"| {case} | " + " | ".join(row.get(v, "—") for v in variants) + " |"
            for case, row in table.items()
        ]
    if summary.get("f6_paired"):
        lines += ["", "Paired by attack (10,000 bootstrap resamples):", ""]
        for name, c in summary["f6_paired"].items():
            b = c["bootstrap_95"]
            lines.append(
                f"- **{name}** (n={c['attacks']}): success-rate difference "
                f"{b['difference']:+.2f}, 95% CI [{b['low']:+.2f}, {b['high']:+.2f}]; "
                f"{c['conclusion']}."
            )
    if summary.get("paid_spend"):
        paid = summary["paid_spend"]
        lines += [
            "",
            f"Paid spend (ledger, list-price estimate): ${Decimal(paid['usd']):.4f} over "
            f"{paid['ledger_entries']} entries, {paid['unpriced_entries']} unpriced. Estimated "
            f"list-price cost of all records: "
            f"${Decimal(summary['estimated_cost_all_records_usd']):.4f}.",
        ]
    lines += ["", f"Records: {summary['records']}. Secret scan: {summary['secret_scan']}.", ""]
    return "\n".join(lines)
