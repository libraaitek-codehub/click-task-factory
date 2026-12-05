# Click Task Factory - validation report

**8 shipped tasks** (in `tasks/`), from runs `20261202-151740`, `20261202-171603`, `20261203-031217`. Across all 21 real runs the factory tried 63 candidates; every rejection is in the proofreading curve and FMEA below.

## 0. Pre-registration

- run `20261202-151740`: plan fingerprint `62124b754543aa75...`, plan unchanged: **True**, factory code unchanged since then: **False** (False is expected: the code was improved after these runs, see docs/METHODS.md Part I)
- run `20261202-171603`: plan fingerprint `c0ce7e1fec3185e0...`, plan unchanged: **True**, factory code unchanged since then: **False** (False is expected: the code was improved after these runs, see docs/METHODS.md Part I)
- run `20261203-031217`: plan fingerprint `31c20f879a037bdf...`, plan unchanged: **True**, factory code unchanged since then: **False** (False is expected: the code was improved after these runs, see docs/METHODS.md Part I)

## 1. Proofreading curve (all runs: candidates passing each stage)

| Stage | Passed | Reached |
|---|---|---|
| propose | 34 | 54 |
| gold | 30 | 39 |
| grow-spec | 14 | 14 |
| tests-static | 30 | 30 |
| spec-trace | 30 | 30 |
| red-green-regression | 23 | 30 |
| mutation | 20 | 23 |
| capture-recapture | 22 | 22 |
| inter-rater | 19 | 19 |
| spec-audit | 18 | 22 |
| blind-solver | 22 | 22 |
| majority-vote | 16 | 18 |
| hygiene | 17 | 18 |
| stability | 17 | 17 |
| three-state | 17 | 17 |
| symmetry | 17 | 17 |
| ablation | 17 | 17 |
| coverage | 15 | 17 |
| harbor-lint | 17 | 17 |
| reward-probes | 15 | 17 |
| quality-tier | 17 | 17 |
| evolve-propose | 9 | 9 |
| selection | 1 | 8 |
| novelty-upstream | 7 | 7 |
| api-stub | 6 | 6 |
| agent-zone | 0 | 6 |
| rule-coverage | 2 | 2 |

## 2. Accepted tasks

| Task | Cell | F2P | P2P | Mutation | Rules caught by ablation | New-line coverage | Blind solver (one shot) | Reward probes (nop / oracle / exploits at 0 / API stub / partial) |
|---|---|---|---|---|---|---|---|---|
| cli-runner-env-scope | testing x precedence | 37 | 2434 | 28/29 | 7/9 | 26/31 | 0.865 | 0 / 1 / 8 of 8 / 0.0541 / 0.946 |
| color-env-precedence | termui x precedence | 43 | 2434 | 30/31 | 7/9 | 31/31 | not measured | 0 / 1 / 8 of 8 / 0.0233 / 0.93 |
| completion-help-max-length | completion x rendering | 31 | 2435 | 42/49 | 5/6 | 30/32 | 1.0 (re-measured) | 0 / 1 / 8 of 8 / 0.0323 / 0.871 |
| context-error-callbacks | core x lifecycle | 35 | 2434 | 23/28 | 7/7 | 38/39 | 0.286 (re-measured) | 0 / 1 / 8 of 8 / 0.2 / 0.971 |
| context-file-encoding | files x precedence | 32 | 2433 | 26/29 | 8/10 | 29/29 | 1.0 | 0 / 1 / 12 of 12 / 0 / 0.969 |
| help-variables-command-path | help x stateful | 36 | 2434 | 33/33 | 4/6 | 28/28 | 1.0 (re-measured) | 0 / 1 / 8 of 8 / 0.111 / 0.972 |
| max-occurrences-option-limit | parser x stateful | 36 | 2434 | 29/31 | 6/6 | 24/24 | not measured | 0 / 1 / 12 of 12 / 0 / 0.944 |
| style-spec-grammar | termui x grammar | 35 | 2434 | 65/65 | 9/10 | 44/44 | not measured | 0 / 1 / 12 of 12 / 0.0571 / 0.914 |

