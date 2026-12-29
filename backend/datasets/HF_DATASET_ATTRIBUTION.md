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
- Per-question source attribution (`source_dataset`, `source_revision`, `source_split`, `source_url`, `license`, `citation`) is preserved in `backend/datasets/bank/hf_apps_questions.py` and exposed on `QuestionDetailOut.source_attribution` via `datasets/bank/__init__.py::get_question_attribution(slug)` without requiring a database schema migration.

## Citation Information
```bibtex
@article{hendrycksapps2021,
  title={Measuring Coding Challenge Competence With APPS},
  author={Dan Hendrycks and Steven Basart and Saurav Kadavath and Mantas Mazeika and Akul Arora and Ethan Guo and Collin Burns and Samir Puranik and Horace He and Dawn Song and Jacob Steinhardt},
  journal={NeurIPS},
  year={2021}
}
```

## MIT License Notice (codeparrot/apps)
```text
MIT License

Copyright (c) 2021 Dan Hendrycks, Steven Basart, Saurav Kadavath, Mantas Mazeika,
Akul Arora, Ethan Guo, Collin Burns, Samir Puranik, Horace He, Dawn Song,
Jacob Steinhardt, and the APPS dataset contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Reproducible Import Command
```powershell
backend\venv\Scripts\python.exe backend\scripts\import_hf_apps_dataset.py --target 250
backend\venv\Scripts\python.exe backend\seed_coding_questions.py
```
The import script is deterministic and idempotent: it skips duplicates against the original 250 curated questions and preserves existing `CodingQuestion` UUIDs and `CodingSubmission` history.

## Standardization & Third-Party Rights Flags
- Built directly on `bee32f9` (preserving all 84 replacement questions, `75 Easy / 125 Medium / 50 Hard` difficulty distribution, 500 total questions, and `2,410` total bank test cases).
- Replaced all 250 generic display titles (`Codeforces ...` x232, `AtCoder ...` x18) with unique, descriptive Title Case English task names matching the original 250-question bank convention (166 overlapping entries reused after verifying exact description match against `096a883`; 84 replacement entries newly titled).
- Faithfully translated the 2 Russian-language problem statements into English (`translated_from: "ru"`):
  - `apps-codeforces-646b-0a886357` — *Recover Overlapping Merged Message*
  - `apps-codeforces-649b-5fb522c7` — *Shortest Travel Time in Circular Building*
- Normalized 3 Cyrillic homoglyphs (`С++` -> `C++` in `325B`, `343C`, `348A`), removed decorative non-ASCII credit headers, zero-width spaces, legacy `%lld` notices, and `[Image]` placeholders, and standardized `-----Section-----` banners into clean Markdown (`### Input Format`, `### Output Format`, `### Notes`, and structured `constraints`).
- Every APPS entry keeps its original `slug`, `topic`, `difficulty`, `starter_code`, `test_cases`, and `source_*` provenance metadata unchanged, and includes:
  - `license`: `"MIT (codeparrot/apps dataset card)"`
  - `rights_flag`: `"third_party_source_statement"` (248 entries) or `"translated_third_party_source_statement"` (2 translated Russian entries)
- **Rights review notice**: While the `codeparrot/apps` dataset card is MIT-licensed, the underlying problem statements originate from `codeforces.com` (232) and `atcoder.jp` (18). The team should review third-party statement reuse and translation rights before public commercial deployment. Note also that a small subset of April Fools entries inherited from `bee32f9` (`409c`, `409f`, `784a`, `784c`, `952a`, `952f`) are preserved unchanged to maintain test-case integrity and difficulty balance.
