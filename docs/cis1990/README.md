# CIS 1990 final project: Kalshi research agent (solo)

Four PydanticAI agents (Research → Hypothesis → Quant → Critic) research Kalshi
Philadelphia daily-high temperature markets with live public Kalshi contract rules and NWS
hourly forecasts, emit typed hypotheses and `StrategySpec` proposals, and pass every proposal
through deterministic eligibility gates. The agent is read-only: it has no order tool, no
exchange credential and no access to protected holdout outcomes. It does not claim a trading
edge.

Claimed features: **F3** multi-agent coordination, **F6** safety and security, **F7**
observability.

## Setup

Requires Python 3.12+ (tested with 3.13) and [uv](https://docs.astral.sh/uv/). Dependencies
are pinned in `uv.lock`; `--locked` refuses an out-of-date lock.

```bash
uv sync --locked
```

Provide a Gemini Developer API key in the environment (never commit it):

```bash
export GEMINI_API_KEY=...   # use your shell or secret manager
```

## One command to run the agent

```bash
uv run --locked entropytrade cis1990-demo --prompt "Is the NWS forecast high closer to the T58 or T65 strike? Propose a typed KXHIGHPHIL strategy if supported."
```

Omit `--prompt` for the default Philadelphia request. The command fetches live Kalshi and NWS
data (three anonymous GETs), runs the four agents on `gemini-3.5-flash-lite`, prints each
stage, the hypotheses, typed proposals, Critic verdicts and deterministic decisions, and saves
`data/cache/cis1990/<run-id>/run.json` (full trace), `report.md` and `checksums.json`.
Exit status: 0 completed, 1 provider/workflow failure (trace still saved), 2 missing key.
`--check-sources` checks only the two public sources without Gemini.

Website: `uv run --locked entropytrade-web` then open
<http://127.0.0.1:43128/#/cis1990> (Real Mode). Edit **Research request**, optionally paste a
key, and click **Run Philadelphia Weather Research**. The page shows the four stages, live
source receipts, hypotheses, typed strategies, Critic decisions and the per-request trace
(download as JSON). The private research server (`127.0.0.1:43138`) serves the same page.

## One command to run the evaluation

```bash
uv run --locked entropytrade cis1990-eval run --plan all --budget-usd 15
```

With all 280 records already saved this command only regenerates the summary; to rerun
from scratch, pass a new `--results docs/cis1990/eval/results/<name>` directory.

This runs, in order, the core comparison on the 25 held-out test cases (rules baseline,
four-agent agent, single all-tools agent), the repeat sample (5 fixed cases × 2 extra runs
per system), the F7 compact-handoff variant, and the F6 attack suite (30 attacks × 5 defense
configurations, all-on and all-off first). Results append to `docs/cis1990/eval/results/final/records.jsonl` and the
command is **resumable**: re-running skips finished (case, variant, repeat) records, so a
free-tier daily-quota stop (exit 3) resumes without re-running or cherry-picking cases. It
paces provider runs (`--min-interval`, default 20 s) and records every HTTP 429 retry.

Other actions:

```bash
uv run --locked entropytrade cis1990-eval report     # recompute summary.json/summary.md from records
uv run --locked entropytrade cis1990-eval run --plan dev --results docs/cis1990/eval/results/dev-N
uv run --locked entropytrade cis1990-eval traces --where variant=four_agent --group-by kind,step
```

`traces` searches `spans.jsonl` (one row per model request, tool call, stage and blocked
tool call) by any field and aggregates latency, tokens and cost.

## Where things are

| What | Path |
| --- | --- |
| Four-agent workflow, stop conditions, gates | `backend/src/entropytrade/agents/pipeline.py` (`run_research`) |
| Agent roles, tool allowlist, instructions | `backend/src/entropytrade/agents/team.py` (`operational_agent`) |
| Read-only evidence tool, untrusted envelope | `backend/src/entropytrade/agents/evidence.py` (`ResearchEvidence.inspect`) |
| Deterministic gates and ground-truth facts | `backend/src/entropytrade/agents/validation.py` |
| Typed handoff schemas | `backend/src/entropytrade/agents/outputs.py` |
| Live sources (Kalshi, NWS) | `backend/src/entropytrade/agents/course_sources.py` |
| Per-request pricing/latency receipts | `backend/src/entropytrade/agents/pricing.py` |
| Ablation-only inert tools (F6) | `backend/src/entropytrade/agents/ablation.py` |
| Evaluation cases, snapshot, transforms | `docs/cis1990/eval/cases/`, `docs/cis1990/eval/snapshots/`, `backend/src/entropytrade/course_eval/cases.py` |
| Programmatic grader (no LLM judge) | `backend/src/entropytrade/course_eval/grade.py` |
| Runner, statistics, report | `backend/src/entropytrade/course_eval/{runner,stats,report}.py` |
| Protocol | [eval/PROTOCOL.md](eval/PROTOCOL.md) |
| Results | `docs/cis1990/eval/results/final/` (`summary.md`, `records.jsonl`, `spans.jsonl`, `traces/`) |
| Gap analysis, write-up outline, demo guide | [final/](final/) |

## Cost and privacy

The evaluation started on a free-tier Gemini key ($0) and finished on the paid tier under a
hard, fail-closed $15 client-side budget (`--budget-usd 15`); ledgered paid spend was $6.99.
Estimated list-price costs are reported per task. Inputs are public market data; no personal data is sent. The key is read
only from the environment, redacted from traces, and every result file is scanned for it
(`summary.md` reports the scan).