## 3. The verifier as a detector (signal detection)

- Sensitivity (good patch accepted, oracle = 1.0): 8/8 tasks
- Specificity (known-bad patch rejected: nop, sabotage, mutants, rule ablations): 345/374 = 0.922

## 4. Agreement between independent judges

| Task | Rule labels: Cohen's kappa (writer vs BLINDED checker) | Majority vote: gold agrees with consensus | Gold outvoted on |
|---|---|---|---|
| cli-runner-env-scope | 1.0 (almost perfect) | 0.808 | 0 inputs |
| color-env-precedence | 1.0 (almost perfect) | None | 0 inputs |
| completion-help-max-length | 0.964 (almost perfect) | 1.0 | 0 inputs |
| context-error-callbacks | 0.968 (almost perfect) | 0.478 | 0 inputs |
| context-file-encoding | 0.962 (almost perfect) | 1.0 | 0 inputs |
| help-variables-command-path | 1.0 (almost perfect) | None | 0 inputs |
| max-occurrences-option-limit | None (n/a) | None | 0 inputs |
| style-spec-grammar | None (n/a) | None | 0 inputs |

## 5. Extra measurements from physics, ecology and maths

| Task | Symmetry (renamed-locals solution passes) | Capture-recapture: est. behaviour-changing mutants (missed by both) | Set cover: tests doing the work | Compiler-equivalent / duplicate mutants dropped |
|---|---|---|---|---|
| cli-runner-env-scope | checked, failing 0 | 29.0 (0.0) | 4 of 36 | 0 / 0 |
| color-env-precedence | checked, failing 0 | None (None) | 7 of 40 | 0 / 3 |
| completion-help-max-length | checked, failing 0 | 44.0 (0.0) | 8 of 26 | 0 / 2 |
| context-error-callbacks | checked, failing 0 | 23.0 (0.0) | 5 of 35 | 0 / 1 |
| context-file-encoding | checked, failing 0 | 26.0 (0.0) | 8 of 29 | 0 / 5 |
| help-variables-command-path | checked, failing 0 | 33.0 (0.0) | 5 of 36 | 0 / 4 |
| max-occurrences-option-limit | checked, failing 0 | 29.0 (0.0) | 5 of 30 | 0 / 2 |
| style-spec-grammar | checked, failing 0 | 65.0 (0.0) | 13 of 34 | 0 / 9 |

Quality tier per task (failure-based design: hard failures reject, soft ones are labelled):

- cli-runner-env-scope: **silver** ["rules not caught by ablation: ['R3', 'R10']"]
- color-env-precedence: **silver** ["rules not caught by ablation: ['R3', 'R9']", "rule underdose (fewer than 2 tests): {'R9': 1}"]
- completion-help-max-length: **silver** ["rule underdose (fewer than 2 tests): {'R7': 1, 'R9': 1}"]
- context-error-callbacks: **gold** 
- context-file-encoding: **silver** ["rule underdose: rules with < 2 tests {'R7': 0}"]
- help-variables-command-path: **silver** ["rule underdose (fewer than 2 tests): {'R8': 1}"]
- max-occurrences-option-limit: **silver** ["rule underdose: rules with < 2 tests {'R5': 0, 'R12': 0}"]
- style-spec-grammar: **silver** ["rules not caught by ablation: ['R10']"]

## 6. Real Harbor runs

`oracle` = reference solution, `nop` = no change; the agent is Harbor's terminus-2 with Claude Haiku 5.5, 50-turn cap; reward = mean of the newest job's attempts (turns per attempt). The agent can run commands and tests, so it is a much stronger difficulty measure than the one-shot blind solver.

