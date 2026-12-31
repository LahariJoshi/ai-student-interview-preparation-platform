# Final Project Technical Documentation — InterviewReady AI

## 1. System Architecture

InterviewReady AI follows a modular full-stack client–server architecture:
- **Frontend (`frontend/`):** Next.js `14.2.35` App Router (`React 18`, `TypeScript`, `Tailwind CSS`, `ESLint`) with `AuthContext` (HTTP-only session hydration + avatar & appearance sync) and `ThemeContext` (`Light` / `Dark` / `System` preference + `reduced-motion`, `high-contrast`, `compact-mode` classes). Communicates via `apiFetch()` and `apiUpload()` (`credentials: "include"`).
- **Backend (`backend/`):** FastAPI (`asyncio`, `uvicorn`) organized into 9 domain modules mounted under `/api/v1`:
  - `auth`, `profile`, `settings`, `resume`, `ats`, `coding`, `interview`, `dashboard`, `recommendations`.
- **Database:** PostgreSQL 17 accessed asynchronously via `SQLAlchemy 2.x` (`asyncpg`) and managed via `Alembic` (`001`–`012`).
- **Execution Sandbox:** `DockerSandboxRunner` executes untrusted student code in 5 languages (`python`, `javascript`, `typescript`, `java`, `cpp`) using version-pinned non-root containers verified against `backend/sandbox/image-digests.json`.
- **Hybrid AI Layer:** Local `Ollama` (`qwen3:4b`, `gemma3:4b`) with bounded timeouts, concurrency guards, PII redaction, and deterministic offline fallbacks (`OfflineDatasetLLMProvider`, deterministic resume/ATS/insight engines), plus `sentence-transformers/all-MiniLM-L6-v2` for semantic ATS similarity.

---

## 2. Backend Module Structure (`backend/app/`)

| Directory | Responsibility |
|---|---|
| `app/main.py` | FastAPI app initialization, CORS, router mounting, coordinated startup warm-up (`Ollama` then `SentenceTransformer`), shutdown cleanup (`close_shared_resume_ollama_clients`, `close_shared_interview_ollama_clients`, `stop_quarantine_reaper`) |
| `app/core/config.py` | Pydantic `Settings` with Docker image/CPU/policy validators and `.env` loading |
| `app/core/database.py` | Async SQLAlchemy engine, `AsyncSessionLocal`, `get_db()` commit/rollback/close dependency |
| `app/core/security.py` | `bcrypt` password hashing, `HS256` JWT creation/decoding with `tv` (token version) and `jti` (session ID) revocation checks, `create_user_session`, `resolve_authenticated_user`, `get_current_user`, `require_admin` |
| `app/core/email.py` | SMTP password reset and email-change verification dispatcher + safe development gating |
| `app/db/models/` | 20 SQLAlchemy ORM models across 11 files (`user`, `profile`, `settings`, `resume`, `resume_analysis`, `job_description`, `ats_analysis`, `coding`, `interview`, `password_reset`, `recommendation`) |
| `app/modules/auth/` | Registration, login (creating `UserSession` + default `UserSettings`), logout (session revocation), password change (session rotation), rate-limited recovery |
| `app/modules/profile/` | Comprehensive student profile CRUD, avatar upload/serving (`uploads/avatars`), weighted completion scoring, Dashboard/Recommendations/Resume/ATS integrations, and backend-enforced public visibility |
| `app/modules/settings/` | Account settings, verified email change, notification/appearance/privacy persistence, active session tracking & revocation, sanitized JSON export, and confirmed account deletion |
| `app/modules/resume/` | PDF/DOCX magic-byte validation, text extraction, document verification, PII redaction, Quality v2 scoring, Ollama evidence validator |
| `app/modules/ats/` | JD CRUD, skill extraction/matching, formatting analyzer, `all-MiniLM-L6-v2` semantic similarity, Hybrid ATS v2 |
| `app/modules/coding/` | 500-problem bank & test-case CRUD, static security policy, `DockerSandboxRunner`, per-user rate limiter, bounded concurrency & quarantine reaper, coding analytics |
| `app/modules/interview/` | Session lifecycle, timer enforcement, adaptive follow-ups, `OllamaLLMProvider` + `OfflineDatasetLLMProvider`, voice upload/metrics, rubric grading |
| `app/modules/dashboard/` | Batched 5-query telemetry aggregator, timezone-aware period/calendar calculations, streaks, 7 chart series, milestones, paginated history |
| `app/modules/recommendations/` | 22-topic prerequisite taxonomy, cross-module priority engine (`0–100`), strict completion criteria, persistent bookmarks/dismissals/milestones, grounded `ai_insights_service` |

