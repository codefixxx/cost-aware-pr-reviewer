import ast
import re
from pathlib import PurePosixPath

_FUNC_DECL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:function\s+\w+|func\s+|"
    r"(?:public|private|protected|static|final|override|\s)*[\w<>\[\]]+\s+\w+\s*\(|"
    r"(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?\()"
)


def _format_numbered_lines(lines: list[str], start_line: int, end_line: int) -> str:
    clipped_start = max(1, start_line)
    clipped_end = min(len(lines), end_line)
    return "\n".join(
        f"{ln}: {lines[ln - 1]}" for ln in range(clipped_start, clipped_end + 1)
    )


def _extract_python_spans(source: str, target_lines: set[int]) -> list[tuple[int, int]]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    spans: list[tuple[int, int]] = []
    for target in sorted(target_lines):
        best_span: tuple[int, int] | None = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start = getattr(node, "lineno", None)
                end = getattr(node, "end_lineno", None)
                if (
                    start is not None
                    and end is not None
                    and start <= target <= end
                    and (best_span is None or (end - start) < (best_span[1] - best_span[0]))
                ):
                    best_span = (start, end)
        if best_span is not None and best_span not in spans:
            spans.append(best_span)
    return spans


def _extract_brace_spans(lines: list[str], target_lines: set[int]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    n = len(lines)
    for target in sorted(target_lines):
        if target < 1 or target > n:
            continue
        start_idx = None
        for idx in range(target - 1, max(-1, target - 80), -1):
            if _FUNC_DECL_RE.match(lines[idx]):
                start_idx = idx
                break
        if start_idx is None:
            continue

        depth = 0
        seen_brace = False
        end_idx = min(n - 1, start_idx + 80)
        for idx in range(start_idx, min(n, start_idx + 120)):
            depth += lines[idx].count("{")
            if "{" in lines[idx]:
                seen_brace = True
            depth -= lines[idx].count("}")
            if seen_brace and depth <= 0:
                end_idx = idx
                break
        span = (start_idx + 1, end_idx + 1)
        if span[0] <= target <= span[1] and span not in spans:
            spans.append(span)
    return spans


def extract_enclosing_contexts(
    file_path: str,
    file_source: str,
    target_lines: set[int],
    *,
    max_chars: int = 2400,
    fallback_radius: int = 12,
) -> list[str]:
    """Extract enclosing function/block snippets for changed lines, bounded by max_chars."""
    if not file_source or not target_lines:
        return []

    lines = file_source.splitlines()
    if not lines:
        return []

    ext = PurePosixPath(file_path.replace("\\", "/")).suffix.lower()
    spans: list[tuple[int, int]] = []
    if ext == ".py":
        spans = _extract_python_spans(file_source, target_lines)
    elif ext in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".java"}:
        spans = _extract_brace_spans(lines, target_lines)

    if not spans:
        min_ln = min(target_lines)
        max_ln = max(target_lines)
        spans = [(max(1, min_ln - fallback_radius), min(len(lines), max_ln + fallback_radius))]

    snippets: list[str] = []
    remaining = max_chars
    for start_ln, end_ln in spans:
        block = _format_numbered_lines(lines, start_ln, end_ln)
        if not block:
            continue
        if len(block) > remaining:
            if remaining < 120:
                break
            block = block[:remaining].rstrip() + "\n... [truncated]"
        snippets.append(block)
        remaining -= len(block)
        if remaining <= 0:
            break
    return snippets


_SYMBOL_DEF_RE = re.compile(
    r"(?:def|async\s+def|function|func)\s+([A-Za-z_]\w*)\s*\("
)


def extract_modified_symbols(patch: str | None) -> list[str]:
    """Extract function/method names defined or modified in a unified diff patch."""
    if not patch:
        return []
    symbols: list[str] = []
    for line in patch.splitlines():
        if line.startswith(("@@ ", "+", "-")) and not line.startswith(("+++ ", "--- ")):
            for match in _SYMBOL_DEF_RE.finditer(line):
                name = match.group(1)
                if name not in symbols and not name.startswith("__"):
                    symbols.append(name)
    return symbols


def extract_caller_contexts(
    modified_symbols: list[str],
    repo_files: dict[str, str],
    *,
    excluded_paths: set[str] | None = None,
    max_chars: int = 2000,
    max_callers: int = 3,
    context_radius: int = 4,
) -> list[str]:
    """Extract bounded 1-hop call-site windows for modified symbols across repo files."""
    if not modified_symbols or not repo_files or max_chars <= 0 or max_callers <= 0:
        return []

    excluded = excluded_paths or set()
    call_patterns = [
        (sym, re.compile(rf"\b{re.escape(sym)}\s*\("))
        for sym in modified_symbols
    ]

    # Prioritize source files over test files so capping never crowds out production callers.
    ordered_paths = sorted(
        (p for p in repo_files if p not in excluded),
        key=lambda p: ("test" in p.lower(), p),
    )

    snippets: list[str] = []
    remaining = max_chars
    for path in ordered_paths:
        if len(snippets) >= max_callers:
            break
        source = repo_files[path]
        lines = source.splitlines()
        if not lines:
            continue
        for idx, line_text in enumerate(lines, start=1):
            if len(snippets) >= max_callers:
                break
            stripped = line_text.lstrip()
            if stripped.startswith(("#", "//", "/*", "*")):
                continue
            for sym, pat in call_patterns:
                if not pat.search(line_text):
                    continue
                if re.search(rf"\b(?:def|function|func)\s+{re.escape(sym)}\b", line_text):
                    continue
                window = _format_numbered_lines(lines, idx - context_radius, idx + context_radius)
                block = f"--- CALLER ({sym}) in {path}:{idx} ---\n{window}"
                if len(block) > remaining:
                    if remaining < 120:
                        return snippets
                    block = block[:remaining].rstrip() + "\n... [truncated]"
                snippets.append(block)
                remaining -= len(block)
                break
            if remaining <= 0:
                return snippets
    return snippets
