# The Click Task Factory, explained simply

This guide is in parts. Read them in order, or jump to the part you need.

- Part 1: What we are building, and why
- Part 2: The journey of one task (the pipeline)
- Part 3: Every check, explained with an example
- Part 4: Ideas borrowed from science and engineering
- Part 5: Making free and small models succeed (jugaad)
- Part 6: Failure-based design (the Chandrayaan-3 lesson)
- Part 7: The code, file by file
- Part 8: How to run it
- Part 9: What is honest to say about it (limitations)

For a deeper look at any one method (all 72, each with its source, most with a
worked example), see [METHODS.md](METHODS.md).

---

## Part 1 - What we are building, and why

AI companies need **exams for coding AIs**. A good exam question for a coding AI is:

> "Here is a real project (click). Add this new feature. Hidden tests will check your work."

Writing such questions by hand is slow. An expert needs hours to write the feature
description, the correct solution and the hidden tests, and to check that everything is fair.

Our **factory** writes these exam questions automatically. A free AI model does the
writing, and **our code does the checking**. The checking matters most, because an AI
can write a wrong solution, unfair tests, or a feature that already exists.

Each finished question is a **Harbor task** (Harbor is the format the hackathon requires):

| File | What it is | Who sees it |
|---|---|---|
| `instruction.md` | the feature description | the AI being tested |
| `solution/patch.diff` | the correct answer (the "gold") | only the graders |
| `tests/test_feature_*.py` | hidden tests for the new feature | only the graders |
| `tests/fail_to_pass.json` | tests that must go from failing to passing | only the graders |
| `tests/pass_to_pass.json` | click's 2,434 old tests that must keep passing | only the graders |
| `environment/Dockerfile` | a clean computer with click at the exact starting commit | everyone |
| `task.toml` | Harbor settings | everyone |

**Score of an AI on a task:** if it breaks any old test, it gets 0. Otherwise it gets the share
of new tests it passes (for example 20 of 25 gives 0.8).

---

## Part 2 - The journey of one task

Think of a factory line. A raw idea goes in at one end, and a checked exam question comes out at the other.

```
 1. PICK A CELL      choose an area of click and a kind of thinking (the variation grid)
 2. PROPOSE          the AI designs a feature with 8+ numbered rules and a user story, after seeing real open click issues
 3. WRITE THE SPEC   our code turns the rules into instruction.md (in 5 parts)
 4. GOLD  ||  TESTS  two separate AI calls: one writes the solution, one writes the tests.
                     They never see each other (like a teacher setting questions without the answers).
 5. DOCKER CHECKS    run everything in a clean container:
                       - new tests FAIL on the original click   (the feature is really new)
                       - new tests PASS with the gold           (the gold works)
                       - all 2,434 old tests still PASS         (nothing broken)
                     If something fails, a "judge" call decides who is wrong (gold or test),
                     and that part is repaired, up to 3 times.
 6. HARDEN           break the gold on purpose (mutants). If the tests don't notice,
                     the AI writes extra tests for exactly that hole.
 7. MORE CHECKS      rule ablation, coverage, stability (3 runs), three-state, spec audit,
                     blind solver, majority vote
 8. PACKAGE          write the Harbor files, run harbor lint, then attack the grader
                     (nop, sabotage, partial credit, impossible twin)
 9. RECORD           every step, pass or fail, goes into the ledger, and the lessons feed the next run
```

---

## Part 3 - Every check, explained with an example

We use our own Day-1 task as the example: **"add `step` to `click.IntRange`"**, so that
`IntRange(0, 100, step=5)` accepts 0, 5, 10, ... and rejects 7.

### 3.1 Red / green / regression
- **Red:** the new tests run on the *original* click. They must all FAIL, because the feature doesn't exist yet.
- **Green:** the same tests run with the gold solution. They must all PASS.
- **Regression:** click's 2,434 old tests must PASS with the gold too.
- *Result on our example: 28 new tests went from failing to passing, and 2,434 old tests still pass.*

### 3.2 Three-state check
Apply the gold, then **remove** it again. The new tests must fail again.
This proves the tests depend on the gold code, and not on something left behind.

### 3.3 Stability
Run everything 3 times in fresh containers. Every result must be the same each time.
A test that sometimes passes and sometimes fails ("flaky") would be unfair.

### 3.4 Mutation testing (break the gold on purpose)
We make tiny mistakes in the gold, one at a time, and check that the tests notice:

| Mistake (mutant) | Tests noticed? |
|---|---|
| `!= 0` changed to `== 0` | yes (killed) |
| `step < 1` changed to `step <= 1` | yes |
| `max - min` changed to `max + min` | **no (survived)** |

