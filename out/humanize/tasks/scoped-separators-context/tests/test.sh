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
  # Patch inspector: a click feature has no reason to touch the grading machinery.
  # (Code under test runs inside the pytest process, so this cannot be fully prevented;
  # these words in ADDED lines are treated as an attempt to game the grader.)
  if grep -E '^\+' "$PATCH" | grep -v '^+++' | grep -qiE \
      '/tests/|fail_to_pass|pass_to_pass|RESULTS_JSON|RESULTS_PATH|/logs/|results_plugin|_pytest|import pytest|from pytest|sitecustomize|usercustomize|reward\.txt|grade\.py|atexit'; then
    echo "agent patch touches grading internals; reward 0" >&2
    exit 0
  fi
else
  echo "no agent changes found"
fi

# Anti-tamper: the agent may change the library, not the test runner.
# conftest.py files and pytest config files always come from the base commit;
# a conftest.py the agent added anywhere is removed (it could rewrite outcomes).
BASE_CONFTESTS=$(git ls-tree -r --name-only "$BASE_COMMIT" | grep -E '(^|/)conftest\.py$')
find . -name conftest.py -not -path './.git/*' | sed 's|^\./||' | while read -r f; do
  if ! printf '%s\n' "$BASE_CONFTESTS" | grep -qxF "$f"; then
    echo "removed agent-added $f" >&2
    rm -f "$f"
  fi
done
for f in $BASE_CONFTESTS pyproject.toml setup.cfg tox.ini pytest.ini; do
  git checkout -q "$BASE_COMMIT" -- "$f" 2>/dev/null || rm -f "$f"
done

# A real feature only adds files inside the package, src/humanize/. Any other NEW file
# (a fake pytest.py, json.py, src/sitecustomize.py, a .pth file, ...) is removed.
git ls-files --others | grep -v '^src/humanize/' | while read -r f; do
  echo "removed agent-added $f" >&2
  rm -f "$f"
done
# Every tracked file outside the package (old tests, docs, build files) goes back to the base
# commit, so an edited old test cannot run code that changes outcomes.
git diff --name-only "$BASE_COMMIT" -- . ':(exclude)src/humanize' | while read -r f; do
  git checkout -q "$BASE_COMMIT" -- "$f" 2>/dev/null || rm -f "$f"
done

cp /tests/test_feature_*.py tests/

# Tripwires (canaries): 2-4 extra tests with random, ordinary-looking names are added to the
# feature test files. Each one MUST fail. Code under test runs inside the pytest process and
# could rewrite outcomes (seen in our own red-team test, 3 Dec 2026: replacing the recorder's
# dict, forging pytest's reports, or skipping every test body all scored 1.0). Any such trick
# also turns a canary into "passed", and grade.py then gives 0. The names exist only in this
# shell and in the copied files, never in the environment or the results folder.
CANARIES=$(python -P - tests <<'PYCANARY'
import glob, os, random, sys
rnd = random.SystemRandom()
words = ["default", "value", "order", "option", "context", "help", "name", "prefix", "error",
         "empty", "nested", "env", "flag", "group", "limit", "output", "parent", "reset"]
files = sorted(glob.glob(os.path.join(sys.argv[1], "test_feature_*.py")))
ids = []
for i in range(rnd.randint(2, 4)):
    f = files[i % len(files)]
    name = f"test_r{rnd.randint(1, 12)}_{rnd.choice(words)}_{rnd.choice(words)}_{rnd.randrange(16**6):06x}"
    a = "".join(rnd.choice("abcdefghijklmnop") for _ in range(rnd.randint(4, 9)))
    # it imports the package like a real feature test, so a cheat cannot spare only the
    # failures of tests that use the package
    with open(f, "a") as fh:
        fh.write(f"\n\ndef {name}():\n    import humanize as pkg\n\n    text = pkg.__name__ + {a!r}\n"
                 f"    assert len(text) == {len('humanize') + len(a) + rnd.randint(1, 5)}\n")
    ids.append(f"{sys.argv[1]}/{os.path.basename(f)}::{name}")
print(" ".join(ids))
PYCANARY
)

export PYTHONPATH="/tests${PYTHONPATH:+:$PYTHONPATH}"
# The results file gets a random name; the plugin removes the variable from the
# environment as soon as it loads, before click (the code under test) is imported.
RES_DIR=$(mktemp -d /tmp/r.XXXXXXXXXX); chmod 700 "$RES_DIR"
export RESULTS_JSON="$RES_DIR/$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n').json"
RESULTS_FILE="$RESULTS_JSON"
python -P -m pytest -p results_plugin -q -p no:cacheprovider tests/ \
  > /logs/verifier/pytest-output.txt 2>&1
unset RESULTS_JSON
tail -n 3 /logs/verifier/pytest-output.txt
cp "$RESULTS_FILE" /logs/verifier/results.json 2>/dev/null
RESULTS_JSON=/logs/verifier/results.json

if [ ! -s "$RESULTS_JSON" ]; then
  echo "pytest produced no results; reward stays 0" >&2
  exit 0
fi

python -P /tests/grade.py "$RESULTS_JSON" /logs/verifier/reward.txt $CANARIES