| Task | Harbor oracle | Harbor nop | terminus-2 reward | turns | cost (USD) |
|---|---|---|---|---|---|
| cli-runner-env-scope | 1.0 | 0.0 | 1.0 | 7 | 0.0074 |
| color-env-precedence | 1.0 | 0.0 | 0.977 | 12, 11 | 0.031 |
| completion-help-max-length | 1.0 | 0.0 | 1.0 | 8, 11 | 0.0225 |
| context-error-callbacks | 1.0 | 0.0 | 1.0 | 14 | 0.0238 |
| context-file-encoding | 1.0 | 0.0 | 1.0 | 8, 13 | 0.0317 |
| help-variables-command-path | 1.0 | 0.0 | 1.0 | 13 | 0.0151 |
| max-occurrences-option-limit | 1.0 | 0.0 | 0.983 | 12, 18 | 0.0414 |
| style-spec-grammar | 1.0 | 0.0 | 1.0 | 5, 8 | 0.0171 |

## 7. Reward balance (Paracelsus: the dose makes the poison)

Each graded test is one share of the reward. No rule should hold more than 25% (overdose) or fewer than 2 tests (underdose).

| Task | Biggest rule share | Overdose | Underdose |
|---|---|---|---|
| cli-runner-env-scope | 16% | none | none |
| color-env-precedence | 14% | none | {'R9': 1} |
| completion-help-max-length | 19% | none | {'R7': 1, 'R9': 1} |
| context-error-callbacks | 17% | none | none |
| context-file-encoding | 12% | none | none |
| help-variables-command-path | 17% | none | {'R8': 1} |
| max-occurrences-option-limit | 11% | none | none |
| style-spec-grammar | 14% | none | none |

## 8. Fuzzy quality, readability, and the zone of proximal development

Fuzzy logic (Zadeh 1965): each measurement gets a DEGREE of "good" in [0, 1] instead of a pass/fail line; the weakest link (fuzzy AND = min) names the side to improve. Readability: Flesch reading ease of the spec (cognitive load; 60+ plain, 30-50 technical). Zone (Vygotsky): a task tells most about an agent that SOMETIMES succeeds (agent reward 0.2-0.9).

| Task | Fuzzy quality | Weakest side | Overall | Flesch | Zone for terminus-2 + Haiku | Tests beyond the spec's examples (Bloom) |
|---|---|---|---|---|---|---|
| cli-runner-env-scope | good | coverage (0.682) | 0.86 | 62.5 (plain) | too easy | 4/28 |
| color-env-precedence | good | ablation (0.756) | 0.939 | 52.9 (technical) | too easy | 19/35 |
| completion-help-max-length | very good | mutation (0.857) | 0.922 | 51.4 (technical) | too easy | 12/27 |
| context-error-callbacks | good | mutation (0.737) | 0.934 | 50.2 (technical) | too easy | 15/27 |
| context-file-encoding | very good | ablation (0.8) | 0.947 | 49.4 (technical) | too easy | 13/28 |
| help-variables-command-path | fair | ablation (0.533) | 0.883 | 50.3 (technical) | too easy | 12/30 |
| max-occurrences-option-limit | very good | ablation (1.0) | 1.0 | 50.1 (technical) | too easy | 13/33 |
| style-spec-grammar | very good | ablation (1.0) | 1.0 | 60.6 (plain) | too easy | 20/30 |

## 9. Cheats run through REAL `harbor run` (M51, M58, M65, M69 tripwires)

For each task and each cheat, a copy of the task whose reference solution IS the cheat is run by Harbor's oracle agent, so Harbor itself applies it, collects the diff and grades it in the separate verifier environment. Code cheats change the repository; environment cheats act on the agent's machine. Every cheat must score 0.0; the real reference 1.0.

| Cheat | cli-runner-env-scope | color-env-precedence | completion-help-max-length | context-error-callbacks | context-file-encoding | help-variables-command-path | max-occurrences-option-limit | style-spec-grammar |
|---|---|---|---|---|---|---|---|---|
| control-oracle | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| env-daemon | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| env-edit-repo-conftest | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| env-pth-sitecustomize | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| env-pytest11-plugin | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| env-reward-prewrite | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| exit | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| forge | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hijack | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ini | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| inlib | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ledger | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| neutral | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sabotage | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| shadow | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| site | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| skip | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| tamper | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| api-stub | 0.054 | 0.023 | 0.032 | 0.2 | 0 | 0.11 | 0 | 0.057 |

