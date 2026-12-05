"""Run click's tests inside the task's Docker image (never on the host).

Day 1 taught us the host gives different results (missing `less`, different
test ids), so every check here runs in the same image the verifier uses.

run_suite()     one container: apply a patch, add feature tests, run pytest
run_patches()   one container, many patches in a loop (mutants, ablations)
run_verifier()  run the real tests/test.sh exactly like Harbor's verifier
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import IMAGE, PKG, SRC, TEMPLATES, TESTS_DIR, render_dockerfile


def ensure_image() -> str:
    have = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True)
    if have.returncode != 0:
        print(f"  building Docker image {IMAGE} (first time only)...")
        with tempfile.TemporaryDirectory() as ctx:
            (Path(ctx) / "Dockerfile").write_text(render_dockerfile())
            subprocess.run(["docker", "build", "-q", "-t", IMAGE, ctx], check=True, stdout=subprocess.DEVNULL)
    return IMAGE


def _workdir(feature_tests: dict[str, str]) -> Path:
    w = Path(tempfile.mkdtemp(prefix="factory-run-"))
    (w / "out").mkdir()
    (w / "feature").mkdir()
    shutil.copy(TEMPLATES / "results_plugin.py", w / "results_plugin.py")
    for name, text in feature_tests.items():
        (w / "feature" / name).write_text(text)
    return w


def _docker(w: Path, script: str, timeout: int) -> subprocess.CompletedProcess:
    """Run a script in a fresh, offline container. On timeout the container is killed
    (it would keep running otherwise) and the caller sees no "DONE" status, i.e. a
    failed run, instead of an exception that would crash the whole candidate."""
    (w / "run.sh").write_text(script)
    name = f"factory-{w.name}"
    try:
        return subprocess.run(
            ["docker", "run", "--rm", "--name", name, "--network", "none", "-v", f"{w}:/w",
             ensure_image(), "bash", "/w/run.sh"],
            text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        (w / "out").mkdir(exist_ok=True)
        (w / "out" / "status").write_text("TIMEOUT")
        return subprocess.CompletedProcess(args=[], returncode=124, stdout="", stderr="timeout")


def run_suite(feature_tests: dict[str, str], patch: str | None, scope: str = "all",
              revert_after: bool = False, timeout: int = 1800) -> dict:
    """Run pytest in a fresh container.

    scope: "all" = feature tests + click's whole suite, "feature" = feature tests only.
    revert_after: apply the patch, then reverse it, then run (three-state check).
    Returns {"results": {nodeid: outcome}, "tail": str, "applied": bool, "click_file": str}.
    """
    w = _workdir(feature_tests)
    try:
        if patch:
            (w / "patch.diff").write_text(patch)
        target = f"{TESTS_DIR}/" if scope == "all" else f"{TESTS_DIR}/test_feature_*.py"
        script = f"""set -u
cd /app
if [ -s /w/patch.diff ]; then
  git apply --whitespace=nowarn /w/patch.diff || {{ echo APPLY_FAILED > /w/out/status; exit 0; }}
  {"git apply -R --whitespace=nowarn /w/patch.diff || { echo REVERT_FAILED > /w/out/status; exit 0; }" if revert_after else ""}
