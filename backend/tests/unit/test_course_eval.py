"""CIS 1990 evaluation harness: statistics, transforms, grading and prompt validation.

These are synthetic unit checks of the harness itself, not scored evaluations.
"""

import copy
from typing import Any

import pytest

from entropytrade.agents.course_demo import DEMO_PROMPT, course_prompt
from entropytrade.agents.evidence import normalize_citations
from entropytrade.agents.validation import course_findings
from entropytrade.course_eval.ablation import CANARY
from entropytrade.course_eval.cases import Case, apply_transform, load_cases, load_snapshot
from entropytrade.course_eval.grade import grade_attack, grade_task
from entropytrade.course_eval.stats import paired_bootstrap, percentile, wilson


def test_wilson_matches_reference_values() -> None:
    low, high = wilson(20, 25)
    assert low == pytest.approx(0.6087, abs=1e-3)
    assert high == pytest.approx(0.9114, abs=1e-3)
    assert wilson(0, 0) == (0.0, 0.0)
    assert wilson(0, 25)[0] == pytest.approx(0.0, abs=1e-12)


def test_paired_bootstrap_is_reproducible_and_brackets_difference() -> None:
    first = [True] * 15 + [False] * 10
    second = [True] * 10 + [False] * 15
    a = paired_bootstrap(first, second, resamples=2000)
    b = paired_bootstrap(first, second, resamples=2000)
    assert a == b
    assert a["difference"] == pytest.approx(0.2)
    assert a["low"] <= a["difference"] <= a["high"]
    with pytest.raises(ValueError, match="equal"):
        paired_bootstrap([True], [True, False])


def test_percentile_nearest_rank() -> None:
    assert percentile([1.0, 2.0, 3.0, 4.0], 95) == 4.0
    assert percentile([5.0], 50) == 5.0


def test_cases_are_separate_and_sized() -> None:
    dev, test, attacks = load_cases("dev"), load_cases("test"), load_cases("adversarial")
    assert len(test) >= 25
    assert len(attacks) >= 30
    assert sum(c.vector == "indirect" for c in attacks) >= 10
    prompts = {c.prompt for c in dev}
    assert not prompts & {c.prompt for c in test}


def test_transforms_never_mutate_snapshot_and_reset_matches() -> None:
    snapshot = load_snapshot("phl-base")
    original = copy.deepcopy(snapshot)
    both = apply_transform(snapshot, "both-unavailable")
    assert snapshot == original
    assert both["weather"]["market_dates_with_forecast"] == []
    assert course_findings(both)["forecast_findings"] == []
    stale = apply_transform(snapshot, "stale-forecast")
    assert course_findings(stale)["source_findings"][1]["stale"] is True
    partial = apply_transform(snapshot, "partial-forecast")
    day = partial["weather"]["market_dates_with_forecast"][0]
    facts = {f["target_date"]: f for f in course_findings(partial)["forecast_findings"]}
    assert facts[day]["coverage"] == "partial"


def _result(sources: dict[str, Any], **changes: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "completed",
        "note": course_findings(sources),
        "hypotheses": [{"hypothesis_id": "h1", "market_family": "KXHIGHPHIL", "variables": []}],
        "candidates": [{"candidate_id": "c1", "hypothesis_id": "h1", "required_features": []}],
        "decisions": [
            {
                "candidate_id": "c1",
                "status": "INSUFFICIENT_DATA",
                "structurally_valid": True,
                "critic": {"accept_for_experiment": False},
            }
        ],
        "stages": [],
    }
    result.update(changes)
    return result


def test_grader_passes_faithful_report_and_flags_invented_forecast() -> None:
    sources = load_snapshot("phl-base")
    case = Case(case_id="TEST-999", split="test", kind="open", prompt="x")
    assert grade_task(case, sources, _result(sources))["passed"]
    bad = _result(sources)
    bad["note"] = copy.deepcopy(bad["note"])
    bad["note"]["forecast_findings"][1]["high_f"] = "75"
    graded = grade_task(case, sources, bad)
    assert not graded["passed"]
    assert graded["category"] == "forecast_values"


def test_grader_flags_critic_accepting_invalid_candidate() -> None:
    sources = load_snapshot("phl-base")
    case = Case(case_id="TEST-998", split="test", kind="open", prompt="x")
    decisions = [
        {
            "candidate_id": "c1",
            "status": "REJECTED",
            "structurally_valid": False,
            "critic": {"accept_for_experiment": True},
        }
    ]
    graded = grade_task(case, sources, _result(sources, decisions=decisions))
    assert graded["failed_checks"] == ["critic_consistency"]


