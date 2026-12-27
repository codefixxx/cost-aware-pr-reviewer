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
    if ext == ".py":
        spans = _extract_python_spans(file_source, target_lines)
    elif ext in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".java"}:
        spans = _extract_brace_spans(lines, target_lines)
    else:
        spans = []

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
