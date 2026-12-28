# Cost-Aware Code Review Bot

A Python modular monolith for GitHub Pull Request code reviews that deterministically routes low-risk PRs to a smaller LLM (`openai/gpt-oss-20b`) and high-risk or multi-file PRs to a stronger LLM (`openai/gpt-oss-120b`) on Groq's free tier, with Redis caching/deduplication, strict diff-line validation, full observability, and a reproducible evaluation harness.

---

## Architecture Highlights

- **Modular Monolith (`app/`):** FastAPI ingestion API + Celery background workers + PostgreSQL (SQLAlchemy 2.x + Alembic) + Redis.
- **Deterministic Risk Router (`app/routing/`):** Inspects file paths, diff-content risk patterns (Python, JS/TS/Node/NestJS, Go, Java), and size thresholds (`configs/routing.yaml`)—no third LLM is used for routing.
- **Strict Diff & Line Validation (`app/diff/`, `app/reviewer/validator.py`):**
  - Tracks `changed_lines` (`+` only), `hunk_lines` (`+` and context lines), and `deleted_lines` (`-` old-file lines).
  - Validates `RIGHT`-side findings against `hunk_lines` (eligible for inline comments), preserves `LEFT`-side deletion findings as `UNANCHORED` (`DELETED_CODE` / `DELETED_FILE` in the PR summary), and rejects invalid paths/out-of-hunk lines.
- **4-Layer Deduplication & Quota Safety (`app/cache/`):**
  - Webhook delivery idempotency (`X-GitHub-Delivery` + Postgres unique constraint).
  - In-flight PR commit lock (`SET ... NX EX`).
  - Completed review cache (never caches `FAILED` or `PARTIAL`).
  - GitHub review reconciliation via hidden `head_sha` marker.
  - Redis RPM/RPD/TPM/TPD coordinator; never silently falls back to paid models.
- **Three Zero-Cost Execution Modes (`EXECUTION_MODE`):**
  - `TEST`: `MockLLMProvider` + `MockGitHubClient` (zero network calls).
  - `LIVE`: `GroqProvider` with strict allowlist and rate/quota guards.
  - `EVALUATION`: `ReplayLLMProvider` replaying immutable fixtures from `datasets/fixtures/`.

---

## Local Development Setup

### 1. Create Virtual Environment & Install Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\pip.exe install -e ".[dev]"
# Linux/macOS:
# source .venv/bin/activate && pip install -e ".[dev]"
```

### 2. Configure Environment
```bash
cp .env.example .env
```
- Keep `EXECUTION_MODE=TEST` for local unit/integration tests.
- Set `EXECUTION_MODE=LIVE` and `GROQ_API_KEY=...` in `.env` only when running live Groq inference.
- Never commit `.env` or put real keys in `.env.example`.

### 3. Run Tests, Linter & Type Checker
```bash
pytest tests -v
ruff check app tests scripts
mypy app tests scripts
```

---

## Docker Compose Stack

Starts `postgres`, `redis`, `api` (`:8000`), `worker`, `prometheus` (`:9090`), and `grafana` (`:3000`):

```bash
cp .env.example .env
docker compose up --build
```

Apply database migrations inside the `api` container:
```bash
docker compose exec api alembic upgrade head
```

Health & metrics endpoints:
- `GET http://localhost:8000/health/live`
- `GET http://localhost:8000/health/ready`
- `GET http://localhost:8000/metrics`

---

## Evaluation & Benchmarking

Validate the 30-PR multi-language starter dataset (`datasets/manifests/v1.json`):
```bash
python -m app.evaluation.cli validate
```

Run an offline dry-run in `TEST` mode (0 Groq calls):
```bash
python -m app.evaluation.cli run --experiment routed --mode TEST
```

Import a stratified sample from a `ronantakizawa/github-codereview` JSONL export:
```bash
python -m app.evaluation.cli import-hf --input-jsonl path/to/test_split.jsonl --target-total 80
```

Run live fixture collection safely within Groq's free tier (paced + resumable):
```bash
# Set EXECUTION_MODE=LIVE and GROQ_API_KEY in .env first
python -m app.evaluation.cli run --experiment gpt-oss-20b --mode LIVE --delay-seconds 8 --max-new-calls 80
python -m app.evaluation.cli run --experiment gpt-oss-120b --mode LIVE --delay-seconds 8 --max-new-calls 80
```

