#!/bin/bash
# Verifier (runs in a fresh copy of the task environment, at the base commit).
#  1. Re-apply the agent's source changes collected as /logs/artifacts/agent.patch
#  2. Add this task's feature tests to the repository's original test suite
#  3. Run everything and compute the reward with grade.py
# Always (re)writes /logs/verifier/reward.txt.
set -u
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt

cd /app || exit 0

PATCH=/logs/artifacts/agent.patch
if [ -s "$PATCH" ]; then
  if ! git apply --whitespace=nowarn "$PATCH"; then
    echo "agent patch failed to apply; reward 0" >&2
    exit 0
  fi
  echo "applied agent patch ($(wc -l < "$PATCH") lines)"
else
  echo "no agent changes found"
fi

cp /tests/test_feature_*.py tests/

export PYTHONPATH="/tests${PYTHONPATH:+:$PYTHONPATH}"
export RESULTS_JSON=/logs/verifier/results.json
python -m pytest -p results_plugin -q -p no:cacheprovider tests/ \
  > /logs/verifier/pytest-output.txt 2>&1
tail -n 3 /logs/verifier/pytest-output.txt

if [ ! -s "$RESULTS_JSON" ]; then
  echo "pytest produced no results; reward stays 0" >&2
  exit 0
fi

python /tests/grade.py "$RESULTS_JSON" /logs/verifier/reward.txt
