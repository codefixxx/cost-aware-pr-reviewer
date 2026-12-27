# Multi-Language `SWE-bench` Benchmark (`swebench-v2`, 25 Fresh PRs)

**Dataset:** `datasets/manifests/swebench-v2.json` (25 fresh, disjoint bug-introducing diffs from `SWE-bench_Verified` `offset=100..300` and `SWE-bench_Multilingual`: 17 Python, 4 JavaScript, 2 TypeScript, 2 Java).

---

## Side-by-Side Comparison

| Provider / Strategy | Completed / Failed | TP / FP / FN / Needs Adj | Precision | Strict Recall | Line-Match Recall | F1 Score | Tokens (In / Out) | Latency (p50 / p95 ms) |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| **Gemini `gemini-3.5-flash-lite` (small)** | **25 / 0** | 6 / **1** / 5 / 14 | 85.71% | 54.55% | **80.00%** | 66.67% | 18,408 / **5,842** | 2,594.0 / **3,917.4** |
| **Groq `gpt-oss-120b` (large)** | 23 / 2 | **14** / 2 / 7 / 4 | **87.50%** | **66.67%** | 72.00% | **75.68%** | 15,928 / 14,691 | **2,018.0** / 16,207.5 |
| **Hybrid `routed` (`flash-lite` + `120b`)** | **25 / 0** | 7 / **1** / 5 / 13 | **87.50%** | 58.33% | **80.00%** | 70.00% | 18,313 / 7,843 | 0.0 / 0.0 *(replay)* |

---

## Key Takeaways

1. **Hybrid Routing (`gemini-3.5-flash-lite` small + `gpt-oss-120b` large) delivered the best all-around balance:**
   - **100% completion (`25/25`)** with **only 1 false positive (`87.50%` Precision)**.
   - **80.00% Line-Match Recall** (`20 / 25` real multi-language bugs caught on the exact lines).
   - **47% fewer output tokens** than `gpt-oss-120b` everywhere (`7,843` vs. `14,691`).
2. **Consistent across both `SWE-bench` batches (`swebench-v1` + `swebench-v2`):**
   - `80.00%` Line-Match Recall on **both** `swebench-v1` (15 Python PRs) and `swebench-v2` (25 multi-language PRs across Python, JS, TS, and Java), with `85.7%–88.9%` Precision.