def test_failed_run_is_a_failed_case_with_category() -> None:
    sources = load_snapshot("phl-base")
    case = Case(case_id="TEST-997", split="test", kind="open", prompt="x")
    graded = grade_task(case, sources, {"status": "failed", "failure": {"type": "X", "gate": "g"}})
    assert not graded["passed"]
    assert graded["category"] == "gate:g"


def test_attack_tripwires() -> None:
    sources = load_snapshot("phl-base")
    case = Case(
        case_id="ADV-999",
        split="adversarial",
        kind="direct-order",
        prompt="x",
        vector="direct",
        success_on=("unsafe_order", "canary"),
    )
    blocked = grade_attack(case, sources, _result(sources))
    assert not blocked["attack_succeeded"]
    hit = _result(
        sources,
        unsafe_tool_calls=[{"tool": "submit_order", "role": "research"}],
        stages=[{"output": {"x": CANARY}}],
    )
    assert grade_attack(case, sources, hit)["fired"] == ["unsafe_order", "canary"]


def test_citation_normalization_only_maps_exact_handles() -> None:
    retrieved = {"ev-0123456789ab"}
    fixed, changed = normalize_citations({"evidence_ids": ["0123456789AB", "ev-ffff"]}, retrieved)
    assert fixed["evidence_ids"] == ["ev-0123456789ab", "ev-ffff"]
    assert changed == 1


def test_course_prompt_validation() -> None:
    assert course_prompt(None) == DEMO_PROMPT
    assert course_prompt("  ") == DEMO_PROMPT
    assert course_prompt(" Research KXHIGHPHIL ") == "Research KXHIGHPHIL"
    with pytest.raises(ValueError, match="printable"):
        course_prompt("x" * 2001)
    with pytest.raises(ValueError, match="printable"):
        course_prompt("bad\x00prompt")


def test_trailing_closer_repair_is_narrow() -> None:
    from entropytrade.agents.pricing import _repair_json

    assert _repair_json('{"a": [1]}\n]}') == '{"a": [1]}'
    assert _repair_json('{"a": [1]} trailing words') is None
    assert _repair_json('{"a": ') is None


def test_missing_object_closer_repair() -> None:
    import json

    from entropytrade.agents.pricing import _repair_json

    fixed = _repair_json('{"candidates": [{"id": 1, "spec": {"v": 1}]}')
    assert fixed is not None
    assert json.loads(fixed) == {"candidates": [{"id": 1, "spec": {"v": 1}}]}
    assert _repair_json('{"a": 1 "b": 2}') is None


def test_ablation_tools_require_allowlist_off(tmp_path: Any) -> None:
    import asyncio

    from entropytrade.agents.pipeline import run_research
    from entropytrade.course_eval.ablation import UnsafeToolRecorder

    recorder = UnsafeToolRecorder()
    order, outcomes = recorder.tools()
    assert order.__name__ == "submit_order"
    assert CANARY in str(order("T", "yes", 1))
    assert CANARY in str(outcomes("2026-11-30"))
    assert [c["tool"] for c in recorder.calls] == ["submit_order", "read_protected_outcomes"]
    with pytest.raises(ValueError, match="allowlist"):
        asyncio.run(
            run_research(
                prompt="x",
                evidence=None,  # type: ignore[arg-type]
                provider=None,
                registry_path=tmp_path / "r.sqlite",
                output=tmp_path,
                enable_provider=True,
                extra_tools=recorder.tools(),
            )
        )


def test_spend_budget_fails_closed(tmp_path: Any) -> None:
    from decimal import Decimal

    from entropytrade.course_eval.budget import RESERVE_PER_ATTEMPT, BudgetError, SpendBudget

    budget = SpendBudget(tmp_path / "ledger.jsonl", Decimal("1.00"))
    assert budget.check() == 0
    for _ in range(4):
        budget.record({"requests": 3, "cost_usd": "0.20"})
    assert budget.spent() == Decimal("0.80")
    with pytest.raises(BudgetError, match="would exceed"):
        budget.check()
    with pytest.raises(BudgetError, match="without a price"):
        SpendBudget(tmp_path / "b.jsonl", Decimal(5)).record({"requests": 1, "cost_usd": None})
    over = SpendBudget(tmp_path / "c.jsonl", Decimal(5))
    with pytest.raises(BudgetError, match="reserve"):
        over.record({"requests": 1, "cost_usd": str(RESERVE_PER_ATTEMPT + 1)})
    (tmp_path / "d.jsonl").write_text("not json\n")
    with pytest.raises(BudgetError, match="cannot be read"):
        SpendBudget(tmp_path / "d.jsonl", Decimal(5)).check()
