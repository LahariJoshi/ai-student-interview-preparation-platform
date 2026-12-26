"""Validate Milestone 3 benchmark dataset splits, provenance, and dual-annotator agreement."""

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from benchmarks.resume_ats.schema import BenchmarkSplitFile


DATASET_DIR = Path(__file__).resolve().parent / "dataset"


def compute_cohens_kappa(labels_a: List[str], labels_b: List[str]) -> float | None:
    """Compute Cohen's kappa for two aligned categorical annotator label lists."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    observed = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    categories = set(labels_a) | set(labels_b)
    expected = sum(
        (labels_a.count(c) / n) * (labels_b.count(c) / n)
        for c in categories
    )
    if expected >= 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return round((observed - expected) / (1.0 - expected), 4)


def validate_all_splits() -> Dict[str, Any]:
    """Validate all three benchmark splits and report exact counts and missing real annotations."""
    report: Dict[str, Any] = {
        "valid": True,
        "splits": {},
        "total_documents_present": 0,
        "total_pairs_present": 0,
        "target_documents": 60,
        "target_pairs": 24,
        "missing_items": [],
    }

    for split_name in ("development", "calibration", "holdout"):
        path = DATASET_DIR / f"{split_name}.json"
        if not path.exists():
            report["valid"] = False
            report["missing_items"].append(f"Missing split file: {path.name}")
            continue

        raw = json.loads(path.read_text(encoding="utf-8"))
        split = BenchmarkSplitFile(**raw)

        synthetic_docs = sum(1 for d in split.documents if d.provenance == "synthetic")
        real_docs = sum(1 for d in split.documents if d.provenance == "anonymized_real")
        annotated_docs = sum(
            1
            for d in split.documents
            if d.annotations and d.annotations.annotator_1 and d.annotations.annotator_2
        )

        labels_1: List[str] = []
        labels_2: List[str] = []
        for d in split.documents:
            if d.annotations and d.annotations.annotator_1 and d.annotations.annotator_2:
                labels_1.append(d.annotations.annotator_1.document_type_correctness)
                labels_2.append(d.annotations.annotator_2.document_type_correctness)

        kappa = compute_cohens_kappa(labels_1, labels_2) if len(labels_1) >= 2 else None

        report["total_documents_present"] += len(split.documents)
        report["total_pairs_present"] += len(split.pairs)
        report["splits"][split_name] = {
            "documents_present": len(split.documents),
            "target_documents": split.target_document_count,
            "pairs_present": len(split.pairs),
            "target_pairs": split.target_pair_count,
            "synthetic_documents": synthetic_docs,
            "anonymized_real_documents": real_docs,
            "dual_annotated_documents": annotated_docs,
            "cohens_kappa_doc_type": kappa,
            "real_annotations_present": split.real_annotations_present,
        }

        if len(split.documents) < split.target_document_count:
            report["missing_items"].append(
                f"{split_name}: {split.target_document_count - len(split.documents)} documents pending"
            )
        if len(split.pairs) < split.target_pair_count:
            report["missing_items"].append(
                f"{split_name}: {split.target_pair_count - len(split.pairs)} resume-JD pairs pending"
            )
        if annotated_docs == 0:
            report["missing_items"].append(
                f"{split_name}: dual human annotations pending"
            )

    return report


if __name__ == "__main__":
    summary = validate_all_splits()
    print(json.dumps(summary, indent=2))
