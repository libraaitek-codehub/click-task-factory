"""Scratch copies of click at the base commit, and the edit format models use.

Models never write diffs (they get line numbers wrong). They return
search/replace edits:

    {"file": "src/click/types.py", "search": "<exact old text>", "replace": "<new text>"}

An empty "search" creates a new file. We apply the edits to a fresh git
worktree and let git produce the real diff.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .config import BASE_COMMIT, REPO, SRC


class EditError(ValueError):
    pass


def git(*args: str, cwd: Path, check: bool = True, input: str | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, input=input)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


@contextmanager
def worktree():
    """A throwaway checkout of click at BASE_COMMIT."""
    tmp = Path(tempfile.mkdtemp(prefix="click-wt-"))
    path = tmp / "repo"
    git("worktree", "add", "--detach", "--quiet", str(path), BASE_COMMIT, cwd=REPO)
    try:
        yield path
    finally:
        git("worktree", "remove", "--force", str(path), cwd=REPO, check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def apply_edits(root: Path, edits: list[dict]) -> list[str]:
    """Apply search/replace edits; return the files touched. Raises EditError with a precise reason."""
    touched: list[str] = []
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict):  # a model answer like ["text"] must become a repairable error
            raise EditError(f"edit {i}: expected an object with file/search/replace, got {type(e).__name__}")
        rel = e.get("file", "")
        if not rel.startswith(SRC + "/") or ".." in rel:
            raise EditError(f"edit {i}: file must be under {SRC}/, got {rel!r}")
        path = root / rel
        search, replace = e.get("search", ""), e.get("replace", "")
        if not search:
            if path.exists():
                raise EditError(f"edit {i}: {rel} already exists; use a search block to change it")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(replace)
        else:
            if not path.exists():
                raise EditError(f"edit {i}: {rel} does not exist")
            text = path.read_text()
            count = text.count(search)
            if count > 1:
                raise EditError(f"edit {i}: search text appears {count} times in {rel}; make it unique "
                                f"by adding a nearby line that differs. The matches are at:\n"
                                f"{_occurrences(text, search)}")
            if count == 1:
                path.write_text(text.replace(search, replace, 1))
            else:
                # Small models often get indentation or trailing spaces slightly wrong.
                span = fuzzy_find(text, search)
                if span is None:
                    trimmed = trim_unchanged_context(text, search, replace)
                    if trimmed:
                        search, replace = trimmed
                        span = fuzzy_find(text, search) if text.count(search) != 1 else (
                            text.index(search), text.index(search) + len(search))
                if span is None:
                    raise EditError(f"edit {i}: search text not found in {rel}:\n{search[:300]}\n"
                                    f"Closest lines in the file:\n{closest_lines(text, search)}")
                a, b = span
                path.write_text(text[:a] + replace + text[b:])
        if rel not in touched:
            touched.append(rel)
    return touched


def _occurrences(text: str, search: str, context: int = 2, limit: int = 3) -> str:
    """Line numbers and a little context around each place `search` occurs, so the model can
    pick a line that tells them apart (seen live: 'appears 2 times' repeated until it gave up)."""
    lines = text.splitlines()
    out, start = [], 0
    while len(out) < limit:
        k = text.find(search, start)
        if k < 0:
            break
        ln = text.count("\n", 0, k)  # 0-based first line of the match
        lo, hi = max(0, ln - context), min(len(lines), ln + search.count("\n") + 1 + context)
        out.append(f"--- match at line {ln + 1}:\n" + "\n".join(lines[lo:hi]))
        start = k + 1
    return "\n".join(out)


def trim_unchanged_context(text: str, search: str, replace: str) -> tuple[str, str] | None:
    """Repair a search block that crosses a hidden gap of a shortened file view.

    Seen live (2 Dec 2026): the model saw `_HELP_OPTION_STORAGE_NAME = ...` and,
    because the code between was shortened away, `class Context:` right after it.
    It wrote search = "<constant>\n\n\nclass Context:" and replace = "<constant>
    <new code>\n\nclass Context:". That block does not exist in the real file, but its
    INTENT is clear: insert code after the constant; `class Context:` is only unchanged
    context. So: drop leading and trailing lines that are identical in search and
    replace (unchanged context) one at a time, and accept the first trimmed search that
    matches the file exactly once. The remaining search must keep a non-blank line,
    so the edit stays anchored. Nothing that the model wanted to change is dropped.
    """
    s_lines = search.splitlines(keepends=True)
    r_lines = replace.splitlines(keepends=True)
    if not s_lines or not r_lines:
        return None
    candidates = []
    # trailing context
    a, b = list(s_lines), list(r_lines)
    while len(a) > 1 and b and a[-1].strip() == b[-1].strip():
        a, b = a[:-1], b[:-1]
        candidates.append(("".join(a), "".join(b)))
    # leading context (on the original and on each trailing-trimmed version)
    for sa, rb in [(search, replace)] + list(candidates):
        a, b = sa.splitlines(keepends=True), rb.splitlines(keepends=True)
        while len(a) > 1 and b and a[0].strip() == b[0].strip():
            a, b = a[1:], b[1:]
            candidates.append(("".join(a), "".join(b)))
    for cs, cr in candidates:
        if not cs.strip():
            continue
        if text.count(cs) == 1 or fuzzy_find(text, cs) is not None:
            return cs, cr
    return None


def _norm(line: str) -> str:
    return " ".join(line.split())


def fuzzy_find(text: str, search: str) -> tuple[int, int] | None:
    """Find `search` ignoring whitespace differences, as whole lines. Returns a unique char span."""
    want = [_norm(x) for x in search.strip("\n").splitlines()]
    want = [w for w in want if w] or [""]
    lines = text.splitlines(keepends=True)
    norm = [_norm(x) for x in lines]
    hits = []
    for start in range(len(lines)):
        j, k = start, 0
        while j < len(lines) and k < len(want):
            if not norm[j]:          # skip blank lines in the file
                j += 1
                continue
            if norm[j] != want[k]:
                break
            j, k = j + 1, k + 1
        if k == len(want) and norm[start]:
            hits.append((start, j))
    if len(hits) != 1:
        return None
    s0, s1 = hits[0]
    a = sum(len(x) for x in lines[:s0])
    return a, a + sum(len(x) for x in lines[s0:s1])


def closest_lines(text: str, search: str, n: int = 6) -> str:
    """Show where the model probably meant, to make the repair prompt precise."""
    import difflib
    first = next((x for x in search.splitlines() if x.strip()), "")
    lines = text.splitlines()
    best = difflib.get_close_matches(first, lines, n=1, cutoff=0.5)
    if not best:
        return "(no similar line)"
    k = lines.index(best[0])
    return "\n".join(lines[max(0, k - 1):k + n])


def diff(root: Path) -> str:
    git("add", "-A", cwd=root)
    return git("diff", "--cached", "--binary", BASE_COMMIT, "--", SRC, cwd=root)


def edits_to_patch(edits: list[dict]) -> tuple[str, list[str]]:
    with worktree() as wt:
        touched = apply_edits(wt, edits)
        check_syntax(wt, touched)
        return diff(wt), touched


def check_syntax(root: Path, files: list[str]) -> None:
    for rel in files:
        if rel.endswith(".py"):
            try:
                compile((root / rel).read_text(), rel, "exec")
            except SyntaxError as err:
                raise EditError(f"syntax error in {rel} line {err.lineno}: {err.msg}") from err


def patch_files(patch: str) -> list[str]:
    return [line[6:] for line in patch.splitlines() if line.startswith("+++ b/")]


def added_lines(patch: str) -> dict[str, set[int]]:
    """Line numbers (in the new file) added by a unified diff, per file."""
    out: dict[str, set[int]] = {}
    current, new_line = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            out.setdefault(current, set())
        elif line.startswith("@@"):
            # @@ -a,b +c,d @@
            plus = line.split("+", 1)[1].split(" ", 1)[0]
            new_line = int(plus.split(",")[0])
        elif current and line.startswith("+") and not line.startswith("+++"):
            out[current].add(new_line)
            new_line += 1
        elif current and line.startswith("-") and not line.startswith("---"):
            pass
        elif current and not line.startswith("\\"):
            new_line += 1
    return out


def count_added(patch: str) -> int:
    return sum(1 for line in patch.splitlines()
               if line.startswith("+") and not line.startswith("+++") and line[1:].strip())


@contextmanager
def patched(patch: str):
    """A worktree with the patch applied (for mutation and ablation)."""
    with worktree() as wt:
        if patch.strip():
            git("apply", "--whitespace=nowarn", "-", cwd=wt, input=patch)
        yield wt
