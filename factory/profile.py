"""Repository profiles: the factory works on ANY Python repository with pytest tests.

A profile is one small JSON file in profiles/<name>.json that says where the repository
comes from and how it is laid out. Everything that used to say "click" reads it instead:

    {
      "name": "click",
      "repo_url": "https://github.com/pallets/click",
      "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
      "base_tag": "8.5.1",
      "package": "click",               # import name
      "src": "src/click",               # package folder inside the repo
      "tests_dir": "tests",
      "install": "pip install --no-cache-dir -q -e .",
      "license": "BSD-3-Clause",
      "areas": {"core": "...", ...},     # where a feature may live (the variation grid rows)
      "area_files": {"core": ["core.py"], ...},
      "banned_ideas": [...],             # optional: ideas already done upstream or by others
      "issues": [...],                   # optional: real feature requests to ground tasks in
      "sabotage": {"file": ..., "find": ..., "replace": ...}   # optional, else generic
    }

Choose one with FACTORY_PROFILE=<name> (default: click). Make one for a new repository with

    python -m factory init-repo https://github.com/<owner>/<repo> [--ref <tag or commit>]

which clones it, pins a release tag, finds the package and tests, and writes the profile.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "profiles"


@dataclass
class Profile:
    name: str
    repo_url: str
    base_commit: str
    base_tag: str
    package: str
    src: str
    tests_dir: str = "tests"
    install: str = "pip install --no-cache-dir -q -e ."
    license: str = "unknown"
    areas: dict = field(default_factory=dict)
    area_files: dict = field(default_factory=dict)
    banned_ideas: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    sabotage: dict = field(default_factory=dict)
    apt_packages: str = "git ca-certificates less"

    @property
    def repo_name(self) -> str:  # "pallets/click"
        return "/".join(self.repo_url.rstrip("/").removesuffix(".git").split("/")[-2:])

    @property
    def local(self) -> Path:
        return ROOT / "repos" / self.name

    @property
    def local_main(self) -> Path:
        return ROOT / "repos" / f"{self.name}-main"


def load(name: str | None = None) -> Profile:
    name = name or os.environ.get("FACTORY_PROFILE", "click")
    path = PROFILES / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"no profile {path}; make one with: python -m factory init-repo <github url>")
    return Profile(**json.loads(path.read_text()))


# ------------------------------------------------------------------ init-repo
def _git(*args: str, cwd: Path | None = None) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()[-300:]}")
    return p.stdout.strip()


def _find_package(repo: Path) -> tuple[str, str]:
    """(import name, package folder) - the biggest package under src/ or the repo root."""
    cands = []
    for base in (repo / "src", repo):
        if not base.is_dir():
            continue
        for d in base.iterdir():
            if (d / "__init__.py").exists() and d.name not in ("tests", "test", "docs", "examples", "scripts"):
                size = sum(p.stat().st_size for p in d.rglob("*.py"))
                cands.append((size, d.name, d.relative_to(repo).as_posix()))
        if cands:
            break
    if not cands:
        raise RuntimeError("no Python package found (looked for src/<pkg>/__init__.py and <pkg>/__init__.py)")
    _, pkg, src = max(cands)
    return pkg, src


def _pyproject(repo: Path) -> dict:
    import tomllib
    f = repo / "pyproject.toml"
    try:
        return tomllib.loads(f.read_text()) if f.exists() else {}
    except tomllib.TOMLDecodeError:
        return {}


def _license(repo: Path) -> str:
    lic = _pyproject(repo).get("project", {}).get("license")
    if isinstance(lic, str) and lic.strip():
        return lic.strip()               # PEP 639: an SPDX expression
    if isinstance(lic, dict) and lic.get("text", "").strip() and len(lic["text"]) < 40:
        return lic["text"].strip()
    for f in ("LICENSE", "LICENSE.txt", "LICENSE.rst", "LICENSE.md", "LICENCE", "LICENCE.txt", "COPYING"):
        p = repo / f
        if p.exists():
            head = p.read_text(errors="ignore")[:1500]
            for key, spdx in (("BSD 3-Clause", "BSD-3-Clause"), ("Redistribution and use", "BSD-3-Clause"),
                              ("MIT License", "MIT"), ("Permission is hereby granted", "MIT"),
                              ("Apache License", "Apache-2.0"), ("GNU GENERAL PUBLIC LICENSE", "GPL"),
                              ("Mozilla Public License", "MPL-2.0")):
                if key.lower() in head.lower():
                    return spdx
    return "unknown"


def _areas(repo: Path, src: str, max_areas: int = 8) -> tuple[dict, dict]:
    """One area per sizeable module: its name and the public names it defines."""
    import ast
    mods = []
    for p in sorted((repo / src).rglob("*.py")):
        if p.name.startswith("_") and p.name != "__init__.py" or "/tests/" in p.as_posix():
            continue
        try:
            tree = ast.parse(p.read_text(errors="ignore"))
        except SyntaxError:
            continue
        names = [n.name for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))
                 and not n.name.startswith("_")]
        if names and p.name != "__init__.py":
            mods.append((len(p.read_text(errors="ignore")), p, names))
    mods.sort(reverse=True)
    areas, files = {}, {}
    for _, p, names in mods[:max_areas]:
        rel = p.relative_to(repo).as_posix()
        key = re.sub(r"\W+", "_", p.relative_to(repo / src).with_suffix("").as_posix())
        areas[key] = f"{rel}: {', '.join(names[:8])}" + (" ..." if len(names) > 8 else "")
        files[key] = [p.name]
    return areas, files


def _base_image() -> str:
    """The exact base image (by digest) that every task Dockerfile starts FROM."""
    for line in (ROOT / "factory" / "templates" / "Dockerfile").read_text().splitlines():
        if line.startswith("FROM "):
            return line.split()[1]
    raise RuntimeError("template Dockerfile has no FROM line")


def _pinned_install(repo: Path, target: str, group: str = "") -> str:
    """Build the install line with EVERY test dependency pinned to an exact version.

    Like writing down the exact recipe instead of "some flour": `pip install --dry-run
    --report` resolves the project's test extras/group plus pytest and coverage inside the
    same pinned base image, and we copy the chosen versions into the Dockerfile
    (harbor lint --select ALL: unpinned-python-dependency). The project itself stays an
    editable install from /app. If Docker or the network is not available, we fall back to
    the unpinned line and say so, so the user can pin by hand.
    """
    pip_up = "pip install --no-cache-dir -q --upgrade pip && " if group else ""
    extra_args = f" --group {group}" if group else ""
    script = (f"cp -r /src /w && cd /w && {pip_up}pip install -q --dry-run --ignore-installed "
              f"--report /tmp/r.json '{target}'{extra_args} pytest coverage >/dev/null && cat /tmp/r.json")
    try:
        # The slim image has no git, so setuptools-scm / hatch-vcs projects cannot read their
        # own version; a stand-in version is fine because only the DEPENDENCIES are resolved.
        out = subprocess.run(["docker", "run", "--rm", "-e", "SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0", "-v", f"{repo}:/src:ro", _base_image(), "sh", "-c", script],
                             capture_output=True, text=True, timeout=600, check=True).stdout
        report = json.loads(out)
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError) as err:
        print(f"  warning: could not resolve exact versions ({err}); install line is NOT pinned")
        return (f"{pip_up}pip install --no-cache-dir -q -e \"{target}\"{extra_args} pytest \"coverage>=7.6\"")
    pins = []
    pip_version = ""
    for item in report.get("install", []):
        meta = item.get("metadata", {})
        nm, ver = meta.get("name", ""), meta.get("version", "")
        if not nm or item.get("download_info", {}).get("dir_info") is not None:
            continue  # the project itself (a local folder): installed editable, not pinned
        if nm.lower() == "pip":
            pip_version = ver
            continue
        pins.append(f'"{nm}=={ver}"')
    if group:
        pip_up = f'pip install --no-cache-dir -q "pip=={pip_version or "25.3"}" && '
    return (f'{pip_up}pip install --no-cache-dir -q -e "{target}"{extra_args} ' + " ".join(sorted(pins, key=str.lower)))


def init_repo(url: str, ref: str = "", name: str = "") -> Profile:
    """Clone a GitHub repository, pin a release, and write profiles/<name>.json."""
    name = name or url.rstrip("/").removesuffix(".git").split("/")[-1].lower()
    # the name becomes a folder and a file name: plain characters only, never "." or ".."
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", name) or ".." in name:
        raise ValueError(f"unusable repository name {name!r}: pass --name")
    if ref.startswith("-"):
        raise ValueError(f"bad ref {ref!r}")
    repo = ROOT / "repos" / name
    if not repo.exists():
        _git("clone", "--quiet", url, str(repo))
    _git("fetch", "--quiet", "--tags", cwd=repo)
    if not ref:  # newest release tag reachable from the default branch; else the branch tip
        try:
            ref = _git("describe", "--tags", "--abbrev=0", cwd=repo)
        except RuntimeError:
            ref = _git("rev-parse", "HEAD", cwd=repo)
    commit = _git("rev-parse", f"{ref}^{{commit}}", cwd=repo)
    _git("checkout", "--quiet", commit, cwd=repo)
    main = ROOT / "repos" / f"{name}-main"
    if not main.exists():  # upstream tip, for the novelty checks
        _git("clone", "--quiet", "--depth", "1", url, str(main))
    pkg, src = _find_package(repo)
    tests_dir = next((t for t in ("tests", "test", f"{src}/tests") if (repo / t).is_dir()), "tests")
    areas, area_files = _areas(repo, src)
    # Test dependencies: the project's own test extras or dependency group if it declares one
    # (seen 3 Dec 2026: humanize needs pytest>=9 and freezegun, so pinning pytest would break it).
    py = _pyproject(repo)
    extras_keys = list(py.get("project", {}).get("optional-dependencies", {}))
    groups = list(py.get("dependency-groups", {}))
    extra = next((k for k in ("tests", "test", "testing", "dev") if k in extras_keys), "")
    group = next((k for k in ("tests", "test", "testing", "dev") if k in groups), "") if not extra else ""
    target = f".[{extra}]" if extra else "."
    install = _pinned_install(repo, target, group)
    prof = Profile(name=name, repo_url=url.removesuffix(".git"), base_commit=commit,
                   base_tag=ref if ref != commit else commit[:12], package=pkg, src=src, tests_dir=tests_dir,
                   install=install,
                   license=_license(repo), areas=areas, area_files=area_files)
    PROFILES.mkdir(exist_ok=True)
    (PROFILES / f"{name}.json").write_text(json.dumps(prof.__dict__, indent=1) + "\n")
    return prof
