# Resume & ATS Hybrid AI Benchmark Framework (Milestone 3)

## Dataset Split Design

Target benchmark corpus:
- **Development**: 20 documents, 8 resume–JD pairs (used for prompt/pipeline iteration)
- **Calibration**: 20 documents, 8 resume–JD pairs (used for threshold validation)
- **Holdout**: 20 documents, 8 resume–JD pairs (kept untouched during tuning)
- **Total**: 60 documents, 24 resume–JD pairs

## Provenance & Integrity Policy

- Every record explicitly declares `provenance`: `"synthetic"` or `"anonymized_real"`.
- **No real student/candidate personal documents are included without authorization and anonymization.**
- **No human annotations or evaluation metrics are fabricated.**
- At present, `development.json` contains **20 clearly labelled synthetic documents and 8 synthetic resume–JD pairs** with deterministic expected structural/skill/verification ground truth, while `calibration.json` and `holdout.json` remain schema-valid placeholders awaiting real anonymized records and dual human annotator ratings.

## Annotation Dimensions (10 Required Criteria)

1. Document type correctness
2. Resume section detection
3. Skill extraction
4. Skill relevance
5. Project relevance
6. Evidence quality
7. Resume quality
8. Job-description alignment
9. Recommendation correctness
10. Unsupported claims

Dual independent annotators (`annotator_1`, `annotator_2`) record disagreements and adjudicated consensus in `DualAnnotatorRecord`.

## Usage

Validate dataset schema and split completeness:
```powershell
backend\venv\Scripts\python.exe backend\benchmarks\resume_ats\validate_dataset.py
```

Run live comparison of `qwen3:4b` vs `gemma3:4b` on the development split:
```powershell
backend\venv\Scripts\python.exe backend\benchmarks\resume_ats\evaluate_models.py --split development
```
