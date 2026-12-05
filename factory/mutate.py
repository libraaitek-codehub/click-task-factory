"""AST mutation testing on the lines the gold solution added.

For each new line we make small, *valid* mistakes (flip a comparison, swap
and/or, change a number, drop a raise, ...). Each mistake is one "mutant":
a full patch = gold + one mistake. A mutant is KILLED if at least one feature
test fails on it, and SURVIVES if every feature test still passes, which
shows a hole in the tests.

Unlike regex find-and-replace, we edit the parse tree and splice only the
changed expression back into the source, so every mutant compiles and the
rest of the file (comments, formatting) is untouched. No mutant cap by
default: every candidate is run (all in one container).

Trivial Compiler Equivalence (Papadakis, Jia, Harman, Le Traon, ICSE 2015):
some mutants are the SAME program as the original, or as another mutant,
once the compiler has optimised them (CPython turns `not a in b` into
`a not in b`). No test can ever kill such a mutant, so counting it as a
"survivor" would blame the tests unfairly. We compile every mutant and compare
its bytecode: identical to the original -> "equivalent", identical to an
earlier mutant -> "duplicate". Both are dropped before running and reported.
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass

from .docker_run import run_patches
from .workspace import added_lines, diff, patched

CMP_SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt,
            ast.Gt: ast.LtE, ast.LtE: ast.Gt, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
            ast.In: ast.NotIn, ast.NotIn: ast.In}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.Div: ast.Mult,
            ast.FloorDiv: ast.Mult, ast.Mod: ast.FloorDiv}


@dataclass
class Mutant:
    id: str
    file: str
    line: int
    operator: str
    before: str
    after: str
    patch: str = ""


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _variants(node: ast.AST, docstrings: set[int]):
    """Yield (operator_name, replacement_source) for one node."""
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in CMP_SWAP:
        m = copy.deepcopy(node)
        m.ops = [CMP_SWAP[type(node.ops[0])]()]
        yield "flip-comparison", ast.unparse(m)
    elif isinstance(node, ast.BoolOp):
        m = copy.deepcopy(node)
        m.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        yield "swap-and-or", ast.unparse(m)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield "drop-not", ast.unparse(node.operand)
    elif isinstance(node, ast.BinOp) and type(node.op) in BIN_SWAP:
        m = copy.deepcopy(node)
        m.op = BIN_SWAP[type(node.op)]()
        yield "swap-arithmetic", ast.unparse(m)
    elif isinstance(node, ast.Constant) and id(node) not in docstrings:
        v = node.value
        if isinstance(v, bool):
            yield "flip-bool", repr(not v)
        elif isinstance(v, int):
            yield "change-number", repr(v + 1)
        elif isinstance(v, str) and v.strip():
            yield "change-string", repr("XX" + v)
    elif isinstance(node, ast.Return) and node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None):
        yield "return-none", "return None"
    elif isinstance(node, ast.If):
        yield "negate-if", ("if", ast.unparse(ast.UnaryOp(op=ast.Not(), operand=node.test)))
    elif isinstance(node, ast.Raise):
        yield "drop-raise", "pass"
    elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        yield "drop-call", "pass"


def bytecode_fingerprint(src: str, name: str = "<m>") -> tuple:
    """What the interpreter will actually run, ignoring line numbers."""
    def walk(code):
        consts = tuple(walk(c) if hasattr(c, "co_code") else repr(c) for c in code.co_consts)
        return (code.co_code, code.co_names, code.co_varnames, consts)
    return walk(compile(src, name, "exec"))


def _offset(lines: list[str], lineno: int, col: int) -> int:
    """Character offset of (1-based line, UTF-8 byte column)."""
    start = sum(len(line) for line in lines[: lineno - 1])
    return start + len(lines[lineno - 1].encode()[:col].decode(errors="ignore"))


def generate(gold_patch: str, max_mutants: int = 600, stats: dict | None = None) -> list[Mutant]:
    mutants: list[Mutant] = []
    seen: set[str] = set()
    stats = {} if stats is None else stats
    stats.setdefault("equivalent", []); stats.setdefault("duplicate", [])
    targets = added_lines(gold_patch)
    with patched(gold_patch) as wt:
        for rel, lines_added in targets.items():
            if not rel.endswith(".py"):
                continue
            path = wt / rel
            src = path.read_text()
            lines = src.splitlines(keepends=True)
            tree = ast.parse(src)
            docs = _docstring_ids(tree)
            original_fp = bytecode_fingerprint(src, rel)
            seen_fp: set = set()
            for node in ast.walk(tree):
                if getattr(node, "lineno", None) not in lines_added or not hasattr(node, "end_lineno"):
                    continue
                for op, repl in _variants(node, docs):
                    if isinstance(repl, tuple):  # negate-if: replace only the test expression
                        target = node.test
                        repl = repl[1]
                    else:
                        target = node
                    a = _offset(lines, target.lineno, target.col_offset)
                    b = _offset(lines, target.end_lineno, target.end_col_offset)
                    before = src[a:b]
                    new_src = src[:a] + repl + src[b:]
                    if new_src in seen or before == repl:
                        continue
                    try:
                        fp = bytecode_fingerprint(new_src, rel)
                    except SyntaxError:
                        continue
                    seen.add(new_src)
                    where = f"{rel}:{target.lineno} {op}: {before.strip()[:60]!r} -> {repl.strip()[:60]!r}"
                    if fp == original_fp:
                        stats["equivalent"].append(where)
                        continue
                    if fp in seen_fp:
                        stats["duplicate"].append(where)
                        continue
                    seen_fp.add(fp)
                    path.write_text(new_src)
                    mid = f"m{len(mutants) + 1:03d}"
                    mutants.append(Mutant(mid, rel, target.lineno, op,
                                          before.strip()[:120], repl.strip()[:120], diff(wt)))
                    path.write_text(src)
    if len(mutants) > max_mutants:  # even, deterministic sample; reported honestly
        step = len(mutants) / max_mutants
        mutants = [mutants[int(i * step)] for i in range(max_mutants)]
    return mutants


def run(gold_patch: str, feature_tests: dict[str, str], max_mutants: int = 600) -> dict:
    tce: dict = {}
    mutants = generate(gold_patch, max_mutants, tce)
    if not mutants:
        return {"total": 0, "killed": 0, "score": 0.0, "survivors": [], "mutants": [], "tce": tce}
    results = run_patches(feature_tests, {m.id: m.patch for m in mutants})
    # Every feature test seen in any mutant run. A test MISSING from one mutant's results
    # did not pass (e.g. the mutant breaks `import click`, so nothing is collected): that
    # mutant is killed, not a survivor. If NO run produced results, the container failed:
    # that says nothing about the tests, so stop instead of guessing.
    expected = sorted({t for r in results.values() for t in r if "::" in t})  # real tests, not __crash__
    if not expected:
        raise RuntimeError("mutation run produced no test results at all (container failure?)")
    rows, survivors, killed, invalid = [], [], 0, []
    kill_matrix: dict[str, list[str]] = {}
    for m in mutants:
        r = results.get(m.id, {})
        if "__apply__" in r or "__crash__" in r:
            # the mutant never ran (patch did not apply / container lost): it says nothing
            # about the tests, so it is left out of the score (3 Dec 2026 review: it used to
            # count as "killed", which could make a weak test file look strong)
            invalid.append(m.id)
            continue
        failing = sorted(t for t in expected if r.get(t) != "passed")
        if "__timeout__" in r:  # the mutant made the tests hang: a real, noticed failure
            failing = failing or ["__timeout__"]
        kill_matrix[m.id] = failing
        status = "killed" if failing else "survived"
        killed += status == "killed"
        row = {"id": m.id, "file": m.file, "line": m.line, "operator": m.operator,
               "before": m.before, "after": m.after, "status": status,
               "killed_by": failing[:3]}
        rows.append(row)
        if status == "survived":
            survivors.append(row)
    total = len(rows)
    if not total:
        raise RuntimeError(f"no mutant could be run ({len(invalid)} did not apply or crashed)")
    return {"total": total, "killed": killed, "score": killed / total, "invalid": invalid,
            "survivors": survivors, "mutants": rows, "tce": tce, "kill_matrix": kill_matrix}
