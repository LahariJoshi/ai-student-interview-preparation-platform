# InterviewReady AI

InterviewReady AI is a student-focused interview preparation web application built with Next.js, FastAPI, PostgreSQL 17, Docker, and local Ollama models. It brings resume review, ATS keyword matching, multi-language coding practice, AI mock interviews, learning recommendations, and progress tracking into one workspace.

Note: This is a student practice tool, not a recruiter hiring system or employer screening product.

---

## Why I Built This Project

Most students preparing for software placements end up switching between separate websites for coding questions, resume checkers, mock interviews, and study notes, with no shared view of what actually needs work. I built InterviewReady AI to connect those pieces around one PostgreSQL database so practice activity in one module updates the student's dashboard metrics and study recommendations automatically.

I also wanted to avoid third-party SaaS dependencies for core functionality where local tooling works well: code runs inside local Docker containers with network access disabled, embeddings use a local SentenceTransformers model, and mock interview evaluation runs against a local Ollama server with an offline fallback when Ollama is stopped.

---

## Main Features

### Authentication and Account Security
- Cookie-based JWT authentication (`HttpOnly`, `HS256`, `SameSite=lax`) with `bcrypt` password hashing.
- Registration, login, protected module routing, password reset tokens (`password_reset_tokens`), token versioning (`token_version`), and active session tracking (`user_sessions`) with per-session or global revocation.

### Resume Analysis and ATS Scoring
- Uploads `.pdf` and `.docx` resumes (up to 5 MB per file, max 5 resumes per user) with extension and binary magic-byte validation (`%PDF`, `PK\x03\x04`).
- Extracts text via `pdfplumber` and `python-docx`, computes deterministic resume quality scores, and evaluates alignment against saved target job descriptions using keyword matching and local `sentence-transformers` (`all-MiniLM-L6-v2`) similarity, with optional Hybrid Ollama verification.
- ATS scores are educational estimates for preparation only.

### Coding Practice and Docker Sandbox
- Includes 500 DSA problems and 2,410 test cases (250 curated questions and 250 imported from `codeparrot/apps`), with search, difficulty/topic filters, and code templates.
- Executes Python, JavaScript, TypeScript, Java 17, and C++17 (GCC 12) code inside non-root (`10001:10001`), network-disabled Docker containers (`--network none`). (`rust` is accepted by schema parsing and rejected cleanly by `execution_policy.py` with HTTP `400`.)
- Separates quick sample runs (`POST /api/v1/coding/run`) from persisted sample-and-hidden grading (`POST /api/v1/coding/submissions` and `/evaluate`), with per-user rate limits, hidden test-case redaction, and container cleanup.

### AI Mock Interviews and Voice Delivery
- Supports configurable `technical`, `behavioral`, `hr`, and `mixed` sessions with optional project context pulled from the student's uploaded resume.
- Generates questions and scores answers using local Ollama (`qwen3:4b` by default) with structured Pydantic validation, falling back automatically to `OfflineDatasetLLMProvider` if Ollama is unavailable or times out.
- Captures spoken answers in supported browsers via `MediaRecorder` and Web Speech API to estimate speaking pace (WPM) and filler-word counts alongside text rubric feedback.

### Performance Dashboard
- Pulls metrics directly from PostgreSQL across ATS/Resume, Coding, and Interview tables (`coding_submissions`, `interview_sessions`, `interview_answers`, `ats_analyses`, `resume_analyses`).
- Separates coding **Attempt Accuracy** (percentage of attempted questions solved) from **Coding Bank Solve Rate** (percentage of the 500-problem bank solved, weighted at 35% in the Readiness Index alongside 30% ATS Match and 35% Interview Delivery).
- Displays period and domain filters, weekly/monthly trends, 4-week skill trajectory, an activity calendar heatmap, topic and difficulty breakdowns, milestones, and paginated assessment history.

### Learning Recommendations
- Tracks topic-level progress (`user_topic_progress`), recommendation runs (`recommendation_history`), and milestones (`user_learning_milestones`), linking weaknesses in coding topics, resume skills, or interviews directly to practice pages.

### Student Profile and Settings
- Manages academic/career fields, social links, safe binary avatar uploads (SVG files rejected), completion tracking, and shareable privacy controls (`private`, `students_only`, `public`).
- Supports Light (default for first-time visitors), Dark, and System themes, accessibility toggles (reduced motion, high border contrast, compact text density), active session management, JSON personal data export, email updates, and two-step account deletion.

---

## How the Application Works

