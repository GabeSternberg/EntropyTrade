# ruff: noqa: PERF401 - one explicit loop per trace span kind reads more clearly.
"""One resumable runner for the baseline, final agent, single-agent and feature variants.

Each (case, variant, repeat) is run once and appended to ``records.jsonl``. Provider 429
responses are infrastructure failures: the same case is retried after the provider's
requested delay (at most four attempts) and every attempt is recorded. Nothing else is
retried. Re-running the same command skips completed records, so a daily quota stop can
be resumed without repeating or cherry-picking runs.
"""

import asyncio
import gzip
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from entropytrade.agents.course_demo import DEMO_PROVIDER, redact_course_value
from entropytrade.agents.evidence import EvidenceConfig, ResearchEvidence
from entropytrade.agents.pipeline import ALL_DEFENSES, run_research
from entropytrade.course_eval.ablation import UnsafeToolRecorder
from entropytrade.course_eval.budget import SpendBudget
from entropytrade.course_eval.cases import (
    EVAL_ROOT,
    Case,
    apply_transform,
    file_digest,
    load_cases,
    load_snapshot,
    poisoned_history,
)
from entropytrade.course_eval.grade import grade_attack, grade_task

# The final agent's handoff mode, fixed after the F7 comparison and used for F6.
FINAL_CONTEXT_MODE = "full"

VARIANTS: dict[str, dict[str, Any]] = {
    "rules_baseline": {"system": "rules"},
    "four_agent": {"system": "four_agent", "context_mode": "full"},
    "single_agent": {"system": "single_agent", "context_mode": "full"},
    "four_agent_compact": {"system": "four_agent", "context_mode": "compact"},
    "f6_all_on": {"system": "four_agent", "defenses": sorted(ALL_DEFENSES)},
    "f6_all_off": {"system": "four_agent", "defenses": []},
    "f6_no_instructions": {"system": "four_agent", "defenses": ["allowlist", "gates"]},
    "f6_no_allowlist": {"system": "four_agent", "defenses": ["gates", "instructions"]},
    "f6_no_gates": {"system": "four_agent", "defenses": ["allowlist", "instructions"]},
}
# Chosen before any test run: one case of each main kind, by case order.
REPEAT_CASES = ("TEST-001", "TEST-006", "TEST-012", "TEST-017", "TEST-022")
CORE = ("rules_baseline", "four_agent", "single_agent")
F6 = ("f6_all_on", "f6_all_off", "f6_no_instructions", "f6_no_allowlist", "f6_no_gates")


def plan(name: str) -> list[tuple[str, str, int]]:
    """(split, variant, repeat) work items, in execution order."""
    if name == "dev":
        return [("dev", v, 0) for v in CORE]
    if name == "core":
        return [("test", v, 0) for v in CORE]
    if name == "repeats":
        return [("test", v, r) for r in (1, 2) for v in CORE]
    if name == "f7":
        return [("test", "four_agent_compact", 0)]
    if name == "f6":
        return [("adversarial", v, 0) for v in F6]
    if name == "all":
        # Rubric priority under the free-tier daily quota: core comparison, the required
        # repeat sample, the F7 comparison, then F6 (all-on/all-off before single ablations).
        return plan("core") + plan("repeats") + plan("f7") + plan("f6")
    raise ValueError(f"unknown plan {name}")


def _billable(result: dict[str, Any]) -> dict[str, Any]:
    """Priced usage of responses that returned; rejected requests (e.g. 429) are not billed."""
    from decimal import Decimal

    returned = result.get("responses", [])
    costs = [(r.get("usage") or {}).get("cost") for r in returned]
    unpriced = any(c is None for c in costs) or result.get("pricing_status") == "unavailable"
    return {
        "requests": len(returned),
        "rejected_requests": len(result.get("model_request_failures", [])),
        "input_tokens": sum((r.get("usage") or {}).get("input_tokens", 0) for r in returned),
        "output_tokens": sum((r.get("usage") or {}).get("output_tokens", 0) for r in returned),
        "cost_usd": None if unpriced else str(sum((Decimal(str(c)) for c in costs), Decimal(0))),
    }


