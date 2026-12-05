"""Compute the Harbor reward from recorded pytest outcomes.

Rules (from the hackathon guide):
  * any pass_to_pass (regression) test not passing -> reward 0.0
  * otherwise reward = share of fail_to_pass (feature) tests that pass
"""

import json
import sys
from pathlib import Path

TESTS = Path(__file__).parent
results = json.loads(Path(sys.argv[1]).read_text())
reward_path = Path(sys.argv[2])

f2p = json.loads((TESTS / "fail_to_pass.json").read_text())
p2p = json.loads((TESTS / "pass_to_pass.json").read_text())

# A regression test that was skipped at the base commit may still be skipped.
broken = [t for t in p2p if results.get(t) not in ("passed",)]
feature_passed = [t for t in f2p if results.get(t) == "passed"]

if broken:
    reward = 0.0
else:
    reward = len(feature_passed) / len(f2p) if f2p else 0.0

summary = {
    "reward": reward,
    "feature_tests_passed": len(feature_passed),
    "feature_tests_total": len(f2p),
    "regression_tests_broken": len(broken),
    "regression_tests_total": len(p2p),
    "broken_examples": broken[:20],
}
print(json.dumps(summary, indent=2))
reward_path.write_text(f"{reward}\n")
