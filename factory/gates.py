"""The proofreading stages. Each gate is cheap, independent, and throws away
one kind of error. Like kinetic proofreading in biology, stacking several
imperfect filters makes the final error rate very small, and the ledger
records how many candidates each stage removed (the "proofreading curve").

Each gate returns a Verdict(ok, kind, detail, data).
"""

from __future__ import annotations

import ast
import difflib
import re
from dataclasses import dataclass, field

from .ablate import tests_for_rule
from .config import REPO, REPO_MAIN, SRC, TESTS_DIR, Thresholds
from .docker_run import feature_ids, regression_ids, run_suite
from .repo_map import name_in_source
from .workspace import count_added, patch_files


LEAK_CHARS = 160  # a 160-character verbatim stretch is code, not a description


@dataclass
class Verdict:
    ok: bool
    kind: str = ""
    detail: str = ""
    data: dict = field(default_factory=dict)


# ---------------------------------------------------------------- static gates
def proposal_gate(p: dict, t: Thresholds) -> Verdict:
    rules = p.get("rules", [])
    inter = [r for r in rules if r.get("interacts_with_existing")]
    files = p.get("target_files", [])
    if len(rules) < t.min_rules:
        return Verdict(False, "too_small", f"{len(rules)} rules, need {t.min_rules}")
    if len(inter) < t.min_interaction_rules:
        return Verdict(False, "too_small", f"{len(inter)} interaction rules, need {t.min_interaction_rules}")
    if len(files) < t.min_target_files:
        return Verdict(False, "too_small", f"{len(files)} target files, need {t.min_target_files}")
    from .matrix import DIFFICULTY_LEVERS
    levers = [x for x in p.get("difficulty_levers", []) if x in DIFFICULTY_LEVERS]
    if len(levers) < t.min_difficulty_levers:
        return Verdict(False, "too_easy", f"{len(levers)} known difficulty levers {levers}, need "
                       f"{t.min_difficulty_levers} of {sorted(DIFFICULTY_LEVERS)}")
    missing = [f for f in files if not (REPO / f).exists() and not p.get("allow_new_files")]
    if missing:
        return Verdict(False, "bad_proposal", f"target files do not exist: {missing}")
    return Verdict(True)


def find_function(path: str):
    """'src/click/core.py::Parameter.consume_value' -> (file, ast node) in the base repo, or None."""
    if not isinstance(path, str) or "::" not in path:
        return None
    rel, qual = path.split("::", 1)
    f = REPO / rel.strip()
    if not rel.strip().startswith(SRC + "/") or not f.is_file():
        return None
    try:
        body = ast.parse(f.read_text()).body
    except SyntaxError:
        return None
    node = None
    for part in qual.strip().split("."):
        node = next((n for n in body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                     and n.name == part), None)
        if node is None:
            return None
        body = node.body
    return (rel.strip(), node) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else None


def hidden_paths_gate(p: dict, instruction: str, t: Thresholds) -> Verdict:
    """M72: the proposal must name >= t.min_hidden_paths EXISTING functions in >= 2 files that the
    feature must also work through, and the task text the agent sees must not name them.
    Each must be in target_files, so the writer edits (or at least reads) it."""
    hp = [h for h in (p.get("hidden_paths") or []) if isinstance(h, dict)]
    found, bad = [], []
    for h in hp:
        r = find_function(h.get("function", ""))
        (found if r else bad).append(h.get("function", "") if not r else (h["function"], r[0]))
    if bad:
        return Verdict(False, "hidden_paths", f"not an existing click function: {bad[:3]}")
    files = {f for _, f in found}
    if len(found) < t.min_hidden_paths or len(files) < 2:
        return Verdict(False, "hidden_paths", f"{len(found)} hidden paths in {len(files)} files, "
                       f"need {t.min_hidden_paths} in 2+ files")
    not_target = sorted(files - set(p.get("target_files", [])))
    if not_target:
        return Verdict(False, "hidden_paths", f"hidden-path files missing from target_files: {not_target}")
    text = instruction.lower()
    leaked = [fn for fn, _ in found
              if any(len(x) >= 6 and ("_" in x or x != x.lower()) and re.search(rf"\b{re.escape(x.lower())}\b", text)
                     for x in [fn.split("::")[1], fn.split("::")[1].split(".")[-1]])]
    if leaked:
        return Verdict(False, "hidden_paths_leaked", f"the task text names hidden paths: {leaked}")
    return Verdict(True, data={"hidden_paths": [fn for fn, _ in found], "files": sorted(files)})


