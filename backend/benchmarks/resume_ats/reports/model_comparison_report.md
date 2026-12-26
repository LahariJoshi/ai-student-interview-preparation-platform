# Milestone 3 — Resume & ATS Model Comparison Report

- **Generated At**: 2026-12-24T13:04:08.052387+00:00
- **Split Evaluated**: `development` (synthetic development dataset; real dual-human annotations pending)

## Deterministic Baseline Checks
- Document Verification Accuracy: 21/21 (1.0)
- ATS JD Mode Classification Accuracy: 9/9 (1.0)

## Local Ollama Model Comparison

| Metric | gemma3:4b |
|---|---:|
| Structured Output Validity | 1.0 |
| Evidence Grounding Rate | 0.9348 |
| Unsupported Claim Rate | 0.0652 |
| Skill-Context Recall (synthetic) | 0.0 |
| Project Analysis Coverage | 0.0 |
| Suggestion Completeness | 1.0 |
| Consistency Spread (lower=better) | 1.0 |
| Avg Latency (ms) | 30978.3 |
| P50 Latency (ms) | 31022.1 |
| P95 Latency (ms) | 37665.1 |
| Avg Prompt Tokens | 319.3 |
| Avg Output Tokens | 71.7 |
| Timeout Frequency | 0.0 |
| Fallback Frequency | 0.0 |

## Recommendation & Limitations
Recommended default based on measured synthetic development runs: `gemma3:4b` (validity=1.0, grounding=0.9348, avg_latency=30978.3 ms).

> Note: Calibration and Holdout real-world anonymized splits with dual-human annotations are pending; these figures reflect measured runs on the synthetic development split only.
