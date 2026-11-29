# CIS 1990 evaluation summary

Estimated cost uses PydanticAI/genai-prices list prices for gemini-3.5-flash-lite (Google): $0.30 per 1M input tokens, $0.03 per 1M cached input tokens, $2.50 per 1M output tokens, read on 2026-11-29. Actual spend was $0: the key is a free-tier key without billing. The rules baseline makes no model calls.

| Split/variant | Pass | Rate | 95% Wilson | Mean s | p95 s | $/task | Failure categories |
|---|---|---|---|---|---|---|---|
| dev/four_agent | 4/8 | 0.50 | [0.22, 0.78] | 12.06 | 20.60 | 0.02356 | valid_spec: 1, critic_consistency: 2, stale_flag: 1 |
| dev/rules_baseline | 5/8 | 0.62 | [0.31, 0.86] | 0.06 | 0.21 | 0.00000 | requested_family: 1, valid_spec: 2 |
| dev/single_agent | 1/8 | 0.12 | [0.02, 0.47] | 18.41 | 25.34 | 0.03179 | critic_consistency: 5, budget_exceeded: 2 |

## Paired comparisons (test split, 10,000 case-pair bootstrap resamples)


Records: 24. Secret scan: passed: configured key absent from all result files.
