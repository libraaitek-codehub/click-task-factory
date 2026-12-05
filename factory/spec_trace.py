"""Spec-trace check: every hidden test must be traceable to the written spec.

Why (real audits of public benchmarks):
  OpenAI's audit of SWE-bench Verified (Feb 2026) found 59.4% of the hard
  problems it re-checked had flawed tests or descriptions. The two biggest
  kinds were:
    - NARROW tests (35.5%): the test demands an implementation detail the
      description never states, e.g. it imports a helper function by a name
      the description never mentions (pylint-dev__pylint-4551).
    - WIDE tests (18.8%): the test checks behaviour the description never asks for.
  The later SWE-bench Pro audit (Jul 2026) adds a famous tiny example: the
  prompt showed one leading space, the hidden test expected two.

A model that fails such a task did not fail at coding: it failed to read our
mind. So we check, with no AI at all, two things in the test file:

  1. NAMES: every name the tests take from click (``from click.x import N``,
     ``click.N``, ``click.x.N``) must already exist in click 8.5.1 or be
     written in the instruction. A test needing an unstated name is "narrow".
  2. EXACT STRINGS: every string literal the tests compare against the output
     (inside ``assert``) should appear in the instruction or in click's own
     source (for example "Usage:" or "Error:"). A string from nowhere means
     the spec under-describes the expected output.

Names are a hard failure (the test writer is asked to fix them). Strings are
a soft flag (the task is labelled silver), because some strings are
legitimately built from parts.
"""

from __future__ import annotations

import ast
import functools
import re

from .config import PKG, REPO, SRC
from .repo_map import public_names

MIN_LITERAL = 6  # shorter strings ("a", "--x") are too generic to judge


@functools.lru_cache(maxsize=1)
def _click_text() -> str:
    return "\n".join(p.read_text(errors="ignore") for p in (REPO / SRC).rglob("*.py"))


@functools.lru_cache(maxsize=1)
def _known() -> frozenset[str]:
    return frozenset(public_names())


def _dotted(node: ast.AST) -> list[str]:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return parts[::-1]
    return []


