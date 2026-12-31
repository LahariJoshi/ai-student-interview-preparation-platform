# Final Project User Manual — InterviewReady AI

**Application URL:** `http://localhost:3000`  
**Platform Name:** InterviewReady AI — AI-Powered Student Interview Preparation Platform

---

## 1. Getting Started & Authentication

1. **Landing Page (`/`):** Review platform modules and click **Get Started** or **Sign In**.
2. **Register (`/register`):** Enter your Full Name, Email Address, and Password (minimum 8 characters). Registration automatically creates your profile, issues an HTTP-only JWT cookie, and redirects to `/profile`.
3. **Login (`/login`):** Sign in with email and password. Sessions persist across browser refreshes.
4. **Password Recovery (`/forgot-password` & `/reset-password`):**
   - In production with SMTP configured, request a single-use email reset link.
   - In local development (`ENVIRONMENT=development`), use the **Development Account Recovery** flow by entering your registered email, registered full name, and the server's `DEV_RECOVERY_KEY`.
5. **Sign Out:** Click **Sign Out** in the left navigation sidebar to revoke the session cookie and redirect to `/login`.

---

## 2. Student Profile & Account Settings

- **Student Profile (`/profile`):**
  - Upload or remove a profile photograph (`.png`, `.jpg`, `.jpeg`, `.webp`, up to 2 MB) synced live across the Sidebar and Header.
  - Manage **Personal & Academic** details (full name, phone, date of birth, location, headline, bio, college, degree, department/branch, CGPA/grade scale, education history, and academic honors).
  - Manage **Skills, Career & Links** (programming languages, frameworks, tools, core skills, preferred roles, target companies, and validated GitHub/LinkedIn/Portfolio/Website/custom links).
  - Showcase **Projects, Experience & Awards** (projects with live/repo URLs, internships, work experience, certifications, hackathons/achievements).
  - Review **Profile Completion %** breakdown, **Resume & ATS Summary** (with direct links to `/resume` and `/ats`), real **Learning & Performance Snapshot** metrics, and **Preview Public View**.
- **Account Settings (`/settings`):**
  - **Account:** Inspect account status/role/join date, update full name, and request verified email updates (SMTP verification link or local development `DEV_RECOVERY_KEY` confirmation).
  - **Security & Sessions:** Change password with strength evaluation (invalidating all prior tokens/sessions), view active tracked sessions, revoke individual sessions, sign out other devices, or **Log Out All Sessions**.
  - **Notifications:** Configure database-persisted preparation notification preferences with transparent server SMTP/push delivery status.
  - **Appearance & Accessibility:** Select **Light Mode**, **Dark Mode**, or **System Preference**, plus **Reduced Motion**, **High Contrast Borders**, and **Compact Density** — persisted in PostgreSQL and `localStorage`.
  - **Privacy & Data:** Configure backend-enforced profile visibility (`Private`, `Students Only`, `Public`) and field-sharing toggles, export a sanitized JSON archive of personal records, or request permanent confirmed account deletion (`DELETE MY ACCOUNT`).

---

## 3. Resume Analysis (`/resume`) & ATS Scoring (`/ats`)

### Resume Quality Analyzer (`/resume`)
1. Drag and drop or select a `.pdf` or `.docx` resume (validated for extension and magic bytes).
2. Text extraction and document verification run automatically (`verified` vs `rejected` for non-resume documents).
3. Choose an analysis mode (`Auto`, `Offline Deterministic`, or an installed Ollama model) and click **Analyze Resume** to view:
   - Overall Resume Quality Score (`0–100`)
   - Section coverage (`Summary`, `Education`, `Skills`, `Projects`, `Experience`, `Certifications`)
   - Extracted technical skills and evidence-backed improvement gaps
   - Hybrid AI mode badge (`Hybrid AI` vs `Offline Fallback`)

### ATS Job Matcher (`/ats`)
1. Navigate to `/ats` (accessible via `/resume` or `/`).
2. Add or select a **Job Description** (Title, Company, Description text).
3. Select a verified uploaded resume and click **Run ATS Match**.
4. Inspect overall **ATS Score** (`0–100`), 4-pillar breakdown (Formatting, Keyword Match, Semantic Similarity, Action/Impact), Matched Skills, Missing Skills, and actionable suggestions.

