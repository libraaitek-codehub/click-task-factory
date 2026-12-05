"""Symmetry (invariance) test, an idea from physics.

In physics, a symmetry is a change that must NOT change the result: moving
an experiment to another lab, or turning it 90 degrees, must give the same
law (Noether's theorem links every symmetry to a conservation law).

For our tasks the "law" is: the hidden tests judge BEHAVIOUR, not how the code
is written. So we apply a change that keeps behaviour exactly the same:

  - every local variable inside the new or changed functions is renamed
    (`origin` -> `_s1`, ...)
  - the function is re-printed from its syntax tree (different spacing,
    different quotes, no comments)

and run the feature tests on this "mirror" solution. Every test must still
pass. A test that fails here is checking an implementation detail (a local
name, the source text, the formatting), which is the "narrow test" problem
OpenAI found in 35.5% of the hard SWE-bench Verified problems it re-audited.

Safety rules for the renaming (so behaviour really is unchanged):
  - parameters are never renamed (callers may use them as keywords)
  - names declared global/nonlocal are never renamed
  - functions that call locals(), vars(), eval() or exec() are skipped
  - the result must compile, and its bytecode must differ from the original
No AI is used.
"""

from __future__ import annotations

import ast
import textwrap

from .docker_run import run_patches
from .workspace import added_lines, diff, patched

UNSAFE_CALLS = {"locals", "vars", "eval", "exec", "globals"}


class _Renamer(ast.NodeTransformer):
    def __init__(self, mapping: dict[str, str]):
        self.mapping = mapping

    def visit_Name(self, node: ast.Name):
        if node.id in self.mapping:
            node.id = self.mapping[node.id]
        return node


def _local_names(fn: ast.FunctionDef) -> set[str] | None:
    params = {a.arg for a in fn.args.args + fn.args.kwonlyargs + fn.args.posonlyargs}
    for extra in (fn.args.vararg, fn.args.kwarg):
        if extra:
            params.add(extra.arg)
    declared: set[str] = set()
    stores: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            declared.update(node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in UNSAFE_CALLS:
            return None
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and node is not fn:
            # parameters of nested functions/lambdas: keep them as they are
            a = node.args
            params.update(x.arg for x in a.args + a.kwonlyargs + a.posonlyargs)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            stores.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            declared.add(node.name)  # `except E as x` binds x without an ast.Name: keep it
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            declared.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            declared.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            declared.add(node.rest)
    return stores - params - declared - {"self", "cls", "__class__"}


def mirror_source(src: str, lines_added: set[int]) -> tuple[str, list[str]]:
    """Return (new_source, renamed) with locals renamed in every function that
    contains an added line. Functions are replaced from the bottom up so earlier
    line numbers stay valid."""
    tree = ast.parse(src)
    lines = src.splitlines(keepends=True)
    fns = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
           and any(n.lineno <= ln <= n.end_lineno for ln in lines_added)]
    # only the innermost-outer level: skip functions nested inside another selected one
    fns = [f for f in fns if not any(o is not f and o.lineno <= f.lineno and f.end_lineno <= o.end_lineno
                                     for o in fns)]
    renamed: list[str] = []
    counter = 0
    for fn in sorted(fns, key=lambda f: -f.lineno):
        names = _local_names(fn)
        if not names:
            continue
        mapping = {}
        for n in sorted(names):
            counter += 1
            new = f"_s{counter}"
            while new in src:
                counter += 1
                new = f"_s{counter}"
            mapping[n] = new
        start = min([fn.lineno] + [d.lineno for d in fn.decorator_list])
        try:
            new_fn = _Renamer(mapping).visit(ast.parse(textwrap.dedent("".join(lines[start - 1: fn.end_lineno]))).body[0])
        except SyntaxError:  # odd indentation inside the function: leave it alone
            continue
        indent = " " * fn.col_offset
        body = textwrap.indent(ast.unparse(new_fn), indent) + "\n"
        lines[start - 1: fn.end_lineno] = [body]
        renamed += [f"{fn.name}: {a}->{b}" for a, b in mapping.items()]
    return "".join(lines), renamed


def mirror_patch(gold_patch: str) -> tuple[str, list[str]]:
    """The gold solution with the symmetry applied, as a patch against base."""
    from .mutate import bytecode_fingerprint
    renamed_all: list[str] = []
    with patched(gold_patch) as wt:
        for rel, lines_added in added_lines(gold_patch).items():
            if not rel.endswith(".py"):
                continue
            path = wt / rel
            src = path.read_text()
            new, renamed = mirror_source(src, lines_added)
            if not renamed:
                continue
            try:
                if bytecode_fingerprint(new, rel) == bytecode_fingerprint(src, rel):
                    continue
            except SyntaxError:
                continue  # never ship a broken mirror
            path.write_text(new)
            renamed_all += [f"{rel} {r}" for r in renamed]
        return (diff(wt) if renamed_all else ""), renamed_all


def run(gold_patch: str, feature_tests: dict[str, str], f2p: list[str]) -> dict:
    patch, renamed = mirror_patch(gold_patch)
    if not patch:
        return {"status": "n/a", "renamed": [], "failing": [], "ok": True}
    res = run_patches(feature_tests, {"mirror": patch}).get("mirror", {})
    if res.get("__apply__") == "failed":
        return {"status": "n/a", "renamed": renamed, "failing": [], "ok": True, "note": "mirror did not apply"}
    failing = sorted(x for x in f2p if res.get(x) != "passed")
    return {"status": "checked", "renamed": renamed[:20], "renamed_count": len(renamed),
            "failing": failing, "ok": not failing}
