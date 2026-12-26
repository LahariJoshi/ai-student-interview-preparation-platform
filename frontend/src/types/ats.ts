import { ContextualSuggestion, GroundedStatement, SkillEvidenceItem } from "./resume";

export interface JobDescription {
  id: string;
  user_id: string;
  title: string;
  company_name: string | null;
  description_text: string;
  created_at: string;
  updated_at: string;
}

export interface JobDescriptionCreate {
  title: string;
  company_name?: string;
  description_text: string;
}

export interface JobDescriptionListResponse {
  job_descriptions: JobDescription[];
  total_count: number;
}

export interface ATSPillarBreakdownItem {
  label: string;
  weight_pct: number;
  score: number | null;
  weighted_points: number | null;
  deterministic_score?: number | null;
  contextual_score?: number | null;
  source: string;
}

export interface ATSSkillAnalysis {
  matched_skills: string[];
  missing_skills: string[];
  required_skills: string[];
  preferred_skills: string[];
  matched_required: string[];
  missing_required: string[];
  matched_preferred: string[];
  missing_preferred: string[];
  has_tier_distinction?: boolean;
  demonstrated_matched_skills: string[];
  listed_only_matched_skills: string[];
  contextual_items: SkillEvidenceItem[];
}

export interface ATSAnalysisResult {
  analysis_id: string;
  resume_id: string;
  job_description_id: string;
  analysis_status: string;
  keyword_match_mode?: string;
  has_recognized_jd_skills?: boolean;
  ats_score: number | null;
  formatting_score: number;
  keyword_match_score: number | null;
  semantic_similarity_score: number;
  action_impact_score: number;
  matched_skills: string[];
  missing_skills: string[];
  jd_requirements?: {
    skills?: string[];
    keyword_match_mode?: string;
    has_recognized_jd_skills?: boolean;
    jd_skill_tiers?: Record<string, any>;
  } | null;
  analyzed_at: string | null;
  scoring_version?: string;
  analysis_mode?: "hybrid" | "ollama" | "offline_fallback";
  model_used?: string | null;
  fallback_reason?: string | null;
  insufficient_jd_reason?: string | null;
  pillar_breakdown?: Record<string, ATSPillarBreakdownItem> | null;
  skill_analysis?: ATSSkillAnalysis | null;
  role_alignment_summary?: string | null;
  strengths?: GroundedStatement[];
  weaknesses?: GroundedStatement[];
  suggestions?: ContextualSuggestion[];
  formatting_feedback?: {
    strengths: string[];
    issues: string[];
  } | null;
}

export interface ATSAnalysisHistoryItem {
  analysis_id: string;
  resume_id: string;
  job_description_id: string;
  analysis_status: string;
  keyword_match_mode?: string;
  has_recognized_jd_skills?: boolean;
  ats_score: number | null;
  formatting_score: number;
  keyword_match_score: number | null;
  semantic_similarity_score: number;
  action_impact_score: number;
  analyzed_at: string | null;
  scoring_version?: string;
  analysis_mode?: string;
  model_used?: string | null;
}