def hidden_paths_touched(patch: str, paths: list[str]) -> dict:
    """Which hidden-path functions the gold patch changes (by base line ranges). Information only:
    a path can matter without being edited (the new value simply flows through it)."""
    changed: dict[str, set[int]] = {}  # base-file line numbers really changed (not context lines)
    cur, old = "", 0
    for line in patch.splitlines():
        if line.startswith("--- "):
            cur = line[6:].strip() if line.startswith("--- a/") else ""
            continue
        if line.startswith("+++ "):
            continue
        m = re.match(r"@@ -(\d+)(?:,\d+)? ", line)
        if m:
            old = int(m.group(1))
            continue
        if not cur or not line:
            continue
        if line[0] == "-":
            changed.setdefault(cur, set()).add(old)
            old += 1
        elif line[0] == "+":  # an insertion sits between old-1 and old: count the line before it
            changed.setdefault(cur, set()).add(max(old - 1, 1))
        elif line[0] == " ":
            old += 1
    out = {}
    for fn in paths:
        r = find_function(fn)
        if r:
            rel, node = r
            lo, hi = node.lineno, getattr(node, "end_lineno", node.lineno)
            out[fn] = any(lo <= n <= hi for n in changed.get(rel, ()))
    return out


def public_identifier(entry) -> str:
    """The identifier inside a new_public_names entry.

    Models often write a description instead of a bare name (seen live with Claude
    Haiku 5.5): "respect_color_env (context_settings key, bool)", "click.globals.resolve_x",
    "Context.color_env attribute", "Context keyword argument color_env". Take a dotted
    path's last part, else the first snake_case token, else the first token."""
    if not isinstance(entry, str) or not entry.strip():
        return ""
    tokens = re.findall(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", entry)
    if not tokens:
        return ""
    for t in tokens:
        if "." in t:
            return t.rsplit(".", 1)[1]
    for t in tokens:
        if "_" in t.strip("_"):
            return t
    return tokens[0]


def novelty_gate(p: dict) -> Verdict:
    """New public names must not exist in the base release nor in upstream main."""
    names = [n for n in (public_identifier(x) for x in p.get("new_public_names", [])) if n]
    if not names:
        return Verdict(False, "not_novel", "proposal lists no new public names")
    in_base = [n for n in names if name_in_source(n, REPO)]
    in_main = [n for n in names if REPO_MAIN.exists() and name_in_source(n, REPO_MAIN)]
    if in_base or in_main:
        return Verdict(False, "not_novel", f"already in click: base={in_base} main={in_main}")
    return Verdict(True, data={"checked_names": names, "main_checked": REPO_MAIN.exists()})


def gold_size_gate(patch: str, t: Thresholds) -> Verdict:
    n, files = count_added(patch), patch_files(patch)
    if n < t.min_gold_lines or len(files) < t.min_target_files:
        return Verdict(False, "too_small", f"gold adds {n} lines in {len(files)} files "
                       f"(need {t.min_gold_lines} lines, {t.min_target_files} files)")
    return Verdict(True, data={"added_lines": n, "files": files})


def test_static_gate(test_text: str, rule_ids: list[str], t: Thresholds) -> Verdict:
    try:
        tree = ast.parse(test_text)
    except SyntaxError as err:
        return Verdict(False, "syntax_error", f"tests line {err.lineno}: {err.msg}")
    names = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    banned = [w for w in ("time.sleep", "random.", "requests.", "socket.", "datetime.now") if w in test_text]
    if banned:
        return Verdict(False, "flaky", f"tests use {banned}")
    if len(names) < t.min_feature_tests:
        return Verdict(False, "too_few_tests", f"{len(names)} test functions, need {t.min_feature_tests}")
    uncovered = [r for r in rule_ids if len(tests_for_rule(names, r)) < t.min_tests_per_rule]
    if uncovered:
        return Verdict(False, "rule_not_covered",
                       f"rules with < {t.min_tests_per_rule} tests named test_r<N>_: {uncovered}")
    return Verdict(True, data={"test_functions": len(names)})


def _without_interface(instruction: str) -> str:
    """The instruction minus its 'Public interface:' block (up to the next '## ' heading)."""
    return re.sub(r"Public interface:.*?(?=\n## |\Z)", "", instruction, flags=re.S)


def hygiene_gate(instruction: str, gold_patch: str) -> Verdict:
    """The spec must not leak the solution or mention the hidden test files."""
    for word in ("fail_to_pass", "pass_to_pass", "test_feature_", "solution/", "patch.diff"):
        if word in instruction:
            return Verdict(False, "leak", f"instruction mentions {word!r}")
    added = [l[1:].strip() for l in gold_patch.splitlines()
             if l.startswith("+") and not l.startswith("+++") and len(l.strip()) > 25]
    # The "Public interface" section MUST state signatures (class/def lines, parameters),
    # and the gold naturally repeats them. Seen live (2 Dec): a FileSpec task was rejected
    # because `class FileSpec(ParamType[...]):` and three parameter lines matched. Stating
    # the API is not leaking the solution, so that section is left out of the leak check;
    # copied LOGIC anywhere else is still caught.
    spec = re.sub(r"\s+", " ", _without_interface(instruction))
    run = 0
    for line in added:
        run = run + 1 if re.sub(r"\s+", " ", line) in spec else 0
        if run >= 3:
            return Verdict(False, "leak", "instruction contains 3+ consecutive lines of the gold code")
    # SWE-Bench+ (Aleithan et al. 2024) found about 1 in 3 "solved" issues had the fix
    # written in the issue itself. Beyond whole lines, look for any long stretch of gold
    # code copied into the spec (even re-wrapped across lines).
    code = re.sub(r"\s+", " ", " ".join(added))
    if code and spec:
        m = difflib.SequenceMatcher(None, code, spec, autojunk=False).find_longest_match(
            0, len(code), 0, len(spec))
        if m.size >= LEAK_CHARS:
            return Verdict(False, "leak", f"instruction copies {m.size} characters of gold code: "
                           f"{code[m.a:m.a + 80]!r}...")
    return Verdict(True)


# ---------------------------------------------------------------- docker gates
def red_green_gate(feature_tests: dict[str, str], gold_patch: str, t: Thresholds) -> Verdict:
    """Base run + gold run of the whole suite -> fail_to_pass / pass_to_pass lists.

    "Taste one grain of rice before serving the pot" (home cooking): first run
    only the feature tests with the gold (seconds). If the gold already fails
    them, we skip the two full-suite runs of 2,434 tests (minutes)."""
    smoke = run_suite(feature_tests, gold_patch, scope="feature")
    if not smoke["applied"]:
        return Verdict(False, "apply_failed", "gold patch does not apply in the image",
                       {"gold_tail": smoke["tail"]})
    s_feats = feature_ids(smoke["results"])
    if not s_feats:
        return Verdict(False, "tests_broken", "no feature tests collected:\n" + smoke["tail"][-1500:],
                       {"gold_tail": smoke["tail"]})
    s_fail = [x for x in s_feats if smoke["results"].get(x) != "passed"]
    if s_fail:
        return Verdict(False, "gold_fails_tests", f"{len(s_fail)} feature tests fail with gold (smoke run)",
                       {"failing_with_gold": s_fail, "passing_at_base": [], "gold_tail": smoke["tail"],
                        "smoke_only": True})
    base = run_suite(feature_tests, None)
    gold = run_suite(feature_tests, gold_patch)
    if not gold["applied"]:
        return Verdict(False, "apply_failed", "gold patch does not apply in the image")
    feats = feature_ids(gold["results"])
    if not feats:
        return Verdict(False, "tests_broken", "no feature tests collected:\n" + gold["tail"][-1500:])
    passing_at_base = [x for x in feats if base["results"].get(x) == "passed"]
    failing_with_gold = [x for x in feats if gold["results"].get(x) != "passed"]
    f2p = [x for x in feats if x not in passing_at_base and x not in failing_with_gold]
    # Guard tests: feature-file tests that pass BEFORE and AFTER (e.g. "old behaviour is
    # unchanged when the option is not used"). They are valuable, so they join the
    # regression list (pass_to_pass) instead of being thrown away, up to a limit.
    guards = [x for x in passing_at_base if gold["results"].get(x) == "passed"]
    p2p = [x for x in regression_ids(base["results"])
           if base["results"][x] == "passed" and gold["results"].get(x) == "passed"] + guards
    broken = [x for x in regression_ids(base["results"])
              if base["results"][x] == "passed" and gold["results"].get(x) != "passed"]
    data = {"f2p": f2p, "p2p": p2p, "passing_at_base": passing_at_base,
            "failing_with_gold": failing_with_gold, "broken": broken,
            "gold_tail": gold["tail"], "click_file": gold["click_file"]}
    if broken:
        return Verdict(False, "regression_broken", f"gold breaks {len(broken)} existing tests: {broken[:5]}", data)
    if failing_with_gold:
        return Verdict(False, "gold_fails_tests", f"{len(failing_with_gold)} feature tests fail with gold", data)
    data["guards"] = guards
    if len(guards) > t.max_guard_share * max(1, len(feats)):
        return Verdict(False, "tests_pass_at_base", f"{len(guards)} of {len(feats)} feature tests already pass at "
                       f"base (max {t.max_guard_share:.0%} allowed as guard tests): {guards[:5]}", data)
    if len(f2p) < t.min_feature_tests:
        return Verdict(False, "too_few_tests", f"{len(f2p)} fail_to_pass tests, need {t.min_feature_tests}", data)
    if f"/app/{SRC}" not in gold["click_file"]:
        return Verdict(False, "isolation", f"tests imported click from {gold['click_file']}", data)
    return Verdict(True, data=data)


def stability_gate(feature_tests: dict[str, str], gold_patch: str, expected: dict, runs: int) -> Verdict:
    """Re-run the gold suite in fresh containers; every outcome must match the first run."""
    flips = set()
    for _ in range(runs - 1):
        again = run_suite(feature_tests, gold_patch)["results"]
        flips |= {k for k in expected if again.get(k) != expected[k]}
    if flips:
        return Verdict(False, "flaky", f"{len(flips)} tests changed outcome between runs: {sorted(flips)[:5]}")
    return Verdict(True, data={"runs": runs})


def three_state_gate(feature_tests: dict[str, str], gold_patch: str, f2p: list[str]) -> Verdict:
    """Apply gold, then reverse it: the feature tests must fail again (state A = C)."""
    res = run_suite(feature_tests, gold_patch, scope="feature", revert_after=True)
    if res["status"] != "DONE":
        return Verdict(False, "revert_failed", f"gold patch does not reverse cleanly ({res['status']})")
    still_passing = [x for x in f2p if res["results"].get(x) == "passed"]
    if still_passing:
        return Verdict(False, "tests_pass_at_base", f"after removing gold, {len(still_passing)} tests still pass")
    return Verdict(True)


def behaviour_novelty(feature_tests: dict[str, str], f2p: list[str], max_share: float = 0.2) -> Verdict:
    """The hidden tests must FAIL on click's upstream main branch, not only on 8.5.1.

    The name check (novelty_gate) only proves the new NAMES are absent upstream. A feature
    can exist upstream under another name, or be half-implemented. So we run the feature
    tests against upstream main's source: if many of them already pass there, the feature
    (or most of it) is not new."""
    import shutil
    from .docker_run import _docker, _workdir
    if not (REPO_MAIN / SRC).exists():
        return Verdict(True, "skipped", "repos/click-main not present")
    w = _workdir(feature_tests)
    try:
        shutil.copytree(REPO_MAIN / SRC, w / "main_click")
        script = """set -u
cd /app
rm -rf @S@ && cp -r /w/main_click @S@
cp /w/feature/*.py @T@/
PYTHONPATH=/w RESULTS_JSON=/w/out/results.json python -P -m pytest -p results_plugin -q \\
  -p no:cacheprovider @T@/test_feature_*.py > /w/out/pytest.txt 2>&1
echo DONE > /w/out/status
""".replace("@S@", SRC).replace("@T@", TESTS_DIR)
        _docker(w, script, 900)
        import json as _json
        rf = w / "out" / "results.json"
        res = _json.loads(rf.read_text()) if rf.exists() else {}
        if not any(x in res for x in f2p):  # main could not even run the tests: no evidence either way
            return Verdict(True, "unmeasured", "feature tests did not run on upstream main",
                           {"count": None, "total": len(f2p), "unmeasured": True})
        passing = [x for x in f2p if res.get(x) == "passed"]
        share = len(passing) / max(1, len(f2p))
        data = {"passing_on_main": passing[:20], "count": len(passing), "total": len(f2p), "share": round(share, 3)}
        if share > max_share:
            return Verdict(False, "not_novel", f"{len(passing)}/{len(f2p)} feature tests already pass on upstream main", data)
        return Verdict(True, data=data)
    finally:
        shutil.rmtree(w, ignore_errors=True)


# ------------------------------------------------- law: void for vagueness
VAGUE = re.compile(r"\b(appropriate(ly)?|reasonabl[ey]|properly|correctly|gracefully|sensibl[ey]|"
                   r"as needed|if needed|where possible|when necessary|etc\.?(?! up to| until)|and so on(?! up to| until)|user-friendly|"
                   r"nicely|clean(ly)?|robust(ly)?|efficient(ly)?|some|various|suitable|adequate(ly)?|"
                   r"handle[sd]? (?:it|this|errors?)(?! by| with| as))\b", re.I)


def vagueness(instruction: str) -> dict:
    """"Void for vagueness" (US due-process doctrine, e.g. Connally v. General Construction Co.,
    1926): a law so vague that people "must necessarily guess at its meaning" is invalid. A
    numbered rule that says "handle errors appropriately" cannot be tested fairly: the hidden
    tests would pick one meaning and punish the others. We flag vague words inside the numbered
    rules, and rules with no concrete example."""
    rules = re.findall(r"^(\d+)\. (.+?)(?=^\d+\. |^## |\Z)", instruction, re.M | re.S)
    vague, no_example = {}, []
    for num, body in rules:
        words = sorted({m.group(0).lower() for m in VAGUE.finditer(body.split("- Example:")[0])})
        if words:
            vague[f"R{num}"] = words
        if "Example" not in body:
            no_example.append(f"R{num}")
    return {"rules": len(rules), "vague_words": vague, "rules_without_example": no_example,
            "ok": not vague}