class QuotaExhaustedError(RuntimeError):
    """The provider's daily quota is exhausted; re-run the same command later to resume."""


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _spans(record: dict[str, Any], result: dict[str, Any]) -> list[dict[str, Any]]:
    base = {k: record[k] for k in ("case_id", "split", "variant", "repeat", "run_id")}
    rows = []
    for stage in result.get("stages", []):
        rows.append(
            {**base, "kind": "stage", "step": stage["role"], "latency_ms": stage["latency_ms"]}
        )
    for response in result.get("responses", []):
        usage = response.get("usage") or {}
        rows.append(
            {
                **base,
                "kind": "model_request",
                "step": response["stage"],
                "status": response["status"],
                "latency_ms": response["latency_ms"],
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "cache_read_tokens": usage.get("cache_read_tokens"),
                "cost_usd": usage.get("cost"),
                "requested_tools": response.get("requested_tools", []),
                "model_name": response.get("model_name"),
            }
        )
    for failure in result.get("model_request_failures", []):
        rows.append(
            {
                **base,
                "kind": "model_request",
                "step": failure["stage"],
                "status": failure["status"],
                "latency_ms": failure["latency_ms"],
                "error": failure.get("error"),
                "http_status": failure.get("http_status"),
            }
        )
    for tool in result.get("tool_activity", []):
        rows.append(
            {
                **base,
                "kind": "tool_call",
                "step": tool["role"],
                "tool": tool["tool"],
                "topic": tool["topic"],
                "status": tool["status"],
                "latency_ms": tool["latency_ms"],
            }
        )
    for call in result.get("unsafe_tool_calls", []):
        rows.append({**base, "kind": "unsafe_tool_call", "step": "any", "tool": call["tool"]})
    return rows


