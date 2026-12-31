# Final Project Setup and Installation Guide — InterviewReady AI

**Repository Root:** `D:\Major project`  
**Stack:** Python 3.14 (`FastAPI`, `SQLAlchemy 2.x`, `Alembic`), Next.js 14 (`React 18`, `TypeScript`, `Tailwind CSS`), PostgreSQL 17, Docker Desktop, Optional Local Ollama (`qwen3:4b`, `gemma3:4b`).

---

## 1. Prerequisites

| Tool | Verified Version / Requirement | Purpose |
|---|---|---|
| Python | 3.12+ (verified on `3.14.6`) | FastAPI backend, Alembic migrations, pytest |
| Node.js & npm | Node `v23.1.0`, npm `10.9.0` (Node 18+ required) | Next.js 14 frontend & `node --test` |
| PostgreSQL | PostgreSQL 17 (`interview_prep_db`) | Primary relational database |
| Docker Desktop | Docker `29.8.0` (Linux containers / WSL2 on Windows) | Isolated 5-language coding sandbox |
| Ollama *(optional)* | Local server on `http://localhost:11434` (`qwen3:4b`, `gemma3:4b`) | Hybrid AI interview, resume/ATS, and learning insights |

---

## 2. Backend Setup

1. Create and activate a Python virtual environment inside `backend/`:
   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Create `backend/.env` from `backend/.env.example` (never commit `.env` to Git):
   ```powershell
   Copy-Item .env.example .env
   ```
3. Configure required keys in `backend/.env`:
   - `ENVIRONMENT=development`
   - `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SERVER=localhost`, `POSTGRES_PORT=5432`, `POSTGRES_DB=interview_prep_db`
   - `SECRET_KEY` (generate a strong random 32+ char string)
   - `FRONTEND_URL=http://localhost:3000`
   - `DEV_RECOVERY_KEY` (development-only password recovery key)
   - `LLM_PROVIDER=auto` (`auto`, `ollama`, or `offline`)
   - `CODING_EXECUTION_ENGINE=auto` (`auto`, `docker`, or `host` in dev) and `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false` (keep `false` for Docker isolation)

---

## 3. PostgreSQL 17 Database & Migrations

1. Ensure PostgreSQL 17 is running on `localhost:5432` and database `interview_prep_db` exists.
   *(Windows note: if launching `postgres.exe` manually from `C:\Program Files\PostgreSQL\17\bin`, ensure `C:\Program Files\PostgreSQL\17\pgAdmin 4\runtime` is on `PATH` so `liblz4.dll` and `zlib1.dll` resolve cleanly.)*
2. Apply all Alembic migrations (`001` through `012`):
   ```powershell
   cd backend
   .\venv\Scripts\python.exe -m alembic upgrade head
   .\venv\Scripts\python.exe -m alembic current
   ```
   Expected output: `012 (head)`.
3. Seed the 500 coding questions and 2,410 test cases (idempotent):
   ```powershell
   .\venv\Scripts\python.exe seed_coding_questions.py
   ```

---

## 4. Docker Sandbox Images Setup

The coding practice module enforces version-pinned local Docker images (`backend/sandbox/*/Dockerfile`) verified against `backend/sandbox/image-digests.json`:
- `interviewready/sandbox-python:1.0.0`
- `interviewready/sandbox-node:1.0.0`
- `interviewready/sandbox-java:1.0.0`
- `interviewready/sandbox-cpp:1.0.0`

Start Docker Desktop and build/verify all 4 sandbox images:
```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\build_sandbox_images.ps1
docker images --format "{{.Repository}}:{{.Tag}} {{.ID}}"
```

---

## 5. Optional Local LLM Setup (Ollama)

Install Ollama and pull the configured open-weight models:
```powershell
ollama pull qwen3:4b
ollama pull gemma3:4b
```
If Ollama is stopped or unavailable when `LLM_PROVIDER=auto`, all modules fall back deterministically to the built-in offline engines without crashing.

---

## 6. Frontend Setup

1. Install dependencies:
   ```powershell
   cd frontend
   npm install
   ```
2. Create `frontend/.env.local`:
   ```env
   NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
   ```
   *(Note: `frontend/src/lib/api.ts` automatically aligns `localhost` / `127.0.0.1` loopback hostnames with the browser origin so `SameSite=Lax` HTTP-only cookies attach reliably.)*

---

## 7. Running the Application Locally

Start Backend (`http://127.0.0.1:8000`):
```powershell
cd backend
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

Start Frontend Development Server (`http://localhost:3000`):
```powershell
cd frontend
npm run dev
```

Or run Frontend Production Build (`http://localhost:3000`):
```powershell
cd frontend
npm run build
npm run start
```
