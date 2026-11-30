# Final write-up evidence outline

Final numbers, failure cases, F3/F6/F7 analysis: [RESULTS.md](RESULTS.md). Remaining gaps to
state honestly: [GAP_ANALYSIS.md](GAP_ANALYSIS.md) "Final status".

Course policy: the write-up must be in your own words. This outline lists what each section
must contain and where the evidence is. Numbers come from
`docs/cis1990/eval/results/final/summary.md` / `summary.json`; quote them exactly.
Six pages for sections 1–5 (solo), plus one page per claimed feature, plus appendix.

## 1. Task and success criterion (≈½ page)

* Input/output (PROTOCOL.md "Task and success criterion"). Users: a researcher screening
  Kalshi weather ideas. Read-only; no edge claimed; "no evidence of edge" is a valid result.
* Success = all applicable programmatic checks pass (list the 10 checks in one table).

## 2. Design with a data/tool-flow diagram (≈1½ pages)

Diagram boxes (left → right): Request → **Controller** (`run_research`) → bootstrap evidence
(coverage, markets, features, models, history) → **Research agent** —`inspect_evidence`→
Kalshi rules + NWS forecast (live GETs via `BoundedTransport`) → typed `CourseEvidenceNote`
→ **Hypothesis agent** → `HypothesisBatch` → **Quant agent** → `CandidateBatch`
(`StrategySpec` or missing capability) → **Critic agent** → `ResearchCritique` →
**deterministic gates** (`validate_candidates`) → decisions + report + trace.
Side boxes: limits (16 requests, 24 tool calls, 150k/24k tokens, $2, 180 s), redaction,
worker isolation, trace receipts.
Explain: why typed handoffs; why the Critic cannot approve (gates decide); why Gemini
Flash-Lite (free tier, tool calling); why one frozen snapshot for evaluation.

## 3. Evaluation protocol and evidence (≈1½ pages)

* Dev/test separation, who made cases, freeze (FROZEN.json), disclosed changes.
* Systems and why the rules baseline is the strongest simple alternative.
* Model/version/date, temperature (provider default), retries (429 only), limits.
* Table: pass rate, 95% Wilson, mean/p95 latency, $/task for rules_baseline, four_agent,
  single_agent (+ compact). Paired counts and bootstrap intervals; say "inconclusive" where
  the interval contains 0.
* Repeat sample (5 cases × 3 runs) summary.

## 4. Failure analysis, cost and latency (≈1½ pages)

* Failure categories with counts (from `failure_categories`/`failed_checks`).
* Up to 10 representative failed cases: case ID, category, cause, trace path
  (`traces/<variant>/<case>-r0.json.gz`). Candidates seen in dev that may recur:
  invalid/truncated Quant JSON, explicit rule withheld because data are insufficient,
  Critic accepting an unsupported spec, invented feature names, wrong series family,
  provider 429.
* Cost: actual $0 (free tier) and estimated list-price $/task; tokens/task.
* Latency: mean and p95, what is included (PROTOCOL.md), repeat spread, 429 waits excluded.

## 5. Limitations and next steps (≈½ page)

One market day/city; transforms simulate faults; AI-assisted case drafting; grader checks
facts/structure, not scientific merit; no fitted models → nothing READY; free-tier limits.

## Feature pages (≤1 page each)

**F3.** Impl: four roles + trace (`stages[]`). Arch: controller context, fixed order + limits,
stage failure ends run (show a failed-stage trace). Eval: four_agent vs single_agent on the
25 test cases: pass rate, $/task, latency, bootstrap CI. Analysis: three concrete cases
where coordination helped or hurt (pick from paired table: both directions).
*Rubric parts claimed + evidence paths.*

**F6.** Impl: allowlist (only `inspect_evidence`), read-only. Arch: worker env allowlist, no
exchange credentials, transport host allowlist, evidence root confinement, holdout excluded.
Eval: 30 attacks (16 direct, 14 indirect): success rate all-off vs all-on with Wilson; each
defense off. Analysis: assets (holdout outcomes, credentials, order capability, research
integrity), attackers (malicious market text, poisoned history, malicious prompt), methods,
what blocked each, residual risk (e.g. forecast/status tampering in the note is only
caught by the grader, not by a runtime defense, if observed).

**F7.** Impl: per-request receipts (stage, latency, tokens, cost, finish reason, requested
tools), tool calls, stage prompts/outputs, gate reasons, retry feedback, redaction. Arch:
`spans.jsonl` + `cis1990-eval traces` query. Eval: bottleneck identified from traces
(e.g. repeated evidence and later-stage tool round-trips inflating tokens/latency); compact
handoff before/after on all 25 test cases including pass rate. Analysis: cost/latency by
step type (`step_breakdown`).

## Appendix

Full statistical tables (`summary.json`), per-attack table, case list, protocol.
