# Final Project Security Audit Report — InterviewReady AI

**Audit Date:** 2026-12-30  
**Scope:** Backend (`FastAPI`, `SQLAlchemy`, `DockerSandboxRunner`), Frontend (`Next.js 14`), Database (`PostgreSQL 17`), Dependencies, and Git Repository Hygiene.

---

## 1. Authentication, Password Storage & Session Security

| Control | Implementation & Verification | Status |
|---|---|---|
| Password Hashing | `bcrypt` via `backend/app/core/security.py` (`bcrypt.gensalt()`, 72-byte safe UTF-8 truncation, `bcrypt.checkpw`) | **PASS** |
| JWT & Session Revocation | `HS256` signed JWT with `exp`, `iat`, `tv` (token version), and `jti` (`UserSession.id`) stored in HTTP-only cookie (`COOKIE_NAME=access_token`, `SameSite=lax`); `/auth/logout`, `/auth/change-password`, `/settings/sessions/{id}`, and `/settings/sessions/logout-all` enforce immediate backend session/token revocation | **PASS** |
| Protected Route Enforcement | `get_current_user` returns HTTP `401` when missing/invalid/expired/revoked; verified on `/dashboard/overview`, `/recommendations`, `/coding/submissions`, `/interviews/*`, `/resume/*`, `/ats/*`, `/profile/*`, `/settings/*` | **PASS** |
| Admin Role Enforcement | `require_admin` checks `current_user.role == "admin"` (`403 Forbidden` for student accounts on coding question/test-case CRUD) | **PASS** |
| Password Reset Security | Tokens generated with `secrets.token_urlsafe(32)`, stored only as SHA-256 hex digest (`token_hash`), single-use (`used=True` invalidated), `15m` expiry, uniform non-enumerating `/forgot-password` response, rate-limited | **PASS** |
| Dev Recovery Gating | `/auth/dev-reset-password` strictly checks `settings.is_development()` (`403` outside dev), verifies `DEV_RECOVERY_KEY` + full name match, rate-limited | **PASS** |

---

## 2. Authorization & Cross-User Data Isolation

- Every student-scoped query across `dashboard`, `recommendations`, `coding` submissions/progress, `interview` sessions/answers/history, `resume`, `ats`, `profile`, and `settings` filters explicitly by `user_id == current_user.id`.
- Profile privacy controls (`profile_visibility`, `show_personal_info`, `show_social_links`, `show_performance_stats`) are enforced directly by `GET /api/v1/profile/public/{user_id}` and `GET /api/v1/profile/avatar/{user_id}` (`403` private, `401` students-only anonymous, redaction of hidden sections, and email/phone/DOB never exposed externally).
- Protected account deletion (`POST /api/v1/settings/delete-account`) requires current password verification plus exact `"DELETE MY ACCOUNT"` confirmation; `GET /api/v1/settings/export` strictly omits password hashes and token hashes.
- Verified live in Phase 36F Workflow 7 (User A vs User B): User B received `403`/`404` on User A's resume analysis, interview session/results, and coding submission, and saw zero cross-user data on `/dashboard/overview`, `/resume/my-resumes`, and `/ats/history`.
- Hidden coding test cases (`is_sample == False`) are excluded from student question details and redacted (`input_data`, `expected_output`, `actual_output`, `error_message`, `verdict`, `passed`, `execution_time_ms` all `None`) in submission responses unless `ENVIRONMENT` is development AND `EXPOSE_HIDDEN_TEST_CASE_STATUS=True`.

---

## 3. Input Validation, Injection & File Upload Security

- **SQL Injection:** All queries use SQLAlchemy 2.x ORM / parameterized `text(..., params)` bindings; zero raw string-interpolated SQL.
- **XSS / Untrusted LLM Prompt Defense:** React escapes JSX output by default; `QuestionDetails.tsx` blocks unsafe URL schemes (`javascript:`, `data:`); `prompts.py` applies `sanitize_untrusted_input()` delimiter escaping; `pii_redactor.py` redacts email/phone/URL PII before sending resume text to local Ollama.
- **CORS (`backend/app/main.py`):** Explicit origin allowlist (`settings.FRONTEND_URL`, `http://localhost:3000`, `http://127.0.0.1:3000`) with `allow_credentials=True` (no wildcard `*`).
- **File Upload Validation:**
  - Resumes (`/resume/upload`): Blocks path traversal (`..`, `/`, `\`), validates `.pdf`/`.docx` extension and magic bytes (`%PDF` / `PK`), enforces `MAX_RESUMES_PER_USER` quota (`malware.exe` rejected cleanly in Workflow 4).
  - Avatars (`/profile/avatar`): Validates `.png`/`.jpg`/`.jpeg`/`.webp` extension, MIME type, `2 MB` size limit, and binary magic bytes (rejects SVG), storing files safely under `AVATARS_DIR/{user_id}` with path-containment checks (`is_relative_to`).
  - Profile URLs (`profile/schemas.py`): Rejects `javascript:`, `data:`, `vbscript:`, and `file:` URL schemes across all profile, project, certification, and custom link fields (`HTTP 422`).
- **Error Handling:** Production/API errors return structured JSON `detail` without raw tracebacks; `analysisMode.ts` sanitizes fallback reasons in UI.

---

## 4. Coding Sandbox Escape & Isolation Controls

Verified live against `DockerSandboxRunner` and `execution_policy.py`:
- **Fail-Closed Policy:** `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false` by default; non-development environments strictly forbid host execution and require `verify_manifest_digest=True` against `backend/sandbox/image-digests.json`.
- **Container Hardening Flags:** `--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, non-root `USER`, `--cpus`, `--memory`, `--pids-limit`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`.
- **Mount & Symlink Protection:** `validate_sandbox_mount_dir()` rejects symlinks, Windows NTFS junctions, and paths outside authorized sandbox roots.
- **Static Pre-Execution Policy:** Rejects prohibited modules/operations (e.g., `import subprocess`, `require('fs')`) prior to container spawn.
- **Container Cleanup:** `ContainerCleanupCoordinator` + `docker rm -f` verified `0` leftover `ir-sandbox-*` containers after live multi-language and timeout/OOM runs.

---

## 5. Secrets, Git Hygiene & Dependency Audit

- **Secrets & `.gitignore`:** `0` secrets, private keys, API keys, or `.env` files tracked in Git (`backend/.env` and `frontend/.env.local` are ignored; `backend/.env.example` contains safe placeholders only). `.gitignore` covers `.env*`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, `.next/`, `uploads/`, `*.db`, `*.sqlite`, `*.sqlite3`, `playwright-report/`, `test-results/`.
- **Production Startup Hardening (`backend/app/main.py`):** Added startup security warnings if `not settings.is_development()` while default `SECRET_KEY` or `COOKIE_SECURE=False` is active.
- **Frontend Dependency Audit (`npm audit`):** Upgraded `next` from `14.2.5` to `14.2.35` and ran `npm audit fix`, resolving the prior `postcss-selector-parser` and `source-map-js` advisories and all Next.js fixes through `14.2.35`. Remaining `npm audit` findings are upstream Next.js advisories requiring a breaking major-version upgrade to `next@16.5.3` plus dev-only `eslint-config-next@14.2.35` transitive `minimatch`/`glob` dev dependencies; both are documented in `FINAL_PROJECT_KNOWN_LIMITATIONS.md`.
