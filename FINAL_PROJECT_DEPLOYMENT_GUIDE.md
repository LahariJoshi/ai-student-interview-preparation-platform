# Final Project Deployment Guide — InterviewReady AI

## 1. Production Architecture Checklist

| Component | Recommended Production Target | Notes |
|---|---|---|
| Frontend | Node.js server (`npm run build && npm run start`) behind HTTPS reverse proxy (Nginx / Caddy / Cloud LB) | Next.js 14 App Router (`18` compiled routes) |
| Backend API | `uvicorn app.main:app --workers 2` (or Gunicorn + UvicornWorker) behind HTTPS reverse proxy | Do not use `--reload` in production |
| Database | Managed PostgreSQL 17 with TLS enabled and automated snapshots | Run `alembic upgrade head` prior to app traffic |
| Code Sandbox | Linux/Docker host with Docker Engine + built `interviewready/sandbox-*:1.0.0` images | `CODING_EXECUTION_ENGINE=docker` mandatory outside development |
| Local AI *(optional)* | Ollama service (`qwen3:4b`, `gemma3:4b`) on private network | App remains operational via deterministic fallbacks if offline |

---

## 2. Production Environment Configuration (`backend/.env`)

Set all required production values securely via secret management or server environment variables (never commit `.env`):

```env
ENVIRONMENT=production
POSTGRES_USER=<db_user>
POSTGRES_PASSWORD=<strong_db_password>
POSTGRES_SERVER=<db_host>
POSTGRES_PORT=5432
POSTGRES_DB=interview_prep_db

SECRET_KEY=<cryptographically_random_64_char_secret>
FRONTEND_URL=https://your-domain.example.com
COOKIE_SECURE=true
COOKIE_SAMESITE=lax

CODING_EXECUTION_ENGINE=docker
ALLOW_HOST_CODE_EXECUTION_FALLBACK=false
EXPOSE_HIDDEN_TEST_CASE_STATUS=false

SMTP_HOST=<smtp_host>
SMTP_PORT=587
SMTP_USER=<smtp_user>
SMTP_PASSWORD=<smtp_password>
SMTP_FROM_EMAIL=noreply@your-domain.example.com
SMTP_TLS=true

LLM_PROVIDER=auto
OLLAMA_BASE_URL=http://127.0.0.1:11434
```

And in `frontend/.env.production`:
```env
NEXT_PUBLIC_API_URL=https://your-domain.example.com/api/v1
```
*(If frontend and backend sit on separate subdomains, set `COOKIE_SAMESITE=none` + `COOKIE_SECURE=true` + `COOKIE_DOMAIN` appropriately, and update CORS origins in `backend/app/main.py` via `FRONTEND_URL`.)*

---

## 3. Deployment Steps

1. **Provision Database & Run Migrations:**
   ```bash
   cd backend
   ./venv/bin/python -m alembic upgrade head
   ./venv/bin/python seed_coding_questions.py
   ```
2. **Build & Pin Docker Sandbox Images:**
   Build `interviewready/sandbox-python:1.0.0`, `sandbox-node:1.0.0`, `sandbox-java:1.0.0`, and `sandbox-cpp:1.0.0`, and ensure `backend/sandbox/image-digests.json` matches local image IDs/digests (non-development mode rejects unpinned or mismatched images).
3. **Build Frontend:**
   ```bash
   cd frontend
   npm ci
   npm run build
   ```
4. **Start Services Behind Reverse Proxy (HTTPS):**
   - Backend: `uvicorn app.main:app --host 127.0.0.1 --port 8000`
   - Frontend: `npm run start` (port `3000`)
   - Reverse proxy routes `/api/` and `/docs` to `:8000` and `/` to `:3000`.
5. **Post-Deploy Verification:**
   - Check `GET /` returns `200 {"status": "online"}`.
   - Confirm `GET /api/v1/auth/recovery-status` reports `"dev_recovery_available": false`.
   - Confirm `GET /api/v1/dashboard/overview` without auth returns `401 Unauthorized`.
   - Run a coding sample test via `/coding` to verify Docker sandbox execution.
