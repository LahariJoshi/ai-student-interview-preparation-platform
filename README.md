# InterviewReady AI

**AI-Driven Interview Preparation Platform with Resume Analysis, Coding Assessment, Adaptive AI Interviews and Voice Analysis.**

![Next.js](https://img.shields.io/badge/Next.js-14.2.5-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.5-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%20Async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-SQLAlchemy%20%2B%20Alembic-4169E1?logo=postgresql&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM%20(Qwen3%204B)-111827)
![Docker](https://img.shields.io/badge/Docker-Sandboxed%20Execution-2496ED?logo=docker&logoColor=white)

> **Project Scope:** InterviewReady AI is a **student-facing** interview preparation and skill-readiness platform built as a major engineering project. It is **not** a recruiter-facing hiring, candidate-screening, or applicant-tracking system.

---

## Table of Contents

- [Introduction](#introduction)
- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Modules and Features](#key-modules-and-features)
  - [1. Resume Analysis and ATS Evaluation](#1-resume-analysis-and-ats-evaluation)
  - [2. Coding Assessment Module](#2-coding-assessment-module)
  - [3. AI Mock Interview Module](#3-ai-mock-interview-module)
  - [4. Voice Analysis Module](#4-voice-analysis-module)
  - [5. Dashboard and Analytics](#5-dashboard-and-analytics)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Current Development Status](#current-development-status)
- [Current Development Phase – Docker Sandbox](#current-development-phase--docker-sandbox)
- [Future Development Roadmap](#future-development-roadmap)
- [Installation and Local Setup](#installation-and-local-setup)
- [Project Directory Structure](#project-directory-structure)
- [Testing and Quality Assurance](#testing-and-quality-assurance)
- [Security Considerations](#security-considerations)
- [Project Status and Contribution](#project-status-and-contribution)
- [License](#license)

---

## Introduction

**InterviewReady AI** is an integrated, AI-assisted preparation platform designed to help college students and entry-level technical candidates systematically evaluate and improve their interview readiness across resumes, algorithmic coding, and mock technical/behavioral interviews.

During campus placements and internship drives, students often prepare using disconnected tools—static resume templates, isolated coding problem sheets, and unguided self-practice—without knowing how their resume aligns with a specific job description or how their technical and verbal explanations hold up under structured evaluation.

InterviewReady AI brings these preparation stages into one unified workflow:

1. **Resume Diagnostics & ATS Alignment:** Extracts text from student resumes (PDF/DOCX), scores structural quality deterministically, and compares resume content against target job descriptions using skill taxonomy matching and semantic sentence embeddings.
2. **Structured Coding Practice:** Provides a curated question bank of 222 Data Structures & Algorithms (DSA) problems across 22 topics with multi-language code execution, sample/hidden test-case evaluation, and topic-level weakness tracking.
3. **Adaptive AI Mock Interviews:** Generates technical, behavioral, HR, and resume/project-grounded interview questions via local open-weight LLMs (Ollama) with transparent rubric-based answer evaluation and an automatic offline fallback engine.
4. **Speech Delivery Feedback:** Captures voice answers in the browser, transcribes speech via the Web Speech API, and computes objective delivery metrics such as speaking pace (WPM) and filler-word frequency.
5. **Centralized Readiness Tracking:** Aggregates verified assessment records into a unified student dashboard and targeted learning recommendations view.

---

## Problem Statement

Students preparing for technical and software engineering interviews commonly face six interconnected challenges:

1. **Difficulty Identifying Resume Weaknesses:** Students often overlook missing sections (such as Projects, Summary, or Contact links), weak action verbs, or lack of quantifiable impact metrics.
2. **Unclear Job Description Alignment:** Students rarely know how well their existing skills and project descriptions match real role requirements or where keyword/semantic gaps exist.
3. **Unstructured Coding Practice:** Practicing random problems without topic-wise accuracy tracking or difficulty breakdowns makes it hard to identify weak DSA areas (e.g., Dynamic Programming, Graphs, or Trees).
4. **Inability to Measure Overall Readiness:** Without a unified record across resume quality, coding proficiency, and interview communication, students struggle to judge whether they are ready for target roles.
5. **Lack of Realistic Mock Interview Experience:** Live mock interviews with mentors or peers are difficult to schedule repeatedly across technical, behavioral (STAR), and project deep-dive rounds.
6. **Limited Personalized Feedback:** Generic checklists do not tell a student which specific resume gaps, algorithmic topics, or technical concepts to revise next.

**How InterviewReady AI Addresses These Problems:**
InterviewReady AI pairs deterministic scoring engines, sentence-embedding similarity, multi-language test-case execution, and local LLM-driven mock interviews with an offline heuristic fallback so students receive structured, repeatable, and actionable feedback across every stage of preparation.

---

## Project Objectives

- Provide deterministic resume parsing, structural quality scoring, and evidence-based gap identification tailored for students.
- Estimate resume-to-job-description alignment through multi-factor ATS compatibility scoring (formatting, skill keyword matching, semantic similarity, and action/impact signals).
- Deliver a structured DSA coding assessment environment supporting multiple programming languages, automated test-case verification, and topic/difficulty analytics.
- Conduct adaptive AI mock interviews (Technical, Behavioral, HR, and Mixed) personalized to the student's target role, experience level, custom skills, and uploaded resume projects.
- Support browser-based voice recording and speech delivery analysis (speaking rate in WPM and filler-word detection) during mock interviews.
- Generate transparent, rubric-based answer evaluations with strengths, weaknesses, concepts to revise, and evaluation-source indicators.
- Track longitudinal student progress through a centralized analytics dashboard and weak-area recommendations page.
- Harden untrusted student code execution using isolated, non-root, network-disabled Docker sandboxes.

---

## Key Modules and Features

### 1. Resume Analysis and ATS Evaluation

Implemented across `backend/app/modules/resume/` and `backend/app/modules/ats/`, with frontend views at `/resume` and `/ats`:

- **Resume Upload & Validation:** Supports `.pdf` and `.docx` uploads up to **5 MB** per file and **5 resumes** per user. Validates filename safety, file extensions, and binary magic bytes (`%PDF` for PDF, `PK\x03\x04` for DOCX).
- **Text Extraction:** Extracts and normalizes text using `pdfplumber` (PDF) and `python-docx` (DOCX paragraphs and tables), rejecting empty or image-only files with clear error feedback.
- **Deterministic Resume Quality Analysis (M3 + M4):** Runs without LLMs or external APIs (`analyze_resume`), producing:
  - **Section Detection & Extraction:** Identifies Contact, Summary/Objective, Education, Skills, Projects, Experience, Internships, Certifications, Achievements, Publications, and Extracurricular sections.
  - **Contact Detection:** Checks for email, phone number, LinkedIn URL, and GitHub URL.
  - **Categorized Skill Detection:** Identifies skills across 8 categories (Programming Languages, Web Technologies, AI/ML, Databases, Cloud/DevOps, Tools/Platforms, Core CS, and Soft Skills).
  - **M4 Advanced Quality Score (0–100):** Evaluates Resume Length & Content Density (10 pts), Action Verbs (10 pts), Quantifiable Metrics (10 pts), Project Quality (15 pts), Skills Breadth (10 pts), Skill Category Diversity (10 pts), Summary Quality (10 pts), Section Completeness (15 pts; student-focused, does not penalize missing work experience), and Contact Information (10 pts).
  - **Evidence-Based Gaps:** Generates structured improvement messages tied directly to missing sections, contact fields, word count, or skill breadth.
- **Job Description Matching & ATS Scoring:**
  - Students can create, list, and delete target Job Descriptions (`/api/v1/ats/job-descriptions`) and inspect extracted JD skills.
  - Computes a weighted **ATS Compatibility Score (0–100)** (`calculate_ats_score`):
    - **Formatting (25%)**: length, core sections, contact details, bullet/line structure, special characters, whitespace, and section ordering.
    - **Keyword Match (35%)**: normalized skill comparison against the JD using `SKILL_ALIASES` (e.g., `reactjs` -> `react`, `postgres` -> `postgresql`, `ml` -> `machine learning`) to report `matched_skills` and `missing_skills`.
    - **Semantic Similarity (25%)**: cosine similarity between resume and JD text using `sentence-transformers/all-MiniLM-L6-v2` with a thread-safe 512-entry LRU embedding cache.
    - **Action & Impact (15%)**: average of action-verb and quantifiable-metrics scores scaled to 100.
  - Stores ATS scan history (`/ats/history`) and latest scan (`/ats/latest`).

> **Disclaimer:** ATS compatibility scores and gap reports are educational preparation estimates. InterviewReady AI does **not** guarantee actual employer ATS selection, shortlisting, or recruitment outcomes.

---

### 2. Coding Assessment Module

Implemented across `backend/app/modules/coding/`, `backend/datasets/bank/`, and `frontend/src/app/coding/`:

- **Curated Coding Question Bank:** Seeded via `backend/seed_coding_questions.py` from `backend/datasets/bank/` containing **222 questions** across **22 topics** (`Easy`: 72, `Medium`: 114, `Hard`: 36) and **683 test cases** (sample + hidden).
- **Filtering, Search & Discovery:** Supports pagination, keyword search, topic/difficulty filtering, solve-status filtering (`all`, `solved`, `unsolved`), random problem selection, and admin-protected CRUD endpoints (`require_admin`) for questions and test cases.
- **Supported Programming Languages:**
  - **Active Execution Languages:** **Python**, **JavaScript (Node.js)**, **TypeScript** (Node.js `--experimental-transform-types`), **Java (OpenJDK 17)**, and **C++ (GCC 12)**.
  - **Explicitly Rejected Language:** `rust` is present in schema validation (`ALLOWED_LANGUAGES`) so API requests are validated cleanly, and `execution_policy.py` rejects it with HTTP `400` prior to execution.
- **Two Execution Modes:**
  - **Interactive Run (`/api/v1/coding/run` and `/questions/{id}/run`):** Runs student code against **sample test cases only** without persisting a submission or result in the database.
  - **Full Submission & Evaluation (`/api/v1/coding/submissions` & `/evaluate`):** Persists the submission (`pending` -> `running` -> `completed` / `failed`), compiles once per evaluation (Java/C++), runs all sample and hidden test cases, computes the normalized score (`passed_tests / total_tests * 100`), and stores verdicts (`Accepted`, `Wrong Answer`, `Compilation Error`, `Runtime Error`, `Time Limit Exceeded`, `Output Limit Exceeded`).
- **Execution Engine Architecture (Host Fallback vs. Docker Sandbox):**
  - **Legacy / Dev-Only Host Execution (`HostSubprocessRunner`):** Executes code using local host runtimes (`python`, `node`, `javac`/`java`, `g++`) with scrubbed environment variables, process-tree termination (`taskkill` on Windows, `killpg` on POSIX), and static AST/regex pre-checks. Strictly **forbidden outside `ENVIRONMENT=development`** and **disabled by default** (`ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`).
  - **New Docker Sandbox (`DockerSandboxRunner`, Phase 6.2 – In Progress):** Executes compile and runtime stages inside isolated, non-root, read-only, network-disabled containers using version-pinned local images. When Docker is unavailable and fallback is disabled, execution **fails closed** with HTTP `503`.
- **Coding Performance Tracking:** Tracks normalized per-submission scores, overall coding progress (`/coding/progress`), topic-wise proficiency (`Not Started`, `Needs Practice`, `Developing`, `Proficient`, `Mastered`), difficulty breakdown, weak topics (`< 70%` threshold), submission history, and a recommendation-context endpoint (`/coding/performance/recommendation-context`) surfaced on `/recommendations`.

---

### 3. AI Mock Interview Module

Implemented across `backend/app/modules/interview/` and `frontend/src/app/interview/`:

- **Session Configuration:** Students configure interview type (`technical`, `behavioral`, `hr`, `mixed`), target role, experience level (`Beginner`, `Intermediate`, `Advanced`), duration (`10`, `15`, or `30` minutes generating `3` to `10` questions), optional custom focus skills, and an optional uploaded resume.
- **Resume-Grounded & Project-Based Questions:** When a resume is linked, `extract_candidate_resume_context` extracts verified skills, project titles/descriptions, work/internship experience, education, and summary. `question_service.py` injects project-specific architecture/trade-off questions and skill-targeted questions for `technical` and `mixed` interviews.
- **Ollama LLM Integration (`OllamaLLMProvider`):**
  - Calls local Ollama `/api/chat` with `format: "json"` (default model `qwen3:4b`, configurable via `OLLAMA_MODEL`), temperature controls, token limits (`OLLAMA_GEN_NUM_PREDICT=1024`, `OLLAMA_EVAL_NUM_PREDICT=512`), and Pydantic validation (`OllamaQuestionItem`, `OllamaEvaluationResult`).
  - Sanitizes untrusted resume snippets and student answers inside `<candidate_context>` and `<student_answer>` boundary tags (`sanitize_untrusted_input`) to mitigate prompt injection.
- **Automatic Offline Fallback (`OfflineDatasetLLMProvider`):**
  - If Ollama is unreachable, times out, or returns malformed JSON, the system transparently falls back without crashing to a curated interview dataset (`backend/datasets/interview_questions.py`) and a grounded offline evaluator.
  - The offline evaluator supports empty/evasive answer detection, synonym-tolerant key-point matching, uncertainty-clause filtering, Sentence-Transformer semantic similarity (with Jaccard token fallback), factual contradiction detection (e.g., Array vs. Linked List, Stack vs. Queue, Process vs. Thread, TCP vs. UDP, SQL vs. NoSQL), and STAR signal detection for behavioral/HR responses.
- **Evaluation-Source Transparency:** Every answer persists an `evaluation_source` (`ollama` or `offline_fallback`), and session results compute a session-level source (`ollama`, `offline_fallback`, or `hybrid`), displayed as badges and explanatory banners in `/interview/[sessionId]/results`.
- **Multi-Criteria Scoring & Results:** Evaluates each answer on Relevance, Technical Accuracy (`null` for behavioral/HR tracks), Completeness, and Clarity (0–100), plus detailed feedback, improvement tips, concepts to revise, reference answers, and aggregated strengths, weaknesses, and next-step recommendations.

---

### 4. Voice Analysis Module

Implemented across `frontend/src/components/interview/VoiceRecorder.tsx`, `backend/app/modules/interview/services/voice_service.py`, and `POST /api/v1/interviews/sessions/{session_id}/audio-upload`:

- **What Is Currently Implemented:**
  - **Browser Audio Capture & Playback:** Uses the browser `MediaRecorder` API (`audio/webm;codecs=opus`, `audio/webm`, or `audio/mp4`) with recording timer, live playback preview (`<audio>`), re-record reset, and audio upload validation (default max `15 MB` stored under `uploads/interview_audio`).
  - **Browser-Based Speech Recognition:** Uses the browser **Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition`) for live English (`en-US`) transcription while recording. Displays an informational notice with typed-response fallback when the browser does not support Web Speech API (e.g., browsers other than Chrome/Edge).
  - **Speaking Rate (WPM) & Pacing Verdict:** `analyze_speech_delivery` calculates `words_count`, `speaking_rate_wpm` from transcript length and `duration_seconds`, and classifies pacing (`< 90 WPM`: Slow/Deliberate, `90–180 WPM`: Optimal pacing, `> 180 WPM`: Fast pace).
  - **Filler-Word Detection:** Counts occurrences of 10 common filler phrases (`um`, `uh`, `like`, `you know`, `basically`, `actually`, `literally`, `sort of`, `kind of`, `i mean`) and displays WPM, filler count, and pacing feedback in the interview results report.
- **Current Limitations & Planned Improvements:**
  - **No Server-Side Speech-to-Text (ASR):** Uploaded audio files are saved to disk, but transcription relies exclusively on the browser Web Speech API (`transcription_text` passed from frontend). If Web Speech is unsupported or silent, the backend falls back to `"Voice answer recorded."`.
  - **No Acoustic/Signal Analysis Yet:** Pitch, tone/confidence estimation, volume stability, and true audio-waveform pause counting are **not** currently implemented (a `pause_count` field is referenced in a model comment only). Server-side ASR and richer acoustic metrics are planned for future iterations.

---

### 5. Dashboard and Analytics

Implemented in `backend/app/modules/dashboard/` (`GET /api/v1/dashboard/overview`) and `frontend/src/app/dashboard/`:

- **Summary Metric Cards (`MetricCards.tsx`):**
  - **ATS Resume Score:** Latest completed `ATSAnalysis.ats_score` (or latest `ResumeAnalysis.quality_score` if no ATS scan exists yet), or `N/A`.
  - **Coding Solved:** Distinct accepted problems out of total bank questions, plus coding accuracy (`solved / attempted * 100`).
  - **Mock Interviews:** Count of completed interview sessions and average `overall_score`.
  - **Overall Readiness Score (0–100, displayed as `/10` on card and `%` in donut):** Weighted score computed strictly from verified DB records (`ATS * 0.30 + Coding Solve Rate * 0.35 + Interview Average * 0.35`) with zero arbitrary baseline.
- **Preparation Progress Chart (`PreparationProgressChart.tsx`):** 8-week (56-day) rolling comparison bar chart of coding submission averages vs. completed mock interview averages (scaled 0–50) with automatic peak-period highlighting.
- **Skill Development & Activity Calendar (`SkillDevelopmentChart.tsx`):** Last 4 weeks of coding proficiency vs. interview fluency trendlines (0–100) paired with a current-UTC-month activity calendar marking coding practice days, mock interview days, or combined activity days.
- **Assessment History Table:** Unified, chronological top-10 history across ATS Analysis, Coding Assessment, and Mock Interview records with client-side category filtering (`All Records`, `ATS`, `Coding`, `Interview`) and deep links to result views.
- **Implementation Note:** In `ReadinessSidePanel.tsx`, the first three breakdown rows (`Resume ATS Match`, `DSA Problem Solving`, `Mock Interview Delivery`) reflect live backend metrics, while the fourth row (`Behavioral & Soft Skills`) currently displays a static `80%` placeholder in the UI.

---

## Technology Stack

Every technology listed below was verified in `frontend/package.json`, `backend/requirements.txt`, `backend/app/`, `backend/sandbox/`, or the local runtime environment:

### Frontend

| Technology | Version / Details | Purpose |
| :--- | :--- | :--- |
| **Next.js** | `14.2.5` (App Router) | React full-stack web framework and routing |
| **React** | `^18.3.1` | Component UI library and state management |
| **TypeScript** | `^5.5.4` | Static typing across pages, components, and API types |
| **Tailwind CSS** | `^3.4.7` (with PostCSS & Autoprefixer) | Utility-first styling and custom theme tokens |
| **lucide-react** | `^0.417.0` | Iconography across dashboard, editor, and interview UI |
| **Browser Web APIs** | `MediaRecorder`, `SpeechRecognition` | Client-side voice recording and live speech transcription |

### Backend

| Technology | Version / Details | Purpose |
| :--- | :--- | :--- |
| **Python** | `3.12+` (venv verified with Python 3.14 / FastAPI) | Core backend runtime |
| **FastAPI** | `>=0.110.0` (`0.162.0` in venv) | Async REST API framework (`/api/v1`) with lifespan hooks |
| **Uvicorn** | `>=0.28.0` (`uvicorn[standard]`) | ASGI server |
| **Pydantic & pydantic-settings** | `>=2.6.4` / `>=2.2.1` | Request/response validation and typed environment config |
| **SQLAlchemy (Async)** | `>=2.0.28` (`2.1.8` in venv) | Async ORM with `asyncpg` (PostgreSQL) & `aiosqlite` (tests) |
| **Alembic** | `>=1.13.1` (`1.20.1` in venv) | Schema migrations (`001` through `008`) |
| **PyJWT & bcrypt / passlib** | `>=2.8.0` / `>=1.7.4` | HS256 JWT HTTP-only cookie auth and bcrypt password hashing |
| **pdfplumber & python-docx** | `>=0.11.0` / `>=1.1.0` | PDF and DOCX resume text extraction |
| **httpx** | `>=0.27.0` | Async HTTP client for Ollama REST API and API testing |

### Database

| Technology | Details | Purpose |
| :--- | :--- | :--- |
| **PostgreSQL** | Primary DB (`asyncpg` driver) | Stores users, profiles, resumes, analyses, JDs, coding bank/submissions/results, interview sessions/Q&As, and reset tokens |
| **SQLite (`aiosqlite`)** | In-memory test DB (`conftest.py`) | Isolated async database fixture for automated pytest runs |

### AI and Machine Learning

| Technology | Details | Purpose |
| :--- | :--- | :--- |
| **Ollama** | Local runtime (`http://localhost:11434/api/chat`) | Serves local open-weight LLMs for question synthesis and answer evaluation |
| **Qwen3 4B (`qwen3:4b`)** | Default `OLLAMA_MODEL` in `config.py` & `.env.example` | Primary configured LLM for interview question generation and answer grading |
| **Gemma3 4B (`gemma3:4b`)** | Available locally in Ollama | Alternate local open-weight model selectable via `OLLAMA_MODEL` |
| **EmbeddingGemma (`embeddinggemma-2:latest`)** | Available locally in Ollama | Local embedding model present in Ollama environment (not yet wired into Python code) |
| **Sentence Transformers** | `>=2.2.0` (`all-MiniLM-L6-v2`) | Computes ATS resume-JD semantic similarity and offline interview semantic evaluation |
| **PyTorch** | `2.15.0` installed via `sentence-transformers` | Tensor backend for `all-MiniLM-L6-v2` embeddings and cosine similarity |
| **Offline Heuristic & Semantic Fallback** | `OfflineDatasetLLMProvider` | Grounded dataset + semantic/rubric/contradiction engine when Ollama is unavailable |

### Code Execution and Security

| Technology | Details | Purpose |
| :--- | :--- | :--- |
| **Docker** | CLI subprocess integration (`docker run`, `inspect`, `rm`) | Hardened container isolation for untrusted coding submissions (Phase 6.2) |
| **Pinned Base Images** | `python:3.12.9-slim-bookworm`, `node:22.14.0-alpine`, `eclipse-temurin:17.0.14_7-jdk-alpine`, `debian:bookworm-slim` (`g++=4:12.2.0-3`) | Immutable `@sha256` digest-pinned, non-root (`10001:10001`) sandbox images |
| **Linux Container Hardening Flags** | `--network none`, `--read-only`, `--cap-drop=ALL`, `no-new-privileges`, `--tmpfs`, `--pids-limit`, `--memory`, `--cpus`, `--ulimit` | Network isolation, read-only rootfs, CPU/memory/PID/output/timeout enforcement |
| **Container Lifecycle Manager** | `ContainerCleanupCoordinator` & `run_streaming_subprocess` | Thread-safe idempotent `docker rm -f`, 64 KB streaming byte cap, OOM check |

### Development and Testing

| Technology | Details | Purpose |
| :--- | :--- | :--- |
| **Git & GitHub** | Feature-branch workflow | Version control and collaboration |
| **npm** | Node.js package manager | Frontend dependency management and scripts (`dev`, `build`, `lint`) |
| **pytest & pytest-asyncio** | `8.4.2` / `0.26.0` | Backend unit, API, DB, sandbox, and integration test suite |
| **TypeScript Compiler (`tsc`)** | `tsc --noEmit` | Frontend static type checking |
| **Next.js Production Build** | `next build` | Production bundle verification script in `frontend/package.json` |

---

## System Architecture

InterviewReady AI follows a modular client–server architecture separating the student UI, FastAPI business modules, relational persistence, local AI inference/embedding engines, and isolated code execution:

```text
Student Browser ──► Next.js 14 Frontend ──► FastAPI Backend (/api/v1)
                       (TypeScript +           ├── Auth & Profile (JWT Cookies + Bcrypt)
                        Tailwind CSS)          ├── Resume & ATS Services (pdfplumber, docx, MiniLM-L6-v2)
                                               ├── AI Interview & Voice (Ollama Qwen3 4B / Offline Fallback)
                                               ├── Coding Assessment (Execution Policy + Docker Sandbox)
                                               └── Dashboard Analytics ──► PostgreSQL (SQLAlchemy Async)
```

### Layer Responsibilities

1. **Student Interface & Next.js Frontend (`frontend/src/`):**
   - Renders landing, authentication/password recovery, resume upload & analysis, ATS matcher, coding IDE (`CodeEditor.tsx`), mock interview studio (`VoiceRecorder.tsx`), results breakdowns, recommendations, and performance dashboard.
   - Uses `credentials: "include"` in `apiFetch` to transmit HTTP-only JWT cookies seamlessly.
2. **FastAPI Backend API (`backend/app/`):**
   - Exposes REST routers under `/api/v1` (`auth`, `profile`, `resume`, `ats`, `coding`, `interviews`, `dashboard`) with CORS configured for `FRONTEND_URL`.
   - Enforces authentication (`get_current_user`), role checks (`require_admin`), Pydantic payload validation, and startup model pre-warming via FastAPI `lifespan`.
3. **PostgreSQL & SQLAlchemy Async (`backend/app/db/`, `backend/alembic/`):**
   - Persists relational entities across 14 models and 8 Alembic migrations with cascade cleanup and strict per-user ownership checks.
4. **AI & NLP Services:**
   - **ATS & Semantic Engine:** Runs `sentence-transformers/all-MiniLM-L6-v2` (PyTorch) in worker threads (`asyncio.to_thread`) with LRU caching.
   - **Mock Interview Engine:** Queries local Ollama (`qwen3:4b`) over HTTP with prompt-injection boundary sanitization and automatic fallback to `OfflineDatasetLLMProvider`.
5. **Coding Execution Sandbox (`backend/sandbox/`, `sandbox_runner.py`):**
   - Resolves execution policy (`execution_policy.py`), validates local image digests (`image-digests.json`), compiles Java/C++ once per evaluation, executes test cases inside ephemeral non-root Docker containers (or dev-only opt-in host runner), and redacts hidden test-case I/O.

### Architecture Diagram

```mermaid
flowchart TB
    Student["Student Browser (UI + MediaRecorder + Web Speech API)"]
    FE["Next.js 14 Frontend (React, TypeScript, Tailwind CSS)"]
    API["FastAPI Backend (/api/v1)"]
    Auth["Auth & Security (JWT HTTP-Only Cookies, Bcrypt, SMTP/Dev Reset)"]
    DB[("PostgreSQL (SQLAlchemy Async + Alembic)")]
    ResumeATS["Resume & ATS Services (pdfplumber, python-docx, MiniLM-L6-v2 / PyTorch)"]
    Interview["AI Interview & Voice Services (Prompts, Context, WPM & Fillers)"]
    Ollama["Local Ollama Runtime (qwen3:4b default / gemma3:4b)"]
    Offline["Offline Dataset & Semantic Fallback Evaluator"]
    Dash["Dashboard & Performance Analytics"]
    Coding["Coding Assessment & Execution Policy"]
    Sandbox["Docker Execution Sandbox (Phase 6.2 - In Progress: Non-Root, Read-Only, No-Net)"]

    Student --> FE
    FE -->|"REST + HTTP-Only Cookies"| API
    API --> Auth
    Auth --> DB
    API --> ResumeATS
    ResumeATS --> DB
    API --> Interview
    Interview -->|"Primary LLM"| Ollama
    Interview -->|"Automatic Fallback"| Offline
    Interview --> DB
    API --> Dash
    Dash --> DB
    API --> Coding
    Coding --> DB
    Coding -->|"compile & execute"| Sandbox
```

---

## Current Development Status

| Module / Component | Current Status | Description |
| :--- | :--- | :--- |
| **Authentication** | **Completed** | JWT HTTP-only cookie auth, bcrypt hashing, registration/login/logout, profile auto-creation, password change, SMTP token reset (rate-limited), and dev-only recovery endpoint (`require_admin` RBAC implemented). |
| **Resume Analysis** | **Completed** | PDF/DOCX upload with magic-byte & size checks, text extraction, M3 structural + M4 9-factor quality scoring (0–100), categorized skill detection, and evidence-based gap generation. |
| **ATS Scoring** | **Completed** | Job description CRUD, JD skill extraction, weighted ATS scoring (Formatting 25%, Keyword 35%, Semantic 25%, Impact 15%), matched/missing skills, and scan history. |
| **Coding Assessment** | **Completed** | 222-question / 683-test-case DSA bank, multi-language support (Python, JS, TS, Java, C++), sample run & full submission evaluation, topic/difficulty analytics, and weak-topic detection. |
| **AI Mock Interviews** | **Completed** | Role/level/type session setup, resume/project-grounded question generation, multi-criteria answer scoring, evaluation-source transparency, and session history. |
| **Ollama Integration** | **Completed** | Native `/api/chat` JSON integration (`qwen3:4b` default), Pydantic schema validation, prompt-injection sanitization, latency logging, and graceful fallback to `OfflineDatasetLLMProvider`. |
| **Voice Analysis** | **Partially Implemented** | Browser `MediaRecorder` capture, Web Speech API live transcription, audio storage, WPM pacing verdict, and 10-phrase filler detection work; server-side ASR and acoustic/pause signal analysis are not yet implemented. |
| **Dashboard Analytics** | **Completed** | Live `/dashboard/overview` metrics, readiness score, 8-week progress chart, 4-week skill curves, UTC activity calendar, and unified history table (`ReadinessSidePanel` retains one static `80%` placeholder row for Behavioral & Soft Skills). |
| **Docker Sandbox** | **In Progress** | Phase 6.2 policy, 4 digest-pinned non-root Dockerfiles, `image-digests.json`, `DockerSandboxRunner`, and `evaluation_service.py` integration are committed; hidden-test redaction refinements are staged; live-Docker E2E validation is pending. |
| **Security Hardening** | **In Progress** | Fail-closed Docker enforcement, non-root/no-net container flags, streaming output caps, traceback scrubbing, and staged hidden-test I/O/error sanitization are implemented; coding endpoint rate limiting is configured in `config.py` but not yet enforced in `coding/router.py`. |
| **Integration Testing** | **In Progress** | 301 backend tests pass against in-memory SQLite and `tsc --noEmit` passes; 41 coding execution tests currently fail closed with HTTP `503` when Docker Desktop is stopped, and full live-Docker + PostgreSQL + Ollama system E2E validation remains pending. |

---

## Current Development Phase – Docker Sandbox

**Phase 6.2** replaces host-level subprocess execution with an isolated, defense-in-depth Docker execution sandbox for untrusted student code.

### Verified Implemented Steps (Committed on `feature/ollama-interview-integration`)

- **Step 1 – Execution Policy & Resource Configuration (`b8f4f54`):**
  - Added `execution_policy.py` and typed configuration validators in `config.py` / `.env.example`.
  - Enforces **fail-closed** behavior outside development (`ENVIRONMENT` != dev/local/test requires Docker; `ALLOW_HOST_CODE_EXECUTION_FALLBACK` defaults to `false`).
  - Rejects unpinned `:latest` Docker tags and unsupported languages (e.g., `rust`) prior to runner invocation.
- **Step 2 – Hardened, Digest-Pinned Docker Images (`c50085d`):**
  - Created 4 minimal Dockerfiles under `backend/sandbox/` (`python`, `node` for JS/TS, `java`, `cpp`) using immutable `@sha256` base image digests and explicit non-root user `10001:10001`.
  - Stripped `npm`, `npx`, `corepack`, and `yarn` from the Node image and pinned `g++=4:12.2.0-3` in the C++ image.
  - Added `backend/scripts/build_sandbox_images.ps1` and generated `backend/sandbox/image-digests.json` recording exact `image_id` and `repo_digests`.
- **Step 3.1 – Hardened `DockerSandboxRunner` Primitives (`95d03e4`):**
  - Enforces `--pull=never`, `--network none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,nodev,...`, `--user 10001:10001`, `--cap-drop=ALL`, `--security-opt no-new-privileges:true`, `--memory` / `--memory-swap` (`128m` default, `256m` Java/compile), `--cpus 0.5`, `--pids-limit` (`32` default, `128` Java), and `--ulimit` file-size/descriptor caps.
  - Separates read-only `/src:ro` and writable `/build:rw` mounts during compilation and mounts `/workspace:ro` during execution, validating that mounts stay strictly inside an evaluation-owned temp directory.
  - Implements concurrent streaming stdout/stderr byte capping (`64 KB` default), `State.OOMKilled` inspection on exit code `137`, and idempotent `ContainerCleanupCoordinator` (`docker rm -f`) on completion, timeout, overflow, or failure.
- **Step 3.2 – Evaluation Service Integration (`75f78f6`):**
  - Integrated `get_code_runner()` into `backend/app/modules/coding/services/evaluation_service.py` across all 5 active languages (**Python, JavaScript, TypeScript, Java, C++**) with preflight validation, single-compile session reuse, and guaranteed temp-directory cleanup.

### Ongoing & Pending Phase 6.2 Work

- **Hidden Test-Case Protection & Error Sanitization (Staged in Working Tree, Uncommitted):**
  - Allowlist fail-closed serialization (`sanitize_test_case_results`, `sanitize_top_level_error_message` in `submission_service.py`), `EXPOSE_HIDDEN_TEST_CASE_STATUS=false` enforcement, frontend redaction updates in `SubmissionResult.tsx` / `types/coding.ts`, and expanded unit/integration tests are currently staged locally awaiting commit and review.
- **Coding API Rate Limiting (Pending Implementation):**
  - Environment settings (`CODING_RATE_LIMIT_ENABLED`, `CODING_RATE_LIMIT_WINDOW_SECONDS`, `CODING_SUBMISSION_RATE_LIMIT_MAX`, `CODING_RUN_RATE_LIMIT_MAX`) exist in `config.py` and `.env.example`, but middleware/dependency enforcement is not yet wired into `backend/app/modules/coding/router.py`.
- **Live-Docker End-to-End Verification (Pending):**
  - Static manifest, policy, and mock-based `DockerSandboxRunner` unit tests are implemented; full live-container E2E execution (`@pytest.mark.live_docker` and full coding suite against a running Docker daemon) remains to be verified and signed off.

---

## Future Development Roadmap

The following roadmap outlines the remaining work required before the project is finalized for production-ready deployment:

1. **Complete Docker Sandbox Security Hardening** *(In Progress)* — Finalize and commit hidden-test protection, error-message sanitization, and container runtime verification.
2. **Complete Coding API Integration and Rate Limiting** *(Pending)* — Enforce `CODING_SUBMISSION_RATE_LIMIT_MAX` and `CODING_RUN_RATE_LIMIT_MAX` in `coding/router.py`.
3. **Validate Hidden-Test Protection and Execution Isolation** *(In Progress)* — Verify via automated security tests that hidden test I/O, hidden stderr, and host filesystem paths never leak in API responses.
4. **Perform End-to-End Coding Execution Testing** *(Pending)* — Run the complete coding E2E and multi-language suite (`Python`, `JS`, `TS`, `Java`, `C++`) against live Docker Desktop / Linux containers.
5. **Individually Test Every Major Module** *(In Progress)* — Re-verify Auth, Profile, Resume, ATS, Coding, Interview, Voice, and Dashboard modules independently against PostgreSQL.
6. **Verify Frontend–Backend Integration** *(Pending)* — Validate all UI flows end-to-end across Next.js pages and FastAPI endpoints, including replacing remaining static UI placeholders (such as `Behavioral & Soft Skills` in `ReadinessSidePanel.tsx` and notification persistence in `/settings`).
7. **Improve AI Interview Evaluation Accuracy** *(Planned)* — Refine Ollama prompt rubrics, benchmark `qwen3:4b` vs. `gemma3:4b`, and expand offline semantic/contradiction coverage.
8. **Improve Voice Analysis Capabilities** *(Planned)* — Add server-side speech transcription (ASR) fallback for non-Web-Speech browsers and true acoustic metrics (pause detection, pitch/clarity cues).
9. **Improve AI Response Latency and Reliability** *(Planned)* — Optimize Ollama context sizing, streaming/progress UX, and timeout handling for lower-resource hardware.
10. **Complete System-Wide Integration Testing** *(Pending)* — Execute full cross-module workflows from resume upload -> ATS scan -> coding assessment -> AI mock interview -> dashboard update.
11. **Perform Final Security and Performance Testing** *(Pending)* — Audit production `.env` policies, CORS/cookie flags, rate limits, and concurrent load behavior.
12. **Prepare Final Deployment-Ready Version and Project Documentation** *(Pending)* — Finalize production configuration, deployment guide, and academic project report artifacts.

---

## Installation and Local Setup

### Prerequisites

- **Python** 3.11+ (3.12 recommended)
- **Node.js** 20+ (Node 22 LTS recommended) & **npm**
- **PostgreSQL** 14+
- **Ollama** (for local LLM interview generation & evaluation)
- **Docker Desktop / Docker Engine** (required for sandboxed code execution)
- **Git**

### 1. Clone the Repository

```bash
git clone https://github.com/LahariJoshi/ai-student-interview-preparation-platform.git
cd ai-student-interview-preparation-platform
git checkout feature/ollama-interview-integration
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv

# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure PostgreSQL & Environment Variables

Create a PostgreSQL database (default expected name: `interview_prep_db`), then copy the example environment file:

```bash
# Inside backend/
cp .env.example .env
```

Update `backend/.env` with your local PostgreSQL credentials and a secure `SECRET_KEY` (never commit `.env` to version control). Key variables defined in `backend/.env.example` include:

- **Database:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SERVER`, `POSTGRES_PORT`, `POSTGRES_DB` (or `DATABASE_URL`)
- **Security & Auth:** `ENVIRONMENT=development`, `SECRET_KEY`, `FRONTEND_URL=http://localhost:3000`, `DEV_RECOVERY_KEY` (development-only recovery), optional `SMTP_*` variables
- **AI / Ollama:** `LLM_PROVIDER=auto`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen3:4b`, `OLLAMA_TIMEOUT_SECONDS=90.0`
- **Coding Sandbox:** `CODING_EXECUTION_ENGINE=auto`, `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`, `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`, `DOCKER_PYTHON_IMAGE`, `DOCKER_NODE_IMAGE`, `DOCKER_JAVA_IMAGE`, `DOCKER_CPP_IMAGE`

### 4. Run Database Migrations & Seed Coding Questions

From `backend/` with the virtual environment activated:

```bash
alembic upgrade head
python seed_coding_questions.py
```

### 5. Ollama Installation and Model Setup

Install Ollama from [ollama.com](https://ollama.com), ensure the Ollama service is running (`http://localhost:11434`), and pull the configured model:

```bash
ollama pull qwen3:4b
# Optional alternative model available in local setup:
# ollama pull gemma3:4b
```

> If Ollama is not running, the interview module automatically falls back to `OfflineDatasetLLMProvider`. Note that the first run of the ATS semantic analyzer will also download `sentence-transformers/all-MiniLM-L6-v2` if not already cached locally.

### 6. Docker Sandbox Setup

Start Docker Desktop / Docker Engine, then build the four hardened, digest-pinned sandbox images from the repository root (PowerShell):

```powershell
.\backend\scripts\build_sandbox_images.ps1
```

This builds `interviewready/sandbox-python:1.0.0`, `interviewready/sandbox-node:1.0.0`, `interviewready/sandbox-java:1.0.0`, and `interviewready/sandbox-cpp:1.0.0` and updates `backend/sandbox/image-digests.json`.

*(For local Windows development without Docker running, you may temporarily set `ALLOW_HOST_CODE_EXECUTION_FALLBACK=true` in `backend/.env` when `ENVIRONMENT=development`; this fallback is strictly blocked in staging/production.)*

### 7. Frontend Setup

In a new terminal:

```bash
cd frontend
npm install
```

Optionally configure `frontend/.env.local` if your backend is not on the default port:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

### 8. Start Backend and Frontend Servers

```bash
# Terminal 1 (inside backend/ with venv activated):
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 (inside frontend/):
npm run dev
```

- Frontend UI: `http://localhost:3000`
- Backend API & Swagger Docs: `http://localhost:8000/docs`

---

## Project Directory Structure

```text
.
├── .gitignore
├── backend/
│   ├── .env.example                  # Environment variable template
│   ├── alembic.ini                   # Alembic configuration
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/                 # 001–008 database migrations
│   ├── app/
│   │   ├── main.py                   # FastAPI app, CORS, lifespan warmup, /api/v1 routers
│   │   ├── core/                     # config.py, database.py, security.py, email.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   └── models/               # SQLAlchemy models (User, Profile, Resume, ATS, Coding, Interview, PasswordResetToken)
│   │   └── modules/
│   │       ├── auth/                 # Registration, JWT cookies, password change & recovery
│   │       ├── profile/              # Student career profile CRUD
│   │       ├── resume/               # PDF/DOCX extraction, M3+M4 quality & gap analysis
│   │       ├── ats/                  # JD management, skill matching, MiniLM-L6-v2 semantic scoring
│   │       ├── coding/               # Question bank, submissions, execution policy, Docker sandbox runner, analytics
│   │       ├── interview/            # Ollama & offline providers, prompt templates, resume context, voice metrics
│   │       └── dashboard/            # Unified overview metrics, charts, calendar, assessment history
│   ├── datasets/
│   │   ├── bank/                     # 13 DSA topic modules (222 questions, 683 test cases)
│   │   ├── interview_questions.py    # Curated offline interview question bank
│   │   └── seed_coding_data.py
│   ├── sandbox/
│   │   ├── image-digests.json        # Recorded image IDs and repo digests
│   │   ├── python/Dockerfile         # Python 3.12 non-root sandbox
│   │   ├── node/Dockerfile           # Node.js 22 (JS/TS) non-root sandbox
│   │   ├── java/Dockerfile           # OpenJDK 17 non-root sandbox
│   │   └── cpp/Dockerfile            # Debian Bookworm + pinned g++ non-root sandbox
│   ├── scripts/
│   │   ├── build_sandbox_images.ps1  # Builds all 4 sandbox images & updates manifest
│   │   └── ...                       # Diagnostic & verification scripts
│   ├── seed_coding_questions.py      # Idempotent PostgreSQL question seeder
│   ├── requirements.txt
│   └── tests/                        # 33 pytest modules covering auth, resume, ATS, coding, sandbox, interview, dashboard
└── frontend/
    ├── package.json                  # Next.js 14, React 18, TypeScript, Tailwind CSS, lucide-react
    ├── next.config.js
    ├── tailwind.config.js
    ├── tsconfig.json
    └── src/
        ├── app/                      # App Router pages (/, /login, /register, /resume, /ats, /coding, /interview, /recommendations, /dashboard, /profile, /settings)
        ├── components/               # UI modules (ats, coding, dashboard, interview, layout, resume)
        ├── context/AuthContext.tsx   # Client auth state provider
        ├── lib/api.ts                # Credentialed fetch wrapper
        └── types/                    # TypeScript interfaces (ats, coding, dashboard, interview)
```

---

## Testing and Quality Assurance

### Test Coverage Areas

- **Backend Unit & API Tests (`backend/tests/`):** 33 test files using `pytest`, `pytest-asyncio`, `httpx.AsyncClient`, and an isolated async SQLite (`aiosqlite`) in-memory fixture (`conftest.py`). Covers authentication, password reset, resume upload/extraction/analysis, ATS scoring, coding questions/test-cases/submissions/performance, interview generation/evaluation, Ollama provider & live validation, and dashboard analytics.
- **Docker Sandbox & Policy Tests:** `test_coding_execution_policy.py`, `test_coding_sandbox_images.py`, and `test_coding_sandbox_runner.py` verify Dockerfile digest pinning, non-root user enforcement, CLI security flags, secret-env scrubbing, mount boundary checks, 64 KB output caps, `OOMKilled` handling, and fail-closed policy rules.
- **Frontend Verification:** Static TypeScript checking via `npx tsc --noEmit` and production bundling via `npm run build` (`next build`) / `npm run lint`.

### Latest Verified Command Results (Observed Directly)

| Check | Command | Observed Result | Scope / Conditions |
| :--- | :--- | :--- | :--- |
| **Frontend TypeScript Check** | `cd frontend && npx tsc --noEmit` | **Passed** (exit code `0`) | Full `frontend/` TypeScript project check |
| **Backend Pytest Suite** | `cd backend && pytest tests/ -q` | **301 passed, 2 skipped, 41 failed** | Run against SQLite in-memory DB with **Docker Desktop stopped** and `ALLOW_HOST_CODE_EXECUTION_FALLBACK=false`. All 41 failures were expected HTTP `503 ExecutionPolicyError` responses on live code-execution endpoints because Docker was offline and fail-closed security is enabled. |

*Note: `npm run build` (`next build`) and live-Docker / live-PostgreSQL end-to-end integration runs are part of the pending QA roadmap.*

---

## Security Considerations

### Implemented Protections

- **Authentication & Password Storage:** Passwords hashed with `bcrypt`; stateless `HS256` JWTs issued inside `HttpOnly` cookies (`SameSite=lax`) with ownership checks across resumes, ATS scans, coding submissions, and interview sessions.
- **Role-Based Admin Guard:** Question and test-case CRUD endpoints require `role == "admin"` via `require_admin`.
- **Password Recovery Controls:** Single-use SHA-256 hashed reset tokens with 15-minute expiry and in-memory IP+email rate limiting (5 requests per 15 minutes). Local dev recovery (`/auth/dev-reset-password`) is strictly blocked when `ENVIRONMENT` is not development and requires `DEV_RECOVERY_KEY` plus matching registered full name.
- **File Upload Validation:** Resume uploads enforce extension allowlists (`.pdf`, `.docx`), magic-byte signature verification, filename sanitization against path traversal, and a 5 MB limit; interview audio uploads enforce a 15 MB limit.
- **Prompt Injection Mitigations:** Untrusted resume snippets and student answers are XML-escaped and wrapped inside `<candidate_context>` / `<student_answer>` delimiters with explicit ignore-override instructions.
- **Fail-Closed Sandbox Policy & Container Isolation:** Staging/production environments strictly require Docker; containers run with `--network none`, `--read-only`, `--cap-drop=ALL`, `no-new-privileges:true`, UID/GID `10001:10001`, memory/CPU/PID/ulimit caps, 64 KB streaming byte caps, host secret scrubbing, and idempotent `docker rm -f` cleanup.
- **Traceback & Hidden-Test Protection (Ongoing Commit):** Path-scrubbing `sanitize_traceback` and staged fail-closed serializers (`sanitize_test_case_results`, `sanitize_top_level_error_message`, `EXPOSE_HIDDEN_TEST_CASE_STATUS=false`) redact hidden test I/O and internal paths.

### Planned / Pending Protections

- **Coding Endpoint Rate Limiting:** Configuration settings (`CODING_RATE_LIMIT_ENABLED`, `CODING_SUBMISSION_RATE_LIMIT_MAX=15`, `CODING_RUN_RATE_LIMIT_MAX=30`) are defined in `config.py` and `.env.example`, and enforcement in `coding/router.py` is **pending implementation**.
- **Production Cookie & Deployment Hardening:** Enabling `COOKIE_SECURE=true` behind HTTPS, non-default `SECRET_KEY` rotation, and live-container security/performance testing before production release.

---

## Project Status and Contribution

- **Repository:** [https://github.com/LahariJoshi/ai-student-interview-preparation-platform](https://github.com/LahariJoshi/ai-student-interview-preparation-platform)
- **Active Development Branch:** `feature/ollama-interview-integration`
- **Current Milestone:** Phase 6.2 — Docker Sandbox Integration, Hidden-Test Redaction, and Coding Security Hardening (In Progress)

### Contributing

1. Fork or branch from `feature/ollama-interview-integration` (do not commit `.env`, `backend/uploads/`, or `node_modules/`).
2. Keep frontend TypeScript clean (`npx tsc --noEmit`) and run backend unit/API tests (`pytest`).
3. Document any new environment variables in `backend/.env.example` and database schema changes via Alembic migrations.
4. Submit a pull request describing the module, verified test scope, and any Docker/Ollama prerequisites.

### Future Contribution Opportunities

- Wiring coding submission/run rate limiting from `config.py` into `coding/router.py`.
- Adding server-side audio transcription (ASR) and acoustic delivery analysis to `voice_service.py`.
- Expanding the automated E2E test suite with live Docker and PostgreSQL CI workflows.

---

## License

No `LICENSE` file is currently present in this repository. Licensing terms have **not yet been specified** by the project authors. All rights remain reserved by the repository owners until a license is explicitly added.