---

## 3. Frontend Structure (`frontend/src/`)

- **App Routes (`src/app/`):** 18 Next.js App Router pages (`/`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/profile`, `/settings`, `/resume`, `/ats`, `/coding`, `/coding/[questionId]`, `/coding/results`, `/interview`, `/interview/[sessionId]`, `/interview/[sessionId]/results`, `/interview/history`, `/dashboard`, `/recommendations`).
- **Component Groups (`src/components/`):**
  - `layout/`: `AppLayout`, `Header`, `Sidebar`
  - `profile/`: `ProfileHeaderCard`, `ProfilePersonalAcademicForm`, `ProfileSkillsCareerSection`, `ProfilePortfolioSection`, `ProfileIntegrationsPanel`
  - `settings/`: `AccountSettingsTab`, `SecuritySessionsTab`, `NotificationsTab`, `AppearanceAccessibilityTab`, `PrivacyAccountDataTab`
  - `dashboard/`: `MetricCards`, `ReadinessSidePanel`, `PreparationProgressChart`, `SkillDevelopmentChart`, `PerformanceFilterBar`, `PerformanceOverviewStats`, `PerformanceChartsSection`, `PerformanceInsightsSection`
  - `recommendations/`: `LearningRecommendationsHeader`, `RecommendationSummaryCards`, `RecommendationFilterBar`, `PersonalizedRecommendations`, `RecommendationCard`, `LearningRoadmap`, `TopicRecommendationList`, `RecommendedPracticeSection`, `LearningInsights`, `LearningProgressTracker`, `SavedRecommendations`, `TopicDetailModal`
  - `coding/`: `QuestionList`, `QuestionDetails`, `CodeEditor`, `SubmissionResult`, `CodingProgress`
  - `interview/`: `InterviewTimer`, `VoiceRecorder`
  - `resume/` & `ats/` & `shared/`: `ResumeUploadDropzone`, `ResumeAnalysis`, `ATSResult`, `JobDescriptionForm`, `JobDescriptionList`, `JobDescriptionSelector`, `ResumeSelector`, `AnalysisProgressBanner`, `SuggestionList`

---

## 4. Key Engineering Design Guarantees

1. **Docker Sandbox Isolation (`backend/app/modules/coding/services/sandbox_runner.py`):**
   - Containers run with `--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, non-root `USER`, `--cpus`, `--memory`, `--pids-limit`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, and explicit `ContainerCleanupCoordinator` (`docker rm -f`).
   - Two-stage C++ compilation (`/build:rw` -> `/workspace:ro`) avoids WSL2/bind-mount execute conflicts.
2. **Cross-Module Metric Consistency:**
   - `dashboard_service.py` and `recommendation_engine.py` share identical definitions for `coding_accuracy` (`solved / attempted`), `readiness_score` (`ats*0.30 + coding_solve_rate*0.35 + interview_avg*0.35`), and `ResumeAnalysis` ordering (`coalesce(analyzed_at, updated_at, created_at)`).
3. **Resilient AI Degradation:**
   - `OllamaLLMProvider`, `ResumeOllamaClient`, and `ai_insights_service` enforce bounded timeouts and fall back cleanly to deterministic engines without failing HTTP requests.
