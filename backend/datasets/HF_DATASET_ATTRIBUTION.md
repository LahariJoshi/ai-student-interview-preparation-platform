# Hugging Face Coding Dataset Attribution

## Selected Dataset
- **Name**: `codeparrot/apps` (APPS — Automated Programming Progress Standard)
- **URL**: https://huggingface.co/datasets/codeparrot/apps
- **Pinned Revision (SHA)**: `21e74ddf8de1a21436da12e3e653065c5213e9d1`
- **Dataset Card License**: **MIT** (`license: mit`)
- **Paper**: Hendrycks et al., *Measuring Coding Challenge Competence With APPS* (https://arxiv.org/abs/2105.09938)

## Why Selected Over Alternatives
| Dataset | Revision | License | Decision |
|---|---|---|---|
| **`codeparrot/apps`** | `21e74ddf8de1a21436da12e3e653065c5213e9d1` | MIT | **Selected** — clean JSONL, streamable without extra dependencies, rich stdin/stdout test suites and Python reference solutions. |
| `BAAI/TACO` | `d593ed0a2becbbc952230bb89be09189bf1056dc` | Apache-2.0 | Viable alternative, but requires Parquet/`pyarrow` shards. |
| `deepmind/code_contests` | `802411c3010cb00d1b05bad57ca77365a3c699d6` | CC-BY-4.0 | Rejected due to 39 multi-GB Parquet shards and higher redistribution/processing overhead. |

## Attribution & Redistribution Notes
- Individual problem statements in APPS originate from public competitive programming platforms (recorded in each entry's `source_url` field).
- Reference solutions are used **strictly at import time** inside isolated, network-disabled Docker containers (`interviewready/sandbox-python:1.0.0`) to validate expected outputs, and are **never committed or exposed** via API/UI.
- Hidden test case inputs/outputs are redacted by `submission_service.py` and never exposed to students.

## Reproducible Import Command
```powershell
backend\venv\Scripts\python.exe backend\scripts\import_hf_apps_dataset.py --target 250
backend\venv\Scripts\python.exe backend\seed_coding_questions.py
```
The import script is deterministic and idempotent: it skips duplicates against the original 250 curated questions and preserves existing `CodingQuestion` UUIDs and `CodingSubmission` history.
