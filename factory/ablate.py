"""Rule ablation: "remove one requirement, its tests must notice".

The gold solution marks the code that implements each numbered rule with a
trailing comment, e.g.

        if step > max - min:  # [rule R8]

For rule N we replace every statement marked [rule RN] with `pass`
(deterministically, through the AST, no AI) and run the feature tests.
Tests named test_rN_... must fail; if none do, rule N is not really tested.

This models the most common agent mistake: forgetting one requirement.
"""

from __future__ import annotations

import ast
import re

from .docker_run import run_patches
from .workspace import diff, patched

MARK = re.compile(r"#\s*\[rule\s+(R\d+)\]")
TEST_RULES = re.compile(r"_r(\d+)(?=_)")


def rule_marks(gold_patch: str) -> dict[str, list[tuple[str, int]]]:
    """{rule_id: [(file, line), ...]} from the added lines of the gold patch."""
    marks: dict[str, list[tuple[str, int]]] = {}
    current, new_line = None, 0
    for line in gold_patch.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("@@"):
            new_line = int(line.split("+", 1)[1].split(" ", 1)[0].split(",")[0])
        elif current and line.startswith("+") and not line.startswith("+++"):
            for rid in MARK.findall(line):
                marks.setdefault(rid, []).append((current, new_line))
            new_line += 1
        elif current and not line.startswith("-") and not line.startswith("\\"):
            new_line += 1
    return marks


def tests_for_rule(test_ids: list[str], rule: str) -> list[str]:
    n = rule.lstrip("R")
    return [t for t in test_ids if n in TEST_RULES.findall(t.split("::")[-1].split("[")[0] + "_")]


def _blank_statements(src: str, lines: set[int]) -> str:
    """Replace each statement that starts on one of `lines` with `pass` (keeps indentation)."""
    tree = ast.parse(src)
    src_lines = src.splitlines()
    starts = {n.lineno for n in ast.walk(tree) if isinstance(n, ast.stmt)}
    # A marker on its own comment line ("# [rule R1] ...") belongs to the NEXT statement.
    # Seen live (2 Dec, Claude Haiku 5.5): every marker was written that way, nothing was
    # blanked, the code stayed identical, and the rule was wrongly reported "missed".
    lines = set(lines)
    for ln in sorted(lines):
        if ln in starts or not (0 < ln <= len(src_lines)) or not src_lines[ln - 1].strip().startswith("#"):
            continue
        nxt = ln + 1
        while nxt <= len(src_lines) and (not src_lines[nxt - 1].strip() or src_lines[nxt - 1].strip().startswith("#")):
            nxt += 1
        if nxt in starts:
            lines.add(nxt)
    spans = []
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and node.lineno in lines:
            spans.append((node.lineno, node.end_lineno, node.col_offset))
    # outermost first, drop nested spans
    spans.sort(key=lambda s: (s[0], -s[1]))
    kept, last_end = [], 0
    for s in spans:
        if s[0] > last_end:
            kept.append(s)
            last_end = s[1]
    out = src.splitlines(keepends=True)
    for start, end, col in reversed(kept):
        out[start - 1:end] = [" " * col + "pass\n"]
    return "".join(out)


def ablation_patches(gold_patch: str) -> dict[str, str]:
    patches = {}
    for rule, places in sorted(rule_marks(gold_patch).items()):
        with patched(gold_patch) as wt:
            by_file: dict[str, set[int]] = {}
            for f, ln in places:
                by_file.setdefault(f, set()).add(ln)
            ok, changed = True, False
            for f, lns in by_file.items():
                p = wt / f
                old_src = p.read_text()
                new = _blank_statements(old_src, lns)
                try:
                    compile(new, f, "exec")
                except SyntaxError:
                    ok = False
                    break
                changed |= new != old_src
                p.write_text(new)
            if ok and changed:  # an ablation that changes nothing proves nothing: leave it out
                patches[rule] = diff(wt)
    return patches


def run(gold_patch: str, feature_tests: dict[str, str], rule_ids: list[str],
        feature_test_ids: list[str]) -> dict:
    patches = ablation_patches(gold_patch)
    results = run_patches(feature_tests, patches) if patches else {}
    per_rule = {}
    for rule in rule_ids:
        tagged = tests_for_rule(feature_test_ids, rule)
        if rule not in patches:
            per_rule[rule] = {"status": "no-marked-code", "tagged_tests": len(tagged)}
            continue
        r = results.get(rule, {})
        if "__apply__" in r or "__crash__" in r:  # never ran: no evidence either way
            per_rule[rule] = {"status": "not-run", "tagged_tests": len(tagged)}
            continue
        failing_tagged = [t for t in tagged if r.get(t) != "passed"]
        failing_any = [t for t, v in r.items() if v != "passed"]
        per_rule[rule] = {
            "status": "caught" if failing_tagged else ("caught-by-other-rule" if failing_any else "missed"),
            "tagged_tests": len(tagged), "tagged_failing": len(failing_tagged),
            "any_failing": len(failing_any),
        }
    caught = sum(v["status"] == "caught" for v in per_rule.values())
    return {"per_rule": per_rule, "caught": caught, "total": len(rule_ids),
            "patches": patches}


def partial_patches(result: dict, n_feature_tests: int, limit: int = 3) -> list[str]:
    """Ablations that break SOME but not all feature tests, fewest broken first (for the
    partial-credit probe). Ablation runs only the feature tests, so a candidate may still
    break an OLD test (reward 0, correctly): the probe tries the next one (3 Dec 2026)."""
    ranked = sorted((row.get("any_failing", 0), rule) for rule, row in result["per_rule"].items()
                    if rule in result["patches"] and 0 < row.get("any_failing", 0) < n_feature_tests)
    return [result["patches"][rule] for _, rule in ranked[:limit]]


def partial_patch(result: dict, n_feature_tests: int) -> str | None:
    """The first partial-credit candidate (kept for older callers)."""
    found = partial_patches(result, n_feature_tests)
    return found[0] if found else None
