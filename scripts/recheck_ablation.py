"""Re-run rule ablation (no AI) on finished tasks and update their evidence files."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory import ablate  # noqa: E402
from factory.config import EVIDENCE, TASKS  # noqa: E402

for name in sys.argv[1:]:
    d = TASKS / name
    gold = (d / "solution" / "patch.diff").read_text()
    tests = {p.name: p.read_text() for p in (d / "tests").glob("test_feature_*.py")}
    f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    part3 = (d / "instruction.md").read_text().split("## Part 3", 1)[-1].split("## Part 4", 1)[0]
    rule_ids = [f"R{n}" for n in re.findall(r"^(\d+)\. ", part3, re.M)]
    ab = ablate.run(gold, tests, rule_ids, f2p)
    ab = {k: v for k, v in ab.items() if k != "patches"}
    for ev in sorted(EVIDENCE.glob(f"*-{name}.json")):
        e = json.loads(ev.read_text())
        if e.get("accepted"):
            e["ablation"] = ab
            ev.write_text(json.dumps(e, indent=1, default=str))
    per = ab.get("per_rule", {})
    counts = {}
    for v in per.values():
        counts[v.get("status")] = counts.get(v.get("status"), 0) + 1
    print(f"{name}: caught {ab.get('caught')}/{ab.get('total')} {counts}", flush=True)