def click_names_used(test_text: str) -> set[str]:
    """Names the tests take from the click package."""
    tree = ast.parse(test_text)
    aliases = {PKG}
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == PKG or a.name.startswith(PKG + "."):
                    aliases.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == PKG:
            for a in node.names:
                if a.name != "*":
                    used.add(a.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            chain = _dotted(node)
            if chain and chain[0] in aliases:
                used.update(chain[1:])
    return used


# methods whose string argument is an EXPECTED text, not an input: x.startswith("Usage:")
CHECK_METHODS = {"startswith", "endswith", "find", "rfind", "index", "rindex", "count", "__contains__"}


def _asserted_nodes(tree: ast.AST) -> list[ast.Constant]:
    """String constants inside assert statements that are EXPECTED values.
    An argument of a call inside the assert is an INPUT (`assert parse("dim,x") == ...`),
    except for check methods like `.startswith("Usage:")` (3 Dec 2026: inputs such as
    'colour=red' were reported as "strings not written in the spec")."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            inputs = {id(a) for call in ast.walk(node.test) if isinstance(call, ast.Call)
                      and not (isinstance(call.func, ast.Attribute) and call.func.attr in CHECK_METHODS)
                      for arg in [*call.args, *(k.value for k in call.keywords)] for a in ast.walk(arg)}
            for sub in ast.walk(node.test):
                if id(sub) in inputs or not (isinstance(sub, ast.Constant) and isinstance(sub.value, str)):
                    continue
                s = sub.value.strip()
                if len(s) >= MIN_LITERAL and re.search(r"[A-Za-z]", s):
                    out.append(sub)
    return out


def asserted_strings(test_text: str) -> set[str]:
    """String constants that appear inside assert statements as expected values."""
    return {n.value for n in _asserted_nodes(ast.parse(test_text))}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


PLACEHOLDER = re.compile(r"\{[^{}]*\}|<[A-Za-z_ -]+>")


def spec_templates(instruction: str) -> list[re.Pattern]:
    """Message templates in the spec, e.g. `{value} is not a valid step of {step}.`,
    turned into regexes where each placeholder matches any text."""
    pieces = (re.findall(r"`([^`]+)`", instruction)
              # quoted templates too: exactly '{value} is not a valid step of {step}.'
              + re.findall(r"'([^'\n]*\{[^'\n]*)'", instruction)
              + re.findall(r'"([^"\n]*\{[^"\n]*)"', instruction)
              + instruction.splitlines())
    out = []
    for piece in pieces:
        piece = piece.strip()
        if not PLACEHOLDER.search(piece) or len(PLACEHOLDER.sub("", piece).strip()) < MIN_LITERAL:
            continue
        parts = PLACEHOLDER.split(piece)
        out.append(re.compile(".+?".join(re.escape(x) for x in parts)))
    return out


def input_strings(test_text: str) -> set[str]:
    """The tests' own inputs: string constants outside asserts (file names, argv), plus the
    arguments of calls inside asserts (`assert resolve("no-such-codec") == "no-such-codec"`)."""
    tree = ast.parse(test_text)
    inside = {id(n) for n in _asserted_nodes(tree)}
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
            and isinstance(n.value, str) and id(n) not in inside and n.value.strip()}


def _explained_by_inputs(s: str, inputs: set[str]) -> bool:
    rest = s
    for x in sorted(inputs, key=len, reverse=True):
        rest = rest.replace(x, "")
    return len(re.findall(r"[A-Za-z0-9]", rest)) < MIN_LITERAL


def _template(piece: str, caps_are_placeholders: bool = False) -> re.Pattern | None:
    """A text with {x} / <x> / %s placeholders (and, in quoted spec text, NAME-style
    capitals) as a regex. Placeholders may be empty; a trailing one runs to the end."""
    pat = PLACEHOLDER.pattern + r"|%[sdr]|%\([a-z_]+\)[sdr]"
    if caps_are_placeholders:
        pat += r"|\b[A-Z]{2,}\b"
    parts = re.split(pat, piece)
    if len(parts) < 2 or len("".join(parts).strip()) < 4:
        return None
    body = ".*?".join(re.escape(x) for x in parts[:-1])
    return re.compile(body + (".*" if parts[-1] == "" else ".*?" + re.escape(parts[-1])), re.S)


@functools.lru_cache(maxsize=1)
def _click_strings() -> tuple[tuple[re.Pattern, ...], tuple[str, ...]]:
    """Message templates and literal strings from click's own source: output that click
    itself builds ("Error: Invalid value for '--n': ...", "Usage: cmd [OPTIONS]") is
    stated by click's existing behaviour, not something the spec must repeat."""
    templates, literals = [], set()
    for path in (REPO / SRC).rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(errors="ignore"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and 4 <= len(n.value) <= 120:
                t = _template(n.value)
                if t is not None:
                    templates.append(t)
                elif re.search(r"[A-Za-z]{3}", n.value):
                    literals.add(n.value.strip())
    return tuple(templates), tuple(sorted(literals, key=len, reverse=True))


def _longest_common(a: str, b: str) -> str:
    import difflib
    m = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    return a[m.a:m.a + m.size]


def explained(s: str, spec_tpls: list, inputs: set[str], use_click: bool = True) -> bool:
    """True when the asserted string s is fully accounted for by: templates from the spec,
    templates/fragments of the test's own inputs (a help text 'Owned by {org}.' rendered as
    'Owned by Acme.', or a truncated input 'Deploy th...'), and click's own messages."""
    rest = s
    input_tpls = [t for t in (_template(x) for x in inputs) if t is not None]
    click_tpls, click_lits = _click_strings() if use_click else ((), ())
    for t in list(spec_tpls) + input_tpls:
        rest = t.sub(" ", rest)
    for x in sorted(inputs, key=len, reverse=True):
        rest = rest.replace(x, " ")
    for x in inputs:                       # truncated or sliced inputs
        while len(x) >= MIN_LITERAL:
            common = _longest_common(rest, x)
            if len(common) < MIN_LITERAL:
                break
            rest = rest.replace(common, " ", 1)
    for t in click_tpls:
        if len(re.findall(r"[A-Za-z0-9]", rest)) < MIN_LITERAL:
            break
        rest = t.sub(" ", rest)
    for lit in click_lits:
        if lit and lit in rest:
            rest = rest.replace(lit, " ")
    return len(re.findall(r"[A-Za-z0-9]", rest)) < MIN_LITERAL


def _numbers(text: str) -> str:
    return re.sub(r"(?<![A-Za-z_])\d+(?:\.\d+)?(?![A-Za-z_])", "N", text)


def _abstract(text: str) -> str:
    """Replace concrete example values by markers: quoted values -> 'V', numbers -> N."""
    return _numbers(re.sub(r"'[^'\n]*'", "'V'", text))


def stated_by_example(s: str, spec: str, spec_abs: str, abs_tpls: list) -> bool:
    """True when the spec states the same message by EXAMPLE: the spec says
    "unknown file encoding: 'nope'" and the test expects "unknown file encoding: 'bogus-enc'".
    The fixed words must be identical (at least 8 letters); only quoted values, numbers and
    NAME-style placeholders may differ."""
    a = _abstract(s).strip()
    if len(re.findall(r"[A-Za-z]", re.sub(r"'V'|\bN\b", "", a))) < 8:
        return False
    # a whole message quoted in the spec ('empty item at position 2') differs only in numbers
    return (a in spec_abs or any(t.fullmatch(a) for t in abs_tpls)
            or _numbers(s).strip() in _numbers(spec))


def trace(instruction: str, test_text: str, known: frozenset[str] | None = None,
          click_text: str | None = None) -> dict:
    known = _known() if known is None else known
    click_text = _click_text() if click_text is None else click_text
    spec = instruction
    spec_norm = _norm(instruction)
    unknown_names = sorted(n for n in click_names_used(test_text)
                           if n not in known and not re.search(rf"\b{re.escape(n)}\b", spec))
    unstated = []
    whitespace_only = []
    templates = spec_templates(instruction)
    inputs = input_strings(test_text)
    spec_abs = _abstract(instruction)
    abs_tpls = [t for t in (_template(q, caps_are_placeholders=True) for q in
                            re.findall(r'"([^"\n]{6,})"|`([^`\n]{6,})`', spec_abs) for q in q if q) if t is not None]
    quoted_tpls = [t for t in (_template(q, caps_are_placeholders=True) for q in
                               re.findall(r"'([^'\n]{4,})'|\"([^\"\n]{4,})\"", instruction)
                               for q in q if q) if t is not None]
    for s in sorted(asserted_strings(test_text)):
        escaped = s.encode("unicode_escape").decode()  # a real tab in the test, '\\t' in the spec
        if (s in spec or s.strip() in spec or escaped in spec or escaped.strip() in spec
                or s.strip() in click_text or _explained_by_inputs(s, inputs)):
            continue
        if any(t.search(s) for t in templates) or any(t.fullmatch(s.strip()) for t in quoted_tpls):
            continue
        if stated_by_example(s, instruction, spec_abs, abs_tpls):
            continue
        if explained(s, templates + quoted_tpls, inputs, use_click=click_text is _click_text()
                     or click_text == ""):
            continue
        if _norm(s) and (_norm(s) in spec_norm):
            whitespace_only.append(s)  # same words, different spaces: the OpenLibrary trap
        else:
            unstated.append(s)
    return {"unknown_names": unknown_names, "unstated_strings": unstated,
            "whitespace_mismatch": whitespace_only,
            "ok": not unknown_names}


# ---------------------------------------------------------------- regression traps
MAX_TRAP_TESTS = 5  # more broken old tests than this = the solver is just wrong, not misled


def regression_trap_note(broken_old: list[str]) -> str:
    """A sentence for the spec when an independent solver passed the NEW tests
    but broke OLD ones.

    Found live on 2 Dec 2026: Gemini 3.6 Flash and Nemotron 3 Ultra (two model
    families) both passed 28/28 feature tests of the IntRange-step task and both
    added "step" to ``IntRange.to_info_dict()``, which breaks click's existing
    ``tests/test_info_dict.py``. Two independent solvers making the SAME change
    means the spec invited it (click's convention is to list every option in
    the info dict). The fix is to say plainly what must not change. Existing
    tests are public repo files, so naming them leaks nothing about the hidden
    feature tests.

    Returns "" when there is nothing to say or too many tests broke.
    """
    funcs = sorted({x.split("[", 1)[0] for x in broken_old})
    if not funcs or len(funcs) > MAX_TRAP_TESTS:
        return ""
    names = ", ".join(f"`{f}`" for f in funcs)
    return ("\n\n## Existing behaviour that must not change\n\n"
            f"- These existing click tests must keep passing unchanged: {names}. "
            "Do not change any existing public output (for example `to_info_dict()` "
            "results or existing messages) unless this description asks for it.\n")


# ------------------------------------------------ blinding for the inter-rater check
_RULE_REF = re.compile(r"\bR\d+\b")


def blind_rule_tags(test_text: str) -> tuple[str, dict[str, str]]:
    """Hide which rule each test belongs to, for the second rater.

    Found in our own review (2 Dec 2026): the auditor saw names like test_r3_..., so its
    "independent" rule label could simply be copied from the name, and Cohen's kappa
    came out as a meaningless 1.0. Like a blinded second opinion in medicine, the auditor
    now gets test_case01_..., with rule ids removed from comments and docstrings.
    Returns (blinded_text, {blinded_name: real_name})."""
    import ast
    import io
    import tokenize

    tree = ast.parse(test_text)
    names = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    doc_lines: set[int] = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                doc_lines.update(range(first.lineno, first.end_lineno + 1))
    lines = test_text.splitlines(keepends=True)
    edits = []  # (row, col_start, col_end, new_text)
    for tok in tokenize.generate_tokens(io.StringIO(test_text).readline):
        if tok.type == tokenize.COMMENT or (tok.type == tokenize.STRING and tok.start[0] in doc_lines):
            if _RULE_REF.search(tok.string) and tok.start[0] == tok.end[0]:
                edits.append((tok.start[0], tok.start[1], tok.end[1], _RULE_REF.sub("R?", tok.string)))
            elif _RULE_REF.search(tok.string):  # multi-line docstring: blank rule ids line by line
                for row in range(tok.start[0], tok.end[0] + 1):
                    lines[row - 1] = _RULE_REF.sub("R?", lines[row - 1])
    for row, a, b, new in sorted(edits, reverse=True):
        line = lines[row - 1]
        lines[row - 1] = line[:a] + new + line[b:]
    text = "".join(lines)
    back: dict[str, str] = {}
    for i, real in enumerate(names, 1):
        rest = re.sub(r"^test_(?:r\d+_)+", "", real)
        blind = f"test_case{i:02d}_{rest}" if rest != real else f"test_case{i:02d}"
        back[blind] = real
        text = re.sub(rf"\bdef {re.escape(real)}\(", f"def {blind}(", text)
    return text, back
