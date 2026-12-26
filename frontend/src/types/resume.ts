export interface VerificationDetails {
  verification_status: "pending" | "verified" | "rejected" | "needs_review";
  document_classification?: string;
  is_valid_resume?: boolean;
  confidence?: number;
  reason?: string;
  verified_at?: string;
}

export interface ResumeItem {
  id: string;
  user_id: string;
  original_filename: string;
  file_size: number;
  mime_type: string;
  created_at: string;
  extraction_status?: string;
  verification_status?: "pending" | "verified" | "rejected" | "needs_review";
  verification_details_json?: VerificationDetails | null;
  character_count?: number | null;
  word_count?: number | null;
}

export interface GroundedStatement {
  statement: string;
  evidence_quote: string;
}

export interface ContextualSuggestion {
  problem_identified: string;
  why_it_matters: string;
  resume_evidence: string;
  suggested_improvement: string;
  priority: "high" | "medium" | "low";
  requires_user_input: boolean;
  missing_info_prompt?: string | null;
  rewritten_example?: string | null;
}

export interface SkillEvidenceItem {
  skill: string;
  demonstrated_in_context: boolean;
  evidence_quote: string;
  depth_note: string;
}

export interface QualityPillarScore {
  label: string;
  weight_pct: number;
  score: number;
  weighted_points: number;
  deterministic_score: number;
  contextual_score: number | null;
  source: string;
}

export interface QualityAnalysisHistorySnapshot {
  score: number;
  scoring_version: string;
  analysis_mode: string;
  model_used: string | null;
  analyzed_at: string;
}

export interface ResumeQualityV2 {
  total_score: number;
  scoring_version: string;
  analysis_mode: "hybrid" | "ollama" | "offline_fallback";
  model_used: string | null;
  prompt_version?: string;
  fallback_reason: string | null;
  latency_ms?: number | null;
  pillar_scores: Record<string, QualityPillarScore>;
  strengths: GroundedStatement[];
  weaknesses: GroundedStatement[];
  supporting_evidence: string[];
  skill_evidence: {
    demonstrated_skills: string[];
    listed_only_skills: string[];
    unsupported_skill_claims: string[];
    demonstrated_ratio: number;
    items: SkillEvidenceItem[];
  };
  project_assessments?: Array<{
    project_title: string;
    substance_score: number;
    demonstrated_technologies: string[];
    evidence_quote: string;
    assessment: string;
  }>;
  vague_statements?: Array<{ statement: string; reason: string }>;
  suggestions: ContextualSuggestion[];
  evidence_validation?: {
    accepted_claims_count: number;
    rejected_claims_count: number;
    rejected_rewrites_count: number;
    grounding_rate: number;
    warnings: string[];
  };
}

export interface ResumeAnalysisData {
  id: string;
  resume_id: string;
  user_id: string;
  analysis_status: string;
  quality_score: number | null;
  sections_json: Record<string, boolean> | null;
  skills_json: Record<string, string[]> | null;
  gaps_json: Array<{ message: string; category: string }> | null;
  quality_details_json: {
    m3_structural?: Record<string, any>;
    m4_advanced?: Record<string, any>;
    v2_quality?: ResumeQualityV2;
    analysis_history?: QualityAnalysisHistorySnapshot[];
  } | null;
  analyzed_at: string | null;
  created_at: string;
  updated_at: string;
}