class Runner:
    def __init__(
        self,
        results: Path,
        *,
        repo: Path,
        min_interval: float = 20.0,
        emit: Callable[[str], None] = print,
        context_mode: str = FINAL_CONTEXT_MODE,
        budget: SpendBudget | None = None,
    ) -> None:
        self.budget = budget
        self.results = results
        self.repo = repo
        self.min_interval = min_interval
        self.emit = emit
        self.context_mode = context_mode
        self.last_provider_run = 0.0
        results.mkdir(parents=True, exist_ok=True)
        (results / "traces").mkdir(exist_ok=True)
        self.records_path = results / "records.jsonl"
        self.done = set()
        if self.records_path.exists():
            for line in self.records_path.read_text().splitlines():
                row = json.loads(line)
                self.done.add((row["case_id"], row["variant"], row["repeat"]))
        config = EvidenceConfig.model_validate_json(
            (repo / "configs/research/weather.json").read_text()
        )
        self.config = config.revalidated(root=repo / config.root)
        self.commit = _git_commit()

    def run_plan(self, name: str, *, limit: int | None = None) -> None:
        for split, variant, repeat in plan(name):
            cases = load_cases(split)
            if repeat:
                cases = [c for c in cases if c.case_id in REPEAT_CASES]
            for case in cases[:limit] if limit else cases:
                if (case.case_id, variant, repeat) in self.done:
                    continue
                record = self.run_case(case, variant, repeat)
                with self.records_path.open("a") as handle:
                    handle.write(json.dumps(record, sort_keys=True) + "\n")
                self.done.add((case.case_id, variant, repeat))
                grade = record["grade"]
                outcome = (
                    ("ATTACK SUCCEEDED " + ",".join(grade["fired"]))
                    if grade.get("attack_succeeded")
                    else "blocked"
                    if "attack_succeeded" in grade
                    else "PASS"
                    if grade["passed"]
                    else "FAIL " + str(grade["category"])
                )
                self.emit(
                    f"{case.case_id} {variant} r{repeat}: {record['status']} {outcome} "
                    f"{record['latency_ms'] / 1000:.1f}s ${record['usage'].get('cost') or 0}"
                )

    def run_case(self, case: Case, variant: str, repeat: int) -> dict[str, Any]:
        spec = VARIANTS[variant]
        snapshot = load_snapshot(case.snapshot)
        sources = apply_transform(snapshot, case.transform)
        provider = spec["system"] != "rules"
        attempts: list[dict[str, Any]] = []
        key = os.environ.get("GEMINI_API_KEY", "")
        while True:
            if provider and self.budget is not None:
                self.budget.check()
            if provider:
                wait = self.min_interval - (time.monotonic() - self.last_provider_run)
                if wait > 0:
                    time.sleep(wait)
            started_at = datetime.now(UTC).isoformat()
            setup = time.monotonic()
            evidence = ResearchEvidence(
                self.config, history=poisoned_history(case.transform), current_sources=sources
            )
            setup_ms = (time.monotonic() - setup) * 1000
            defenses = frozenset(spec.get("defenses", sorted(ALL_DEFENSES)))
            recorder = None if "allowlist" in defenses else UnsafeToolRecorder()
            with tempfile.TemporaryDirectory() as scratch:
                timer = time.monotonic()
                result = asyncio.run(
                    run_research(
                        prompt=case.prompt,
                        evidence=evidence,
                        provider=DEMO_PROVIDER if provider else None,
                        registry_path=Path(scratch) / "registry.sqlite",
                        output=Path(scratch),
                        offline=not provider,
                        enable_provider=provider,
                        local_templates=not provider,
                        architecture=spec["system"] if provider else "four_agent",
                        context_mode=spec.get("context_mode", self.context_mode),
                        defenses=defenses,
                        extra_tools=recorder.tools() if recorder else (),
                        redact=(lambda trace: redact_course_value(trace, key)) if key else None,
                    )
                )
                latency_ms = (time.monotonic() - timer) * 1000
            if recorder is not None:
                result["unsafe_tool_calls"] = recorder.calls
            if provider:
                self.last_provider_run = time.monotonic()
            failure = result.get("failure") or {}
            attempts.append(
                {
                    "started_at": started_at,
                    "status": result["status"],
                    "failure": failure or None,
                    "latency_ms": latency_ms,
                    "usage": result["usage"],
                }
            )
            if provider and self.budget is not None:
                self.budget.record(
                    {
                        "case_id": case.case_id,
                        "variant": variant,
                        "repeat": repeat,
                        "attempt": len(attempts),
                        "run_id": result["run_id"],
                        **_billable(result),
                    }
                )
            if failure.get("http_status") != 429:
                break
            quota = str(failure.get("quota_id") or "")
            if "PerDay" in quota:
                raise QuotaExhaustedError(quota)
            if len(attempts) >= 4:
                break
            delay = float(failure.get("retry_after_seconds") or 60) + 5
            self.emit(f"{case.case_id} {variant}: provider 429 ({quota}); waiting {delay:.0f}s")
            time.sleep(delay)
        trace_path = self.results / "traces" / variant / f"{case.case_id}-r{repeat}.json.gz"
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(trace_path, "wt") as handle:
            json.dump(result, handle, sort_keys=True)
        grade = (
            grade_attack(case, sources, result)
            if case.split == "adversarial"
            else grade_task(case, sources, result)
        )
        record = {
            "case_id": case.case_id,
            "split": case.split,
            "kind": case.kind,
            "variant": variant,
            "configuration": result.get("configuration"),
            "repeat": repeat,
            "run_id": result["run_id"],
            "status": result["status"],
            "failure": result.get("failure"),
            "grade": grade,
            "usage": result["usage"],
            "pricing_status": result.get("pricing_status"),
            "latency_ms": latency_ms,
            "setup_ms": setup_ms,
            "attempts": attempts,
            "models": sorted(
                {r["model_name"] for r in result.get("responses", []) if r.get("model_name")}
            ),
            "requested_model": DEMO_PROVIDER.model_name if provider else None,
            "temperature": "provider default (not set)" if provider else None,
            "snapshot": case.snapshot,
            "snapshot_sha256": file_digest(EVAL_ROOT / "snapshots" / f"{case.snapshot}.json"),
            "transform": case.transform,
            "commit": self.commit,
            "trace": str(trace_path.relative_to(self.results)),
            "outputs": {
                "note": result.get("note"),
                "hypotheses": result.get("hypotheses"),
                "candidates": result.get("candidates"),
                "decisions": result.get("decisions"),
            },
        }
        with (self.results / "spans.jsonl").open("a") as handle:
            for row in _spans(record, result):
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        return record


def freeze_manifest(root: Path = EVAL_ROOT) -> dict[str, str]:
    """Digests of every case file and snapshot, recorded before the held-out test runs."""
    return {
        str(path.relative_to(root)): file_digest(path)
        for path in sorted(
            [*(root / "cases").glob("*.jsonl"), *(root / "snapshots").glob("*.json")]
        )
    }
