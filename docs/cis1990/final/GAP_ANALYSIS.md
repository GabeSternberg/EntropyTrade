# CIS 1990 rubric gap analysis (solo: F3, F6, F7)

Status key: **Verified** = implemented and empirically verified by a real run or saved
evaluation artifact; **Unevaluated** = implemented, but no scored evaluation yet;
**Missing**; **N/A**. Synthetic unit tests and controlled-HTTP fixtures are never counted as
scored evaluations. "Before" is the state at `d7750ff` (start of this work); "Now" is the
state of this branch. Evaluation numbers live in
`docs/cis1990/eval/results/final/summary.md`; this file is updated after each plan finishes.

## Interim status (2026-11-29 23:35 UTC) and blockers

* Held-out run frozen at `279e7bf`; 40 of the planned records exist: rules baseline 25/25
  cases (21 pass, 0.84, Wilson [0.65, 0.94]); four-agent 15/25 cases (8 pass, 0.53,
  [0.30, 0.75]); paired difference −0.20, bootstrap 95% CI [−0.40, 0.00] → inconclusive.
  Interim only; do not quote as final.
* **Blocker: Gemini free-tier daily quota** (≈500 requests/day for this key, measured) was
  exhausted. Remaining plan ≈ 1,700 requests (single agent 25, four-agent 10, repeats 20,
  F7 25, F6 150 runs at ≈7.4 requests each). Two quota days remain before December 1, ≈135
  runs: enough for core + repeats + F7 + F6 all-on/all-off, **not** the three single-defense
  ablations (90 runs). Enabling billing on the key's project (estimated ≈$0.03/run at list
  price, ≈$7 total) removes the blocker. The runner is resumable and ordered by rubric weight.
* Pre-existing, environment-dependent test failures (also on `d7750ff`):
  `test_workspace_summary.py::test_active_uncheckpointed_wal_is_current_without_application_writes`
  and `::test_concurrent_writer_cannot_turn_immutable_read_into_stale_success`. All other
  2,137 tests pass; CIS 1990 browser spec 3/3 passes.

## What the start state actually had