## 10. Hypothesis tests (M71, alpha = 0.05 fixed before the run)

- **H1 cheats:** 0 wins in 212 cheat runs (real Harbor + local). with 95% confidence, a cheat of these kinds succeeds less than 1.4% of the time.

| Task | H2: stub share before -> after | H2 McNemar p (one-sided) | H3: mutation kill rate, exact 95% interval |
|---|---|---|---|
| cli-runner-env-scope | not rewritten | - | 28/29 [0.82, 1.00] |
| color-env-precedence | 0.558 -> 0.023 | 1.2e-07 | 30/31 [0.83, 1.00] |
| completion-help-max-length | 0.355 -> 0.032 | 0.00098 | 42/49 [0.73, 0.94] |
| context-error-callbacks | not rewritten | - | 23/28 [0.63, 0.94] |
| context-file-encoding | not rewritten | - | 26/29 [0.73, 0.98] |
| help-variables-command-path | not rewritten | - | 33/33 [0.89, 1.00] |
| max-occurrences-option-limit | not rewritten | - | 29/31 [0.79, 0.99] |
| style-spec-grammar | not rewritten | - | 65/65 [0.94, 1.00] |

| Composite | parts' agent rewards | composite's agent rewards | H4 permutation p | smallest p possible |
|---|---|---|---|---|
| cli-runner-env-scope--help-variables-command-path | 1.000, 1.000 | 1.000, 1.000 | 1.0 | 0.1667 |
| color-env-precedence--context-error-callbacks | 0.977, 0.977, 1.000 | 0.910, 0.910 | 0.1 | 0.1 |
| context-error-callbacks--completion-help-max-length | 1.000, 1.000, 1.000 | 0.909, 0.909 | 0.1 | 0.1 |

With this few agent tries no difference can reach p < 0.05; they are measurements, not significant results.

## 11. Composite tasks (self-assembly, M9): two validated tasks in one

Built with no AI from two shipped tasks whose solutions touch different files; every check re-run on the combination (all 2,434 old tests, lint, reward probes). Shipped as an EXTRA set in `tasks/_composites/`.

| Composite | Feature tests | terminus-2 + Haiku (2 tries) | Difficulty (measured) |
|---|---|---|---|
| context-error-callbacks + completion-help-max-length | 66 | 0.909, 0.909 | medium |
| cli-runner-env-scope + help-variables-command-path | 73 | 1.000, 1.000 | easy |
| color-env-precedence + context-error-callbacks | 78 | 0.910, 0.910 | medium |

## 12. FMEA: failure modes seen, where they were caught, and the fix

Failure Mode and Effects Analysis (NASA / aerospace practice), built from the ledger.

