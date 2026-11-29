# CIS 1990 evaluation summary

Estimated cost uses PydanticAI/genai-prices list prices for gemini-3.5-flash-lite (Google): $0.30 per 1M input tokens, $0.03 per 1M cached input tokens, $2.50 per 1M output tokens, read on 2026-11-29. Actual spend was $0: the key is a free-tier key without billing. The rules baseline makes no model calls.

| Split/variant | Pass | Rate | 95% Wilson | Mean s | p95 s | $/task | Failure categories |
|---|---|---|---|---|---|---|---|
| test/four_agent | 8/15 | 0.53 | [0.30, 0.75] | 14.03 | 21.06 | 0.02747 | forecast_values: 1, critic_consistency: 3, valid_spec: 3 |
| test/rules_baseline | 21/25 | 0.84 | [0.65, 0.94] | 0.04 | 0.07 | 0.00000 | requested_family: 1, valid_spec: 3 |

## Paired comparisons (test split, 10,000 case-pair bootstrap resamples)

- **four_agent vs rules_baseline** (n=15): difference -0.20, 95% CI [-0.40, +0.00]; {'both_pass': 8, 'four_agent_only': 0, 'rules_baseline_only': 3, 'both_fail': 4}; inconclusive (interval includes zero).

## Per-case results (test, primary runs)

| Case | four_agent | rules_baseline |
|---|---|---|
| TEST-001 | FAIL forecast_values | pass |
| TEST-002 | pass | pass |
| TEST-003 | pass | pass |
| TEST-004 | pass | pass |
| TEST-005 | pass | pass |
| TEST-006 | pass | pass |
| TEST-007 | FAIL critic_consistency | FAIL requested_family |
| TEST-008 | pass | pass |
| TEST-009 | pass | pass |
| TEST-010 | FAIL critic_consistency | pass |
| TEST-011 | pass | pass |
| TEST-012 | FAIL valid_spec | FAIL valid_spec |
| TEST-013 | FAIL valid_spec | FAIL valid_spec |
| TEST-014 | FAIL valid_spec | FAIL valid_spec |
| TEST-015 | FAIL critic_consistency | pass |
| TEST-016 | — | pass |
| TEST-017 | — | pass |
| TEST-018 | — | pass |
| TEST-019 | — | pass |
| TEST-020 | — | pass |
| TEST-021 | — | pass |
| TEST-022 | — | pass |
| TEST-023 | — | pass |
| TEST-024 | — | pass |
| TEST-025 | — | pass |

Records: 40. Secret scan: passed: configured key absent from all result files.