---

## 4. Technical Coding Practice (`/coding` & `/coding/[questionId]`)

1. **Problem Bank (`/coding`):** Browse 500 problems across 22 algorithmic topics and `Easy` / `Medium` / `Hard` tiers. Filter by topic, difficulty, solve status (`all`, `solved`, `unsolved`), keyword search, or sort order, or click **Pick Random Question**.
2. **Code Workspace (`/coding/[questionId]`):**
   - Switch between **Python**, **JavaScript**, **TypeScript**, **Java**, and **C++** using starter templates.
   - Click **Run Sample Tests** to execute against visible sample test cases inside isolated Docker containers without recording a submission.
   - Click **Submit Solution** to evaluate against all sample and hidden test cases (hidden test inputs/outputs remain redacted), persist your submission, and inspect runtime (`ms`), peak memory (`KB`), and submission history.
3. **Analytics Tab (`My Progress & Analytics` & `/coding/results`):** View bank solve rate, accuracy, topic proficiency, weak topics, and recent submissions.

---

## 5. AI Mock Interview (`/interview`, `/interview/[sessionId]`, `/interview/history`)

1. **Configure Interview (`/interview`):** Select Interview Type (`technical`, `behavioral`, `hr`, `mixed`), Target Role, Experience Level, Duration (`5–60` minutes), optional custom skills, and optional verified resume for resume-aware questions.
2. **Live Session (`/interview/[sessionId]`):**
   - Monitor the server-synchronized countdown timer (`InterviewTimer`).
   - Answer via text or record audio (`VoiceRecorder` -> `/audio-upload` delivery metrics).
   - Receive per-question scores (`relevance`, `technical_accuracy`, `completeness`, `clarity`), feedback, and concepts to revise, plus adaptive follow-up questions.
3. **Results & History (`/interview/[sessionId]/results`, `/interview/history`):** Review session rubric averages, strengths, weaknesses, and score trend over time.

---

## 6. Performance Dashboard (`/dashboard`)

- **Date & Domain Filters (`PerformanceFilterBar`):** Filter telemetry across `All Time`, `Today`, `7D`, `30D`, `90D`, `This Week`, `This Month`, `This Year`, or `Custom` date range using your browser's local timezone (`tz_offset`).
- **KPI Cards & Readiness Ring:** Track ATS Score, Resume Quality, Coding Solved/Accuracy, Interview Average/Voice Fluency, and weighted `30/35/35` Interview Readiness.
- **Interactive Charts & Calendar:** Explore Daily/Accuracy/Weekly/Monthly/Topic/Difficulty/Language charts, Period-over-Period comparisons, and the Monthly Practice Activity Calendar with Prev/Next/Today navigation and Day Activity Inspector.
- **Server-Paginated History:** Filter Assessment History by `All`, `ATS`, `Coding`, or `Interview`.

---

## 7. Learning Recommendations (`/recommendations`)

- **Personalized Header & 7 KPI Cards:** Track Learning Level, Overall Progress %, High/Medium/Low priorities, Completed/In-Progress counts, Saved count, and Weak Topics.
- **7 Recommendation Categories:** `Improve Weak Topics`, `Strengthen Skills`, `Learn New Topics`, `Practice Questions`, `Interview Prep`, `Revision`, and `Advanced Learning` (unlocked only when prerequisite topics satisfy `>= 2` solved and `>= 70%` accuracy).
- **Interactive Actions:** Search/filter/sort recommendations, inspect **Explainable Priority Factors** (`0–100`) and prerequisite roadmaps, bookmark (`Save`), `Dismiss`, `Start Learning` (`in_progress`), or view detailed topic guides and practice links (`TopicDetailModal`).
- **Completion Enforcement:** Topics marked `completed` require verified completion thresholds (`coding`: `>= min(3, total_questions)` solved, `>= 70%` accuracy, `>= 75%` avg score; `interview`: `>= 2` attempts, `>= 70%` avg score).
