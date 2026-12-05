# Click Task Factory - validation report

**1 shipped tasks** (in `tasks/`), from runs `20261202-225517`. Across all 1 real runs the factory tried 2 candidates; every rejection is in the proofreading curve and FMEA below.

## 0. Pre-registration

- run `20261202-225517`: plan fingerprint `9a49eca16b5f94d4...`, plan unchanged: **True**, factory code unchanged since then: **False** (False is expected: the code was improved after these runs, see docs/METHODS.md Part I)

## 1. Proofreading curve (all runs: candidates passing each stage)

| Stage | Passed | Reached |
|---|---|---|
| propose | 2 | 2 |
| gold | 2 | 2 |
| tests-static | 2 | 2 |
| spec-trace | 2 | 2 |
| red-green-regression | 1 | 2 |
| mutation | 1 | 1 |
| api-stub | 1 | 1 |
| capture-recapture | 1 | 1 |
| inter-rater | 1 | 1 |
| spec-audit | 1 | 1 |
| blind-solver | 1 | 1 |
| majority-vote | 1 | 1 |
| hygiene | 1 | 1 |
| stability | 1 | 1 |
| three-state | 1 | 1 |
| novelty-upstream | 1 | 1 |
| symmetry | 1 | 1 |
| ablation | 1 | 1 |
| coverage | 1 | 1 |
| harbor-lint | 0 | 1 |
| reward-probes | 1 | 1 |
| quality-tier | 1 | 1 |

## 2. Accepted tasks

| Task | Cell | F2P | P2P | Mutation | Rules caught by ablation | New-line coverage | Blind solver (one shot) | Probes (nop/oracle/sabotage/partial) |
|---|---|---|---|---|---|---|---|---|
| scoped-separators-context | i18n x api | 29 | 747 | 55/68 | 5/7 | 44/44 | 0.931 | 0/1/0/0.931 |

## 3. The verifier as a detector (signal detection)

- Sensitivity (good patch accepted, oracle = 1.0): 1/1 tasks
- Specificity (known-bad patch rejected: nop, sabotage, mutants, rule ablations): 62/77 = 0.805

## 3b. Agreement between independent judges

| Task | Rule labels: Cohen's kappa (writer vs BLINDED checker) | Majority vote: gold agrees with consensus | Gold outvoted on |
|---|---|---|---|
| scoped-separators-context | 1.0 (almost perfect) | 0.966 | 0 inputs |

## 3c. Extra measurements from physics, ecology and maths

| Task | Symmetry (renamed-locals solution passes) | Capture-recapture: est. behaviour-changing mutants (missed by both) | Set cover: tests doing the work | Compiler-equivalent / duplicate mutants dropped |
|---|---|---|---|---|
| scoped-separators-context | checked, failing 0 | 55.0 (0.0) | 6 of 29 | 0 / 4 |

Quality tier per task (failure-based design: hard failures reject, soft ones are labelled):

- scoped-separators-context: **silver** ["rule underdose: rules with < 2 tests {'R8': 0, 'R10': 1}", "rules not caught by ablation: ['R6']", "rule underdose (fewer than 2 tests): {'R8': 0, 'R10': 1}"]

## 2b. Real Harbor runs

`oracle` = reference solution, `nop` = no change; the agent is Harbor's terminus-2 with Claude Haiku 5.5, one attempt, 50-turn cap. The agent can run commands and tests, so it is a much stronger difficulty measure than the one-shot blind solver.

| Task | Harbor oracle | Harbor nop | terminus-2 reward | turns | cost (USD) |
|---|---|---|---|---|---|
| scoped-separators-context | None | None | None | None | None |

## 2c. Reward balance (Paracelsus: the dose makes the poison)

Each graded test is one share of the reward. No rule should hold more than 25% (overdose) or fewer than 2 tests (underdose).

| Task | Biggest rule share | Overdose | Underdose |
|---|---|---|---|
| scoped-separators-context | 24% | none | {'R8': 0, 'R10': 1} |

## 2d. Fuzzy quality, readability, and the zone of proximal development

Fuzzy logic (Zadeh 1965): each measurement gets a DEGREE of "good" in [0, 1] instead of a pass/fail line; the weakest link (fuzzy AND = min) names the side to improve. Readability: Flesch reading ease of the spec (cognitive load; 60+ plain, 30-50 technical). Zone (Vygotsky): a task tells most about an agent that SOMETIMES succeeds (agent reward 0.2-0.9).

| Task | Fuzzy quality | Weakest side | Overall | Flesch | Zone for terminus-2 + Haiku | Tests beyond the spec's examples (Bloom) |
|---|---|---|---|---|---|---|
| scoped-separators-context | good | ablation (0.629) | 0.832 | 36.4 (technical) | not measured | 10/15 |

## 4. FMEA: failure modes seen, where they were caught, and the fix

Failure Mode and Effects Analysis (NASA / aerospace practice), built from the ledger.

| Failure mode | Times | Caught at stage | Mitigation fed back to the model |
|---|---|---|---|
| gold_fails_tests | 3 | red-green-regression | Implement every numbered rule exactly as written, including exact error messages. |
| regression_broken | 2 | red-green-regression | Keep all existing behaviour unchanged when the new option/argument is not used. |
| red_green | 1 | REJECTED | repair loop / rejection |
| mutants_survive | 1 | mutation-round-0 | Add tests for boundary values and for each branch of the new code. For exact messages, compare the whole line (e.g. `line in result.output.splitlines()` or `==`), not a substring: `'msg' in output` also accepts 'XXmsg'. |
| lint | 1 | harbor-lint | repair loop / rejection |

## 5. Control chart (Shewhart p-chart): is any stage failing more than usual?

Needs at least one earlier run to compare with.

Lessons fed into the next run:

- Implement every numbered rule exactly as written, including exact error messages.
- Design a feature that needs changes in at least two source files and real logic, not a thin wrapper.
- Add tests for boundary values and for each branch of the new code. For exact messages, compare the whole line (e.g. `line in result.output.splitlines()` or `==`), not a substring: `'msg' in output` also accepts 'XXmsg'.
- Each `search` text must be copied exactly from the current file, including indentation; keep search blocks short (3-8 lines).
- Pick a feature whose public names do not exist in click or its upstream main branch.
