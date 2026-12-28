# Multi-Language `SWE-bench` Benchmark (`swebench-v2`, 25 Fresh PRs)

**Dataset:** `datasets/manifests/swebench-v2.json` (25 fresh, disjoint bug-introducing diffs from `SWE-bench_Verified` `offset=100..300` and `SWE-bench_Multilingual`: 17 Python, 4 JavaScript, 2 TypeScript, 2 Java).

---

## Complete Model & Strategy Comparison

| Provider / Strategy | Completed / Failed | TP / FP / FN / Needs Adj | Precision | Strict Recall | Line-Match Recall | F1 Score | Tokens (In / Out) | Latency (p50 / p95 ms) |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| **Groq `gpt-oss-20b` (small)** | 23 / 2 | 12 / **0** / 9 / 4 | **100.00%** | 57.14% | 64.00% | 72.73% | 18,933 / 28,994 | 2,162.0 / 5,665.4 |
| **Groq `gpt-oss-120b` (large)** | **25 / 0** | **14** / 2 / 5 / 6 | 87.50% | **73.68%** | **80.00%** | **80.00%** | 17,353 / 15,962 | **1,979.0** / 14,873.2 |
| **Groq `routed` (`20b` + `120b`)** | 23 / 2 | 12 / **0** / 10 / 3 | **100.00%** | 54.55% | 60.00% | 70.59% | 18,933 / 27,752 | 0.0 / 0.0 *(replay)* |
| **Gemini `gemini-3.5-flash-lite` (small)** | **25 / 0** | 6 / 1 / 5 / 14 | 85.71% | 54.55% | **80.00%** | 66.67% | 18,408 / **5,842** | 2,594.0 / **3,917.4** |
| **Gemini `gemini-3.5-flash` (large)** | 1 / 24 *(quota/timeout)* | 0 / 0 / 25 / 0 | 0.00% | 0.00% | 0.00% | 0.00% | 713 / 68 | — |
| **Hybrid `routed` (`flash-lite` + `120b`)** | **25 / 0** | 7 / 1 / 5 / 13 | 87.50% | 58.33% | **80.00%** | 70.00% | 18,313 / 7,843 | 0.0 / 0.0 *(replay)* |
| **Hybrid `routed` + 2-Pass Consensus** | **25 / 0** | 7 / 1 / 5 / 13 | 87.50% | 58.33% | **80.00%** | 70.00% | 19,057 / 8,111 | 0.0 / 0.0 *(replay)* |

---

## Ablation: Context & 2-Pass Consensus (`--use-context` + `--consensus`)

Adding enclosing-function + bounded 1-hop caller context (`--use-context`, with 22 base files and 45 caller files cached locally) and 2-pass consensus verification on `LARGE` PRs (`--consensus`):

| Provider / Strategy | Completed / Failed | TP / FP / FN / Needs Adj | Precision | Strict Recall | Line-Match Recall | F1 Score | Tokens (In / Out) | Latency (p50 / p95 ms) |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| **Hybrid `routed` + Context (`--use-context`)** | **25 / 0** | 9 / 1 / **4** / 12 | 90.00% | 69.23% | **84.00%** | 78.26% | 34,687 / **7,800** | **2,282.0** / **5,356.4** |
| **Hybrid `routed` + Context + 2-Pass Consensus** | **25 / 0** | 9 / 1 / **4** / 12 | 90.00% | 69.23% | **84.00%** | 78.26% | 38,005 / 8,095 | — *(cached pass-1)* |
| **Groq `gpt-oss-120b` + Context + 2-Pass Consensus** | **25 / 0** | **11** / **0** / **4** / 10 | **100.00%** | **73.33%** | **84.00%** | **84.62%** | 31,481 / 20,213 | 5,321.0 / 19,009.0 |

---

## Key Findings & Takeaways

1. **Groq `gpt-oss-120b` hit 25/25 (100%) with `80.00%` F1 and `80.00%` Line-Match Recall:**
   - Best single-model accuracy (`87.50%` Precision, `73.68%` Strict Recall, `80.00%` Line-Match Recall), though it used `15,962` output tokens.
2. **Groq `gpt-oss-20b` had `100.00%` Precision (0 FPs) on `swebench-v2`,** but lower Line-Match Recall (`64.00%`), `2` failed cases (`23/25`), and the highest output token usage (`28,994` — **5×** more than `gemini-3.5-flash-lite`).
3. **Hybrid `routed` (`gemini-3.5-flash-lite` + `gpt-oss-120b`) is the best cost-aware configuration:**
   - **100% completion (`25/25`)**, **87.50% Precision**, **80.00% Line-Match Recall** (matching `120B` everywhere!), and **50% fewer output tokens** (`7,843` vs. `15,962` on `120B` everywhere; **72% fewer** than `20B` everywhere).
   - Adding 2-Pass Consensus on `LARGE` PRs cost only `+268` output tokens (`8,111`) while preserving `80.00%` Line-Match Recall and `87.50%` Precision.
4. **`gemini-3.5-flash` is unsuitable for free-tier production use** due to slow thinking latency and tight daily quota (`1/25` completed).