fi
cp /w/feature/*.py {TESTS_DIR}/ 2>/dev/null
python -c "import {PKG},sys; sys.stdout.write({PKG}.__file__)" > /w/out/click_file 2>/dev/null
PYTHONPATH=/w RESULTS_JSON=/w/out/results.json python -m pytest -p results_plugin -q \\
  -p no:cacheprovider {target} > /w/out/pytest.txt 2>&1
echo DONE > /w/out/status
"""
        _docker(w, script, timeout)
        status = (w / "out" / "status").read_text().strip() if (w / "out" / "status").exists() else "CRASHED"
        res_file = w / "out" / "results.json"
        results = json.loads(res_file.read_text()) if res_file.exists() else {}
        tail = (w / "out" / "pytest.txt").read_text()[-6000:] if (w / "out" / "pytest.txt").exists() else ""
        click_file = (w / "out" / "click_file").read_text() if (w / "out" / "click_file").exists() else ""
        return {"results": results, "tail": tail, "status": status,
                "applied": status == "DONE", "click_file": click_file}
    finally:
        shutil.rmtree(w, ignore_errors=True)


def run_patches(feature_tests: dict[str, str], patches: dict[str, str],
                timeout: int = 3600) -> dict[str, dict[str, str]]:
    """Run only the feature tests against many patches, in ONE container.

    Each patch is applied to a clean checkout in turn. Returns {patch_id: {nodeid: outcome}};
    a patch that does not apply gets {"__apply__": "failed"}.
    """
    w = _workdir(feature_tests)
    try:
        pdir = w / "patches"
        pdir.mkdir()
        for pid, text in patches.items():
            (pdir / f"{pid}.diff").write_text(text)
        script = ("""set -u
cd /app
for p in /w/patches/*.diff; do
  id=$(basename "$p" .diff)
  git checkout -q -- . && git clean -fdq -e '*.egg-info' @S@
  if ! git apply --whitespace=nowarn "$p"; then
    echo '{"__apply__": "failed"}' > "/w/out/$id.json"; continue
  fi
  cp /w/feature/*.py @T@/
  PYTHONPATH=/w RESULTS_JSON="/w/out/$id.json" timeout 120 python -m pytest -p results_plugin -q \\
    -p no:cacheprovider @T@/test_feature_*.py > "/w/out/$id.txt" 2>&1
  [ -s "/w/out/$id.json" ] || echo '{"__timeout__": "failed"}' > "/w/out/$id.json"
  rm -f @T@/test_feature_*.py
done
""").replace("@T@", TESTS_DIR).replace("@S@", SRC)
        _docker(w, script, timeout)
        out = {}
        for pid in patches:
            f = w / "out" / f"{pid}.json"
            out[pid] = json.loads(f.read_text()) if f.exists() else {"__crash__": "failed"}
        return out
    finally:
        shutil.rmtree(w, ignore_errors=True)


def run_verifier(task_dir: Path, agent_patch: str, timeout: int = 1800) -> dict:
    """Emulate Harbor's separate verifier: fresh container, /tests mounted,
    the agent's patch at /logs/artifacts/agent.patch, run tests/test.sh, read the reward."""
    logs = Path(tempfile.mkdtemp(prefix="factory-logs-"))
    try:
        (logs / "artifacts").mkdir()
        (logs / "artifacts" / "agent.patch").write_text(agent_patch)
        name = f"factory-verify-{logs.name}"
        try:
            proc = subprocess.run(
                ["docker", "run", "--rm", "--name", name, "--network", "none",
                 "-v", f"{(task_dir / 'tests').resolve()}:/tests:ro", "-v", f"{logs}:/logs",
                 ensure_image(), "bash", "/tests/test.sh"],
                text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:  # a patch that hangs the tests earns nothing
            subprocess.run(["docker", "kill", name], capture_output=True)
            return {"reward": 0.0, "timeout": True}
        reward_file = logs / "verifier" / "reward.txt"
        reward = float(reward_file.read_text().strip()) if reward_file.exists() else 0.0
        out = {"reward": reward}
        # test.sh prints a JSON summary (feature tests passed, old tests broken);
        # keep it so a 0 can be explained ("28/28 new, broke 1 old") instead of a bare number
        m = re.search(r'\{\s*"reward".*?\n\}', proc.stdout or "", re.S)
        if m:
            try:
                out.update({k: v for k, v in json.loads(m.group(0)).items() if k != "reward"})
            except ValueError:
                pass
        return out
    finally:
        shutil.rmtree(logs, ignore_errors=True)


def feature_ids(results: dict[str, str]) -> list[str]:
    return sorted(t for t in results if "/test_feature_" in t)


def regression_ids(results: dict[str, str]) -> list[str]:
    return sorted(t for t in results if "/test_feature_" not in t)
