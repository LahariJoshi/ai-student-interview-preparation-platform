"""Pydantic v2 schemas for the Milestone 3 Resume & ATS Benchmark Dataset and Annotation Protocol."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


ProvenanceType = Literal["synthetic", "anonymized_real"]
DocumentCategory = Literal[
    "valid_fresher_resume",
    "valid_experienced_resume",
    "non_resume_document",
    "ambiguous_document",
    "insufficient_text",
    "empty_document",
]


class AnnotatorRatings(BaseModel):
    """Ratings covering all 10 required human annotation dimensions."""

    annotator_id: str = Field(..., min_length=1)
    document_type_correctness: Literal["valid_resume", "non_resume", "ambiguous", "insufficient"]
    resume_section_detection_score: int = Field(..., ge=1, le=5)
    skill_extraction_score: int = Field(..., ge=1, le=5)
    skill_relevance_score: int = Field(..., ge=1, le=5)
    project_relevance_score: int = Field(..., ge=1, le=5)
    evidence_quality_score: int = Field(..., ge=1, le=5)
    resume_quality_score: float = Field(..., ge=0.0, le=100.0)
    jd_alignment_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    recommendation_correctness_score: int = Field(..., ge=1, le=5)
    unsupported_claims_observed: int = Field(..., ge=0)
    notes: Optional[str] = None


class DualAnnotatorRecord(BaseModel):
    """Independent dual-annotator record with disagreement tracking and adjudication."""

    annotator_1: Optional[AnnotatorRatings] = None
    annotator_2: Optional[AnnotatorRatings] = None
    disagreements: List[str] = Field(default_factory=list)
    adjudicated_document_type: Optional[str] = None
    adjudicated_resume_quality_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    adjudicated_jd_alignment_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    adjudication_notes: Optional[str] = None


class BenchmarkDocument(BaseModel):
    doc_id: str = Field(..., min_length=2)
    provenance: ProvenanceType
    category: DocumentCategory
    expected_verification_status: Literal["verified", "rejected", "needs_review"]
    expected_skills: List[str] = Field(default_factory=list)
    expected_demonstrated_skills: List[str] = Field(default_factory=list)
    expected_sections: List[str] = Field(default_factory=list)
    raw_text: str
    annotation_status: Literal["completed", "pending_human_review"] = "pending_human_review"
    annotations: Optional[DualAnnotatorRecord] = None


class BenchmarkPair(BaseModel):
    pair_id: str = Field(..., min_length=2)
    provenance: ProvenanceType
    doc_id: str = Field(..., min_length=2)
    job_title: str = Field(..., min_length=2)
    job_description_text: str
    expected_jd_mode: Literal["taxonomy", "non_taxonomy_overlap_fallback", "insufficient_jd_signal"]
    expected_matched_skills: List[str] = Field(default_factory=list)
    expected_missing_skills: List[str] = Field(default_factory=list)
    annotation_status: Literal["completed", "pending_human_review"] = "pending_human_review"
    annotations: Optional[DualAnnotatorRecord] = None


class BenchmarkSplitFile(BaseModel):
    split_name: Literal["development", "calibration", "holdout"]
    target_document_count: int = 20
    target_pair_count: int = 8
    real_annotations_present: bool = False
    notes: str = ""
    documents: List[BenchmarkDocument] = Field(default_factory=list)
    pairs: List[BenchmarkPair] = Field(default_factory=list)


class BenchmarkDatasetManifest(BaseModel):
    schema_version: str = "1.0.0"
    target_totals: Dict[str, int] = Field(
        default_factory=lambda: {"documents": 60, "pairs": 24}
    )
    splits: Dict[str, Dict[str, int | bool | str]] = Field(default_factory=dict)
    real_human_annotations_available: bool = False
    missing_data_report: List[str] = Field(default_factory=list)
