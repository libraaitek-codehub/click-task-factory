"""Run the API-stub hardening round (M64) on an already shipped task, then re-validate it.

    FACTORY_MAX_USD=2 python scripts/harden_stub_task.py <task>

1. Load the task (spec, gold, tests, fail_to_pass) and its accepted evidence.
2. Factory._stub_round: if an implementation with no behaviour passes more than 20% of the
   feature tests, the writer adds tests that only the real behaviour passes (one model call);
   the new tests must be valid fail-to-pass tests (red/green with all old tests).
3. Write a fixture to build/stub-harden/<task>/ for `python -m factory check`, which re-runs
   every non-AI check (mutation, ablation, coverage, probes, impossible twin). Install only
   after that check passes (scripts/install_checked.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory.config import EVIDENCE, TASKS, Settings  # noqa: E402
from factory.matrix import Cell  # noqa: E402
from factory.package import test_filename  # noqa: E402
from factory.pipeline import Candidate, Factory  # noqa: E402


def main(name: str) -> int:
    d = TASKS / name
    ev = [p for p in sorted(EVIDENCE.glob(f"2*-{name}.json")) if json.loads(p.read_text()).get("accepted")][-1]
    e = json.loads(ev.read_text())
    area, _, shape = e.get("cell", "core x api").partition(" x ")
    f = Factory(Settings(), run_id=f"stub-harden-{name}")
    c = Candidate(Cell(area, shape), 1)
    c.proposal = e["proposal"]
    c.instruction = (d / "instruction.md").read_text()
    c.gold_patch = (d / "solution" / "patch.diff").read_text()
    c.test_text = (d / "tests" / test_filename(name)).read_text()
    c.f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    c.p2p = json.loads((d / "tests" / "pass_to_pass.json").read_text())
    f._stub_round(c)
    r = c.evidence.get("api_stub_hardening", {})
    print(f"{name}: stub share {r.get('before')} -> {r.get('after', (r.get('rewrite') or {}).get('after', r.get('before')))}; "
          f"feature tests {len(c.f2p)}")
    out = ROOT / "build" / "stub-harden" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "gold.diff").write_text(c.gold_patch)
    (out / "instruction.md").write_text(c.instruction)
    (out / test_filename(name)).write_text(c.test_text)
    (out / "stub_round.json").write_text(json.dumps(r, indent=1))
    print(f"fixture for re-validation: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