1. **Public Home vs. App Shell:** Visiting `/` renders the standalone landing page without the application sidebar. Signing in routes the student into the authenticated workspace (`AppLayout` + collapsible `Sidebar`), while saving theme state in `ThemeContext` and `user_settings`.
2. **Backend API Communication:** Next.js communicates with FastAPI (`/api/v1`) using `credentials: "include"` so JWT session cookies stay out of client-accessible `localStorage`.
3. **Code Execution Path:** When a student runs or submits code, FastAPI validates rate limits and language policy, checks Docker availability (`docker version`), writes code to a temporary validated mount, executes compilation/tests in an isolated container, redacts hidden inputs/outputs on errors, records the submission in PostgreSQL, and updates dashboard aggregates.
4. **AI Path:** Resume/ATS and Interview services call Ollama over HTTP (`/api/chat`); if Ollama is stopped or slow to cold-load, the service falls back to deterministic/offline providers rather than failing requests.

---

## Technology Stack

| Layer | Stack |
| :--- | :--- |
| **Frontend** | Next.js `14.2.35` (App Router), React `^18.3.1`, TypeScript `^5.5.4`, Tailwind CSS `^3.4.7`, `lucide-react` `^0.417.0`, ESLint `^8.57.1` |
| **Backend** | Python 3.12+ (developed on 3.14), FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2 (Async), Alembic (`001`–`012`) |
| **Database** | PostgreSQL 17 (`asyncpg` driver); `aiosqlite` for unit/API tests |
| **AI & NLP** | Ollama (`qwen3:4b`, `gemma3:4b`), `sentence-transformers` (`all-MiniLM-L6-v2`), `OfflineDatasetLLMProvider` |
| **Sandbox** | Docker Engine / Docker Desktop with custom non-root Python, Node, Java, and C++ images |
| **Parsing** | `pdfplumber`, `python-docx`, `python-multipart` |
| **Testing** | `pytest`, `pytest-asyncio`, `httpx`, Node test runner (`node --test`), TypeScript compiler, `next lint` |

---

## Project Architecture & Folder Structure

```text
.
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example                      # Environment variable template
│   ├── alembic.ini                       # Alembic configuration
│   ├── alembic/versions/                 # Database migrations 001 through 012
│   ├── app/
│   │   ├── main.py                       # FastAPI app, middleware, health check, 9 API routers
│   │   ├── core/                         # config.py, database.py, security.py, email.py
│   │   ├── db/models/                    # SQLAlchemy ORM models
│   │   └── modules/
│   │       ├── ats/                      # ATS scoring & target job matching
│   │       ├── auth/                     # Registration, login, JWT/session lifecycle, resets
│   │       ├── coding/                   # Question bank, execution policy, Docker runner
│   │       ├── dashboard/                # Metrics, trends, calendar & readiness aggregation
│   │       ├── interview/                # Mock sessions, Ollama evaluation, voice metrics
│   │       ├── profile/                  # Student profile, projects, avatar storage
│   │       ├── recommendations/          # Topic mastery, roadmaps, milestones
│   │       ├── resume/                   # PDF/DOCX extraction, quality & semantic analysis
│   │       └── settings/                 # Sessions, notifications, appearance, export, deletion
│   ├── benchmarks/resume_ats/            # Resume/ATS dataset validation & model comparison scripts
│   ├── datasets/bank/                    # 500 coding problems & 2,410 test cases
│   ├── sandbox/                          # Dockerfiles (python, node, java, cpp) & image-digests.json
│   ├── scripts/                          # Image build, APPS import, sanitization, DB check scripts
│   ├── seed_coding_questions.py          # Idempotent PostgreSQL problem & test-case seeder
│   ├── requirements.txt
│   └── tests/                            # 48 pytest modules
└── frontend/
    ├── .eslintrc.json
    ├── package.json
    ├── src/
    │   ├── app/                          # 18 Next.js App Router pages
    │   ├── components/
    │   │   ├── ats/
    │   │   ├── coding/
    │   │   ├── dashboard/
    │   │   ├── interview/
    │   │   ├── layout/                   # AppLayout, Sidebar, Header, AuthThemeSwitcher
    │   │   ├── profile/
    │   │   ├── recommendations/
    │   │   ├── resume/
    │   │   ├── settings/
    │   │   └── shared/
    │   ├── context/                      # AuthContext.tsx, ThemeContext.tsx
    │   ├── lib/                          # API client, origin alignment, helper utilities
    │   └── types/                        # Shared TypeScript interfaces
    └── tests/                            # 9 Node (.test.mjs) unit/UI test suites
```

---

