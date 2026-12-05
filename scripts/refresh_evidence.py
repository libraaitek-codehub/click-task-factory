"""Re-measure shipped tasks with TODAY's checks and store the results in their evidence:
reward probes (nop, oracle, 8 exploits, API stub, partial) and upstream-main novelty.
No model is called.   python scripts/refresh_evidence.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import ablate, gates, probes  # noqa: E402
from factory.report import shipped_evidence  # noqa: E402
from factory.config import EVIDENCE, TASKS  # noqa: E402

for e in shipped_evidence():
    slug = e["proposal"]["slug"]
    d = TASKS / slug
    gold = (d / "solution" / "patch.diff").read_text()
    tests = {p.name: p.read_text() for p in (d / "tests").glob("test_feature_*.py")}
    f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    partial = None
    if e.get("ablation", {}).get("per_rule"):
        try:
            partial = ablate.partial_patches(ablate.run(gold, tests, [r["id"] for r in e["proposal"]["rules"]], f2p), len(f2p))
        except Exception:
            partial = None
    rp = probes.run_reward_probes(d, gold, partial)
    nv = gates.behaviour_novelty(tests, f2p)
    path = EVIDENCE / e["_evidence_file"]
    full = json.loads(path.read_text())
    full["reward_probes_before_refresh"] = full.get("reward_probes")
    full["reward_probes"] = rp
    full["behaviour_novelty"] = nv.data
    path.write_text(json.dumps(full, indent=1, default=str))
    print(f"{slug}: verifier_ok {rp['verifier_ok']}, stub {rp.get('api_stub')}, partial {rp.get('partial')}, "
          f"upstream {nv.data.get('count')}/{nv.data.get('total')}", flush=True)
