# Final Project API Documentation — InterviewReady AI

**Base URL:** `http://127.0.0.1:8000/api/v1` (Interactive OpenAPI: `/docs`, ReDoc: `/redoc`)  
**Authentication:** HTTP-only `access_token` cookie (`SameSite=Lax`) or `Authorization: Bearer <jwt>` header. Protected endpoints return `401 Unauthorized` when unauthenticated and enforce strict ownership (`user_id == current_user.id`) or `admin` role (`403 Forbidden`).

---

## 1. Health & Auth (`/api/v1/auth`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Service status (`status`, `app`, `version`, `docs`) |
| `GET` | `/api/v1/auth/recovery-status` | Public | Reports whether `dev_recovery_available` is enabled (`ENVIRONMENT=development`) |
| `POST` | `/api/v1/auth/register` | Public | Register student account (`201 Created`, sets auth cookie) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate credentials (`200 OK`, sets auth cookie) |
| `POST` | `/api/v1/auth/logout` | Public | Clears `access_token` cookie |
| `GET` | `/api/v1/auth/me` | User | Retrieve authenticated user profile |
| `POST` | `/api/v1/auth/change-password` | User | Update password after verifying current password |
| `POST` | `/api/v1/auth/forgot-password` | Public | Request single-use reset token (rate-limited, SMTP-backed) |
| `POST` | `/api/v1/auth/dev-reset-password` | Public (Dev) | Local development recovery requiring `DEV_RECOVERY_KEY` + full-name verification (`403` outside dev) |
| `GET` | `/api/v1/auth/verify-reset-token` | Public | Validate reset token without consuming it |
| `POST` | `/api/v1/auth/reset-password` | Public | Consume reset token and update password |

## 2. Student Profile (`/api/v1/profile`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/profile` | User | Fetch (or auto-initialize) full student profile & completion % |
| `PUT` | `/api/v1/profile` | User | Update personal, academic, skills, projects, experience, certifications, and validated links |
| `GET` | `/api/v1/profile/overview` | User | Unified profile, completion breakdown, privacy summary, Resume/ATS summary, and Dashboard/Recommendations metrics |
| `POST` | `/api/v1/profile/avatar` | User | Upload `.png`/`.jpg`/`.jpeg`/`.webp` profile photograph (magic-byte & 2 MB limit validated) |
| `DELETE` | `/api/v1/profile/avatar` | User | Remove stored profile photograph and recompute completion % |
| `GET` | `/api/v1/profile/avatar/{user_id}` | Privacy-gated | Serve student avatar enforcing `private` (`403`) and `students_only` (`401`) privacy rules |
| `GET` | `/api/v1/profile/public/{user_id}` | Privacy-gated | Serve privacy-filtered public/peer student profile (`403`/`401` and field redaction enforced server-side) |

## 2B. Account Settings (`/api/v1/settings`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/settings` | User | Fetch account metadata, pending email change, notification/delivery status, appearance, privacy, and active sessions |
| `PUT` | `/api/v1/settings/account` | User | Update editable account full name |
| `POST` | `/api/v1/settings/email-change/request` | User | Request verified email change (requires current password; sends SMTP verification link) |
| `POST` | `/api/v1/settings/email-change/confirm` | User | Verify single-use SHA-256 hashed email verification token and update email |
| `POST` | `/api/v1/settings/email-change/dev-confirm` | User (Dev) | Local development email verification guarded by `settings.is_development()` + `DEV_RECOVERY_KEY` |
| `PUT` | `/api/v1/settings/notifications` | User | Persist 5 notification category toggles in `user_settings` |
| `PUT` | `/api/v1/settings/appearance` | User | Persist `theme_preference` (`light`/`dark`/`system`), `reduced_motion`, `high_contrast`, `compact_mode` |
| `PUT` | `/api/v1/settings/privacy` | User | Persist backend-enforced visibility and sharing toggles |
| `GET` | `/api/v1/settings/sessions` | User | List active non-revoked server sessions with device label, masked IP, and `is_current` |
| `DELETE` | `/api/v1/settings/sessions/{session_id}` | User | Revoke a specific owned session (`404` for other users) |
| `POST` | `/api/v1/settings/sessions/revoke-others` | User | Revoke all active sessions except current caller session |
| `POST` | `/api/v1/settings/sessions/logout-all` | User | Increment `token_version`, revoke all active sessions, and clear auth cookie |
| `GET` | `/api/v1/settings/export` | User | Export sanitized personal data archive as JSON (no password hashes or token secrets) |
| `POST` | `/api/v1/settings/delete-account` | User | Permanently delete account, uploaded files, and cascading data after password + `"DELETE MY ACCOUNT"` confirmation |

