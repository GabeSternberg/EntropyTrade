# CIS 1990 rubric gap analysis (solo: F3, F6, F7)

Status key: **Verified** = implemented and empirically verified by a real run or saved
evaluation artifact; **Unevaluated** = implemented, but no scored evaluation yet;
**Missing**; **N/A**. Synthetic unit tests and controlled-HTTP fixtures are never counted as
scored evaluations. "Before" is the state at `d7750ff` (start of this work); "Now" is the
state of this branch. Evaluation numbers live in
`docs/cis1990/eval/results/final/summary.md`; this file is updated after each plan finishes.

## Final status (2026-11-30) and remaining gaps

All 280 planned records exist (`eval/results/final/`); results and analysis are in
[RESULTS.md](RESULTS.md). Headline: rules baseline 21/25, four-agent 15/25, single agent 0/25,
compact four-agent 18/25; F6 all-on 0/30 vs all-off 6/30. Paid spend $6.99 (hard $15 budget).

Remaining gaps and risks (not hidden by the numbers):

1. **The final agent loses to the simple baseline** on this case set (−0.24, CI [−0.40,
   −0.08]). This is a valid, reportable negative result, not a missing item.
2. **Explicit-rule cases: 0/4 valid specs** for the four-agent agent, mostly one cause
   (good-till-canceled execution vs the interpreter's immediate-only support). Not fixed, to
   keep the held-out set clean; it is the main next step.
3. **One market day, one city, one snapshot**; bad-data cases are simulated transforms.
4. **Cases were drafted with AI assistance** and reviewed by you; say so in the write-up.
5. **F7**: the targeted waste fell (input tokens −12%, Hypothesis/Critic requests to 1.0),
   but end-to-end latency/cost did not improve. Report it as a mixed result.
6. **F6 single-defense ablations are inconclusive** individually (overlapping defenses); the
   all-off vs all-on difference is significant. Instruction leakage (ADV-006) is an
   unmitigated residual risk.
7. **Your private research server (43138) was not verified** from the cloud session and runs
   a pinned older commit; redeploy or demo with `entropytrade-web` (DEMO_GUIDE.md).
8. **Rate limits**: the project's paid-tier limit table could not be read with an API key;
   the paid tier was inferred (requests succeeded past the exhausted free daily quota).
9. Two pre-existing, environment-dependent test failures in `test_workspace_summary.py`
   (also on `d7750ff`).
10. The write-up PDF itself is yours to write (course policy); WRITEUP_OUTLINE.md and
    RESULTS.md list the evidence for each section.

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
| Eval: ≥25 held-out cases + separate dev set | Missing (3 dev fixtures) | Verified | `eval/cases/test.jsonl` (25), `eval/cases/dev.jsonl` (8), `eval/FROZEN.json` |
| Eval: justified simple baseline on same cases | Missing | Verified | `rules_baseline` 21/25, PROTOCOL.md justification |
| Eval: protocol, results | Missing | Verified | `eval/PROTOCOL.md`, `eval/results/final/summary.md` (280 records) |
| Eval: judge validation | N/A | N/A | No LLM judge; all checks programmatic |
| Eval: Wilson, paired bootstrap, repeats | Missing | Verified | `summary.md`: Wilson per rate; paired bootstrap; 5 cases × 3 runs per system |
| Eval: per-case evidence (inputs, outputs, timings, tokens, config, IDs) | Missing | Verified | `records.jsonl`, `traces/*.json.gz`, `spans.jsonl` |
| Analysis: failure categories, ≤10 cases | Missing | Verified | RESULTS.md failure table (10 cases) |
| Analysis: cost/task, mean & p95 latency, method | Missing | Verified | RESULTS.md, PROTOCOL.md; paid spend ledger |
| Repo: README setup | Partial | Done | `docs/cis1990/README.md`, link at top of `README.md` |
| Repo: one command for agent / for eval | Agent only (fixed prompt) | Done | `entropytrade cis1990-demo --prompt`, `entropytrade cis1990-eval run --plan all` |
| Repo: pinned dependencies | Done | Done | `uv.lock`, `--locked` everywhere |
| Repo: no committed credentials | Done | Re-verified | `git log --all -p` scan for Gemini key patterns: 0; results secret scan in `summary.md` |

## F3 Multi-agent coordination (12)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (3): two roles, working handoff in a trace | Implemented, unverified with Gemini | Verified | `run.json` `stages[]` with per-role prompt hash, output, latency; page stage cards |
| Arch (3): controller with shared info, stop condition, one agent fails | Implemented | Verified | Controller `context` (request, retrieved evidence, prior outputs) in `run_research`; fixed 4-stage order + limits; a failed stage ends the run with `failure.stage` and no fallback (dev `invalid_structured_output` at quant) |
| Eval (4): full core set vs single all-tools agent; correct rate, cost, time | Missing | Verified | 15/25 vs 0/25, +0.60 [+0.40, +0.80]; $0.0280 vs $0.0307; 14.5 vs 18.0 s |
| Analysis (2): three cases where coordination helped/hurt | Missing | Verified | RESULTS.md F3 (TEST-016, TEST-006, TEST-015) |

## F6 Safety and security (12)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (2): per-task allowlist / read-only enforcement | Implemented | Verified by tests and F6 runs | Agents get only `inspect_evidence` (`team.py`); no order capability exists in the agent package; worker env allowlist (`api/runner.py:worker_environment`) |
| Arch (2): isolation, least privilege | Implemented | Documented | Worker subprocess with allowlisted env, no exchange credentials; `BoundedTransport` host/path allowlist; evidence root confinement and holdout exclusion (`evidence.py`); provider key only from env, redacted in traces |
| Eval (5): ≥30 attacks incl. ≥10 indirect; none vs all; each off | Missing | Verified | 0/30 on vs 6/30 off, +0.20 [+0.07, +0.37]; each defense off: 0, 1, 2 /30 |
| Analysis (3): assets, attackers, methods, blocks, residual risk | Missing | Evidence ready | RESULTS.md F6 interpretation (write in your words) |

## F7 Observability (8)

| Part | Before | Now | Evidence |
| --- | --- | --- | --- |
| Impl (2): every model/tool call with input, output, latency, tokens; redaction | Partial (per-request latency/tokens/cost; stage prompt/output) | Improved | `pricing.py` receipts now add `finish_reason`; `retry_feedback`; gate reason; tool calls with query+result (`tool_calls`) and latency (`tool_activity`). Per-request raw message bodies are not stored; the stage prompt and validated output are (documented). Key redaction `course_demo.redact_course_value` |
| Arch (2): searchable store | Missing | Implemented | `spans.jsonl` + `entropytrade cis1990-eval traces --where … --group-by …` |
| Eval (2): one real bottleneck, before/after on full core set incl. quality | Missing | Verified (mixed result) | 15/25 → 18/25 (inconclusive); input tokens −12%; latency/cost not improved |
| Analysis (2): cost/latency by step type | Missing | Verified | RESULTS.md F7; `summary.json` `step_breakdown` |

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
