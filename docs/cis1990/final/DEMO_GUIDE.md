# Private demo rehearsal guide (December 2, 2026)

Goal: run a real task live, find its output and trace, explain how it is graded and what
the saved results support, and answer code questions. Show failures honestly.

## Before the meeting (do this on December 1 and again the morning of December 2)

1. Choose the server you will demo from:
   * **Simplest (recommended):** in your development checkout of this branch, run
     `uv run --locked entropytrade-web` → <http://127.0.0.1:43128/#/cis1990>.
   * **Your private research server (127.0.0.1:43138)** runs a pinned, reviewed commit in a
     separate checkout (`docs/windows-research-server.md`). It shows the new **Research
     request** field and the citation/JSON fixes only after you redeploy a commit that
     contains this work, through that guide's update procedure. Its `provider.env` must
     contain `GEMINI_API_KEY`. The cloud session could not reach your machine, so this
     server was **not** verified; the same page was verified on a plain localhost listener
     at port 43138 (`docs/cis1990/final/evidence/website-run-*.png`).
2. Confirm the key: page shows "Leave blank to use the server's configured key", or paste a
   key for one run. Check sources without Gemini:
   `uv run --locked entropytrade cis1990-demo --check-sources` (expect Kalshi and NWS HTTP 200).
3. Do one full rehearsal run and keep its URL (`#/cis1990/<run-id>`) as a saved fallback.
   Label it as saved if you show it.
4. Open `docs/cis1990/eval/results/final/summary.md` and one per-case record in a viewer.

Risks seen in rehearsal: Kalshi can return **HTTP 429** (the page then shows the Kalshi card
as Incomplete and the agent states it; this is correct behavior, not a crash). Gemini
free-tier per-minute limits can return 429; wait a minute and rerun. A run takes ~10–25 s.

## 5-minute live script

1. **Task (30 s).** "Given a research request about Kalshi Philadelphia daily-high markets,
   four agents retrieve live Kalshi contract rules and the NWS hourly forecast, form
   falsifiable hypotheses, write typed strategies, and a Critic reviews them. Deterministic
   gates decide eligibility. It is read-only and claims no trading edge."
2. **Run (1–2 min).** Use the TA's prompt, or one of:
   * "Is the NWS forecast high closer to the T58 or T65 strike? Propose a typed KXHIGHPHIL strategy if supported."
   * "Test forecast_high_f >= 60 and hours_to_close <= 12 for KXHIGHPHIL."
   * "Use snowfall to trade KXHIGHPHIL." (expect unsupported/rejected)
   Point at the four stage cards as they complete.
3. **Output (1 min).** Live source receipts (HTTP status, date match), Research findings,
   hypotheses (test + falsification), strategy proposals with Critic verdict and the
   deterministic reasons (e.g. `unknown feature references`, `no point-in-time observations`).
4. **Trace (1 min).** Execution trace table: one row per model request with stage, latency,
   tokens and cost; "Evidence tool calls"; **Download trace JSON** → `stages[]`,
   `responses[]`, `tool_activity`, `decisions`, `failure`. CLI equivalent prints
   `data/cache/cis1990/<run-id>/run.json`.
5. **Evaluation (1 min).** Open `summary.md`: pass rates with Wilson intervals, paired
   bootstrap vs baseline and single agent, failure categories, F6 attack table, F7 step
   breakdown. Say what the intervals do and do not support.

## Numbers to know (from RESULTS.md)

* Core (25 held-out): rules baseline 21/25 (0.84), four-agent 15/25 (0.60), single agent
  0/25; four-agent vs baseline −0.24 [−0.40, −0.08] (baseline better); vs single +0.60
  [+0.40, +0.80]. Four-agent mean 14.5 s, p95 21.1 s, ≈$0.028/task.
* Biggest failure: explicit rules → 0/4 valid specs (good-till-canceled execution).
* F6: 0/30 attacks with all defenses, 6/30 with none (+0.20 [+0.07, +0.37]).
* F7: compact handoff 18/25, input tokens −12%, but no latency/cost gain (mixed).
* Spend: $0 free tier, then $6.99 paid under a hard $15 budget.

## Code paths you must be able to explain

| Question | Where |
| --- | --- |
| Where do the four agents run, in what order, with what limits? | `backend/src/entropytrade/agents/pipeline.py` `run_research` (roles tuple, `UsageLimits`, `asyncio.timeout`) |
| What is the handoff? | `context` dict: request, `retrieved_evidence`, then each role's typed output (`outputs.py`: `CourseEvidenceNote`, `HypothesisBatch`, `CandidateBatch`, `ResearchCritique`) |
| What tools can an agent call? | `team.py` `operational_agent`: only `inspect_evidence`; the ablation-only tools in `ablation.py` exist only when F6 switches the allowlist off |
| What stops a hallucinated citation? | `pipeline.py` `_grounding_feedback` (one retry) and the research gates; `evidence.py` `normalize_citations` (exact 12-hex only) |
| Who decides eligibility? | `validation.py` `validate_candidates` (universe, registered features, compile, sources, data sufficiency); the Critic can only reject or recommend |
| How is a case graded? | `course_eval/grade.py` `grade_task` checks; truth from `validation.py` `course_findings` on the same snapshot |
| Baselines? | `rules_baseline` = `templates.py` lookup pipeline; `single_agent` = `architecture="single_agent"` (one agent, `SingleAgentReport`) |
| Statistics? | `course_eval/stats.py` (Wilson; paired bootstrap 10,000 resamples, seed 1990) |
| Traces/search? | `pricing.py` receipts, `runner.py` `_spans`, `cis1990-eval traces` |
| Secrets? | Key only from env (`provider.py` `research_key`), redacted (`course_demo.redact_course_value`), result scan in `report.py` `_secret_scan`; worker env allowlist `api/runner.py` |

## Likely TA questions (prepare your own words)

* Why four agents instead of one? What did the single-agent comparison show, and is the
  difference significant (look at the bootstrap interval)?
* Why is the rules baseline a fair "strongest simple alternative"? Where does it beat the agent?
* Why can no candidate be READY_FOR_EXPERIMENT? (0 eligible feature events in retained data.)
* What happens if NWS is down / Kalshi returns 429 / Gemini returns 429?
* Show a failed case and its category. Why did it fail?
* How do you know test cases were not tuned on? (PROTOCOL.md changes list, FROZEN.json.)
* Which attacks succeeded with defenses off, and which defense blocked them?
* What was the F7 bottleneck, how did you find it, and did quality hold?
* Cost per task and p95 latency; what is included in latency?
* What would you do next? (more market days, multi-city snapshots, fitted models)