## 3. Resume Management & Quality Analysis (`/api/v1/resume`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/resume/upload` | User | Upload `.pdf` / `.docx` resume (validated extension + magic bytes, max quota enforced) |
| `GET` | `/api/v1/resume/my-resumes` | User | List authenticated user's uploaded resumes |
| `DELETE` | `/api/v1/resume/{resume_id}` | User | Delete owned resume and stored file |
| `POST` | `/api/v1/resume/{resume_id}/extract-text` | User | Extract text & verify document authenticity |
| `POST` | `/api/v1/resume/{resume_id}/verify` | User | Re-run document verification check |
| `GET` | `/api/v1/resume/{resume_id}/text` | User | Retrieve extracted resume text |
| `POST` | `/api/v1/resume/{resume_id}/analyze` | User | Run Hybrid AI Resume Quality v2 analysis (optional `?model=...`) |
| `GET` | `/api/v1/resume/latest/analysis` | User | Fetch latest valid analysis across non-rejected resumes |
| `GET` | `/api/v1/resume/{resume_id}/analysis` | User | Fetch stored analysis for a specific owned resume |

## 4. ATS Job Matching (`/api/v1/ats`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/ats/job-descriptions` | User | Create target job description |
| `GET` | `/api/v1/ats/job-descriptions` | User | List user's job descriptions |
| `GET` | `/api/v1/ats/job-descriptions/{job_description_id}` | User | Get owned job description |
| `DELETE` | `/api/v1/ats/job-descriptions/{job_description_id}` | User | Delete owned job description |
| `GET` | `/api/v1/ats/job-descriptions/{job_description_id}/skills` | User | Preview extracted required/preferred JD skills |
| `POST` | `/api/v1/ats/semantic-analysis` | User | Compute embedding similarity between owned resume and JD |
| `POST` | `/api/v1/ats/analyze` | User | Run full Hybrid ATS v2 match (Formatting, Keyword, Semantic, Impact) |
| `GET` | `/api/v1/ats/latest` | User | Retrieve latest ATS analysis |
| `GET` | `/api/v1/ats/history` | User | Retrieve user's ATS analysis history list |