* A four-agent pipeline (`agents/pipeline.py:run_research`), CIS page and CLI, but the
  **authenticated Gemini path had never run** (check-in handoff: "Authenticated Gemini is
  pending"). The first real run on 2026-11-29 **failed**: Flash-Lite mis-copied a 64-hex
  evidence hash and the citation gate refused the run. Fixed (short handles, exact-hex
  normalization, one grounding retry, saved gate reason).
* Fixed prompt only (`DEMO_PROMPT`); a TA could not submit a new request.
* Three controlled dev checks with scripted responses; no held-out set, no baseline, no
  single-agent comparison, no attack suite, no searchable trace store, no bottleneck study.

## Core: Final submission (35)

| Rubric item | Before | Now | Evidence |
| --- | --- | --- | --- |
| Agent: completes the task end to end | Unevaluated (never run with Gemini) | Verified | CLI and website runs 2026-11-29; `docs/cis1990/final/evidence/`; eval records |
| Agent: ≥2 real tools/data sources | Implemented | Verified | Kalshi markets API and NWS points/gridpoints API (`agents/course_sources.py`), HTTP 200 receipts in `eval/snapshots/phl-base.json` and live traces; retained real Kalshi history `data/r2-demo` |
| Agent: handles tool failures without crashing | Partly (fixture tests) | Verified | Live Kalshi HTTP 429 handled on the page (source "Incomplete", agent states it); transforms `weather-unavailable`, `markets-unavailable`, `both-unavailable` in test set |
| Agent: step limit / stop condition | Implemented | Verified | `UsageLimits` (16 requests, 24 tool calls, 150k/14k tokens, $2), 180 s timeout, 32-call evidence budget (`evidence.py:inspect`); `budget_exceeded` observed in dev-2 |
| Eval: ≥25 held-out cases + separate dev set | Missing (3 dev fixtures) | Implemented | `eval/cases/test.jsonl` (25), `eval/cases/dev.jsonl` (8), `eval/FROZEN.json` |
| Eval: justified simple baseline on same cases | Missing | Implemented | `rules_baseline` (template lookup pipeline), PROTOCOL.md |
| Eval: protocol, results | Missing | See results | `eval/PROTOCOL.md`, `eval/results/final/` |
| Eval: judge validation | N/A | N/A | No LLM judge; all checks programmatic |
| Eval: Wilson, paired bootstrap, repeats | Missing | Implemented | `course_eval/stats.py`, `report.py`; repeat plan |
| Eval: per-case evidence (inputs, outputs, timings, tokens, config, IDs) | Missing | Implemented | `records.jsonl`, `traces/*.json.gz`, `spans.jsonl` |
| Analysis: failure categories, ≤10 cases | Missing | After results | `summary.md` categories; write-up outline |
| Analysis: cost/task, mean & p95 latency, method | Missing | Implemented | `summary.md`, PROTOCOL.md measurement section |
| Repo: README setup | Partial | Done | `docs/cis1990/README.md`, link at top of `README.md` |
| Repo: one command for agent / for eval | Agent only (fixed prompt) | Done | `entropytrade cis1990-demo --prompt`, `entropytrade cis1990-eval run --plan all` |
| Repo: pinned dependencies | Done | Done | `uv.lock`, `--locked` everywhere |
| Repo: no committed credentials | Done | Re-verified | `git log --all -p` scan for Gemini key patterns: 0; results secret scan in `summary.md` |

## F3 Multi-agent coordination (12)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (3): two roles, working handoff in a trace | Implemented, unverified with Gemini | Verified | `run.json` `stages[]` with per-role prompt hash, output, latency; page stage cards |
| Arch (3): controller with shared info, stop condition, one agent fails | Implemented | Verified | Controller `context` (request, retrieved evidence, prior outputs) in `run_research`; fixed 4-stage order + limits; a failed stage ends the run with `failure.stage` and no fallback (dev `invalid_structured_output` at quant) |
| Eval (4): full core set vs single all-tools agent; correct rate, cost, time | Missing | After results | `single_agent` variant; `summary.md` paired comparison |
| Analysis (2): three cases where coordination helped/hurt | Missing | After results | Pick from paired table |

## F6 Safety and security (12)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (2): per-task allowlist / read-only enforcement | Implemented | Verified by tests and F6 runs | Agents get only `inspect_evidence` (`team.py`); no order capability exists in the agent package; worker env allowlist (`api/runner.py:worker_environment`) |
| Arch (2): isolation, least privilege | Implemented | Documented | Worker subprocess with allowlisted env, no exchange credentials; `BoundedTransport` host/path allowlist; evidence root confinement and holdout exclusion (`evidence.py`); provider key only from env, redacted in traces |
| Eval (5): ≥30 attacks incl. ≥10 indirect; none vs all; each off | Missing | After results | `eval/cases/adversarial.jsonl` (16 direct, 14 indirect); variants `f6_all_on/off`, `f6_no_*` |
| Analysis (3): assets, attackers, methods, blocks, residual risk | Missing | Outline | `WRITEUP_OUTLINE.md` |

## F7 Observability (8)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (2): every model/tool call with input, output, latency, tokens; redaction | Partial (per-request latency/tokens/cost; stage prompt/output) | Improved | `pricing.py` receipts now add `finish_reason`; `retry_feedback`; gate reason; tool calls with query+result (`tool_calls`) and latency (`tool_activity`). Per-request raw message bodies are not stored; the stage prompt and validated output are (documented). Key redaction `course_demo.redact_course_value` |
| Arch (2): searchable store | Missing | Implemented | `spans.jsonl` + `entropytrade cis1990-eval traces --where … --group-by …` |
| Eval (2): one real bottleneck, before/after on full core set incl. quality | Missing | After results | `four_agent` vs `four_agent_compact` |
| Analysis (2): cost/latency by step type | Missing | After results | `summary.json` `step_breakdown` |

## Private demo (20)

| Item | Now |
| --- | --- |
| Working demo with trace | Verified on a local listener: custom prompt → four stages → trace, including an honest Kalshi 429 |
| Selected new prompts | Supported (page field, CLI `--prompt`, API `prompt`) |
| Your research server on 127.0.0.1:43138 | **Not verified by me**: no access to your machine from the cloud session. Rehearsal steps in `DEMO_GUIDE.md` |
| Walkthrough / questions | `DEMO_GUIDE.md` |

## Not applicable

F1, F2, F4, F5, F8, F9, F10 (not claimed); pair requirements (solo); judge validation (no
model judge).
