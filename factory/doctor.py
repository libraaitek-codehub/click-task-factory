"""Pre-flight checklist (aviation / launch-control style GO / NO-GO).

Failure-based design starts before launch: check everything that could make a
run fail, and say exactly how to fix it, before spending any model calls.
"""

from __future__ import annotations

import os
import shutil
import subprocess

from .config import BASE_COMMIT, CACHE, DEFAULT_MODELS, IMAGE, PROFILE, REPO, REPO_MAIN, REPO_URL, ROOT, Settings

KEYS = {"gemini": "GEMINI_API_KEY", "openrouter": "OPENROUTER_API_KEY", "groq": "GROQ_API_KEY",
        "openai-compat": "FACTORY_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def _ok(cmd: list[str]) -> tuple[bool, str]:
    try:
        p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
        return p.returncode == 0, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as err:
        return False, str(err)


def checklist() -> list[tuple[str, bool, str]]:
    s = Settings()
    items = []
    ok, out = _ok(["docker", "info", "--format", "{{.ServerVersion}}"])
    items.append(("Docker engine running", ok, out[:60] if ok else "start Docker"))
    ok, _ = _ok(["docker", "image", "inspect", IMAGE])
    items.append((f"Task image {IMAGE}", ok, "ready" if ok else "will be built on first use (needs network)"))
    ok, out = _ok(["git", "-C", str(REPO), "rev-parse", "HEAD"])
    items.append((f"{PROFILE.name} checkout at base commit", ok and out.startswith(BASE_COMMIT),
                  out[:12] if ok else f"python -m factory init-repo {REPO_URL}"))
    items.append(("upstream main (novelty check)", REPO_MAIN.exists(),
                  "present" if REPO_MAIN.exists() else f"git clone --depth 1 {REPO_URL} {REPO_MAIN}"))
    harbor = ROOT / ".venv" / "bin" / "harbor"
    ok, out = _ok([str(harbor) if harbor.exists() else "harbor", "--version"])
    items.append(("Harbor 0.25.x", ok and out.startswith("0.25"), out[:20] if ok else 'pip install "harbor==0.25.*"'))
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    items.append(("Disk space >= 10 GB", free_gb >= 10, f"{free_gb:.0f} GB free"))
    for role, backend in (("writer", s.backend), ("checker", s.solver_backend or s.backend)):
        if backend in ("replay", "claude-code"):
            ok = backend == "replay" or shutil.which("claude") is not None
            items.append((f"{role} backend '{backend}'", ok, "no key needed"))
        else:
            env = KEYS.get(backend, "?")
            items.append((f"{role} key {env} set", bool(os.environ.get(env)),
                          f"model {s.model if role == 'writer' and s.model else DEFAULT_MODELS.get(backend, '')}"
                          if os.environ.get(env) else f"export {env}=...  (value is never printed)"))
    n = len(list(CACHE.glob("*.json"))) if CACHE.exists() else 0
    items.append(("Saved model answers (replay)", True, f"{n} cached answers"))
    return items


def main() -> int:
    items = checklist()
    for name, ok, note in items:
        print(f"  [{'GO   ' if ok else 'NO-GO'}] {name:<36} {note}")
    # real blockers only: a missing task image is built on first use, so it is not one
    # (3 Dec 2026 review: a fresh clone was told HOLD because the image did not exist yet)
    critical = [n for n, ok, _ in items if not ok and (n == "Docker engine running" or n.endswith("at base commit"))]
    keys = [n for n, ok, _ in items if "key" in n and not ok]
    if critical:
        print(f"\nLAUNCH: HOLD - fix first: {critical}")
        return 1
    print("\nLAUNCH: GO for `check` and `scripts/offline_demo.py` (no key needed)")
    print("        " + (f"HOLD for `run` until set: {keys}" if keys else "GO for `run` (keys present)"))
    return 0
