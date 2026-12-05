"""A compact map of click's source code, built with Python's ast module.

The proposal prompt gets this map (signatures only, a few thousand tokens)
instead of the whole repository, which keeps free-tier token limits happy.
Later steps get the *full* text of only the files a feature touches.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .config import REPO, SRC as _SRC_REL, TESTS_DIR

SRC = REPO / _SRC_REL


def _sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = ast.unparse(node.args)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"def {node.name}({args}){ret}"


def module_outline(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    lines: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            lines.append(f"class {node.name}({bases}):  # line {node.lineno}")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    not item.name.startswith("_") or item.name in ("__init__", "__call__")
                ):
                    lines.append(f"    {_sig(item)}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            lines.append(f"{_sig(node)}  # line {node.lineno}")
    return lines


def repo_outline(max_sig_len: int = 160) -> str:
    """Text outline of every public class/function in the package."""
    out = []
    for path in sorted(SRC.glob("*.py")):
        if path.name.startswith("_") and path.name != "__init__.py":
            continue
        n = len(path.read_text().splitlines())
        out.append(f"### {_SRC_REL}/{path.name}  ({n} lines)")
        for line in module_outline(path):
            out.append(line if len(line) <= max_sig_len else line[: max_sig_len - 3] + "...")
    return "\n".join(out)


def public_names() -> set[str]:
    """Every identifier defined anywhere in click's source (for the novelty gate)."""
    names: set[str] = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.arg):
                names.add(node.arg)
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
                names.add(node.attr)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                names.add(node.id)
    return names


def name_in_source(name: str, root: Path) -> bool:
    """True if `name` appears as a whole word in any .py file under root/src."""
    pat = re.compile(rf"\b{re.escape(name)}\b")
    return any(pat.search(p.read_text(errors="ignore")) for p in (root / _SRC_REL).rglob("*.py"))


def read_files(rel_paths: list[str], root: Path = REPO) -> str:
    """Full text of the given repo files, each under a header, for prompts."""
    parts = []
    for rel in rel_paths:
        p = root / rel
        if p.exists():
            parts.append(f"===== {rel} =====\n{p.read_text()}")
    return "\n\n".join(parts)


def test_style_example() -> str:
    """A short real test from click, so generated tests look like the project's own."""
    tests = REPO / TESTS_DIR
    pick = tests / "test_options.py"  # click's; for other repos the biggest test file
    if not pick.exists():
        files = sorted(tests.rglob("test_*.py"), key=lambda p: p.stat().st_size, reverse=True)
        if not files:
            return ""
        pick = files[0]
    return "\n".join(pick.read_text(errors="ignore").splitlines()[:60])


SMALL_NODE_LINES = 60


def focused_source(path: Path, wheres: list[str], max_full_lines: int = 700) -> str:
    """Jugaad for small context windows: show big files only where the plan says to work.

    Small files are returned whole. For a big file (core.py is ~3,000 lines) we keep:
      - the import block at the top,
      - the FULL source of every top-level class/function the plan mentions
        (e.g. "Option.__init__" -> class Option),
      - a one-line outline of everything else.
    The kept parts are exact copies, so `search` blocks copied from them still match.
    """
    text = path.read_text()
    lines = text.splitlines(keepends=True)
    if len(lines) <= max_full_lines:
        return text
    wanted = {w.replace("click.", "").split(".")[0].split("(")[0].strip() for w in wheres if w}
    tree = ast.parse(text)
    top_names = {n.name for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    if not wanted & top_names:  # the plan did not name anything we can find: be safe, show it all
        return text
    first_def = next((n.lineno for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))), 1)
    parts = ["".join(lines[: first_def - 1]), "\n# ... (file shortened: only the parts the plan needs are shown in full)\n"]
    # `shown_to` = last file line already copied. While nothing is hidden, the text is
    # copied straight from the file INCLUDING the blank lines and comments between nodes,
    # so a search block that spans two neighbouring shown nodes still matches exactly.
    shown_to = first_def - 1
    for node in tree.body:
        if node.lineno < first_def:
            continue  # already in the import block above
        is_def = isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        start = min([d.lineno for d in node.decorator_list] + [node.lineno]) if is_def else node.lineno
        # small nodes (enums, helpers, module constants) are cheap to show in full; models edit
        # them often and otherwise write their text from memory (seen live: ParameterSource)
        show = (is_def and node.name in wanted) or node.end_lineno - start + 1 <= SMALL_NODE_LINES
        if show:
            parts.append("".join(lines[shown_to: node.end_lineno]))
            shown_to = node.end_lineno
        else:
            head = lines[node.lineno - 1].strip() if is_def else ""
            parts.append(f"\n# (not shown: lines {start}-{node.end_lineno} hidden; a search block must not "
                         f"cross this line) {head}\n")
            shown_to = node.end_lineno
    return "".join(parts)