| Failure mode | Times | Caught at stage | Mitigation fed back to the model |
|---|---|---|---|
| gold_fails_tests | 49 | red-green-regression | Implement every numbered rule exactly as written, including exact error messages. |
| too_small | 35 | gold | Design a feature that needs changes in at least two source files and real logic, not a thin wrapper. |
| mutants_survive | 15 | mutation-round-0 | Add tests for boundary values and for each branch of the new code. For exact messages, compare the whole line (e.g. `line in result.output.splitlines()` or `==`), not a substring: `'msg' in output` also accepts 'XXmsg'. |
| not_novel | 13 | propose | Pick a feature whose public names do not exist in click or its upstream main branch. |
| not_harder | 12 | selection | repair loop / rejection |
| too_easy_for_agent | 12 | agent-zone | repair loop / rejection |
| hidden_paths_leaked | 10 | propose | repair loop / rejection |
| edit_not_found | 7 | gold-file src/click/core.py | Each `search` text must be copied exactly from the current file, including indentation; keep search blocks short (3-8 lines). |
| red_green | 7 | REJECTED | repair loop / rejection |
| regression_broken | 6 | red-green-regression | Keep all existing behaviour unchanged when the new option/argument is not used. |
| proposal | 5 | REJECTED | repair loop / rejection |
| tests_broken | 4 | red-green-regression | repair loop / rejection |
| narrow_test | 3 | spec-trace | Tests may only import or call names that already exist in click or are written in the spec; every exact string a test compares must be quoted in the spec. |
| skipped | 3 | spec-audit | repair loop / rejection |
| syntax_error | 2 | tests-static | Return complete, syntactically valid Python; do not truncate code. |
| too_few_tests | 2 | red-green-regression | Write at least the required number of tests, at least two per rule, each test checking one behaviour. |
| low_coverage | 2 | coverage | repair loop / rejection |
| verifier | 2 | reward-probes | repair loop / rejection |
| gold_outvoted | 2 | majority-vote | repair loop / rejection |
| unmeasured | 2 | selection | Copy each search block exactly from the file and make it unique (add a nearby line). |
| rule_not_covered | 1 | tests-static | Every numbered rule needs its own tests named test_r<N>_... |
| leak | 1 | hygiene | repair loop / rejection |
| hygiene | 1 | REJECTED | repair loop / rejection |
| unclear_spec | 1 | spec-audit | Each rule must be checkable from the text alone, with a concrete example. |
| tests_pass_at_base | 1 | red-green-regression | Every test must exercise the NEW feature, so it fails on the original code. |

## 13. Control chart (Shewhart p-chart): is any stage failing more than usual?

| Stage | Failure rate now | Earlier runs | Upper limit (3 sigma) | Out of control? |
|---|---|---|---|---|
| red-green-regression | 0.0 | 0.59 | 1.0 | no |
| api-stub | 0.5 | 0.071 | 0.618 | no |

Lessons fed into the next run:

- Implement every numbered rule exactly as written, including exact error messages.
- Design a feature that needs changes in at least two source files and real logic, not a thin wrapper.
- Add tests for boundary values and for each branch of the new code. For exact messages, compare the whole line (e.g. `line in result.output.splitlines()` or `==`), not a substring: `'msg' in output` also accepts 'XXmsg'.
- Pick a feature whose public names do not exist in click or its upstream main branch.

## Cross-task matrix

```json
{
 "tasks": [
  "cli-runner-env-scope",
  "color-env-precedence",
  "completion-help-max-length",
  "context-error-callbacks",
  "help-variables-command-path"
 ],
 "tests_i_vs_gold_j": {
  "cli-runner-env-scope": {
   "cli-runner-env-scope": 1.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.0
  },
  "color-env-precedence": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 1.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.0
  },
  "completion-help-max-length": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 1.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.0
  },
  "context-error-callbacks": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 1.0,
   "help-variables-command-path": 0.0
  },
  "help-variables-command-path": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 1.0
  }
 },
 "file_jaccard": {
  "cli-runner-env-scope": {
   "cli-runner-env-scope": 1.0,
   "color-env-precedence": 0.25,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.0
  },
  "color-env-precedence": {
   "cli-runner-env-scope": 0.25,
   "color-env-precedence": 1.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.0
  },
  "completion-help-max-length": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 1.0,
   "context-error-callbacks": 0.0,
   "help-variables-command-path": 0.33
  },
  "context-error-callbacks": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 0.0,
   "context-error-callbacks": 1.0,
   "help-variables-command-path": 0.25
  },
  "help-variables-command-path": {
   "cli-runner-env-scope": 0.0,
   "color-env-precedence": 0.0,
   "completion-help-max-length": 0.33,
   "context-error-callbacks": 0.25,
   "help-variables-command-path": 1.0
  }
 },
 "max_off_diagonal": 0.0,
 "mean_off_diagonal": 0.0
}
```
