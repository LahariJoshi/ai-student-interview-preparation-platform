export interface EducationItem {
  id?: string;
  institution: string;
  degree: string;
  field_of_study?: string | null;
  start_year?: number | null;
  end_year?: number | null;
  grade?: string | null;
  description?: string | null;
}

export interface AcademicAchievementItem {
  id?: string;
  title: string;
  issuer?: string | null;
  year?: string | null;
  description?: string | null;
}

export interface ExperienceItem {
  id?: string;
  role: string;
  company: string;
  employment_type?: string | null;
  location?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  current: boolean;
  description?: string | null;
}

export interface CertificationItem {
  id?: string;
  name: string;
  issuer?: string | null;
  issue_date?: string | null;
  credential_url?: string | null;
}

export interface ProjectItem {
  id?: string;
  title: string;
  role?: string | null;
  tech_stack: string[];
  summary?: string | null;
  project_url?: string | null;
  repo_url?: string | null;
}

export interface AchievementItem {
  id?: string;
  title: string;
  category?: string | null;
  date?: string | null;
  description?: string | null;
}

export interface CustomLinkItem {
  label: string;
  url: string;
}

export interface ProfileCompletionSection {
  key: string;
  label: string;
  points_earned: number;
  points_possible: number;
  completed: boolean;
  hint?: string | null;
}

export interface ProfileCompletion {
  percentage: number;
  completed_sections: string[];
  missing_sections: string[];
  sections: ProfileCompletionSection[];
}

export interface StudentProfile {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  avatar_url?: string | null;

  phone_number?: string | null;
  date_of_birth?: string | null;
  gender?: string | null;
  city_location?: string | null;
  state?: string | null;
  country?: string | null;
  headline?: string | null;
  bio?: string | null;

  college_name?: string | null;
  degree?: string | null;
  department?: string | null;
  branch?: string | null;
  current_year?: string | null;
  graduation_year?: number | null;
  cgpa?: number | null;
  grade_scale?: "cgpa_10" | "cgpa_4" | "percentage" | null;
  education_history: EducationItem[];
  academic_achievements: AcademicAchievementItem[];

  target_role?: string | null;
  experience_level?: string | null;
  target_companies: string[];
  tech_skills: string[];
  programming_languages: string[];
  frameworks: string[];
  tools_technologies: string[];
  internships: ExperienceItem[];
  work_experience: ExperienceItem[];
  certifications: CertificationItem[];
  projects: ProjectItem[];
  achievements: AchievementItem[];
  career_interests: string[];
  preferred_roles: string[];

  github_url?: string | null;
  linkedin_url?: string | null;
  portfolio_url?: string | null;
  website_url?: string | null;
  other_links: CustomLinkItem[];

  profile_completion_pct: number;
  created_at: string;
  updated_at: string;
}

export interface ProfileResumeSummary {
  has_resume: boolean;
  total_resumes: number;
  latest_resume_id?: string | null;
  latest_filename?: string | null;
  uploaded_at?: string | null;
  verification_status?: string | null;
  latest_resume_quality_score?: number | null;
  latest_ats_score?: number | null;
  latest_ats_job_title?: string | null;
  latest_ats_company?: string | null;
  matched_skills: string[];
  missing_skills: string[];
  analysis_status: string;
}

export interface SkillProgressSummaryItem {
  topic_name: string;
  source_domain: string;
  accuracy_percentage?: number | null;
  learning_status: string;
  completion_progress_pct: number;
}

export interface AchievementMilestone {
  milestone_key: string;
  title: string;
  description: string;
  category: string;
  earned_at: string;
}

export interface ProfilePerformanceSummary {
  coding_attempted: number;
  coding_solved: number;
  coding_total: number;
  coding_accuracy?: number | null;
  interview_count: number;
  interview_avg_score?: number | null;
  latest_ats_score?: number | null;
  latest_resume_quality_score?: number | null;
  readiness_score: number;
  recommendations_completed: number;
  recommendations_total: number;
  overall_learning_progress_pct: number;
  current_streak_days: number;
  skill_progress: SkillProgressSummaryItem[];
  recent_achievements: AchievementMilestone[];
}

export interface ProfilePrivacySummary {
  profile_visibility: "private" | "students_only" | "public";
  show_personal_info: boolean;
  show_social_links: boolean;
  show_performance_stats: boolean;
}

export interface AccountSummary {
  id: string;
  email: string;
  full_name: string;
  role: string;
  account_status: string;
  created_at: string;
  updated_at?: string | null;
}

export interface ProfileOverviewResponse {
  account: AccountSummary;
  profile: StudentProfile;
  completion: ProfileCompletion;
  resume_summary: ProfileResumeSummary;
  performance_summary: ProfilePerformanceSummary;
  privacy: ProfilePrivacySummary;
}
