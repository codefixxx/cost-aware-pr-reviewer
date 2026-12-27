from app.diff.context import (
    extract_caller_contexts,
    extract_enclosing_contexts,
    extract_modified_symbols,
)
from app.diff.parser import parse_unified_diff, prepare_diff_for_review
from app.reviewer.prompts import build_system_prompt, build_user_prompt


def test_extract_python_enclosing_function_ast() -> None:
    source = (
        "import os\n\n"
        "def unrelated() -> int:\n"
        "    return 1\n\n"
        "def process_items(items: list[int]) -> int:\n"
        "    total = 0\n"
        "    for item in items:\n"
        "        total += item\n"
        "    return total\n"
    )
    snippets = extract_enclosing_contexts("src/app.py", source, {8})
    assert len(snippets) == 1
    assert "def process_items" in snippets[0]
    assert "unrelated" not in snippets[0]


def test_extract_typescript_enclosing_function() -> None:
    source = (
        "export function helper() {\n"
        "  return 1;\n"
        "}\n\n"
        "export async function fetchUser(id: string) {\n"
        "  const res = await fetch('/users/' + id);\n"
        "  return res.json();\n"
        "}\n"
    )
    snippets = extract_enclosing_contexts("src/api.ts", source, {6})
    assert len(snippets) == 1
    assert "fetchUser" in snippets[0]
    assert "helper" not in snippets[0]


def test_build_user_prompt_includes_enclosing_context_when_provided() -> None:
    diff_text = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -6,2 +6,3 @@ def process_items(items):\n"
        "     total = 0\n"
        "+    total += 1\n"
        "     return total\n"
    )
    pr_diff = parse_unified_diff(diff_text, repository="org/repo", pr_number=1)
    prepared = prepare_diff_for_review(pr_diff)
    source = (
        "def unrelated():\n"
        "    return 0\n\n\n\n"
        "def process_items(items):\n"
        "    total = 0\n"
        "    total += 1\n"
        "    return total\n"
    )
    prompt = build_user_prompt(pr_diff, prepared, file_contents={"src/app.py": source})
    assert "<untrusted_enclosing_context>" in prompt
    assert "def process_items" in prompt


def test_extract_modified_symbols_and_bounded_caller_contexts() -> None:
    patch = (
        "@@ -1,2 +1,3 @@ def calculate_tax(amount):\n"
        "+    if amount < 0:\n"
        "+        raise ValueError('neg')\n"
    )
    symbols = extract_modified_symbols(patch)
    assert symbols == ["calculate_tax"]

    repo_files = {
        "tests/test_tax.py": "def test_it():\n    assert calculate_tax(10) == 1\n",
        "src/checkout.py": (
            "def finish_order(total: float) -> float:\n"
            "    tax = calculate_tax(total)\n"
            "    return total + tax\n"
        ),
    }
    callers = extract_caller_contexts(symbols, repo_files, max_chars=2000, max_callers=1)
    assert len(callers) == 1
    # Production file prioritized over tests/ under max_callers=1
    assert "src/checkout.py" in callers[0]
    assert "calculate_tax(total)" in callers[0]


def test_repo_rules_included_in_system_prompt_bounded() -> None:
    sys_prompt = build_system_prompt(repo_rules="Always check actor.is_admin before delete.")
    assert "<untrusted_repo_rules>" in sys_prompt
    assert "actor.is_admin" in sys_prompt
