# Final Project Known Limitations — InterviewReady AI

This document lists verified technical constraints, environment dependencies, and non-critical limitations observed during Phase 36 and Phase 37 certification:

1. **Docker Desktop Cold WSL2 Wake-Up Sensitivity:**
   - `verify_docker_daemon_and_image()` checks `docker info` (with up to 3 bounded retries on transient failure/timeout) and `docker image inspect` (up to 2 bounded attempts on transient wake-up failure). While Phase 37 eliminated the transient `503` failure across the full `499`-test backend suite (`0` failures), if Docker Desktop / WSL2 is completely stopped on the host, coding execution intentionally fails closed with HTTP `503 Service Unavailable`.
2. **Local LLM (Ollama) CPU Latency:**
   - When Ollama (`qwen3:4b`, `gemma3:4b`) runs on CPU-constrained local hosts under concurrent load, interview question generation or evaluation can approach `OLLAMA_GEN_TIMEOUT_SECONDS` (`150.0s`) and gracefully fall back to `OfflineDatasetLLMProvider`.
3. **Coding Practice Time-on-Task Tracking:**
   - `coding_submissions` records submission timestamps (`created_at`) and sandbox execution duration (`execution_time_ms`), not active editor typing time. Dashboard `practice_time_seconds` therefore aggregates verified completed `interview_sessions` durations and displays an explicit explanatory note.
4. **Frontend Dependency Advisories (`npm audit`):**
   - `frontend/package.json` was upgraded to `next@14.2.35` + `npm audit fix`, eliminating `postcss-selector-parser` and `source-map-js` vulnerabilities and all 14.2.x fixes. Remaining `npm audit` findings reflect upstream `next` (`<=16.3.0-preview.10`) / bundled `postcss` requiring a breaking major-version jump (`next@16.5.3`) and dev-only ESLint 8 transitive `minimatch`/`glob` dependencies. Upgrading Next.js to 15/16 should be paired with a React 19 + App Router migration test pass before public internet deployment.
5. **Frontend ESLint Dev Dependencies:**
   - Added `frontend/.eslintrc.json` with `eslint@^8.57.1` and `eslint-config-next@14.2.35`; `npm run lint` runs non-interactively with `0` errors and `7` non-blocking hook/font warnings across older pages.
6. **Notification Delivery Without SMTP:**
   - Notification preferences are persisted in PostgreSQL (`user_settings`), and the Settings UI explicitly displays whether outbound email (`SMTP_HOST`) and push delivery are configured on the server. When SMTP is unconfigured in local development, outbound notifications are not sent.
7. **External Study Resource Links in Recommendations:**
   - Learning recommendations intentionally avoid hardcoded external third-party URLs so all study actions link reliably to verified internal modules (`/coding`, `/interview`, `/resume`, `/ats`) and built-in question hints.
8. **Unprivileged Windows Symlink Test:**
   - `test_l2_os_symlink_mount_target_and_escape` in `backend/tests/test_coding_sandbox_runner.py` skips on unprivileged Windows hosts without symlink creation rights (`WinError 1314`), while Windows NTFS junction escape prevention is verified by `test_l2b_windows_ntfs_junction_mount_target_and_escape`.
9. **PostgreSQL 17 Manual Launch DLL Path on Host:**
   - On this Windows host, `C:\Program Files\PostgreSQL\17\bin` does not contain `liblz4.dll` / `zlib1.dll`; starting `postgres.exe` manually requires `C:\Program Files\PostgreSQL\17\pgAdmin 4\runtime` on `PATH`.
10. **Local Third-Party Problem Statement Attribution Notice:**
   - The `250` standardized `codeparrot/apps` problems carry MIT dataset-card attribution and `rights_flag` notices in `backend/datasets/HF_DATASET_ATTRIBUTION.md`; underlying problem statements originate from Codeforces and AtCoder.
11. **Host In-Memory Rate Limiters:**
   - Auth password-reset and coding execution rate limiters (`rate_limiter.py`) use in-process memory (`15` submissions/min, `30` runs/min) — suitable for single-instance deployment; multi-worker production scaling should back rate limits with Redis.
