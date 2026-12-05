#!/usr/bin/env bash
# Final full test suite, 3 Dec 2026 night. No model calls; Docker and Harbor only.
cd "$(dirname "$0")/.."
log=runs/final_suite.log; : > $log
say() { echo "[$(date +%H:%M)] $*" | tee -a $log; }
say "1. unit tests: $(.venv/bin/python -m pytest -q tests_factory 2>&1 | tail -1)"
say "1b. lint (pyflakes errors): $(uvx ruff check --select F,E9 factory scripts tests_factory website 2>&1 | tail -1)"
.venv/bin/python scripts/verify_all.py > runs/final_verify_all.log 2>&1
say "2. verify_all: $(tail -1 runs/final_verify_all.log)"; grep "^\[FAIL" runs/final_verify_all.log | sed 's/^/     /' | tee -a $log
for t in $(ls tasks | grep -v "^_"); do for a in nop oracle; do
  rm -rf runs/harbor-final4-$t-$a
  .venv/bin/harbor run -p tasks/$t -a $a -k 1 -o runs/harbor-final4-$t-$a --no-delete -y > /dev/null 2>&1
  r=$(find runs/harbor-final4-$t-$a -name reward.txt | head -1 | xargs cat 2>/dev/null)
  echo "harbor $t $a ${r:-NONE}" >> runs/harbor-final-4.log
done; done
say "3. real Harbor nop/oracle: $(grep -c ' nop 0' runs/harbor-final-4.log)/8 nop 0.0, $(grep -c ' oracle 1' runs/harbor-final-4.log)/8 oracle 1.0"
.venv/bin/python scripts/harbor_exploits.py --concurrent 4 > runs/final_exploits.log 2>&1
say "4. cheats through real Harbor: $(tail -1 runs/final_exploits.log)"
.venv/bin/python scripts/certify.py > runs/final_certify.log 2>&1
say "5. certificates: $(.venv/bin/python scripts/certify.py --verify 2>&1 | grep -c '^OK')/8 verify OK"
.venv/bin/python scripts/hypothesis_tests.py > runs/final_hypothesis.log 2>&1
say "6. hypothesis tests: $(python3 -c "import json;d=json.load(open('evidence/hypothesis_tests.json'));a=d['H1_cheats']['all'];print(a['wins'],'wins in',a['trials'],'-> bound',a['upper_bound'])")"
.venv/bin/python scripts/offline_demo.py > runs/final_offline_demo.log 2>&1
say "7. offline demo: $(grep -o 'task(s) accepted.*' runs/final_offline_demo.log | tail -1)"
.venv/bin/python -m factory report > runs/final_report.log 2>&1
say "8. report: $(tail -1 runs/final_report.log | sed "s|$PWD/||")"
say "DONE"