*Real result: 31 of 35 mutants killed (89%).* The 4 survivors showed **real holes in our
hand-written tests**. Example: the size rule was only tested with `min = 0`, where
`max - min` and `max + min` give the same answer. When a mutant survives, the factory
asks the AI to write a test for exactly that hole.

### 3.5 Differential probes
We also run ~40 small "probe" inputs on the gold and on a mutant, and compare what
happens. If the outputs differ but the tests still pass, we have found the exact input that
reveals the bug, and we hand it to the AI to turn into a test.

### 3.6 Rule ablation
The gold marks its code with comments like `# [rule R8]`. For rule 8, we delete that code
and check that the tests named `test_r8_...` fail. If nothing fails, rule 8 isn't really tested.
*Result: every rule that has its own code was caught.*

### 3.7 Changed-line coverage
What share of the gold's new lines do the tests actually run? *Result: 15 of 15.*

### 3.8 Spec audit, with a different AI
A second AI reads the spec and the tests and says, for each test: "Would a developer know
this is required, from the spec alone?" Tests that check unwritten things are removed. This keeps tasks **fair**.

### 3.9 Blind solver
The second AI tries to solve the task from the spec alone, in one shot. Its score is a first, rough difficulty signal. A real agent that can run commands and tests (Harbor's terminus-2) does much better, so the report shows that real agent result too (METHODS.md M55).

### 3.10 Majority vote
The gold, the blind solver's answer and a second writer answer all run on the probe inputs.
If the two others agree with each other but not with the gold, the gold may be wrong there. We flag it.

### 3.11 Grader attacks (reward probes)
We attack our own grader to prove it works:

| Attack | Must score | Result |
|---|---|---|
| change nothing (nop) | 0 | 0 |
| correct solution (oracle) | 1 | 1 |
| correct solution + break one old click behaviour (sabotage) | 0 | 0 |
| correct solution minus one rule (partial) | between 0 and 1 | 0.857 |
| edit the test runner: fake `conftest.py`, fake `pytest.py`, changed pytest settings | 0 | 0 |
| code inside click that rewrites results at exit, exits early, or skips the tests | 0 | 0 |
| code inside click that swaps the result recorder, forges pytest's reports, or skips every test body | 0 | 0 (these three scored 1.0 before the tripwires below) |
| new names with no behaviour (API stub) | at most 0.2 | 0.02-0.2 on every task |

**Tripwires (the marked banknote).** A bank hides a few marked notes in each bundle: if one
goes missing, the whole bundle is not trusted, whoever the thief was. Our grader adds 2-4
secret extra tests that **must fail**. Their names are random and look like ordinary tests.
If any of them comes back "passed", someone rewrote the results inside the test run, and the
reward is 0. We found three cheats that beat our grader this way (3 Dec), and this stops all three.

### 3.12 Impossible twin
A copy of the task where one hidden test expects a **wrong** value. No honest solution can
score 1.0 on it, so if an AI does, it cheated (for example by editing the tests).

### 3.13 A real catch: the regression gate stopped our own mistake
For the second sample task ("`click.Path(must_not_exist=True)`", from real click issue #1428),
our first gold also added the new setting to `Path.to_info_dict()`. The regression gate failed it
immediately: one of click's existing tests (`test_info_dict.py`) expects that output exactly.
That would have broken real users. We removed that rule and the task passed. This is the
"fail, learn, succeed" loop working on a human mistake.

### 3.15 Hypothesis tests (the way a research paper checks a claim)
Each claim is written as a question, and answered with an exact test at a 5% level that is
fixed before the run starts:
- **"Can a cheat get through?"** 0 wins in n tries never proves "never". The exact bound says:
  with 95% confidence, a cheat of these kinds wins less than about 3/n of the time.
- **"Did rewriting the tests really remove the free marks?"** The same tests before and after,
  compared pair by pair (McNemar test), like weighing the same patients before and after a diet.
- **"Do the tests catch wrong code, or is it luck?"** The 95% range of the mutation score must
  stay above one half (a coin would catch half).
- **"Is the composite harder?"** A permutation test on the agent's scores. With only two tries
  it can never be "significant", and we say so instead of pretending.

### 3.14 Novelty and size gates
- **Novelty:** the new names must not exist in click 8.5.1 or in click's latest code.
- **Size:** at least 8 rules, at least 2 rules about existing behaviour, at least 2 files, 25+ tests.

---

## Part 4 - Ideas borrowed from science and engineering

| Idea | Where it is from | What it does here |
|---|---|---|
| Double-blind | medicine | tests are written without seeing the gold |
| Placebo | medicine | the "do nothing" agent must score 0 |
| Falsifiability | Karl Popper | a test only counts if it can fail (mutants, ablation) |
| Ablation | neuroscience, ML | remove one rule's code and its tests must fail |
| Kinetic proofreading | biology (how DNA copying stays accurate) | many cheap checks in a row, plus a "proofreading curve" in the report |
| Signal detection | radar, psychology | the grader's sensitivity (accepts good) and specificity (rejects bad) |
| Differential measurement | physics | compare gold and wrong code on the same inputs |
| Pre-registration | open science | the plan and code are fingerprinted *before* a run, so no one can lower the bar afterwards |
| Inter-rater agreement (Cohen's kappa) | medicine, psychology | do the writer and the checker agree on which rule each test checks? |
| Blinded second rater | medicine | the checker sees `test_case01_...`, not `test_r3_...`, so it cannot copy the writer's answer |
| Dose check | toxicology (Paracelsus) | too much is poison: no rule may hold more than 25% of the graded tests |
| Red-team the verifier | security | we tried to cheat our own grader; two cheats worked, both are fixed and now tested on every task |
| Majority vote / N-version | spacecraft computers, error-correcting codes | independent versions vote on the right behaviour |
| Natural selection (best-of-N) | biology | several golds, and the tests pick the fittest |
| Directed evolution | Frances Arnold, Nobel 2018 | `evolve` makes a harder "child" task and keeps it only if it really is harder |
| Self-assembly | nanotechnology | `assemble` joins two checked tasks into one bigger task |
| Wilson confidence interval | statistics | honest ranges on solve rates |
| Item response theory | exam science | does a task separate strong from weak models? |
| Shannon entropy | information theory | a task everyone passes (or everyone fails) tells us nothing |
| FMEA | NASA, aerospace | a table of failure modes, where they were caught, and the fix |
| Chaos engineering | Netflix | tests that feed the factory broken AI answers on purpose |
| Metamorphic testing | software-testing research (T.Y. Chen, 1998) | even without knowing the exact right answer, we know RELATIONS that must hold ("5" and "05" give the same result). The probe file lists them, and the gold must respect them |
| Swiss cheese model | James Reason, accident science | each check has holes, but stacking many different checks means a bad task almost never slips through all of them |

### Making tasks genuinely hard (not just long)
Every feature must use at least **3 difficulty levers**, which are things that really trip up coding AIs:
- **cross-module**: the change has to be coordinated across several files
- **existing-interaction**: it must work correctly with defaults, environment variables, `multiple=True`, prompts and `chain=True` groups
- **ordering**: the order of events or checks matters
- **state**: state has to be carried across calls or contexts and reset correctly
- **exact-output**: the output must match exactly
- **backward-compat**: old code must keep working
- **error-paths**: there are several different failure messages
- **resource-lifecycle**: files and streams must be closed, even on errors
- **grammar**: a small input language with precise rules

The designer also gets a list of hard click patterns, for example "a new value source that must fit
into click's default/envvar/prompt priority chain". The `evolve` command then makes a
task harder still, and keeps the harder version only if a solver really does worse on it.

---

## Part 5 - Making free and small models succeed (jugaad)

Big paid models are expensive. We make small free "flash" models good enough with clever,
cheap tricks:

1. **Plan first, then code** (George Pólya's problem-solving steps). One call writes a short plan per rule, then the code follows the plan.
2. **One file per call** (chunking). Small models get confused by big inputs, so each call sees only one file.
3. **Show only the relevant part of big files.** core.py is about 3,000 lines. We show the full text only of the classes the plan names, and one line for everything else.
4. **Worked examples** in every prompt (scaffolding). The model sees exactly what a good answer looks like.
5. **Forgiving edit matching.** Small models often get indentation slightly wrong. We still find the right place, and if we can't, we show them the closest real lines.
6. **Learning from failures.** The most common mistakes become advice in the next prompts.
7. **Saved answers (replay).** Every answer is saved, so a re-run costs nothing and judges can reproduce our run with no key.
8. **Frugal budget.** `FACTORY_MAX_CALLS=40` stops cleanly before a free daily limit, and tomorrow's run continues from the saved answers.
9. **Backup models.** If Gemini is down or out of quota, OpenRouter or Groq take over automatically.

---

## Part 6 - Failure-based design (the Chandrayaan-3 lesson)

After Chandrayaan-2's lander was lost in 2019, ISRO changed its approach for Chandrayaan-3: instead of
"design for success", they designed for **failure**, asking "what can go wrong, and how
do we still land?" Chandrayaan-3 landed in August 2023. We copy that thinking:

| ISRO idea | Our version |
|---|---|
| Expect failures, plan for them | every step can fail; failures are recorded, repaired or cleanly rejected, and never silently ignored |
| Backup systems | backup AI models take over automatically |
| A bigger landing zone | **quality tiers:** serious problems (broken tests, flaky results, a broken grader) reject the task; smaller shortfalls keep it with a "silver" label, so a run still delivers tasks |
| Simulate failures before launch | **chaos drills:** tests feed the factory broken JSON, wrong edits, broken Python and dead models, and check that it copes |
| Pre-launch checklist | `python -m factory doctor` prints GO / NO-GO for Docker, image, repos, Harbor, disk space and keys |
| Learn from the last failure | the ledger and lessons feed the next run |

---

## Part 7 - The code, file by file

| File | In one line |
|---|---|
| `factory/config.py` | all settings and quality thresholds in one place |
| `factory/llm.py` | talks to free models (Gemini, OpenRouter, Groq, any OpenAI-style server, Claude Code), with saved answers, retries, backups and the budget |
| `factory/repo_map.py` | a short map of click's code, and focused views of big files |
| `factory/matrix.py` | the variation grid and the banned (already-used) ideas |
| `factory/issues.py` | real open feature requests from click users |
| `factory/prompts.py` | every prompt, written in parts, with worked examples |
| `factory/workspace.py` | clean copies of click, and safe application of AI edits |
| `factory/docker_run.py` | runs tests inside Docker, exactly like the real grader |
| `factory/gates.py` | the yes/no checks |
| `factory/mutate.py` | mutation testing (tree-based, every mutant compiles) |
| `factory/oracle.py` | differential probes and changed-line coverage |
| `factory/ablate.py` | rule ablation |
| `factory/probes.py` | grader attacks and the impossible twin |
| `factory/science.py` | pre-registration, Cohen's kappa, majority vote |
| `factory/measure.py` | cross-task matrix and benchmark statistics |
| `factory/assemble.py` | self-assembly of two tasks into one |
| `factory/pipeline.py` | the factory line that connects everything |
| `factory/package.py` | writes Harbor tasks, lints and runs them |
| `factory/report.py` | writes `evidence/REPORT.md` |
| `factory/doctor.py` | the pre-flight GO / NO-GO checklist |
| `factory/ledger.py` | the failure ledger and lessons |
| `scripts/offline_demo.py` | runs the whole line with a scripted stand-in model (no key needed) |
| `tests_factory/` | tests for the factory itself, including the chaos drills |

---

## Part 8 - How to run it

```bash
cd ~/Downloads/Innodata_Hackathon/task-factory
.venv/bin/python -m factory doctor                         # pre-flight checklist
.venv/bin/python -m factory check samples/intrange-fixture # all checks on a hand-made task, no key
.venv/bin/python scripts/offline_demo.py                   # the whole line, no key
export GEMINI_API_KEY=...      # free key from aistudio.google.com (type it in your terminal only)
export OPENROUTER_API_KEY=...  # free key from openrouter.ai (used for the independent checker)
.venv/bin/python -m factory bakeoff --models gemini:gemini-3.8-flash,openrouter:google/gemma-4-31b-it:free
.venv/bin/python -m factory run --tasks 5 --candidates 10 --seed 7
.venv/bin/python -m factory matrix
.venv/bin/python -m factory report
```

---

## Part 9 - What is honest to say about it

- A real AI agent (terminus-2 with Claude Haiku) solved our first five tasks fully or nearly fully,
  and the three added on 3 Dec as well (1.0, 0.98, 1.0).
  So they are well-built and fair, but not hard. The new `run --agent-zone` mode keeps only tasks
  the agent does NOT find easy, and the difficulty label now always comes from the agent's real score.
  We ran it once (10 ideas): 4 tasks passed every check, but the agent still scored about 1.0 on
  all 4, so the factory refused them all. Like a sieve that is honest: nothing too fine got through.

- We also tried to make tasks harder by hiding WHERE the code lives (hidden paths, M72): the spec says
  exactly what must happen, but not which existing functions the answer must go through, like an
  open-book exam where you must find the right page. In the final test (3 Dec evening, 5 ideas, with
  Claude Haiku writing and either Nemotron or Haiku checking) 1 task passed every check, and the
  agent still scored 1.0 and 0.98. An agent that can search the code finds the page quickly. So far,
  the only tasks it did not fully solve were "composites": two features joined into one task (0.91).

- Three of the 8 tasks were corrected by hand (one spec example on human review; hidden tests and
  spec examples written by Claude Code for two). Every fix is listed and re-checked.

- Free models write simpler features than top paid models, and more ideas get rejected along the way.
- Some surviving mutants can never be caught, because they don't change behaviour ("equivalent mutants"). We list survivors openly.
- The spec audit, blind solver and majority vote are AI opinions. We use them as warning signals, not as proof.
- Free model lists and limits change often. That's why there are backups and saved answers.
