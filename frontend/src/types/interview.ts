export interface QuestionOut {
  id: string;
  order_index: number;
  question_text: string;
  category: "technical" | "behavioral" | "hr" | "project_based" | string;
  difficulty: "Beginner" | "Intermediate" | "Advanced" | string;
  topic_or_skill?: string | null;
  expected_key_points: string[];
  reference_answer?: string | null;
  evaluation_rubric?: Record<string, any> | null;
  is_follow_up?: boolean;
  adaptive_reason?: string | null;
}

export interface ScoringBreakdownItem {
  criterion: string;
  score: number;
  weight: number;
  weighted_points: number;
  band: string;
  explanation: string;
}

export interface DeliveryMetrics {
  words_count?: number;
  speaking_rate_wpm?: number;
  pacing_verdict?: string;
  filler_words?: string[];
  filler_count?: number;
  filler_rate_per_min?: number;
  duration_seconds?: number;
  active_speaking_seconds?: number;
  pause_count?: number;
  long_pause_count?: number;
  total_pause_seconds?: number;
  avg_pause_seconds?: number;
  pause_stats_measured?: boolean;
  fluency_score?: number | null;
  fluency_verdict?: string;
  delivery_tips?: string[];
  stt_confidence?: number;
}

export interface AnswerOut {
  id: string;
  question_id: string;
  answer_text: string;
  is_voice_response: boolean;
  score?: number | null;
  relevance_score?: number | null;
  technical_accuracy_score?: number | null;
  completeness_score?: number | null;
  clarity_score?: number | null;
  detailed_feedback?: string | null;
  improvement_tips?: string[];
  concepts_to_revise?: string[];
  scoring_breakdown?: ScoringBreakdownItem[] | null;
  delivery_metrics?: DeliveryMetrics | null;
  evaluation_source?: "ollama" | "offline_fallback" | string | null;
  submitted_at: string;
}

export interface RecommendationItem {
  title: string;
  description: string;
  action_type: "coding" | "resume" | "study" | "interview" | string;
  link: string;
}

export interface InterviewSessionOut {
  id: string;
  user_id: string;
  resume_id?: string | null;
  interview_type: "technical" | "hr" | "behavioral" | "mixed" | string;
  target_role: string;
  experience_level: "Beginner" | "Intermediate" | "Advanced" | string;
  duration_minutes: number;
  custom_skills: string[];
  status: "in_progress" | "completed" | "abandoned" | string;
  total_questions: number;
  current_question_index: number;
  overall_score?: number | null;
  technical_score?: number | null;
  communication_score?: number | null;
  strengths?: string[];
  weaknesses?: string[];
  recommendations?: RecommendationItem[];
  started_at: string;
  ended_at?: string | null;
  expires_at?: string | null;
  remaining_seconds?: number | null;
  server_time?: string | null;
  auto_ended?: boolean;
  questions: QuestionOut[];
}

export interface InterviewSessionListItem {
  id: string;
  interview_type: string;
  target_role: string;
  experience_level: string;
  duration_minutes: number;
  status: string;
  total_questions: number;
  answered_count?: number;
  overall_score?: number | null;
  technical_score?: number | null;
  communication_score?: number | null;
  voice_fluency_score?: number | null;
  started_at: string;
  ended_at?: string | null;
}

export interface InterviewHistoryResponse {
  total_interviews: number;
  completed_interviews: number;
  average_score: number;
  average_technical_score?: number | null;
  average_communication_score?: number | null;
  average_voice_fluency_score?: number | null;
  score_trend?: Array<{
    session_id: string;
    label: string;
    overall_score: number;
    technical_score?: number | null;
    communication_score?: number | null;
    voice_fluency_score?: number | null;
  }>;
  sessions: InterviewSessionListItem[];
}

export interface InterviewResultsResponse {
  session_id: string;
  interview_type: string;
  target_role: string;
  experience_level: string;
  status: string;
  overall_score: number;
  technical_score: number | null;
  communication_score: number;
  strengths: string[];
  weaknesses: string[];
  recommendations: RecommendationItem[];
  started_at: string;
  ended_at?: string | null;
  duration_seconds_used?: number | null;
  total_questions: number;
  answered_count?: number;
  auto_ended?: boolean;
  voice_summary?: {
    voice_answer_count: number;
    avg_speaking_rate_wpm: number;
    total_filler_count: number;
    avg_filler_rate_per_min: number;
    total_pause_count: number;
    total_long_pause_count: number;
    total_pause_seconds: number;
    avg_pause_seconds: number;
    voice_fluency_score?: number | null;
    avg_stt_confidence?: number | null;
  } | null;
  evaluation_source?: "ollama" | "offline_fallback" | "hybrid" | string | null;
  questions: QuestionOut[];
  answers: AnswerOut[];
}

export interface AudioUploadResponse {
  transcript: string;
  duration_seconds: number;
  delivery_metrics: DeliveryMetrics;
  audio_file_path?: string | null;
}
