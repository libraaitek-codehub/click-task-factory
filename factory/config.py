"""Shared settings for the click task factory.

Every number the gates use lives here, so a judge can see (and change) the bar
in one place.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTORY = ROOT / "factory"
TEMPLATES = FACTORY / "templates"
# Which repository: profiles/<FACTORY_PROFILE>.json (default click). See factory/profile.py.
from .profile import load as _load_profile  # noqa: E402

PROFILE = _load_profile()
REPO = PROFILE.local             # checkout at BASE_COMMIT (read only)
REPO_MAIN = PROFILE.local_main   # upstream main, for the novelty gates
PKG = PROFILE.package            # import name, e.g. "click"
SRC = PROFILE.src                # package folder in the repo, e.g. "src/click"
TESTS_DIR = PROFILE.tests_dir
# finished Harbor task packages; the offline demo points this at build/ so a demo run
# never adds files to the shipped set (seen 2 Dec 2026)
# Every repository other than click gets its own out/<name>/ folder, so the shipped click
# tasks, runs and evidence never mix with another repository's (seen 3 Dec 2026: a humanize
# run would have written its task into tasks/).
_OUT = ROOT if PROFILE.name == "click" else ROOT / "out" / PROFILE.name
TASKS = Path(os.environ.get("FACTORY_TASKS_DIR") or _OUT / "tasks")
RUNS = _OUT / "runs"                        # one folder per factory run (ledger, drafts)
CACHE = ROOT / ".cache" / "llm"             # saved model answers (replay without a key), shared
EVIDENCE = _OUT / "evidence"
LESSONS_ROOT = ROOT / "runs"                # lessons are general advice: shared by every repository

BASE_COMMIT = PROFILE.base_commit
BASE_TAG = PROFILE.base_tag
REPO_URL = PROFILE.repo_url


def render_dockerfile() -> str:
    """The task Dockerfile for this profile. The template is written for click; other
    repositories get their URL, commit, packages and install command substituted in."""
    text = (TEMPLATES / "Dockerfile").read_text()
    if PROFILE.name == "click":
        return text
    import re as _re
    text = _re.sub(r"^ARG BASE_COMMIT=\S+", f"ARG BASE_COMMIT={BASE_COMMIT}", text, flags=_re.M)
    text = text.replace("https://github.com/pallets/click.git", REPO_URL + ".git")
    text = text.replace("# pallets/click at the recorded base commit (tag 8.5.1).",
                        f"# {PROFILE.repo_name} at the recorded base commit ({BASE_TAG}).")
    text = text.replace("git ca-certificates less", PROFILE.apt_packages)
    text = _re.sub(r'^RUN pip install .*$', f"RUN {PROFILE.install}", text, flags=_re.M)
    return text


# the local image tag is a fingerprint of the full rendered Dockerfile (template, install line,
# system packages, commit), so a changed recipe is never run on a stale image
import hashlib as _hashlib  # noqa: E402
IMAGE = f"{PROFILE.name}-factory:{BASE_COMMIT[:12]}-{_hashlib.sha256(render_dockerfile().encode()).hexdigest()[:8]}"


def render_test_sh() -> str:
    text = (TEMPLATES / "test.sh").read_text()
    return text if SRC == "src/click" else text.replace("'^src/click/'", f"'^{SRC}/'").replace(
        "inside the package, src/click/", f"inside the package, {SRC}/").replace(
        "tests/ \\", f"{TESTS_DIR}/ \\").replace("cp /tests/test_feature_*.py tests/",
                                                     f"cp /tests/test_feature_*.py {TESTS_DIR}/").replace(
        "python -P - tests <<'PYCANARY'", f"python -P - {TESTS_DIR} <<'PYCANARY'").replace(
        "':(exclude)src/click'", f"':(exclude){SRC}'").replace(
        "import click as pkg", f"import {PKG} as pkg").replace("len('click')", f"len({PKG!r})")


@dataclass
class Thresholds:
    """The quality bar a generated task must clear."""

    min_rules: int = 8                 # numbered requirements in the spec
    min_interaction_rules: int = 2     # rules about how the feature meets existing behaviour
    min_target_files: int = 2          # source files the gold solution edits
    min_hidden_paths: int = 3          # M72: existing functions the agent must find (run --hidden-paths)
    min_difficulty_levers: int = 3     # named reasons the task is hard (see matrix.DIFFICULTY_LEVERS)
    # added lines in the gold patch. Was 60; lowered to 35 on 2 Dec 2026 after evidence:
    # our hand-checked IntRange-step task is 39 lines yet two model families first scored 0
    # on it, while Claude Haiku 5.5 writes compact code (39 lines in 4 files for a 10+-rule
    # spec). Line count is a weak proxy; difficulty is measured by the blind solver,
    # mutation hardening and min_rules instead.
    min_gold_lines: int = 35
    min_feature_tests: int = 25        # fail_to_pass tests
    min_tests_per_rule: int = 2
    max_guard_share: float = 0.20     # share of feature tests allowed to pass at base (backward-compat guards)
    mutation_kill_target: float = 0.80
    # Hard floors (2 Dec 2026): below these a task is REJECTED, between floor and target it
    # is labelled silver. A task with 13/24 mutants killed and 38/53 lines covered was
    # accepted as silver live; that is too weak to ship.
    mutation_floor: float = 0.65
    coverage_floor: float = 0.70
    stability_runs: int = 3
    max_repairs: int = 3               # repair rounds per stage
    max_strengthen_rounds: int = 2     # survivor -> new tests rounds
    alpha: float = 0.05                # significance level of every hypothesis test (pre-registered)


@dataclass
class Settings:
    backend: str = os.environ.get("FACTORY_BACKEND", "gemini")
    model: str = os.environ.get("FACTORY_MODEL", "")
    # The checker should be a DIFFERENT model family from the writer.
    solver_backend: str = os.environ.get("FACTORY_SOLVER_BACKEND", "openrouter")
    solver_model: str = os.environ.get("FACTORY_SOLVER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
    # (2 Dec bakeoff: Nemotron scored 1.0 on the Day-1 task; Gemma was rate-limited upstream,
    #  and Gemma is a Google model like the Gemini writer, so it is a weaker independent checker)
    replay_only: bool = os.environ.get("FACTORY_REPLAY_ONLY", "0") == "1"
    # Backup writers if the main one fails or hits its free limit (comma separated backend:model)
    fallbacks: str = os.environ.get("FACTORY_FALLBACKS",
                                    "gemini:gemini-3.7-flash,gemini:gemini-3.6-flash,gemini:gemini-3-flash-preview,"
                                    "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite,"
                                    "openrouter:nvidia/nemotron-3-ultra-550b-a55b:free,groq:openai/gpt-oss-120b")
    # other Gemini Flash versions first: each has its OWN free quota (20 requests per model per
    # day on the free tier, Dec 2026), and a 503 "high demand" on one often does not hit the others.
    # 2 Dec bakeoff: 3.5-flash-lite scored 1.0, 3.1-flash-lite 0 (broke 6 old FloatRange tests)
    # Small-model mode: plan first, then one file per call (on by default for free flash models)
    stepwise: bool = os.environ.get("FACTORY_STEPWISE", "1") == "1"
    # Frugal mode: max LIVE model calls per run (0 = no limit). Free tiers have daily caps;
    # stop cleanly before hitting them and resume tomorrow from the saved answers.
    max_live_calls: int = int(os.environ.get("FACTORY_MAX_CALLS", "0"))
    # Best-of-N: write N independent gold versions, keep the one the tests like best
    gold_samples: int = int(os.environ.get("FACTORY_GOLD_SAMPLES", "1"))
    thresholds: Thresholds = field(default_factory=Thresholds)


DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "openrouter": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "groq": "openai/gpt-oss-120b",
    "openai-compat": "",
    "claude-code": "",  # empty = the user's default Claude Code model
    "anthropic": "claude-haiku-5-5",
}
