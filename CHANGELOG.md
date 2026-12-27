# Changelog

All notable changes to **Cost-Aware Code Review Bot** (`v0.1.0`) are documented below. Commit hashes and timestamps on `main` are preserved intact.

---

## [0.1.0] — Initial Production-Ready Release (PRs `#1`–`#19`)

### Core Pipeline, Diff Parsing & Context Extraction
- **Diff Parser & Strict Line Validation (`#1`, `#2`):** Unified diff parser tracking `changed_lines` (`+`), `hunk_lines` (`+` and context), and `deleted_lines` (`-`). Strict `LEFT`/`RIGHT` validation anchors valid findings to exact diff lines, preserves deleted-code findings as `UNANCHORED` (`DELETED_CODE` / `DELETED_FILE`), and rejects hallucinated paths or out-of-hunk lines.
- **Multi-Language Support (`#7`):** Added risk patterns and build-directory filters for Python, JavaScript, TypeScript, Node/NestJS, Go, and Java.
- **Enclosing-Function Context (`#17`):** Added AST-based (Python) and brace-scanning (TS/JS/Go/Java) enclosing-function context extraction (`app/diff/context.py`) bounded by `max_chars=2400`.

### Cost-Aware Routing, Hybrid Providers & Resilience
- **Deterministic Risk Router & Hybrid Providers (`#12`, `#14`, `#17`):** Routes routine/low-risk PRs to the small tier (`gemini-3.5-flash-lite`) and high-risk/multi-file PRs to the large tier (`openai/gpt-oss-120b`), with `SMALL_PROVIDER` / `LARGE_PROVIDER` hybrid support (`configs/models.hybrid.yaml`).
- **Automatic Escalation & Hardening (`#12`, `#15`):** Automatically escalates from `small` to `large` once on `INVALID_OUTPUT` or `LOW_CONFIDENCE` (`< 0.70`), normalizes near-miss LLM category aliases, and parses provider `Retry-After` / `"try again in Xs"` rate-limit delays.

### GitHub Integration, Deduplication & Async Workers
- **GitHub Webhook, Client & Safe Publisher (`#3`, `#4`):** FastAPI `/webhooks/github` endpoint with constant-time HMAC SHA-256 verification, PostgreSQL (SQLAlchemy 2.x + Alembic) persistence, Redis 4-layer deduplication (delivery idempotency, inflight PR lock, completed review cache, and `head_sha` marker reconciliation), and Celery async execution.
- **Docker Compose & Live E2E Wiring (`#9`, `#10`, `#19`):** Full `postgres`, `redis`, `api`, `worker`, `prometheus`, and `grafana` stack; fixed `packaging` dependency, Celery `include=["app.workers.tasks"]`, and `AUTO_WIRE_DB=true` auto-wiring of `CeleryReviewEnqueuer` and Redis.

### Observability & Evaluation
- **Tracing & Metrics (`#5`, `#6`):** Langfuse tracing hooks, low-cardinality Prometheus `/metrics`, and pre-provisioned Grafana dashboards.
- **Reproducible Benchmarks (`#8`, `#16`, `#18`):**
  - **`v1` (30 curated multi-language PRs):** `gemini-3.5-flash-lite` achieved **95.00% F1** (`95.00%` Precision, `95.00%` Strict Recall, `14.29%` Clean-PR FPR); Groq `routed` achieved **80.95% F1**.
  - **`swebench-v1` (15 `SWE-bench_Verified` Python bugs):** `gemini-3.5-flash-lite` achieved **80.00% F1** (`88.89%` Precision, `80.00%` Line-Match Recall, `15/15` completed).
  - **`swebench-v2` (25 multi-language `SWE-bench` bugs: Python, JS, TS, Java):** Hybrid `routed` (`flash-lite` + `120b`) achieved **100% completion (`25/25`)**, **87.50% Precision**, **80.00% Line-Match Recall**, and **47% fewer output tokens** (`7,843` vs. `14,691` for `120b` everywhere).
  - **Live GitHub E2E Verification (`codefixxx/test`):** Verified live webhook → Celery → Hybrid LLM → GitHub inline review comments on buggy PR #1 (`src/billing.py`: `Division by zero` + `Missing permission check`, followed by `NO_ISSUES` after pushing the fix) and clean PR #2 (`src/formatter.py`: `NO_ISSUES`).

---

## Known Limitations & Free-Tier Limits

- **Diff-only context:** Reviews PR diff hunks (plus optional enclosing-function context when file source is supplied), not untouched repository files or cross-file callers.
- **No code or linter execution:** Does not run `pytest`, `mypy`, `tsc`, `eslint`, or `ruff` in a sandbox; relies on GitHub Actions CI for compilation, type checking, and style rules.
- **Free-tier provider limits (configured in `configs/models*.yaml`):**
  - **Groq (`openai/gpt-oss-20b` / `120b`):** `8,000` TPM, `100` RPD, `200,000` TPD, `10` RPM.
  - **Google Gemini (`gemini-3.5-flash-lite`):** ~`250,000` TPM, ~`500` RPD, `15` RPM (`gemini-3.5-flash` has heavier thinking latency `~27s` p50 and tighter quota).
- **GitHub identity:** Local testing uses `GITHUB_PAT` (comments appear under the PAT owner); production multi-repo deployments should use `GITHUB_APP_ID` + `GITHUB_PRIVATE_KEY_PATH`.