## Prerequisites

- **Python** 3.12 or newer
- **Node.js** 20+ and **npm**
- **PostgreSQL** 17 (`interview_prep_db`; on Windows without the background service running, make sure both `PostgreSQL\17\bin` and `PostgreSQL\17\pgAdmin 4\runtime` are on `PATH` so `liblz4.dll` and `zlib1.dll` resolve)
- **Docker Desktop** or Docker Engine (required for coding execution when `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`)
- **Ollama** (optional; mock interview generation/scoring falls back to offline mode when Ollama is not running)
- **Git**

---

## Installation and Setup (Windows)

Clone the repository and install backend and frontend dependencies:

```powershell
git clone https://github.com/LahariJoshi/ai-student-interview-preparation-platform.git
cd "ai-student-interview-preparation-platform"

# 1. Backend virtual environment & dependencies
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Frontend dependencies
cd ..\frontend
npm install
```

On macOS/Linux, activate the virtual environment with `source venv/bin/activate`.

---

## Environment Configuration

Copy the backend template and configure local values in `backend/.env` (never commit `.env` or put real credentials in source control):

```powershell
cd backend
Copy-Item .env.example .env
```

Review `backend/.env` and update placeholders as needed:
- **Database:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SERVER=localhost`, `POSTGRES_PORT=5432`, `POSTGRES_DB=interview_prep_db`
- **Security:** `ENVIRONMENT=development`, `SECRET_KEY=<replace-with-random-secret-outside-dev>`, `FRONTEND_URL=http://localhost:3000`, `DEV_RECOVERY_KEY=<local-dev-recovery-key>`
- **SMTP (optional):** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`
- **Ollama:** `LLM_PROVIDER=auto`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen3:4b`
- **Docker & Coding Policy:** `CODING_EXECUTION_ENGINE=auto`, `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`, `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`

Optionally create `frontend/.env.local` if the backend runs on a custom host or port:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

---

## Database Setup and Migrations

1. Create an empty PostgreSQL 17 database named `interview_prep_db` matching the credentials in `backend/.env`.
2. Run Alembic migrations (`001` through `012`) and seed the 500 coding problems:

```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe seed_coding_questions.py
.\venv\Scripts\python.exe -m scripts.verify_db_counts
```

---

## Docker Sandbox Configuration

With Docker Desktop running, build the four sandbox images from the repository root:

```powershell
.\backend\scripts\build_sandbox_images.ps1
```

This creates:
- `interviewready/sandbox-python:1.0.0`
- `interviewready/sandbox-node:1.0.0`
- `interviewready/sandbox-java:1.0.0`
- `interviewready/sandbox-cpp:1.0.0`

Image SHA-256 digests are recorded in `backend/sandbox/image-digests.json`. Each run enforces `--pull=never`, `--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt no-new-privileges:true`, CPU (`0.5`), memory (`128 MB` / `256 MB` for Java), PID limits, and a 64 KB combined output cap.

---

## AI / Ollama Configuration

Install Ollama, ensure it is listening on `http://localhost:11434`, and pull the models used by InterviewReady AI:

```powershell
ollama pull qwen3:4b
# Optional alternate model used in Resume/ATS comparison & UI selector:
ollama pull gemma3:4b
```

If Ollama is stopped or times out while loading a model into memory, `OllamaLLMProvider` logs the fallback reason and routes generation/scoring to `OfflineDatasetLLMProvider`.

---

## Running the Application

Run the backend and frontend in separate terminals:

```powershell
# Terminal 1 (from repository root):
cd backend
.\venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 (from repository root):
cd frontend
npm run dev
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000/api/v1`

For a production Next.js server, run `npm run build` followed by `npm run start` inside `frontend/`.

---

## Running Tests

### Frontend Checks and Unit Tests

```powershell
cd frontend
npx tsc --noEmit
npm run lint
node --test tests/*.test.mjs
npm run build
```

### Backend Tests

```powershell
cd backend
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m pytest -q --tb=short
```

Notes on environment-dependent backend tests:
- `tests/test_coding_rate_limiting.py` (`test_postgres_cross_session_atomic_claim`) requires `TEST_POSTGRES_URL` pointing to a separate disposable PostgreSQL database (`postgresql+asyncpg://...`) migrated to `012` — do not point it at your primary `interview_prep_db`.
- Sandbox runner and multi-language tests require Docker Desktop running with the 4 sandbox images built.
- `tests/test_ollama_live_validation.py` requires Ollama running locally with `qwen3:4b`.
- `backend/benchmarks/resume_ats/validate_dataset.py` and `evaluate_models.py --split development` validate the Resume/ATS benchmark splits (note: `evaluate_models.py` writes a generated report under `backend/benchmarks/resume_ats/reports/`).

