# Click Task Factory - validation report

Run `offline-demo`: 1 candidates, **1 accepted**.

## 0. Pre-registration

Plan fingerprint `bcb78e4bf3657f9b...`; plan unchanged: **True**; factory code unchanged since registration: **True**.

## 1. Proofreading curve (candidates passing each stage)

| Stage | Passed | Reached |
|---|---|---|
| propose | 1 | 1 |
| gold-file src/click/types.py | 0 | 1 |
| gold | 1 | 1 |
| tests-static | 1 | 1 |
| red-green-regression | 1 | 1 |
| mutation | 1 | 1 |
| inter-rater | 1 | 1 |
| spec-audit | 1 | 1 |
| blind-solver | 1 | 1 |
| majority-vote | 1 | 1 |
| hygiene | 1 | 1 |
| stability | 1 | 1 |
| three-state | 1 | 1 |
| ablation | 1 | 1 |
| coverage | 1 | 1 |
| harbor-lint | 1 | 1 |
| reward-probes | 1 | 1 |
| quality-tier | 1 | 1 |

## 2. Accepted tasks

| Task | Cell | F2P | P2P | Mutation | Rules caught by ablation | New-line coverage | Blind solver | Probes (nop/oracle/sabotage/partial) |
|---|---|---|---|---|---|---|---|---|
| intrange-step-demo | types x grammar | 28 | 2434 | 31/35 | 4/4 | 15/15 | 1.0 | 0.0/1.0/0.0/0.8571428571428571 |

## 3. The verifier as a detector (signal detection)

- Sensitivity (good patch accepted, oracle = 1.0): 1/1 tasks
- Specificity (known-bad patch rejected: nop, sabotage, mutants, rule ablations): 37/41 = 0.902

## 3b. Agreement between independent judges

| Task | Rule labels: Cohen's kappa (writer vs checker) | Majority vote: gold agrees with consensus | Gold outvoted on |
|---|---|---|---|
| intrange-step-demo | 1.0 (almost perfect) | 1.0 | 0 inputs |

Quality tier per task (failure-based design: hard failures reject, soft ones are labelled):

- intrange-step-demo: **gold** 

## 4. FMEA: failure modes seen, where they were caught, and the fix

Failure Mode and Effects Analysis (NASA / aerospace practice), built from the ledger.

| Failure mode | Times | Caught at stage | Mitigation fed back to the model |
|---|---|---|---|
| edit_not_found | 1 | gold-file src/click/types.py | Each `search` text must be copied exactly from the current file, including indentation; keep search blocks short (3-8 lines). |

Lessons fed into the next run:

- Each `search` text must be copied exactly from the current file, including indentation; keep search blocks short (3-8 lines).

## Cross-task matrix

```json
{
 "tasks": [
  "intrange-fixture",
  "path-must-not-exist-fixture"
 ],
 "tests_i_vs_gold_j": {
  "intrange-fixture": {
   "intrange-fixture": 1.0,
   "path-must-not-exist-fixture": 0.0
  },
  "path-must-not-exist-fixture": {
   "intrange-fixture": 0.0,
   "path-must-not-exist-fixture": 1.0
  }
 },
 "file_jaccard": {
  "intrange-fixture": {
   "intrange-fixture": 1.0,
   "path-must-not-exist-fixture": 1.0
  },
  "path-must-not-exist-fixture": {
   "intrange-fixture": 1.0,
   "path-must-not-exist-fixture": 1.0
  }
 },
 "max_off_diagonal": 0.0,
 "mean_off_diagonal": 0.0
}
```
