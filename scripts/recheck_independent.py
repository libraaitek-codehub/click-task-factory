"""Re-run the two INDEPENDENT checks on a finished task: the blinded spec audit and the blind
solver (M-series: second rater + blind solve). Used when a run skipped them, e.g. because the
free checker had used its daily quota (3 Dec 2026: OpenRouter free tier, 50 requests a day).

    source ~/.factory_keys
    FACTORY_SOLVER_BACKEND=gemini FACTORY_SOLVER_MODEL=gemini-3.8-flash \\
        python scripts/recheck_independent.py <task_dir> [<task_dir> ...]

The checker must be a different model family from the task's writer. Nothing in the task is
changed: tests the audit calls unjustified are REPORTED for a person to review, not dropped.
Writes evidence/recheck-<slug>.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory.config import EVIDENCE, Settings  # noqa: E402
from factory.matrix import Cell  # noqa: E402
from factory.package import test_filename  # noqa: E402
from factory.pipeline import Candidate, Factory  # noqa: E402


def proposal_for(slug: str) -> dict:
    """The newest accepted evidence file for this task holds its proposal (rules, target files)."""
    for f in sorted(EVIDENCE.glob(f"*-{slug}.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        e = json.loads(f.read_text())
        if (e.get("proposal") or {}).get("slug") == slug:
            return e["proposal"]
    raise SystemExit(f"{slug}: no evidence file with its proposal")


def main(dirs: list[str]) -> int:
    f = Factory(Settings(), run_id="recheck-independent")
    if f.solver.backend in ("anthropic", "claude-code"):  # our tasks were written by Claude Haiku
        raise SystemExit("the checker must not be the writer's model family (Anthropic)")
    f.red_green = lambda c: None  # never change the task here; report only
    for d in map(Path, dirs):
        slug = d.name
        c = Candidate(Cell("recheck", "recheck"), 0)
        c.proposal = proposal_for(slug)
        c.instruction = (d / "instruction.md").read_text()
        c.gold_patch = (d / "solution" / "patch.diff").read_text()
        c.test_text = (d / "tests" / test_filename(slug)).read_text()
        c.f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
        c.p2p = json.loads((d / "tests" / "pass_to_pass.json").read_text())
        before = c.test_text
        f.audit_and_solve(c)
        out = {"task": slug, "checker": f.solver.name,
               "spec_audit": c.evidence.get("spec_audit"), "inter_rater": c.evidence.get("inter_rater"),
               "blind_solver": {k: v for k, v in (c.evidence.get("blind_solver") or {}).items()
                                if k not in ("patch",)},
               "tests_unchanged": c.test_text == before or "(audit wanted to drop tests: review them)"}
        (EVIDENCE / f"recheck-{slug}.json").write_text(json.dumps(out, indent=1, default=str))
        sa, bs = out["spec_audit"], out["blind_solver"]
        audit = (f"audit {sa['tests_reviewed']} tests, {len(sa['unjustified'])} unjustified" if sa
                 else "AUDIT DID NOT RUN (checker error: see the ledger), so nothing is proven")
        solve = (f"blind solver reward {bs.get('reward')} ({bs.get('passed')}/{bs.get('total')})"
                 if bs.get("reward") is not None else "BLIND SOLVER UNMEASURED")
        print(f"{slug}: {audit}; {solve}")
        out["complete"] = bool(sa) and bs.get("reward") is not None
        (EVIDENCE / f"recheck-{slug}.json").write_text(json.dumps(out, indent=1, default=str))
        for u in (sa or {}).get("unjustified", [])[:10]:
            print(f"   unjustified? {u.get('name')}: {str(u.get('reason', ''))[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