---

## API Documentation

When the FastAPI server is running:
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`
- **Health Check:** `http://localhost:8000/health`

Mounted routers under `/api/v1`: `/auth`, `/profile`, `/settings`, `/resume`, `/ats`, `/coding`, `/interviews`, `/dashboard`, and `/recommendations`.

---

## Security and Development Notes

- Keep `ENVIRONMENT` set to `production` or `staging` outside local development, set a strong unique `SECRET_KEY`, enable `COOKIE_SECURE=true` over HTTPS, and leave `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false` and `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`.
- On Windows, `backend/app/main.py` configures `WindowsProactorEventLoopPolicy` so Docker subprocess streams work reliably; async SQLAlchemy must use `postgresql+asyncpg://` (`psycopg` async does not support `ProactorEventLoop`).

---

## Current Limitations

- **Frontend Dependency Advisories:** The frontend pins `next@14.2.35` and `eslint-config-next@14.2.35`. `npm audit` reports unresolved critical/high advisories (`next`, `postcss`, `glob`) whose fix requires a breaking upgrade to Next.js 16.
- **Python CVE Scan Tooling:** Dependency consistency passes `pip check`, though `pip-audit` is not installed in the default environment setup.
- **Local Ollama Model-Swap Latency:** Switching sequentially between `gemma3:4b` (Resume/ATS) and `qwen3:4b` (Interview) on CPU-heavy hosts can hit request timeouts during model reload, triggering offline fallback instead of live LLM output.
- **Legacy Dark-Mode Styling Coverage:** While Home, Auth, Dashboard, Profile, Settings, Coding, Recommendations, and the Resume header support Dark mode, several inner cards in older Resume/ATS, Coding subviews, and Interview history pages still retain Light-only styling.
- **Practice Time Calculation & Coding Formatting:** Dashboard `practice_time_seconds` tracks completed mock interview durations rather than IDE keystroke time; markdown inline backticks in problem statements render literally inside `QuestionDetails`.
- **Single-Worker Rate Limiting & Unconfigured SMTP:** Rate limiters run in-memory per Uvicorn worker (multi-worker deployments would need Redis). When `SMTP_HOST` is blank, email-change/reset relies on development recovery tokens.
- **Windows Symlink Privilege Check:** `test_l2_os_symlink_mount_target_and_escape` skips on unprivileged Windows accounts lacking `SeCreateSymbolicLinkPrivilege` (NTFS junction escape protection runs and passes via `test_l2b_windows_ntfs_junction_mount_target_and_escape`).

---

## Future Improvements

- Upgrade Next.js and ESLint packages off `14.2.35` once breaking App Router/config changes are validated.
- Add Redis-backed rate limiting so multi-worker FastAPI deployments share quotas.
- Complete `dark:` styling parity across older Resume/ATS, Coding sub-cards, and Interview history components, and render markdown inline code spans in problem descriptions.
- Wire production SMTP credentials for password-reset and email-verification flows.

---

## Author, Dataset Attribution, and License

- **Author:** Krishna Lahari Joshi
- **Repository:** `https://github.com/LahariJoshi/ai-student-interview-preparation-platform`

### Coding Dataset Attribution (`codeparrot/apps`)
Half of the 500-question coding bank (`250` problems) was imported from [`codeparrot/apps`](https://huggingface.co/datasets/codeparrot/apps) (revision `21e74ddf8de1a21436da12e3e653065c5213e9d1`, MIT License; Hendrycks et al., *Measuring Coding Challenge Competence With APPS*, NeurIPS 2021). Original problem statements attribute their competitive-programming origins (`codeforces.com`, `atcoder.jp`) via `source_attribution`, and reference solutions were used only inside offline containers at import time.

```powershell
# Optional script used during dataset preparation:
.\backend\venv\Scripts\python.exe backend\scripts\import_hf_apps_dataset.py --target 250
```

> **MIT License Notice (`codeparrot/apps`):** Copyright (c) 2021 Dan Hendrycks, Steven Basart, Saurav Kadavath, Mantas Mazeika, Akul Arora, Ethan Guo, Collin Burns, Samir Puranik, Horace He, Dawn Song, Jacob Steinhardt, and the APPS dataset contributors. Provided under the MIT License without warranty.

### Repository License
No root `LICENSE` file is currently included in this repository; all original application source code remains reserved by the author unless a license is added later.
