from datetime import date, datetime
import re
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import urlparse
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


PHONE_PATTERN = re.compile(r"^[+\d][\d\s().-]{5,25}$")
GRADE_SCALE_LIMITS = {
    "cgpa_10": 10.0,
    "cgpa_4": 4.0,
    "percentage": 100.0,
}


def validate_safe_http_url(value: Optional[str], field_label: str = "URL") -> Optional[str]:
    """Validate that optional external URLs use only http/https schemes and contain a host."""
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    if len(cleaned) > 255:
        raise ValueError(f"{field_label} cannot exceed 255 characters.")
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError(f"{field_label} contains invalid whitespace or control characters.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"{field_label} must start with http:// or https://.")
    if not parsed.netloc or ("." not in parsed.netloc and not parsed.netloc.startswith("localhost")):
        raise ValueError(f"{field_label} must include a valid domain name.")
    return cleaned


def normalize_string_list(values: Optional[List[str]], *, max_items: int = 50, item_max_len: int = 80) -> Optional[List[str]]:
    if values is None:
        return None
    seen = set()
    cleaned: List[str] = []
    for raw in values:
        item = str(raw or "").strip()
        if not item:
            continue
        item = item[:item_max_len]
        key = item.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(item)
        if len(cleaned) >= max_items:
            break
    return cleaned


class EducationItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    institution: str = Field(..., min_length=1, max_length=180)
    degree: str = Field(..., min_length=1, max_length=120)
    field_of_study: Optional[str] = Field(None, max_length=120)
    start_year: Optional[int] = Field(None, ge=1980, le=2040)
    end_year: Optional[int] = Field(None, ge=1980, le=2045)
    grade: Optional[str] = Field(None, max_length=40)
    description: Optional[str] = Field(None, max_length=500)


class AcademicAchievementItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    title: str = Field(..., min_length=1, max_length=180)
    issuer: Optional[str] = Field(None, max_length=140)
    year: Optional[str] = Field(None, max_length=20)
    description: Optional[str] = Field(None, max_length=500)


class ExperienceItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    role: str = Field(..., min_length=1, max_length=140)
    company: str = Field(..., min_length=1, max_length=140)
    employment_type: Optional[str] = Field(None, max_length=60)
    location: Optional[str] = Field(None, max_length=120)
    start_date: Optional[str] = Field(None, max_length=40)
    end_date: Optional[str] = Field(None, max_length=40)
    current: bool = False
    description: Optional[str] = Field(None, max_length=1000)


class CertificationItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    name: str = Field(..., min_length=1, max_length=160)
    issuer: Optional[str] = Field(None, max_length=140)
    issue_date: Optional[str] = Field(None, max_length=40)
    credential_url: Optional[str] = None

    @field_validator("credential_url", mode="before")
    @classmethod
    def check_credential_url(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "Credential URL")


class ProjectItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    title: str = Field(..., min_length=1, max_length=160)
    role: Optional[str] = Field(None, max_length=100)
    tech_stack: List[str] = Field(default_factory=list)
    summary: Optional[str] = Field(None, max_length=1000)
    project_url: Optional[str] = None
    repo_url: Optional[str] = None

    @field_validator("tech_stack", mode="before")
    @classmethod
    def clean_stack(cls, v: Any) -> List[str]:
        if not v:
            return []
        return normalize_string_list(list(v), max_items=20, item_max_len=50) or []

    @field_validator("project_url", mode="before")
    @classmethod
    def check_project_url(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "Project URL")

    @field_validator("repo_url", mode="before")
    @classmethod
    def check_repo_url(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "Repository URL")


class AchievementItem(BaseModel):
    id: Optional[str] = Field(None, max_length=64)
    title: str = Field(..., min_length=1, max_length=160)
    category: Optional[str] = Field(None, max_length=60)
    date: Optional[str] = Field(None, max_length=40)
    description: Optional[str] = Field(None, max_length=600)


class CustomLinkItem(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    url: str

    @field_validator("url", mode="before")
    @classmethod
    def check_url(cls, v: Any) -> str:
        validated = validate_safe_http_url(v, "Link URL")
        if not validated:
            raise ValueError("Link URL cannot be empty.")
        return validated


class ProfileCompletionSectionOut(BaseModel):
    key: str
    label: str
    points_earned: int
    points_possible: int
    completed: bool
    hint: Optional[str] = None


class ProfileCompletionOut(BaseModel):
    percentage: int
    completed_sections: List[str] = Field(default_factory=list)
    missing_sections: List[str] = Field(default_factory=list)
    sections: List[ProfileCompletionSectionOut] = Field(default_factory=list)


class ProfileOut(BaseModel):
    id: UUID
    user_id: UUID
    full_name: str = ""
    email: str = ""
    avatar_url: Optional[str] = None

    # Personal info
    phone_number: Optional[str] = None
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    city_location: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    headline: Optional[str] = None
    bio: Optional[str] = None

    # Academic info
    college_name: Optional[str] = None
    degree: Optional[str] = None
    department: Optional[str] = None
    branch: Optional[str] = None
    current_year: Optional[str] = None
    graduation_year: Optional[int] = None
    cgpa: Optional[float] = None
    grade_scale: Optional[str] = None
    education_history: List[EducationItem] = Field(default_factory=list)
    academic_achievements: List[AcademicAchievementItem] = Field(default_factory=list)

    # Professional info
    target_role: Optional[str] = None
    experience_level: Optional[str] = None
    target_companies: List[str] = Field(default_factory=list)
    tech_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks: List[str] = Field(default_factory=list)
    tools_technologies: List[str] = Field(default_factory=list)
    internships: List[ExperienceItem] = Field(default_factory=list)
    work_experience: List[ExperienceItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    achievements: List[AchievementItem] = Field(default_factory=list)
    career_interests: List[str] = Field(default_factory=list)
    preferred_roles: List[str] = Field(default_factory=list)

    # Links
    github_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    website_url: Optional[str] = None
    other_links: List[CustomLinkItem] = Field(default_factory=list)

    profile_completion_pct: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=255)
    phone_number: Optional[str] = Field(None, max_length=40)
    date_of_birth: Optional[date] = None
    gender: Optional[str] = Field(None, max_length=40)
    city_location: Optional[str] = Field(None, max_length=120)
    state: Optional[str] = Field(None, max_length=120)
    country: Optional[str] = Field(None, max_length=120)
    headline: Optional[str] = Field(None, max_length=180)
    bio: Optional[str] = Field(None, max_length=2000)

    college_name: Optional[str] = Field(None, max_length=200)
    degree: Optional[str] = Field(None, max_length=120)
    department: Optional[str] = Field(None, max_length=120)
    branch: Optional[str] = Field(None, max_length=120)
    current_year: Optional[str] = Field(None, max_length=40)
    graduation_year: Optional[int] = Field(None, ge=1990, le=2040)
    cgpa: Optional[float] = Field(None, ge=0.0, le=100.0)
    grade_scale: Optional[Literal["cgpa_10", "cgpa_4", "percentage"]] = None
    education_history: Optional[List[EducationItem]] = None
    academic_achievements: Optional[List[AcademicAchievementItem]] = None

    target_role: Optional[str] = Field(None, max_length=100)
    experience_level: Optional[str] = Field(None, max_length=50)
    target_companies: Optional[List[str]] = None
    tech_skills: Optional[List[str]] = None
    programming_languages: Optional[List[str]] = None
    frameworks: Optional[List[str]] = None
    tools_technologies: Optional[List[str]] = None
    internships: Optional[List[ExperienceItem]] = None
    work_experience: Optional[List[ExperienceItem]] = None
    certifications: Optional[List[CertificationItem]] = None
    projects: Optional[List[ProjectItem]] = None
    achievements: Optional[List[AchievementItem]] = None
    career_interests: Optional[List[str]] = None
    preferred_roles: Optional[List[str]] = None

    github_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    website_url: Optional[str] = None
    other_links: Optional[List[CustomLinkItem]] = None

    @field_validator("phone_number", mode="before")
    @classmethod
    def check_phone(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        cleaned = str(v).strip()
        if not cleaned:
            return None
        if not PHONE_PATTERN.fullmatch(cleaned):
            raise ValueError("Phone number must be 6-25 valid phone characters (digits, +, spaces, hyphens).")
        return cleaned

    @field_validator("date_of_birth")
    @classmethod
    def check_dob(cls, v: Optional[date]) -> Optional[date]:
        if v is None:
            return None
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        if v.year < 1940:
            raise ValueError("Date of birth year must be 1940 or later.")
        return v

    @field_validator(
        "target_companies",
        "tech_skills",
        "programming_languages",
        "frameworks",
        "tools_technologies",
        "career_interests",
        "preferred_roles",
        mode="before",
    )
    @classmethod
    def clean_lists(cls, v: Any) -> Optional[List[str]]:
        if v is None:
            return None
        return normalize_string_list(list(v))

    @field_validator("github_url", mode="before")
    @classmethod
    def check_github(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "GitHub URL")

    @field_validator("linkedin_url", mode="before")
    @classmethod
    def check_linkedin(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "LinkedIn URL")

    @field_validator("portfolio_url", mode="before")
    @classmethod
    def check_portfolio(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "Portfolio URL")

    @field_validator("website_url", mode="before")
    @classmethod
    def check_website(cls, v: Any) -> Optional[str]:
        return validate_safe_http_url(v, "Personal website URL")

    @model_validator(mode="after")
    def validate_grade_against_scale(self) -> "ProfileUpdate":
        if self.cgpa is not None and self.grade_scale is not None:
            max_allowed = GRADE_SCALE_LIMITS[self.grade_scale]
            if self.cgpa > max_allowed:
                raise ValueError(
                    f"Score {self.cgpa} exceeds maximum allowed ({max_allowed}) for scale '{self.grade_scale}'."
                )
        return self


class ProfileResumeSummaryOut(BaseModel):
    has_resume: bool = False
    total_resumes: int = 0
    latest_resume_id: Optional[UUID] = None
    latest_filename: Optional[str] = None
    uploaded_at: Optional[datetime] = None
    verification_status: Optional[str] = None
    latest_resume_quality_score: Optional[float] = None
    latest_ats_score: Optional[float] = None
    latest_ats_job_title: Optional[str] = None
    latest_ats_company: Optional[str] = None
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    analysis_status: str = "not_uploaded"


class SkillProgressSummaryItem(BaseModel):
    topic_name: str
    source_domain: str
    accuracy_percentage: Optional[float] = None
    learning_status: str = "not_started"
    completion_progress_pct: float = 0.0


class AchievementMilestoneOut(BaseModel):
    milestone_key: str
    title: str
    description: str
    category: str
    earned: bool = True
    earned_at: Optional[datetime] = None


class ProfilePerformanceSummaryOut(BaseModel):
    coding_attempted: int = 0
    coding_solved: int = 0
    coding_total: int = 0
    coding_accuracy: Optional[float] = None
    interview_count: int = 0
    interview_avg_score: Optional[float] = None
    latest_ats_score: Optional[float] = None
    latest_resume_quality_score: Optional[float] = None
    readiness_score: float = 0.0
    recommendations_completed: int = 0
    recommendations_total: int = 0
    overall_learning_progress_pct: float = 0.0
    current_streak_days: int = 0
    skill_progress: List[SkillProgressSummaryItem] = Field(default_factory=list)
    recent_achievements: List[AchievementMilestoneOut] = Field(default_factory=list)


class ProfilePrivacySummaryOut(BaseModel):
    profile_visibility: str = "private"
    show_personal_info: bool = False
    show_social_links: bool = True
    show_performance_stats: bool = False


class AccountSummaryOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: str
    account_status: str
    created_at: datetime
    updated_at: Optional[datetime] = None


class ProfileOverviewResponse(BaseModel):
    account: AccountSummaryOut
    profile: ProfileOut
    completion: ProfileCompletionOut
    resume_summary: ProfileResumeSummaryOut
    performance_summary: ProfilePerformanceSummaryOut
    privacy: ProfilePrivacySummaryOut


class AvatarUploadResponse(BaseModel):
    avatar_url: str
    message: str


class PublicProfileResponse(BaseModel):
    user_id: UUID
    full_name: str
    avatar_url: Optional[str] = None
    headline: Optional[str] = None
    bio: Optional[str] = None
    city_location: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    college_name: Optional[str] = None
    degree: Optional[str] = None
    department: Optional[str] = None
    branch: Optional[str] = None
    graduation_year: Optional[int] = None
    target_role: Optional[str] = None
    experience_level: Optional[str] = None
    tech_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks: List[str] = Field(default_factory=list)
    tools_technologies: List[str] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    achievements: List[AchievementItem] = Field(default_factory=list)
    github_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    website_url: Optional[str] = None
    other_links: List[CustomLinkItem] = Field(default_factory=list)
    performance_summary: Optional[ProfilePerformanceSummaryOut] = None
    visibility: str
