# Final Project Database Documentation — InterviewReady AI

**DBMS:** PostgreSQL 17  
**Database Name:** `interview_prep_db`  
**ORM & Migrations:** SQLAlchemy 2.x (`asyncpg`) + Alembic (`001`–`012`, current head: `012`)

---

## 1. Migration History (`backend/alembic/versions/`)

| Revision | Down Revision | Migration File | Purpose |
|---|---|---|---|
| `001` | `None` | `001_initial_user_profile.py` | Creates `users` and `profiles` tables |
| `002` | `001` | `002_add_resumes_table.py` | Creates `resumes` table |
| `003` | `002` | `003_add_resume_extraction_fields.py` | Adds extraction text, status, character/word counts |
| `004` | `003` | `004_add_resume_analyses_table.py` | Creates `resume_analyses` table |
| `005` | `004` | `005_add_ats_job_descriptions_and_analyses.py` | Creates `job_descriptions` and `ats_analyses` tables |
| `006` | `005` | `006_add_coding_assessment_tables.py` | Creates `coding_questions`, `coding_test_cases`, `coding_submissions`, `coding_results` |
| `007` | `006` | `007_add_interview_tables.py` | Creates `interview_sessions`, `interview_questions`, `interview_answers` |
| `008` | `007` | `008_add_password_reset_tokens.py` | Creates `password_reset_tokens` table |
| `009` | `008` | `009_add_resume_verification_fields.py` | Adds `verification_status` and `verification_details_json` to `resumes` |
| `010` | `009` | `010_add_performance_query_indexes.py` | Adds 4 composite `(user_id, timestamp)` indexes for dashboard performance queries |
| `011` | `010` | `011_add_learning_recommendations_tables.py` | Creates `user_topic_progress`, `recommendation_histories`, `user_learning_milestones` |
| `012` | `011` | `012_add_profile_and_settings_tables.py` | Extends `users` (`account_status`, `token_version`, `updated_at`) and `profiles` (personal, academic, portfolio, links); creates `user_settings`, `user_sessions`, `email_change_requests` |

Reversibility (`alembic upgrade head` -> `012 (head)` -> `alembic downgrade 011` -> `alembic upgrade head`) was verified on a disposable PostgreSQL database (`interview_prep_phase37_mig_test`) with exit code `0` (`task-784`), following full `001`–`011` `base` reversibility verification in Phase 36 (`task-422`).

---

## 2. Schema Reference (20 Application Tables)

| Table | Primary Key | Foreign Keys | Key Constraints & Indexes |
|---|---|---|---|
| `users` | `id (UUID)` | — | Unique `ix_users_email` on `email`; `account_status`, `token_version` |
| `profiles` | `id (UUID)` | `user_id -> users.id` | 1:1 extended student academic & professional profile |
| `user_settings` | `id (UUID)` | `user_id -> users.id` | Unique `ix_user_settings_user_id`; persisted notifications, appearance, privacy |
| `user_sessions` | `id (UUID)` | `user_id -> users.id` | `ix_user_sessions_user_id`, `ix_user_sessions_user_revoked`; JWT `jti` session tracking |
| `email_change_requests` | `id (UUID)` | `user_id -> users.id` | Unique `uq_email_change_requests_token_hash`, `ix_email_change_requests_user_id` |
| `password_reset_tokens` | `id (UUID)` | `user_id -> users.id` | `ix_password_reset_tokens_user_id`, `ix_password_reset_tokens_token_hash` |
| `resumes` | `id (UUID)` | `user_id -> users.id` | `ix_resumes_user_id` |
| `resume_analyses` | `id (UUID)` | `resume_id -> resumes.id`, `user_id -> users.id` | `ix_resume_analyses_resume_id`, `ix_resume_analyses_user_id`, `ix_resume_analyses_user_updated` |
| `job_descriptions` | `id (UUID)` | `user_id -> users.id` | `ix_job_descriptions_user_id` |
| `ats_analyses` | `id (UUID)` | `user_id -> users.id`, `resume_id -> resumes.id`, `job_description_id -> job_descriptions.id` | `ix_ats_analyses_user_id`, `ix_ats_analyses_resume_id`, `ix_ats_analyses_job_description_id`, `ix_ats_analyses_user_created` |
| `coding_questions` | `id (UUID)` | — | Unique `ix_coding_questions_slug`, `ix_coding_questions_topic`, `ix_coding_questions_difficulty` |
| `coding_test_cases` | `id (UUID)` | `question_id -> coding_questions.id` | `ix_coding_test_cases_question_id` |
| `coding_submissions` | `id (UUID)` | `user_id -> users.id`, `question_id -> coding_questions.id` | `ix_coding_submissions_user_id`, `ix_coding_submissions_question_id`, `ix_coding_submissions_user_created` |
| `coding_results` | `id (UUID)` | `submission_id -> coding_submissions.id` | `ix_coding_results_submission_id` |
| `interview_sessions` | `id (UUID)` | `user_id -> users.id`, `resume_id -> resumes.id` | `ix_interview_sessions_user_id`, `ix_interview_sessions_resume_id`, `ix_interview_sessions_status`, `ix_interview_sessions_user_started` |
| `interview_questions` | `id (UUID)` | `session_id -> interview_sessions.id` | `ix_interview_questions_session_id` |
| `interview_answers` | `id (UUID)` | `session_id -> interview_sessions.id`, `question_id -> interview_questions.id` | `ix_interview_answers_session_id`, `ix_interview_answers_question_id` |
| `user_topic_progress` | `id (UUID)` | `user_id -> users.id` | Unique `(user_id, topic_key)`, `ix_user_topic_progress_user_id`, `ix_user_topic_progress_user_status`, `ix_user_topic_progress_user_saved` |
| `recommendation_histories` | `id (UUID)` | `user_id -> users.id` | `ix_recommendation_histories_user_id`, `ix_rec_history_user_created`, `ix_rec_history_user_topic` |
| `user_learning_milestones` | `id (UUID)` | `user_id -> users.id` | Unique `(user_id, milestone_key)`, `ix_user_learning_milestones_user_id` |

---

## 3. Verified Live Dataset & Integrity Status (`interview_prep_db`)

- **Coding Bank:** `500` unique questions (`162 Easy / 251 Medium / 87 Hard`) across `22` topics (`250` curated + `250` standardized `codeparrot/apps` problems) and `2,410` test cases.
- **Referential & Uniqueness Integrity:** `0` orphan rows (`coding_results`, `coding_test_cases`, `interview_answers`, `resume_analyses`, `ats_analyses`) and `0` duplicate emails, slugs, or titles.