## 5. Coding Practice & Sandbox Execution (`/api/v1/coding`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/coding/questions` | Optional | Paginated/filtered/sorted question list (`topic`, `difficulty`, `search`, `status`, `sort_by`, `sort_order`, `page`, `limit`) |
| `GET` | `/api/v1/coding/questions/random` | Optional | Pick random problem matching optional filters |
| `GET` | `/api/v1/coding/questions/topics` | Public | Distinct list of 22 topics |
| `GET` | `/api/v1/coding/questions/topics/summary` | Public | Per-topic question counts and difficulty distribution |
| `GET` | `/api/v1/coding/questions/difficulties` | Public | Standard difficulty tiers |
| `GET` | `/api/v1/coding/questions/difficulties/summary` | Public | Counts per difficulty tier |
| `GET` | `/api/v1/coding/questions/id/{question_id}` | Optional | Question details + sample test cases only (hidden cases omitted) |
| `GET` | `/api/v1/coding/questions/{id_or_slug}` | Optional | Lookup question by UUID or slug |
| `POST` / `PUT` / `DELETE` | `/api/v1/coding/questions` (`/{question_id}`) | Admin | Create, update, or delete coding questions |
| `GET` | `/api/v1/coding/questions/{question_id}/test-cases/samples` | Public | Sample test cases for a problem |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/v1/coding/questions/{question_id}/test-cases*` & `/test-cases/{id}` | Admin | Full test case CRUD and reordering |
| `POST` | `/api/v1/coding/run` & `/questions/{question_id}/run` | User | Execute code against sample cases (rate-limited, sandboxed, not persisted) |
| `POST` | `/api/v1/coding/submissions` | User | Persist and optionally evaluate submission against all sample + hidden cases |
| `GET` | `/api/v1/coding/submissions` | User | User's paginated submission history |
| `GET` | `/api/v1/coding/submissions/{submission_id}` | User | Owned submission details (hidden case I/O redacted unless dev opt-in) |
| `GET` | `/api/v1/coding/questions/{question_id}/submissions` | User | User's submissions for a specific question |
| `POST` | `/api/v1/coding/submissions/{submission_id}/evaluate` | User | Trigger evaluation of an owned submission |
| `GET` | `/api/v1/coding/submissions/{submission_id}/score` | User | Normalized performance score breakdown |
| `GET` | `/api/v1/coding/progress` & `/performance/*` | User | Coding progress, topics, difficulties, weak topics, history, recommendation context |

## 6. AI Mock Interview (`/api/v1/interviews`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/interviews/sessions` | User | Create session and generate questions (optional `resume_id`) |
| `GET` | `/api/v1/interviews/sessions/{session_id}` | User | Retrieve owned session state & remaining timer |
| `GET` | `/api/v1/interviews/sessions/{session_id}/current-question` | User | Get current active question |
| `POST` | `/api/v1/interviews/sessions/{session_id}/answers` | User | Submit answer, run multi-criteria evaluation, and generate follow-up if needed |
| `POST` | `/api/v1/interviews/sessions/{session_id}/audio-upload` | User | Upload WAV/WebM/MP3/OGG/M4A voice response for delivery metrics |
| `POST` | `/api/v1/interviews/sessions/{session_id}/end` | User | Finalize session and compute overall/technical/communication scores |
| `GET` | `/api/v1/interviews/sessions/{session_id}/results` | User | Full rubric, strengths, weaknesses, recommendations, and Q&A breakdown |
| `GET` | `/api/v1/interviews/history` | User | Past interview sessions and score trend |

## 7. Performance Dashboard (`/api/v1/dashboard`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/dashboard/overview` | User | Unified dashboard analytics (`period`, `start_date`, `end_date`, `tz_offset`, `calendar_month`, `range`, `history_type`, `history_page`, `history_limit`) |

## 8. Learning Recommendations (`/api/v1/recommendations`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/recommendations` | User | Full personalized recommendations overview (`search`, `priority`, `difficulty`, `status`, `category`, `sort_by`, `page`, `limit`) |
| `GET` | `/api/v1/recommendations/topics` | User | Topic-wise mastery breakdown (`filter_by`, `search`) |
| `GET` | `/api/v1/recommendations/weak-topics` | User | Cross-module coding + interview weak-topic diagnostics |
| `GET` | `/api/v1/recommendations/roadmap` | User | 22-topic prerequisite-ordered learning roadmap |
| `GET` | `/api/v1/recommendations/practice` | User | Real DB practice question recommendations (`topic`, `difficulty`, `mode`, `limit`) |
| `GET` | `/api/v1/recommendations/progress` | User | Persisted topic progress summary, milestones, and action history |
| `GET` | `/api/v1/recommendations/insights` | User | Deterministic + optional grounded Ollama coach insights |
| `POST` | `/api/v1/recommendations/topics/{topic_key}/status` | User | Persist `not_started`, `in_progress`, or validated `completed` (`400` if criteria unmet) |
| `POST` | `/api/v1/recommendations/topics/{topic_key}/save` | User | Bookmark/unbookmark a recommendation |
| `POST` | `/api/v1/recommendations/topics/{topic_key}/dismiss` | User | Dismiss/restore a recommendation |