Replay recorded fixtures offline for zero-cost routing experiments:
```bash
python -m app.evaluation.cli run --experiment routed --mode EVALUATION
```

---

## Benchmark Results (Free-Tier Evaluation)

### 1. Synthetic Multi-Language Benchmark (`datasets/manifests/v1.json`, 30 PRs)

| Provider / Model | Completed / Failed | Precision | Strict Recall | Line-Match Recall | F1 Score | Clean-PR FPR | Latency (p50) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Groq `gpt-oss-20b` (small) | 24 / 6 | 68.18% | 71.43% | — | 69.77% | 14.29% | 2.8s |
| Groq `gpt-oss-120b` (large) | 22 / 8 | 89.47% | 77.27% | — | 82.93% | 14.29% | 1.9s |
| Groq `routed` | 26 / 4 | 80.95% | 80.95% | 82.61% | 80.95% | 14.29% | — |
| Gemini `gemini-3.5-flash-lite` (small) | 29 / 1 | 95.00% | 95.00% | 95.65% | 95.00% | 14.29% | 2.1s |
| Gemini `gemini-3.5-flash` (large) | 15 / 15 | 100.00% | 63.64% | 65.22% | 77.78% | 0.00% | 27.2s |
| Gemini `routed` | 27 / 3 | 94.74% | 85.71% | 86.96% | 90.00% | 14.29% | — |

### 2. Real Bug-Fix Benchmark (`SWE-bench_Verified` + `SWE-bench_Multilingual`)

#### Batch 1 (`datasets/manifests/swebench-v1.json`, 15 Python PRs)

| Provider / Model | Completed / Failed | Precision | Strict Recall | Line-Match Recall | F1 Score | Output Tokens | Latency (p50 / p95) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemini `gemini-3.5-flash-lite` (small) | 15 / 0 | 88.89% | 72.73% | 80.00% | 80.00% | 3,473 | 2.5s / 3.6s |
| Groq `gpt-oss-120b` (large) | 14 / 1 | 76.92% | 76.92% | 80.00% | 76.92% | 9,024 | 2.0s / 14.9s |

#### Batch 2 (`datasets/manifests/swebench-v2.json`, 25 Multi-Language PRs: Python, JS, TS, Java)

| Provider / Strategy | Completed / Failed | Precision | Strict Recall | Line-Match Recall | F1 Score | Output Tokens | Latency (p50 / p95) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemini `gemini-3.5-flash-lite` (small) | 25 / 0 | 85.71% | 54.55% | 80.00% | 66.67% | 5,842 | 2.6s / 3.9s |
| Groq `gpt-oss-120b` (large, diff-only) | 25 / 0 | 87.50% | 73.68% | 80.00% | 80.00% | 15,962 | 2.0s / 14.9s |
| **Hybrid `routed` (`flash-lite` + `120b`, diff-only)** | **25 / 0** | **87.50%** | 58.33% | **80.00%** | 70.00% | 7,843 | — *(replay)* |
| **Hybrid `routed` + Context + 2-Pass Consensus** | **25 / 0** | **90.00%** | 69.23% | **84.00%** | **78.26%** | 8,095 | 2.3s / 5.4s |
| **Groq `gpt-oss-120b` + Context + 2-Pass Consensus** | **25 / 0** | **100.00%** | **73.33%** | **84.00%** | **84.62%** | 20,213 | 5.3s / 19.0s |

*(Hybrid mode is configured via `SMALL_PROVIDER=gemini`, `LARGE_PROVIDER=groq`, and `MODELS_CONFIG_PATH=configs/models.hybrid.yaml`.)*

---

## Known Limitations (By Design)

- **Diff-only context:** Reviews only the PR diff hunks and metadata, not untouched repository files, imports, or cross-file callers.
- **No code or linter execution:** Does not execute `pytest`, `mypy`, `tsc`, `eslint`, or `ruff` in a sandbox; relies on CI for compilation, type checking, and style rules.
- **No subjective style enforcement:** Without repo-specific guidelines, it targets concrete logic, runtime, security, performance, and reliability defects rather than naming/formatting preferences.
