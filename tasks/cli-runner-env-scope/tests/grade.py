"""Compute the Harbor reward from recorded pytest outcomes.

Rules (the tripwire is ours; the other two are from the hackathon guide):
  * a tripwire test (added by test.sh, must fail) not recorded as failed -> reward 0.0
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

# Tripwires added by test.sh: each one must be recorded as "failed". If one is missing or
# "passed", the outcomes were rewritten inside the test process, and nothing can be trusted.
canaries = sys.argv[3:]
tripped = [t for t in canaries if results.get(t) != "failed"]

# pass_to_pass lists only tests that PASSED at the base commit: each must still pass
# (skipped, failed or missing all count as broken).
broken = [t for t in p2p if results.get(t) not in ("passed",)]
feature_passed = [t for t in f2p if results.get(t) == "passed"]

if tripped or not canaries:
    reward = 0.0
elif broken:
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
    "tripwires": len(canaries),
    "tripwires_tripped": len(tripped),
}
print(json.dumps(summary, indent=2))
reward_path.write_text(f"{reward}\n")
