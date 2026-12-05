"""Two extra measuring tools that do not trust the tests.

1. Differential oracle (idea from UTBoost / PatchDiff, arXiv 2506.09289, 2503.15223).
   Each task has a probe file: ~30-60 small calls that exercise the feature
   and RECORD what happens (return value, output, exit code or error message)
   without asserting anything. We run the probes under the gold solution and
   under any other patch (a mutant, a blind solver's attempt) and diff the
   outputs. "Tests pass but probes differ" = a hole in the tests, which we
   then close with a new test.

2. Changed-line coverage (idea from TDD-Bench's tddScore, arXiv 2412.02883).
   Share of the gold patch's executable new lines that the feature tests run.
"""

from __future__ import annotations

import json

from .config import SRC, TESTS_DIR
from .docker_run import _docker, _workdir
from .workspace import added_lines

PROBE_RUNNER = r'''
import importlib.util, json, sys, traceback
spec = importlib.util.spec_from_file_location("probe", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
out = {}
try:
    spec.loader.exec_module(mod)
    cases = mod.CASES
except Exception as e:  # the feature does not exist at all
    print(json.dumps({"__import__": f"{type(e).__name__}: {e}"[:300]})); sys.exit(0)
for name, fn in cases.items():
    try:
        r = fn()
        if hasattr(r, "exit_code") and hasattr(r, "output"):   # click.testing.Result
            r = {"exit_code": r.exit_code, "output": r.output}
        out[name] = {"value": repr(r)[:500]}
    except BaseException as e:
        out[name] = {"error": f"{type(e).__name__}: {e}"[:300]}
rels = []
for rel in getattr(mod, "RELATIONS", []) or []:
    try:
        a, b, kind = rel
        if a in out and b in out:
            same = out[a] == out[b]
            rels.append({"a": a, "b": b, "kind": kind, "holds": same if kind == "same" else not same})
    except Exception:
        pass
out["__relations__"] = rels
print(json.dumps(out, sort_keys=True))
'''


def run_probes(probe_text: str, patches: dict[str, str], timeout: int = 1800) -> dict[str, dict]:
    """{patch_id: {case: observation}} for every patch, in one container."""
    w = _workdir({})
    try:
        (w / "probe.py").write_text(probe_text)
        (w / "probe_runner.py").write_text(PROBE_RUNNER)
        (w / "patches").mkdir()
        for pid, text in patches.items():
            (w / "patches" / f"{pid}.diff").write_text(text)
        script = """set -u
cd /app
for p in /w/patches/*.diff; do
  id=$(basename "$p" .diff)
  git checkout -q -- . && git clean -fdq -e '*.egg-info' @S@
  if [ -s "$p" ] && ! git apply --whitespace=nowarn "$p"; then echo '{"__apply__":"failed"}' > "/w/out/$id.json"; continue; fi
  timeout 60 python /w/probe_runner.py /w/probe.py > "/w/out/$id.json" 2>/dev/null || echo '{"__crash__":"timeout"}' > "/w/out/$id.json"
done
""".replace("@S@", SRC)
        _docker(w, script, timeout)
        out = {}
        for pid in patches:
            f = w / "out" / f"{pid}.json"
            try:
                out[pid] = json.loads(f.read_text())
            except (OSError, json.JSONDecodeError):
                out[pid] = {"__crash__": "no output"}
        return out
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def divergences(gold_obs: dict, other_obs: dict) -> list[dict]:
    rows = []
    for case in sorted((set(gold_obs) | set(other_obs)) - {"__relations__"}):
        g, o = gold_obs.get(case), other_obs.get(case)
        if g != o:
            rows.append({"case": case, "gold": g, "other": o})
    return rows


def changed_line_coverage(gold_patch: str, feature_tests: dict[str, str], timeout: int = 900) -> dict:
    w = _workdir(feature_tests)
    try:
        (w / "patch.diff").write_text(gold_patch)
        script = """set -u
cd /app
git apply --whitespace=nowarn /w/patch.diff
cp /w/feature/*.py @T@/
python -m coverage run --source=/app/@S@ -m pytest -q -p no:cacheprovider @T@/test_feature_*.py > /w/out/pytest.txt 2>&1
python -m coverage json -o /w/out/cov.json > /dev/null 2>&1
""".replace("@S@", SRC).replace("@T@", TESTS_DIR)
        _docker(w, script, timeout)
        cov_file = w / "out" / "cov.json"
        if not cov_file.exists():
            return {"covered": 0, "executable": 0, "score": 0.0, "error": "no coverage data"}
        cov = json.loads(cov_file.read_text())["files"]
        covered = executable = 0
        missed: list[str] = []
        for rel, lines in added_lines(gold_patch).items():
            key = next((k for k in cov if k.endswith(rel)), None)
            if not key:
                continue
            ran = set(cov[key]["executed_lines"])
            miss = set(cov[key]["missing_lines"])
            for ln in sorted(lines):
                if ln in ran:
                    covered += 1
                    executable += 1
                elif ln in miss:
                    executable += 1
                    missed.append(f"{rel}:{ln}")
        return {"covered": covered, "executable": executable,
                "score": covered / executable if executable else 0.0, "missed": missed[:40]}
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def relation_report(obs: dict) -> dict:
    """Metamorphic testing (Chen et al., 1998): relations between outputs that must hold."""
    rels = obs.get("__relations__", [])
    broken = [r for r in rels if not r.get("holds")]
    return {"relations": len(rels), "broken": broken[:10]}
