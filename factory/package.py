"""Write a finished task as a Harbor 0.25 package, then lint and (optionally) run it.

tasks/<slug>/
  instruction.md            what the agent reads
  task.toml                 Harbor config (separate verifier + collect hook)
  environment/Dockerfile    click at the base commit
  solution/patch.diff, solve.sh
  tests/test.sh, grade.py, results_plugin.py,
        test_feature_<slug>.py, fail_to_pass.json, pass_to_pass.json
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .config import (BASE_COMMIT, BASE_TAG, PROFILE, REPO_URL, ROOT, TASKS, TEMPLATES, TESTS_DIR, render_dockerfile,
                     render_test_sh)

TOML = '''schema_version = "1.4"
artifacts = []

[task]
name = "{pkg}-task-factory/{slug}"
version = "1.0.0"
description = {description}
keywords = ["python", "{pkg}", "feature", "{area}", "{shape}"]

[[task.authors]]
name = "click-task-factory"

[metadata]
repository = "{repo_url}"
repository_name = "{repo_name}"
base_commit = "{base_commit}"
base_tag = "{base_tag}"
language = "python"
test_runner = "pytest"
task_type = "feature"
license = "{license}"
repository_license = "{license}"
difficulty = "{difficulty}"
variation_area = "{area}"
variation_shape = "{shape}"
generator_model = "{model}"
feature_tests = {n_f2p}
regression_tests = {n_p2p}

[verifier]
timeout_sec = 900.0
environment_mode = "separate"

[[verifier.collect]]
command = "mkdir -p /logs/artifacts && cd /app && git add -A && git diff --cached --binary $BASE_COMMIT -- . ':(exclude){tests_dir}' > /logs/artifacts/agent.patch"
timeout_sec = 120.0

[verifier.env]

[agent]
timeout_sec = 1800.0
user = "agent"

[environment]
network_mode = "public"
build_timeout_sec = 900.0
os = "linux"
mcp_servers = []

[environment.env]

[solution.env]
'''


def test_filename(slug: str) -> str:
    return f"test_feature_{slug.replace('-', '_')}.py"


def write_task(slug: str, *, instruction: str, gold_patch: str, test_text: str,
               f2p: list[str], p2p: list[str], area: str, shape: str,
               description: str, difficulty: str, model: str, out_root: Path = TASKS,
               extra_tests: dict[str, str] | None = None) -> Path:
    names = [test_filename(slug)] + list(extra_tests or {})
    wrong = [x for x in f2p if not any(f"/{n}::" in x for n in names)]
    if wrong:  # lesson from a real bug: the F2P ids must name the packaged test file
        raise ValueError(f"fail_to_pass ids do not match the test files {names}: {wrong[:3]}")
    d = out_root / slug
    if d.exists():
        shutil.rmtree(d)
    (d / "environment").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "tests").mkdir()
    (d / "environment" / "Dockerfile").write_text(render_dockerfile())
    shutil.copy(TEMPLATES / "solve.sh", d / "solution" / "solve.sh")
    (d / "tests" / "test.sh").write_text(render_test_sh())
    for f in ("grade.py", "results_plugin.py"):
        shutil.copy(TEMPLATES / f, d / "tests" / f)
    (d / "instruction.md").write_text(instruction)
    (d / "solution" / "patch.diff").write_text(gold_patch)
    if test_text:
        (d / "tests" / test_filename(slug)).write_text(test_text)
    for name, text in (extra_tests or {}).items():
        (d / "tests" / name).write_text(text)
    (d / "tests" / "fail_to_pass.json").write_text(json.dumps(f2p, indent=1) + "\n")
    (d / "tests" / "pass_to_pass.json").write_text(json.dumps(p2p, indent=1) + "\n")
    (d / "task.toml").write_text(TOML.format(
        slug=slug, description=json.dumps(description), area=area, shape=shape, pkg=PROFILE.package,
        repo_name=PROFILE.repo_name, license=PROFILE.license,
        repo_url=REPO_URL, base_commit=BASE_COMMIT, base_tag=BASE_TAG, difficulty=difficulty,
        model=model, n_f2p=len(f2p), n_p2p=len(p2p), tests_dir=TESTS_DIR))
    for f in (d / "solution" / "solve.sh", d / "tests" / "test.sh"):
        f.chmod(0o755)
    return d


def harbor_bin() -> str:
    local = ROOT / ".venv" / "bin" / "harbor"
    return str(local) if local.exists() else "harbor"


def lint(task_dir: Path) -> tuple[bool, str]:
    p = subprocess.run([harbor_bin(), "lint", str(task_dir)], text=True, capture_output=True)
    return p.returncode == 0, (p.stdout + p.stderr)[-3000:]


def harbor_run(task_dir: Path, agent: str, out_dir: Path, model: str = "", attempts: int = 1,
               agent_kwargs: dict | None = None) -> float | None:
    """Real `harbor run`. Returns the mean reward, or None if it could not be read."""
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", str(attempts),
           "-o", str(out_dir), "--no-delete", "-y"]
    if model:
        cmd += ["-m", model]
    for k, v in (agent_kwargs or {}).items():
        cmd += ["--ak", f"{k}={v}"]
    import time
    start = time.time() - 1
    try:
        subprocess.run(cmd, text=True, capture_output=True, timeout=7200)
    except subprocess.TimeoutExpired:
        return None
    # only reward files written by THIS run: an output folder reused from an earlier run
    # would otherwise mix old rewards into the mean (found in the 3 Dec 2026 code review)
    rewards = [float(p.read_text().strip()) for p in out_dir.rglob("reward.txt")
               if p.stat().st_mtime >= start and p.read_text().strip()]
    return sum(rewards) / len(rewards) if rewards else None
