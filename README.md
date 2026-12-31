# InterviewReady AI

**AI-Driven Student Interview Preparation Platform with Resume Analysis, ATS Alignment, Sandboxed Coding Assessment, Adaptive AI Mock Interviews, Voice Delivery Analysis, Performance Analytics, Learning Recommendations, and Student Profile & Settings Management.**

![Next.js](https://img.shields.io/badge/Next.js-14.2.35-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-18.3.1-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.5.4-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%20Async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17%20%2B%20Alembic-4169E1?logo=postgresql&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM%20(Qwen3%204B)-111827)
![Docker](https://img.shields.io/badge/Docker-Sandboxed%20Execution-2496ED?logo=docker&logoColor=white)

> **Project Scope:** InterviewReady AI is a **student-facing** interview preparation and skill-readiness platform built as an engineering major project. It is **not** a recruiter-facing hiring, candidate-screening, or applicant-tracking system.

---

## Table of Contents

- [Overview & Core Modules](#overview--core-modules)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Directory Structure](#directory-structure)
- [Prerequisites](#prerequisites)
- [Environment Configuration](#environment-configuration)
- [Backend & PostgreSQL 17 Setup](#backend--postgresql-17-setup)
- [Docker Sandbox Setup](#docker-sandbox-setup)
- [Ollama Local LLM Integration](#ollama-local-llm-integration)
- [Frontend Setup & Production Build](#frontend-setup--production-build)
- [Running the Application](#running-the-application)
- [API Documentation Access](#api-documentation-access)
- [Testing & Quality Validation](#testing--quality-validation)
- [Resume & ATS Benchmark Framework](#resume--ats-benchmark-framework)
- [Security Architecture & Production Guidance](#security-architecture--production-guidance)
- [Deployment Guidance](#deployment-guidance)
- [Troubleshooting & Known Limitations](#troubleshooting--known-limitations)
- [Dataset Attribution & Licensing](#dataset-attribution--licensing)

---

## Overview & Core Modules

InterviewReady AI unifies campus placement and technical interview preparation into a single authenticated platform:

1. **Authentication & Account Security (`/login`, `/register`, `/forgot-password`, `/reset-password`)**
   - JWT authentication via `HttpOnly` cookies (`HS256`, `SameSite=lax`), `bcrypt` password hashing, token versioning (`token_version`), per-session `jti` tracking (`user_sessions`), password reset tokens (`password_reset_tokens`), and role-based admin guards (`require_admin`).
2. **Resume Analysis & ATS Evaluation (`/resume`, `/ats`)**
   - Validates `.pdf` and `.docx` uploads (5 MB max, 5 resumes max per user, binary magic-byte checks `%PDF` / `PK\x03\x04`), extracts text (`pdfplumber`, `python-docx`), scores structural quality deterministically, and evaluates job-description alignment using keyword normalization, action/impact scoring, and `sentence-transformers/all-MiniLM-L6-v2` semantic similarity (plus optional Hybrid Ollama verification).
   - *Educational disclaimer:* ATS scores and suggestions are educational preparation estimates and do not guarantee employer selection.
3. **Coding Assessment & Hardened Docker Sandbox (`/coding`, `/coding/[questionId]`, `/coding/results`)**
   - Bank of **500 DSA coding questions** and **2,410 test cases** (`250` curated + `250` standardized APPS problems) across **Python, JavaScript, TypeScript, Java 17, and C++17 (GCC 12)**. (`rust` is accepted by schema validation and explicitly rejected by `execution_policy.py` with HTTP `400`).
   - Supports non-persisted interactive sample runs (`/coding/run`) and full persisted sample+hidden evaluations (`/coding/submissions`, `/coding/evaluate`), rate limiting (`15` submissions/min, `30` runs/min), single-flight atomic DB claiming, hidden test-case I/O redaction, and non-root `--network none` Docker sandboxes.
4. **AI Mock Interview & Voice Delivery Analysis (`/interview`, `/interview/[sessionId]`, `/interview/[sessionId]/results`, `/interview/history`)**
   - Configurable `technical`, `behavioral`, `hr`, and `mixed` interview sessions with optional resume project context injection.
   - Calls local Ollama (`/api/chat`, `qwen3:4b` default) with Pydantic schema validation and prompt-injection delimiters, automatically falling back to `OfflineDatasetLLMProvider` when Ollama is unavailable.
   - Browser `MediaRecorder` + Web Speech API capture with speaking rate (WPM) and filler-word detection.
5. **Performance Dashboard (`/dashboard`)**
   - Aggregates verified PostgreSQL telemetry across ATS/Resume, Coding, and Mock Interview records: KPI cards, 8-week comparative chart, 4-week skill progression, UTC activity calendar, date/module filters, and paginated unified history.
6. **Personalized Learning Recommendations (`/recommendations`)**
   - Tracks per-topic progress (`user_topic_progress`), recommendation history (`recommendation_history`), and milestones (`user_learning_milestones`), linking students directly to internal practice routes without dead external links.
7. **Student Profile & Account Settings (`/profile`, `/settings`)**
   - Complete student academic/professional profile, validated GitHub/LinkedIn/portfolio URLs, safe binary avatar uploads (SVG rejected), completion scoring, resume & performance telemetry integration, notification preferences, light/dark/system themes, accessibility options (reduced motion, high contrast, compact layout), backend-enforced privacy redaction, sanitized JSON data export, active session revocation, email-change verification, and two-step protected account deletion.

---

## Technology Stack

| Layer | Technologies Verified in Repository |
| :--- | :--- |
| **Frontend** | Next.js `14.2.35` (App Router), React `^18.3.1`, TypeScript `^5.5.4`, Tailwind CSS `^3.4.7`, `lucide-react` `^0.417.0`, ESLint `^8.57.1` |
| **Backend** | Python 3.12+ (venv verified on 3.14), FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, SQLAlchemy (Async), Alembic (`001`–`012`) |
| **Database** | PostgreSQL 17 (`asyncpg` driver) for development/production; SQLite (`aiosqlite`) for isolated unit/API tests |
| **AI & NLP** | Ollama (`/api/chat`, `qwen3:4b` default, `gemma3:4b` alternate), `sentence-transformers` (`all-MiniLM-L6-v2`), `OfflineDatasetLLMProvider` |
| **Code Sandbox** | Docker Engine / Docker Desktop with `@sha256` digest-pinned non-root (`10001:10001`) Python, Node, Java, and C++ images |
| **Document Parsing** | `pdfplumber`, `python-docx`, `python-multipart` |
| **Testing** | `pytest`, `pytest-asyncio`, `httpx.AsyncClient`, Node test runner (`node --test`), `tsc --noEmit`, `next lint`, `next build` |

---

## System Architecture

```text
Student Browser ──► Next.js 14 Frontend (18 App Router routes)
                       │  REST + HttpOnly JWT Cookies (credentials: "include")
                       ▼
                 FastAPI Backend (/api/v1)
                       ├── /auth, /profile, /settings
                       ├── /resume, /ats (pdfplumber, python-docx, MiniLM-L6-v2)
                       ├── /coding (execution policy, rate limits, DockerSandboxRunner)
                       ├── /interviews (Ollama Qwen3 4B + OfflineDatasetLLMProvider)
                       ├── /dashboard, /recommendations
                       └── PostgreSQL 17 (SQLAlchemy Async + Alembic 001–012)
```

---

## Directory Structure

```text
.
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example                      # Safe environment variable template
│   ├── alembic.ini                       # Alembic configuration
│   ├── alembic/versions/                 # Linear migrations 001–012
│   ├── app/
│   │   ├── main.py                       # FastAPI lifespan, CORS, 9 /api/v1 routers
│   │   ├── core/                         # config.py, database.py, security.py, email.py
│   │   ├── db/models/                    # SQLAlchemy models across all modules
│   │   └── modules/                      # auth, profile, settings, resume, ats, coding, interview, dashboard, recommendations
│   ├── benchmarks/resume_ats/            # Milestone 3 synthetic/calibration benchmark suite
│   ├── datasets/bank/                    # 500 coding questions & 2,410 test cases
│   ├── sandbox/                          # Digest-pinned Dockerfiles (python, node, java, cpp) & image-digests.json
│   ├── scripts/                          # build_sandbox_images.ps1, import_hf_apps_dataset.py, sanitize_bank_files.py, verify_db_counts.py
│   ├── seed_coding_questions.py          # Idempotent PostgreSQL question/test-case seeder
│   ├── requirements.txt                  # Backend Python dependencies
│   └── tests/                            # 47 pytest test modules
└── frontend/
    ├── .eslintrc.json                    # Next.js ESLint configuration
    ├── package.json                      # Next.js 14.2.35 scripts & dependencies
    ├── src/
    │   ├── app/                          # 18 App Router pages
    │   ├── components/                   # ats, coding, dashboard, interview, layout, profile, recommendations, resume, settings
    │   ├── context/                      # AuthContext.tsx, ThemeContext.tsx
    │   ├── lib/                          # api.ts, authHelpers.ts, analysisMode.ts
    │   └── types/                        # TypeScript interfaces per module
    └── tests/                            # 7 Node .test.mjs frontend verification suites
```

---

## Prerequisites

- **Python** 3.12+ (or 3.14)
- **Node.js** 20+ and **npm**
- **PostgreSQL** 17 (`interview_prep_db`; on Windows manual launches without the Windows service, ensure `C:\Program Files\PostgreSQL\17\pgAdmin 4\runtime` is on `PATH` alongside `PostgreSQL\17\bin` so `liblz4.dll`/`zlib1.dll` resolve)
- **Docker Desktop / Docker Engine** (required when `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`)
- **Ollama** (optional for live local LLM inference; offline fallback runs automatically if stopped)
- **Git**

---

## Environment Configuration

Copy `backend/.env.example` to `backend/.env` and replace placeholder values locally (never commit `.env` or real credentials):

- **Database:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SERVER`, `POSTGRES_PORT`, `POSTGRES_DB` (default `interview_prep_db`), or `DATABASE_URL` (`postgresql+asyncpg://...`).
- **Security:** `ENVIRONMENT=development` (or `staging`/`production`), `SECRET_KEY` (strong random secret outside dev), `FRONTEND_URL=http://localhost:3000`, `DEV_RECOVERY_KEY` (development-only recovery).
- **SMTP (optional):** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_TLS`, `SMTP_SSL`, `RESET_TOKEN_EXPIRE_MINUTES`.
- **Storage Directories:** `INTERVIEW_AUDIO_DIR=uploads/interview_audio`, `UPLOADS_DIR=uploads/resumes`, `AVATARS_DIR=uploads/avatars`, `MAX_AUDIO_SIZE_MB=15`.
- **LLM / Ollama:** `LLM_PROVIDER=auto` (`auto`, `ollama`, `offline`), `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen3:4b`, `OLLAMA_TIMEOUT_SECONDS=90.0`.
- **Coding Sandbox & Rate Limits:** `CODING_EXECUTION_ENGINE=auto`, `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`, `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`, `DOCKER_*_IMAGE`, `CODING_RATE_LIMIT_ENABLED=true`, `CODING_SUBMISSION_RATE_LIMIT_MAX=15`, `CODING_RUN_RATE_LIMIT_MAX=30`.

Optionally create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

---

## Backend & PostgreSQL 17 Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create the PostgreSQL database (`interview_prep_db`), configure `backend/.env`, apply migrations (`001` through `012`), and seed the 500 coding questions / 2,410 test cases:

```powershell
alembic upgrade head
python seed_coding_questions.py
python -m scripts.verify_db_counts
```

On macOS/Linux, activate the environment with `source venv/bin/activate` and use forward slashes.

---

## Docker Sandbox Setup

Start Docker Desktop / Docker Engine, then build the four hardened, non-root (`10001:10001`), digest-pinned images from the repository root:

```powershell
.\backend\scripts\build_sandbox_images.ps1
```

This builds `interviewready/sandbox-python:1.0.0`, `interviewready/sandbox-node:1.0.0`, `interviewready/sandbox-java:1.0.0`, and `interviewready/sandbox-cpp:1.0.0`, and updates `backend/sandbox/image-digests.json`. Every sandbox execution enforces `--pull=never`, `--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt no-new-privileges:true`, CPU/memory/PID/ulimit quotas, and 64 KB output caps.

---

## Ollama Local LLM Integration

Install Ollama, keep the service running on `http://localhost:11434`, and pull the default model:

```bash
ollama pull qwen3:4b
# Optional alternate model:
ollama pull gemma3:4b
```

If Ollama is stopped or cold-loading exceeds timeout bounds, `OllamaLLMProvider` logs the event and falls back seamlessly to `OfflineDatasetLLMProvider`.

---

## Frontend Setup & Production Build

```bash
cd frontend
npm install
npx tsc --noEmit
npm run lint
node --test tests/*.test.mjs
npm run build
```

---

## Running the Application

Start both services in separate terminals:

```powershell
# Terminal 1 (inside backend/ with venv active):
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 (inside frontend/):
npm run dev
```

- **Frontend UI:** `http://localhost:3000`
- **Backend API Base:** `http://localhost:8000/api/v1`

---

## API Documentation Access

When the FastAPI backend is running in development:

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI Schema:** `http://localhost:8000/openapi.json`

Mounted API route prefixes under `/api/v1`: `/auth`, `/profile`, `/settings`, `/resume`, `/ats`, `/coding`, `/interviews`, `/dashboard`, `/recommendations`.

---

## Testing & Quality Validation

### Backend Suite

```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -q --tb=short
```

- **PostgreSQL Cross-Session Concurrency Test (`test_postgres_cross_session_atomic_claim`):** Requires setting `TEST_POSTGRES_URL` in the shell/process to a separate disposable PostgreSQL database (`postgresql+asyncpg://...`, e.g., `interview_prep_test_db` migrated to head `012` with a seeded test submission — never run destructive tests against `interview_prep_db`).
- **Docker Sandbox Tests:** Require Docker Desktop / Docker Engine running with the 4 built sandbox images.
- **Live Ollama Tests (`tests/test_ollama_live_validation.py`):** Require local Ollama running with `qwen3:4b`.

### Frontend Suite

```bash
cd frontend
npx tsc --noEmit
npm run lint
node --test tests/*.test.mjs
npm run build
```

---

## Resume & ATS Benchmark Framework

Located under `backend/benchmarks/resume_ats/`, the Milestone 3 benchmark framework evaluates Resume & ATS pipelines across `development` (20 synthetic documents, 8 resume-JD pairs), `calibration`, and `holdout` splits.

- Validate dataset schema and split completeness:
  ```powershell
  backend\venv\Scripts\python.exe backend\benchmarks\resume_ats\validate_dataset.py
  ```
- Compare local Ollama models (`qwen3:4b` vs `gemma3:4b`) on the development split:
  ```powershell
  backend\venv\Scripts\python.exe backend\benchmarks\resume_ats\evaluate_models.py --split development
  ```
  (Note: Running `evaluate_models.py` writes a generated report under `backend/benchmarks/resume_ats/reports/model_comparison_report.md`.)

---

## Security Architecture & Production Guidance

- **JWT & Session Security:** `HttpOnly` cookies, `token_version` invalidation on password/account actions, and `UserSession` `jti` validation/revocation.
- **Authorization & Isolation:** Strict user-ID ownership filters across resumes, ATS scans, coding submissions, interviews, profile, settings, and privacy-redacted responses (`require_admin` on question-bank mutations).
- **Upload Hardening:** Extension allowlists, binary magic-byte checks, size caps, SVG avatar rejection, and path-traversal sanitization.
- **Production Checklist:**
  - Set `ENVIRONMENT=production` (or `staging`).
  - Provide a strong unique `SECRET_KEY` (the app logs a startup warning if the dev key is retained).
  - Set `COOKIE_SECURE=true` behind HTTPS/TLS reverse proxy.
  - Keep `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false` and `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`.
  - Configure `SMTP_*` if enabling email-backed password reset notifications.

---

## Deployment Guidance

1. Provision PostgreSQL 17, apply `alembic upgrade head`, and run `seed_coding_questions.py`.
2. Provision Docker Engine on the backend host and build the 4 digest-pinned sandbox images via `build_sandbox_images.ps1` (or equivalent `docker build` per Dockerfile in `backend/sandbox/`).
3. Deploy the FastAPI ASGI service (`uvicorn app.main:app --host 0.0.0.0 --port 8000`) with production environment variables.
4. Build and serve the Next.js production bundle (`npm ci && npm run build && npm run start`) with `NEXT_PUBLIC_API_URL` pointing to your HTTPS API origin.
5. Configure Ollama locally or on a dedicated private network host if using live LLM interview generation.

---

## Troubleshooting & Known Limitations

- **Docker Cold-Start / Stopped Daemon:** Coding execution fails closed with HTTP `503` when Docker is unavailable and `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`. Start Docker Desktop / Docker Engine before running coding evaluations.
- **Ollama CPU Latency & Cold-Load:** On CPU-bound hosts, first-request model loading (`qwen3:4b`) can approach timeouts or return a cold-load error; subsequent calls reuse the loaded model, and failures fall back cleanly to `OfflineDatasetLLMProvider`.
- **Unprivileged Windows OS Symlink Test:** `test_l2_os_symlink_mount_target_and_escape` skips on unprivileged Windows hosts lacking symlink creation privileges (`WinError 1314`); NTFS junction protection passes on Windows (`test_l2b_windows_ntfs_junction_mount_target_and_escape`), and POSIX symlink rejection passes on Linux/WSL2.
- **Async Driver on Windows (`asyncpg` vs `psycopg`):** Because `backend/app/main.py` selects `WindowsProactorEventLoopPolicy` on Windows, async SQLAlchemy connections must use `postgresql+asyncpg://` (`psycopg` async rejects `ProactorEventLoop`).
- **SMTP Unconfigured Locally:** When `SMTP_HOST` is empty, notification preferences persist in PostgreSQL (`user_settings`), and the Settings UI indicates that outbound delivery is inactive.
- **In-Memory Rate Limiters:** Password-reset and coding execution rate limiters (`15` submissions / `30` runs per 60s) operate per worker process; multi-worker production deployments should back rate limits with Redis.
- **Coding Active Typing Time:** Dashboard `practice_time_seconds` aggregates completed interview session durations; `coding_submissions` stores submission timestamps and sandbox runtime (`execution_time_ms`), not IDE keystroke duration.
- **Frontend Dependency Advisories:** Production builds pin `next@14.2.35`; upstream `npm audit` advisories targeting newer Next.js releases (`16.x`) require a breaking major framework migration evaluation before upgrading.

---

## Dataset Attribution & Licensing

### Hugging Face `codeparrot/apps` Dataset Attribution

- **Dataset:** `codeparrot/apps` (`https://huggingface.co/datasets/codeparrot/apps`)
- **Pinned Revision:** `21e74ddf8de1a21436da12e3e653065c5213e9d1`
- **Dataset Card License:** **MIT**
- **Citation:** Hendrycks et al., *Measuring Coding Challenge Competence With APPS*, NeurIPS 2021 (`https://arxiv.org/abs/2105.09938`).
- **Reproducible Import:**
  ```powershell
  backend\venv\Scripts\python.exe backend\scripts\import_hf_apps_dataset.py --target 250
  backend\venv\Scripts\python.exe backend\seed_coding_questions.py
  ```
- **MIT License Notice (`codeparrot/apps`):**
  > MIT License — Copyright (c) 2021 Dan Hendrycks, Steven Basart, Saurav Kadavath, Mantas Mazeika, Akul Arora, Ethan Guo, Collin Burns, Samir Puranik, Horace He, Dawn Song, Jacob Steinhardt, and the APPS dataset contributors. Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
- **Third-Party Rights Notice:** Individual APPS problem statements originate from public competitive programming platforms (`codeforces.com` and `atcoder.jp`, recorded in `source_attribution` per question). Reference solutions are used strictly at import time inside network-disabled containers to validate expected outputs and are never committed or exposed via API/UI.

### Repository License

No standalone root `LICENSE` file is currently present in this repository; all original project source code remains reserved by the project authors unless a license is explicitly added.
