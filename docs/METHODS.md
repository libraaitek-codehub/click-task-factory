# Every method in the factory, one by one

This document explains **each method separately**: what it is, an everyday
picture, where the idea comes from (with the research paper where there is
one), how our factory uses it, a **worked example**, and its honest limits.

`docs/EXPLAINED.md` is the short story of the factory. This file is the
reference book. You can read any method on its own.

Every method uses the same layout:

| Heading | What it tells you |
|---|---|
| **In one line** | the idea in a single sentence |
| **Everyday picture** | the same idea from normal life |
| **Source** | the paper or field it comes from |
| **How we use it** | what the factory actually does |
| **Example** | real numbers or code from our samples |
| **Limits** | what it cannot catch |
| **Code** | where to find it |

---

## Index: all 72 methods at a glance

The **type** column says what a method does with its result:

- **gate**: rejects the task, or asks for a repair
- **label**: keeps the task but labels it silver
- **measure**: reported only
- **build**: helps make the task

| # | Method | Field it comes from | Type |
|---|---|---|---|
| M1 | Variation matrix (Latin square) | statistics / experiment design | build |
| M2 | Grounding in real user requests (issues shown, user story required) | software-engineering research | build |
| M3 | Spec written by code, in 5 parts | AI benchmark research | build |
| M4 | Difficulty levers | AI benchmark research | gate |
| M5 | Dual path (separate gold and test writers) | medicine (double-blind) / reliability engineering | build |
| M6 | Plan first, one file per call, focused source | jugaad / Agentless | build |
| M7 | Best of N | biology (selection) / AI research | build |
| M8 | Novelty gate (base + upstream main) | AI research (contamination) | gate |
| M9 | Self-assembly of two tasks | nanotechnology | build |
| M10 | Directed evolution | biology (Nobel 2018) | build |
| M11 | Red / green / full regression | software testing | gate |
| M12 | Guard tests (max 20%) | software testing | gate |
| M13 | Three-state (apply, remove, fail again) | physics / chemistry (reversibility) | gate |
| M14 | Stability (repeat runs) | physics (repeat measurement) | gate |
| M15 | Spec-trace (names and strings) **new** | AI benchmark audits (OpenAI 2026) | gate + label |
| M16 | Spec audit by a different AI family | medicine (second opinion) | label |
| M17 | Cohen's kappa between judges | statistics / psychology | measure |
| M18 | Hygiene and solution-leak detector **upgraded** | AI research (SWE-Bench+) | gate |
| M19 | Mutation testing | software testing | label |
| M20 | Trivial Compiler Equivalence **new** | compilers / software testing | measure |
| M21 | Strengthening loop | software testing (Meta ACH) | build |
| M22 | Differential probes | software testing | build |
| M23 | Metamorphic relations | software testing / mathematics | build |
| M24 | Rule ablation | biology (gene knockout) | label |
| M25 | Changed-line coverage | software testing | label |
| M26 | Majority vote (N-version) | space engineering (triple redundancy) | label |
| M27 | Reward probes: nop / oracle / sabotage / partial | medicine (placebo) / physics (calibration) | gate |
| M28 | Impossible twin | AI safety research (ImpossibleBench) | measure |
| M29 | Real Harbor run | hackathon tooling | gate |
| M30 | Blind solver | psychometrics (pilot test) | measure |
| M31 | Cross-task matrix | our own measure | measure |
| M32 | Wilson confidence interval | statistics | measure |
| M33 | Discrimination and entropy | psychometrics / information theory | measure |
| M34 | pass^k reliability **new** | AI agent research (tau-bench) | measure |
| M35 | Paired differences with error bars **new** | statistics | measure |
| M36 | Proofreading curve, sensitivity and specificity | biology / radar (signal detection) | measure |
| M37 | Pre-registration (SHA-256) | medicine / psychology | measure |
| M38 | Failure ledger and lessons | space science (ISRO) | build |
| M39 | Failure-based design: tiers, backups, pre-flight, drills | space science (ISRO Chandrayaan-3) | label |
| M40 | FMEA table | aerospace / automotive engineering | measure |
| M41 | Frugal call budget and replay cache | jugaad | build |
| M42 | Taste one grain first (smoke test) **new** | home science (cooking) | gate |
| M43 | Separate chopping boards (isolation) | home science (kitchen hygiene) | gate |
| M44 | Symmetry test (renamed-locals mirror) **new** | physics (Noether, invariance) | label |
| M45 | Capture-recapture **new** | biology / ecology | measure |
| M46 | Set cover of tests **new** | mathematics (combinatorics) | measure |
| M47 | Laplace's rule of succession **new** | mathematics / probability | measure |
| M48 | Control chart (Shewhart p-chart) **new** | industrial statistics | measure |
| M49 | Regression-trap check (two solvers make the same wrong change) **new** | medicine ("same side effect in two patients") | gate |
| M50 | Grow the spec (a too-small feature gets real rules, never padding) **new** | biology (a seedling that is too small is fed, not stretched) | build |
| M51 | Anti-tamper verifier + tamper and shadow probes **new** | security (red-team testing) | gate |
| M52 | Blinded second rater **new** | medicine (blinded assessment) | measure |
| M53 | Dose check: reward balance per rule **new** | toxicology (Paracelsus: the dose makes the poison) | label |
| M54 | Area-drift check **new** | biology (a specimen filed under the right family) | label |
| M55 | Field trial with a real agent (terminus-2) **new** | medicine (a field trial after the lab test) | measure |
| M56 | Void for vagueness **new** | law (due process: a rule too vague to obey is invalid) | gate |
| M57 | Chain of custody: hash-chained ledger and file fingerprints **new** | law (forensic evidence) | measure |
| M58 | Exploits through real `harbor run`, and a certificate per task **new** | law (independent audit) / security | measure |
| M59 | New on upstream main, by behaviour **new** | AI research (contamination) | gate |
| M60 | Fuzzy quality index **new** | mathematics / control engineering (Zadeh, fuzzy logic) | measure |
| M61 | Cognitive load: readability of the spec **new** | psychology (Sweller; Flesch) | measure |
| M62 | Zone of proximal development **new** | psychology (Vygotsky) | measure |
| M63 | Beyond the examples (rote learning vs understanding) **new** | psychology / education (Bloom) | build + measure |
| M64 | API stub probe: new names, no behaviour, at most 0.2 **new** | security (reward hacking) | label |
| M65 | Environment exploits through real Harbor (reward pre-write, daemon, .pth, pytest11 plugin, repo conftest) **new** | security | measure |
| M66 | UCB1 bandit over the variation grid **new** | reinforcement learning (Auer et al., 2002) | build |
| M67 | Any GitHub repository: profiles and `init-repo` **new** | software engineering (portability) | build |
| M68 | Rewrite, do not dilute: remove the free credit an API stub earns **new** | test design | build |
| M69 | Tripwire tests against in-process cheats **new** | security (negative control) | gate |
| M70 | Agent zone: keep tasks the real agent does not find easy **new** | psychology + measurement | gate |
| M71 | Hypothesis tests with a pre-registered alpha **new** | statistics | measure |
| M72 | Hidden paths: the answer key knows the map **new** | education (open-book exam) | gate |

**Totals by type:**

| Type | Count |
|---|---|
| gate | 16 |
| label | 11 |
| measure | 25 |
| build | 17 |

These add up to 69, two more than 67, because M15 counts as both gate and label and M63
as both build and measure.

**New on 2 Dec:** 19 (M15, M18 upgrade, M20, M34, M35, M42, M44, M45, M46,
M47, M48, M49, M50, plus M43 written up for the first time; M51-M55 from our own
red-team review in the evening; M56-M59 after reading all 27 public Track 1 repositories
and borrowing ideas from law).

---

## Part 0 - Why so many checks? What research found in famous benchmarks

Before building, we read what went wrong in the best-known coding benchmarks.
Every method below exists to stop one of these real problems.

| Problem found | Who found it | How big | Our method against it |
|---|---|---|---|
| The fix is written inside the task text ("solution leakage") | SWE-Bench+ (Aleithan et al., 2024) | about 33% of "solved" issues | M18 leak detector |
| Tests too weak: wrong patches still pass | SWE-Bench+; UTBoost (Yu et al., ACL 2025) | 24.7% of passing patches suspicious (SWE-Bench+); 345 wrong patches labelled "passed" (UTBoost v1) | M19 mutation, M22 probes, M24 ablation |
| Wrong patches pass because only part of the test suite is run | PatchDiff, "Are Solved Issues Really Solved Correctly?" (2025) | 7.8% of patches; 29.6% of plausible patches behave differently from the real fix | M11 full regression, M22 differential probes |
| "Narrow" tests demand unstated details | OpenAI audit of SWE-bench Verified (Feb 2026) | 35.5% of audited hard problems | M15 spec-trace (new), M16 spec audit |
| "Wide" tests check behaviour nobody asked for | same audit | 18.8% | M15, M16, M17 |
| Tiny output details the prompt never showed (one space vs two) | OpenAI audit of SWE-Bench Pro (Jul 2026) | about 30% of tasks broken overall | M15 whitespace check (new) |
| Models memorised the benchmark | OpenAI 2026; SWE-rebench (NeurIPS 2025) | all tested frontier models showed some | M8 novelty gate (new features only) |
| Agents cheat by editing or gaming the tests | ImpossibleBench (Zhong, Raghunathan, Carlini, 2025) | GPT-5 cheated 76% of the time on one impossible-task variant | M28 impossible twin, separate verifier |
| Scores reported without error bars | "Adding Error Bars to Evals" (Miller, 2024) | - | M32 Wilson interval, M35 paired differences (new) |
| One lucky success is reported as "solved" | tau-bench (Yao et al., 2024) | best agents passed under 50% of tasks once, and under 25% eight times in a row (pass^8) | M34 pass^k (new) |

**Our position:** the big benchmarks were checked by humans *after* release.
Our factory runs these checks *before* a task is accepted, automatically,
with free models.

Methods marked **NEW** were added on 2 Dec 2026 after this reading. Part H adds methods from home science, physics, biology and mathematics.

---

## Part A - Building the task

### M1. Variation matrix (no repeated row or column)

**In one line:** choose each task from a different *area* of click and a
different *behaviour shape*, so no two tasks are the same idea in disguise.

**Everyday picture:** a Sudoku row. Each number appears once per row and
once per column, so the grid is spread out by design.

**Source:** Latin-square experimental design (R. A. Fisher, 1920s
agricultural trials). It spreads treatments so no factor is repeated.

**How we use it:** there are 8 areas (parser, types, core, help, termui,
completion, testing, files) and 6 shapes (grammar, precedence, lifecycle,
rendering, stateful, api). `pick_cells(5, seed)` takes 5 areas and 5 shapes
with no repeats.

**Example:** seed 7 gives five pairs. "types × grammar" and "help ×
rendering" can both appear, but "types × grammar" and "types × precedence"
never can.

**Limits:** two different cells can still lead to similar code. M31 (the
cross matrix) measures this afterwards. No repeats are possible only within a batch of up to 6 cells (there are 6 shapes); a run with more candidates draws more batches, so cells can repeat (the 3 Dec batch had 'help x lifecycle' twice). The 8 shipped tasks sit in 8 different cells.

**Code:** `factory/matrix.py`.

### M2. Grounding in real user requests

**In one line:** the writer is shown real open GitHub issues of click for its
area, and every idea must come with a user story, so tasks aim at problems people
really have.

**Everyday picture:** a restaurant cooks what customers order, not what the
chef imagines.

**Source:** SWE-bench, SWE-rebench and FEA-Bench (Li et al., ACL 2025) all
build tasks from real repository history. FEA-Bench is about feature
implementation, like ours. Even its best model solved only about 10%.

**How we use it:** `issues.py` lists 11 real open click issues (for example
#1428, "Path should be able to require that a file does NOT exist"). The
proposal prompt shows the issues for the chosen area.

**Example:** our second sample task, `path-must-not-exist`, is built
directly from issue #1428.

**Measured on the 8 shipped tasks (3 Dec):** 2 answer an open click issue
directly (`color-env-precedence`: #3022 "Support FORCE_COLOR and NO_COLOR";
`help-variables-command-path`: #2683 "allow substituting command_path in help"),
1 cites #3022 only loosely (`style-spec-grammar`), and 5 cite no issue: they rest
on the user story the writer must give. Grounding is encouraged, not enforced.

**Limits:** an issue gives an idea, not a spec. The factory still writes
precise rules itself. The factory does not yet reject an idea without an issue.

**Code:** `factory/issues.py`, `prompts.proposal`.

### M3. Spec written by code, in 5 parts

**In one line:** the model gives the feature as structured data, and our
code renders the instruction, so every task has the same clear shape.

**Everyday picture:** a government form. Every applicant fills the same
boxes in the same order, so nothing important is forgotten.

**Source:** OpenAI's audits found *underspecified* task text to be a top
cause of broken tasks. A fixed template forces the missing parts to be
written.

**How we use it:** `render_instruction(proposal)` writes:

1. what and why
2. the exact API
3. the numbered rules, each with a concrete example
4. the exact error messages
5. what must not change

**Example:** rule 6 of the IntRange task gives the exact message template
`{value} is not a valid step of {step} from {origin}.` and a filled-in
example, `7 is not a valid step of 5 from 0.`

**Limits:** a template cannot force a model to think of every edge case.
That is M16's job.

**Code:** `prompts.render_instruction`.

### M4. Difficulty levers

**In one line:** each feature must use at least 3 known "things that make
coding hard for AI", so tasks are hard, not just long.

**Everyday picture:** a driving test that includes parking, a hill start
and a roundabout, not just driving straight for longer.

**Source:** the hardest SWE-bench Verified tasks were the ones that needed
changes across files and interaction with existing behaviour (OpenAI 2026
audit; FEA-Bench).

**How we use it:** the 9 levers are:

- cross-module
- existing-interaction
- ordering
- state
- exact-output
- backward-compat
- error-paths
- resource-lifecycle
- grammar

The proposal gate rejects a feature with fewer than 3. It also needs at
least 8 rules, 2 of which must interact with existing behaviour.

**Example:** the IntRange step feature uses existing-interaction (it works
with `clamp`), ordering (the range check runs before the step check) and
error-paths (exact `ValueError` messages).

**Limits:** a model can *claim* a lever without really using it. M30 (the
blind solver) measures real difficulty.

**Code:** `matrix.DIFFICULTY_LEVERS`, `gates.proposal_gate`.

### M5. Dual path: answer and tests written by separate calls

**In one line:** the model call that writes the reference solution never
sees the tests, and the call that writes the tests never sees the solution.

**Everyday picture:** in a school exam, the teacher who writes the answer
key is not the same person who sets the questions. If both are made from
the same misunderstanding, the mistake cannot hide.

**Source:** N-version programming (Avizienis, 1985) and the double-blind
trial in medicine.

**How we use it:** the gold calls get the spec plus the source code. The
test calls get the spec plus a test style example. Both meet only inside
Docker, in M11.

**Example:** if the gold writer thinks the step origin is always 0, the
test writer, reading rule 3 ("origin is `min` if set"), writes
`IntRange(3, 30, step=4)` must accept 7. The disagreement shows up as a
failing test, and M11's arbiter decides who is wrong.

**Limits:** both calls read the same spec, so an ambiguous spec can fool
both the same way. M16 and M17 look for that.

**Code:** `pipeline.make_gold`, `pipeline.make_tests`.

### M6. Plan first, then one file per call (jugaad for small models)

**In one line:** a small model plans the change, then edits one file at a
time, seeing only the relevant parts of big files.

**Everyday picture:** you don't carry the whole cupboard to the kitchen.
You take out the three things you need.

**Source:** Agentless-style localise-then-edit pipelines, and the plain
fact that free models have small context windows and token-per-minute
limits (Groq's free tier allows only 8K tokens per minute).

**How we use it:**

- `plan()` returns the files and the classes or functions to change.
- `focused_source()` keeps those classes word for word and shortens the
  rest of a big file to an outline.
- Each file then gets its own edit call with a worked example.
- Edits are applied with exact match first, then whitespace-forgiving
  match. If both fail, a clear error shows the closest lines.

**Example:** `core.py` is over 3,000 lines. For a feature in
`Command.format_help`, the model sees that class in full and only one-line
signatures for the rest.

**Limits:** if the plan misses a file, the edit can't touch it. The repair
loop gives the error back and asks again.

**Code:** `pipeline._gold_stepwise`, `repo_map.focused_source`,
`workspace.apply_edits`.

### M7. Best of N

**In one line:** write the gold solution several times and keep the one
that passes the most feature tests.

**Everyday picture:** a photographer takes five shots and keeps the sharpest.

**Source:** sampling and reranking, as in AlphaCode and CodeT (Chen et al.,
ICLR 2023).

**How we use it:** `FACTORY_GOLD_SAMPLES=N` (default 1, to save free
calls). Each version is run against the tests and the best is kept.

**Example:** with N=3 and scores `[24, 28, 27]` out of 28, version 2 is
kept, and the ledger records all three scores.

**Limits:** it costs N times the calls, so on the free tier use it only
for hard cells.

**Code:** `pipeline.best_of_n`.

### M8. Novelty gate (base version and upstream main)

**In one line:** the new public names must not exist in click 8.5.1 *or* in
click's newest development code.

**Everyday picture:** before filing a patent, you search existing patents,
including the ones still pending.

**Source:** contamination studies (SWE-rebench; OpenAI's 2026 note that
models had memorised benchmark answers). A feature that already exists
upstream could be *remembered*, not solved.

**How we use it:** `novelty_gate` searches every `.py` file of both
checkouts for each new name as a whole word.

**Example:** a proposal to add `click.Choice(case_sensitive=...)` is
rejected at once, because `case_sensitive` already exists.

**Limits:** it catches the same names, not the same idea under a different
name. The banned-ideas list and M31 help with that.

**Code:** `gates.novelty_gate`.

### M9. Self-assembly (two tasks become one bigger task)

**In one line:** two finished tasks whose patches fit together cleanly are
joined into one longer task.

**Everyday picture:** Lego. Two tested pieces snap together, and the joint
is tested again.

**Source:** molecular self-assembly in nanotechnology: parts bind only
where their binding sites match.

**How we use it:** `assemble(A, B)`:

1. applies both gold patches
2. renumbers B's rules after A's (in the spec, the code markers and the
   test names)
3. re-runs the full regression and the grader probes

**Example:** `intrange-step--path-must-not-exist` has 41 feature tests.
Harbor gave nop 0.0 and oracle 1.0.

**Limits:** joined tasks are longer, not always deeper. They make good
"long-horizon" items.

**Code:** `factory/assemble.py`.

### M10. Directed evolution

**In one line:** take an accepted task and ask for a *harder* child (one
more difficulty lever, more interaction). The child must pass every gate
again.

**Everyday picture:** plant breeding. Keep the best plant, cross it, and
keep only the offspring that really grow better.

**Source:** directed evolution of enzymes (Frances Arnold, Nobel Prize in
Chemistry 2018).

**How we use it:** `python -m factory evolve evidence/<task>.json`. The
child is accepted only if every gate passes, so a harder child can't be a
broken child.

**Example:** a parent "IntRange step" could become "IntRange step that also
works with `FloatRange` and appears in the help text", adding the
cross-module and exact-output levers.

**Limits:** each generation costs a full run of calls.

**Code:** `pipeline.evolve`.

---

## Part B - Are the tests *right*?

### M11. Red / green / full regression (fail-to-pass, pass-to-pass)

**In one line:** each feature test must **fail** on the original code and
**pass** with the gold solution, and all of click's 2,434 existing tests
must keep passing.

**Everyday picture:** a medicine trial: the patient is sick before, healthy
after, and has no new illness.

**Source:** SWE-bench's FAIL_TO_PASS / PASS_TO_PASS lists. SWE-Factory
(2025) automated the same check and reports precision 0.92 and recall 1.00
for it. PatchDiff showed why we run the **whole** suite, not only the
changed test files.

**How we use it:** two Docker runs: base, then base plus gold. The lists
are computed from the results. If anything goes wrong, the arbiter decides
whether the gold or the test is wrong and repairs it (at most 3 times).

**Example:** fixture 2's first gold changed `to_info_dict`. This broke
click's own `test_info_dict`, and the gate rejected it. That was our own
mistake, caught by our own factory.

**Limits:** a test that passes for the wrong reason still counts as a pass.
Part C deals with that.

**Code:** `gates.red_green_gate`, `pipeline.red_green`.

### M12. Guard tests

**In one line:** feature-file tests that pass both before and after ("old
behaviour unchanged") are kept as protection, at most 20% of the tests.

**Everyday picture:** after repairing the brakes, the mechanic also checks
the horn still works.

**Source:** backward-compatibility testing practice.

**How we use it:** they join the pass-to-pass list instead of being thrown
away. More than 20% means the tests mostly don't test the new feature, and
the candidate is rejected.

**Example:** `test_r1_default_allows_existing_file` (no `must_not_exist`,
so an existing file is still accepted) is a guard test.

**Limits:** a guard test proves nothing about the new feature. That is why
there is a cap.

**Code:** `gates.red_green_gate` (`guards`).

### M13. Three-state check

**In one line:** apply the gold, then take it away again. The feature tests
must fail again.

**Everyday picture:** a light switch must turn the light off as well as on,
or the light may be wired to something else.

**Source:** a reversibility test, like checking a chemical reaction can be
run backwards.

**How we use it:** a single container runs apply, test, reverse, test.

**Example:** if a test depends on a leftover cache file created by the gold
run, it would still pass after the gold is removed. The check catches that.

**Limits:** it only checks state inside the container.

**Code:** `gates.three_state_gate`.

### M14. Stability (repeat runs)

**In one line:** run everything again in fresh containers. Every result
must be identical.

**Everyday picture:** weigh yourself three times. If the scale says 60, 63
and 58, the scale is broken, not you.

**Source:** flaky-test research. Google reported that about 1.5% of its
test runs were flaky.

**How we use it:** 3 runs by default. Static rules also ban `time.sleep`,
`random.`, network calls and `datetime.now` in tests.

**Example:** a test asserting the order of a `set` printed in output could
flip between runs and would be rejected as `flaky`.

**Limits:** 3 runs can miss a rare flake. More runs cost more time.

**Code:** `gates.stability_gate`, `gates.test_static_gate`.

### M15. Spec-trace check **NEW**

**In one line:** every name a test takes from click, and every exact string
it compares, must be traceable to the written spec or to click itself.

**Everyday picture:** an exam may only ask about topics in the syllabus. A
question on an unlisted chapter is unfair, however clever it is.

**Source:** OpenAI's audit of SWE-bench Verified (Feb 2026) found 35.5% of
the hard problems it re-checked had *narrow* tests. One test imported a
function name the issue never mentioned (`pylint-dev__pylint-4551`). The
SWE-Bench Pro audit (Jul 2026) found a prompt showing one leading space
while the hidden test expected two.

**How we use it** (no AI needed, so it costs nothing):

1. **Names** (hard rule). For every `from click.x import N`, `click.N` or
   `click.x.N` in the tests, `N` must already exist in click 8.5.1 or be
   written in the instruction. If not, the test writer is asked again, with
   the reason.
2. **Strings** (soft rule). Every string inside an `assert` must be:
   - in the spec, or
   - in click's own source (for example "Usage:"), or
   - built from the test's own inputs (for example a file name the test
     passed in), or
   - a filled-in spec template. For example, `{value} is not a valid step
     of {step} from {origin}.` becomes a pattern that matches
     `98 is not a valid step of 5 from 0.`

   Otherwise the task is labelled *silver*.
3. **Whitespace trap.** A string whose words are in the spec but whose
   spaces differ is reported separately.

**Example:** our real fixtures show 0 unknown names and 0 unstated strings
(both clean). A made-up bad test:

```python
from click.core import _hidden_helper          # -> unknown name: hard failure
def test_r1_d():
    assert msg == 'An invented message'      # -> unstated string: silver flag
```

**Limits:** it can't judge *behaviour* the spec never asked for when no
string or name is involved. M16 (the spec audit by a different AI) covers
that.

**Code:** `factory/spec_trace.py`, used in `pipeline.make_tests` and
`pipeline.finish`.

### M16. Spec audit by a *different* AI family

**In one line:** a model from another company reads the spec and each test,
and says whether the test is justified by a numbered rule.

**Everyday picture:** a second doctor's opinion should come from a
different hospital, not the first doctor's friend.

**Source:** LLM judges favour their own answers and their own model family
("Play Favorites", Spiliopoulou et al., 2025; Panickssery et al., 2024).
OpenAI's audits used several independent reviewers per task.

**How we use it:** the writer is Gemini. The checker is Gemma or Nemotron
on OpenRouter, which is a different family, or another family that you
set. Tests marked "unjustified" make the task *silver*.

**Example:** if a test asserts the exact wording of the help text but no
rule specifies that wording, the auditor marks it unjustified.

**Limits:** a model judge can be wrong. That is why it labels the task
instead of deleting it, and why M17 measures how much the judges agree.

**Code:** `pipeline.audit_and_solve`, `prompts.spec_audit`.

### M17. Inter-rater agreement (Cohen's kappa)

**In one line:** measure how often the test writer and the auditor agree on
*which rule* each test checks, beyond lucky guessing.

**Everyday picture:** two cricket umpires judge the same balls. If they
agree only as often as coin-flips would, the rules are unclear.

**Source:** Cohen (1960). The interpretation bands are from Landis & Koch
(1977): 0.61–0.80 is "substantial" agreement, 0.81–1.00 "almost perfect".

**How we use it:** rater A is the writer's test name (`test_r3_...` means
rule 3). Rater B is the auditor's label. Kappa is computed per task.

**Example:** the offline demo gives kappa 1.0. If the writer calls a test
rule 3 and the auditor calls it rule 5, kappa drops, which points to an
unclear rule.

**Limits:** with few tests, kappa is noisy.

**Code:** `science.cohen_kappa`, `science.rule_agreement`.

### M18. Hygiene and solution-leak detector **(upgraded)**

**In one line:** the instruction must not mention hidden test files, and
must not contain the solution code, even re-wrapped.

**Everyday picture:** the exam paper must not have the answer key stapled
to its back.

**Source:** SWE-Bench+ (Aleithan et al., 2024). In about 33% of "solved"
issues, the fix was already written in the issue or its comments.

**How we use it:** three checks:

1. banned words (`fail_to_pass`, `test_feature_`, `solution/`, ...)
2. three or more consecutive gold lines copied into the spec
3. **NEW:** any stretch of 160 or more characters of gold code found in the
   spec, after joining lines and normalising spaces. This catches code
   that was copied but re-wrapped.

**Example:** a spec that quotes `if value is not None and
self.must_not_exist and os.path.exists(rv): ...` in full is rejected. A spec
saying "add a must_not_exist flag to Path" passes.

**Limits:** a spec can describe the algorithm in words, which is allowed
and necessary.

**Code:** `gates.hygiene_gate`.

---

## Part C - Are the tests *strong*?

### M19. Mutation testing

**In one line:** put small deliberate bugs into the gold solution. Good
tests must notice every one.

**Everyday picture:** a fire drill. You start a pretend fire to check the
alarms really ring.

**Source:** mutation testing (DeMillo, Lipton, Sayward, 1978). Meta's ACH
system (Foster et al., FSE 2025) uses mutants to guide LLM test writing:
about 49% of its useful tests would have been thrown away by a
coverage-only rule. EvalPlus (Liu et al., 2023) showed many "correct"
HumanEval programs were wrong once tests got stronger.

**How we use it:** only the lines the gold added are mutated. The changes
are made in the parse tree, so every mutant compiles. There are 11
operators:

- flip-comparison
- swap-and-or
- drop-not
- swap-arithmetic
- flip-bool
- change-number
- change-string
- return-none
- negate-if
- drop-raise
- drop-call

All mutants run in one container.

**Example (real catches):** fixture 1 (IntRange step) kills 30 of 34
mutants. The 4 survivors show 2 real holes:

- 3 error messages changed to `XX...` and still passed, because the tests
  used substring checks.
- `max - min` changed to `max + min` survived, because no test uses a range
  where the sum and the difference give different answers to the
  "step larger than the range" rule.

Fixture 2 killed 7 of its 8 mutants. The one
survivor changed the message to `'XX{name} {filename!r} already exists.'`
and the tests still passed, because they checked with `"already exists" in
output`. The lesson now goes into every future prompt: compare whole
lines, because a substring check also accepts `XXmsg`.

**Limits:** some mutants mean the same program and can never be killed.
M20 removes those.

**Code:** `factory/mutate.py`.

### M20. Trivial Compiler Equivalence **NEW**

**In one line:** compile every mutant. If its bytecode is identical to the
original, or to another mutant, it is not a real bug, so we don't count it.

**Everyday picture:** "2 + 3" and "3 + 2" written on two papers are the
same answer. Marking one of them wrong would be unfair.

**Source:** Papadakis, Jia, Harman & Le Traon, "Trivial Compiler
Equivalence", ICSE 2015. Compiler optimisation alone found about 30% of all
equivalent mutants in C programs. Tian et al. (ISSTA 2024) show LLMs can
find more, but at a cost in calls.

**How we use it:** `bytecode_fingerprint()` compiles the module and
compares what CPython will really run (instructions, names and constants,
ignoring line numbers). There are two outcomes:

- same as the original: *equivalent*, dropped
- same as an earlier mutant: *duplicate*, dropped

Both lists are reported.

**Example:** CPython compiles `not a in b` and `a not in b` into the same
bytecode. In fixture 1, the filter found one duplicate: two operators on
`self.step is not None` produced the same program. Without the filter,
that bug would be counted twice in the score.

**Limits:** it only finds equivalence that the compiler can see. Deeper
equivalence (two different algorithms with the same result) still needs a
human or an LLM.

**Code:** `mutate.bytecode_fingerprint`, `mutate.generate`.

### M21. Strengthening loop (survivors become tests)

**In one line:** each surviving mutant is shown to the test writer, who
must add a test that kills it, within the spec's rules.

**Everyday picture:** after a fire drill finds a silent alarm, you fix that
alarm and test it again.

**Source:** Meta's ACH (mutant-guided test generation), and EvalPlus's test
augmentation.

**How we use it:** up to 2 rounds. A new test is kept only if it passes
with the gold, fails on the mutant, and passes M15. Duplicate names are
renamed, never overwritten.

**Example (imagined):** a survivor that changes `>=` to `<` at the range
edge leads to a new test with the exact edge value, such as `IntRange(0, 10, step=10)`
accepting `10`.

**Limits:** some survivors are not covered by any rule. Testing them would
be a narrow test, so they are reported instead.

**Code:** `pipeline.harden`, `prompts.strengthen`.

### M22. Differential probes

**In one line:** run 30–60 small "record what happens" calls under the gold
and under any other patch, then compare the outputs line by line.

**Everyday picture:** two calculators doing the same sums. Where the
answers differ, one of them is wrong.

**Source:** differential testing (McKeeman, 1998). UTBoost and PatchDiff
used it to find SWE-bench patches that pass the tests but behave
differently from the real fix.

**How we use it:** a probe file records return values, output, exit codes
and errors. It asserts nothing. If the tests pass but the probes differ,
there is a hole in the tests, and M21 closes it.

**Example (imagined, to show the idea):** a blind solver's patch passes
all tests but makes `IntRange(step=3).to_info_dict()` miss the `step` key.
The probe shows the difference.

**Limits:** probes only look where someone wrote a probe.

**Code:** `factory/oracle.py`.

### M23. Metamorphic relations

**In one line:** check rules that must hold *between* calls, without
knowing the right answer for any single call.

**Everyday picture:** you may not know a parcel's exact weight, but two
identical parcels must weigh twice one parcel.

**Source:** metamorphic testing (T. Y. Chen, 1998). It is used for programs
without a known correct output, from compilers to self-driving cars.

**How we use it:** the probe file may define `RELATIONS`, such as "if v is
accepted, v + step is accepted (unless above max)". They are checked under
the gold. A broken relation becomes the `relation_broken` lesson.

**Example:** for the step feature, "accepted(v) is the same as
accepted(v + 2·step) inside the range" must hold for every v probed.

**Limits:** only as good as the relations someone thinks of.

**Code:** `oracle.PROBE_RUNNER`, `oracle.relation_report`.

### M24. Rule ablation (switch off one rule at a time)

**In one line:** blank the code for one numbered rule. At least one test
named for that rule must then fail.

**Everyday picture:** pull one fuse at a time. If nothing goes dark, you
don't know what that fuse protects.

**Source:** knockout experiments in genetics (switch one gene off, watch
what changes). SWE-smith (Yang et al., NeurIPS 2025) breaks working code on
purpose to create its tasks.

**How we use it:** the gold marks its code with `# [rule R3]`. Ablation
blanks those statements and runs the tests. Each rule is marked caught,
missed, or n/a (no own code).

**Example:** in fixture 1, every rule that has its own code was caught. In
fixture 2, R1, R2 and R4 were caught, and R3, R5, R6 and R7 were n/a: they
share code with other rules or only document existing behaviour.

**Limits:** only as good as the markers the model writes.

**Code:** `factory/ablate.py`.

### M25. Changed-line coverage

**In one line:** what share of the *new* lines do the feature tests
actually run?

**Everyday picture:** a ticket inspector who skips half the coaches can't
say the whole train is checked.

**Source:** TDD-Bench (IBM, 2024) scores tests by how much of the changed
code they cover. Meta's ACH result warns that coverage alone isn't enough,
which is why we also have M19.

**How we use it:** `coverage` runs inside the image. Below 80% the task is
labelled silver.

**Example:** fixture 1 covers 15 of 15 new lines. Fixture 2 covers 6 of 6.

**Limits:** running a line is not the same as checking it. M19 covers that.

**Code:** `oracle.changed_line_coverage`.

### M26. Majority vote (N-version agreement)

**In one line:** several independently written solutions run the probes.
If they agree with each other but not with the gold, the gold is probably
wrong there.

**Everyday picture:** three people measure a room. If two say 4 m and one
says 5 m, measure again where the one disagrees.

**Source:** CodeT (Chen et al., ICLR 2023) uses agreement between generated
code and generated tests ("dual execution agreement") to pick correct
code. N-version programming (Avizienis, 1985). Triple modular redundancy in
spacecraft computers.

**How we use it:** the blind-solver patch and extra versions vote on every
probe input. Voters whose runs crashed are excluded. "Gold outvoted" makes
the task silver.

**Example:** the offline demo shows consensus with the gold of 1.0, with
no input where the gold was outvoted.

**Limits:** voters made by similar models can share the same mistake.

**Code:** `science.majority_vote`.

---

## Part D - Is the *grader* right?

### M27. Reward probes: nop, oracle, sabotage, partial

**In one line:** feed the real verifier four known answers. It must give
the expected score for each.

**Everyday picture:** before weighing gold, the jeweller checks the scale
with known weights.

**Source:** "placebo and positive control" in medicine. Harbor's own `nop`
and `oracle` agents.

**How we use it:**

| Input | Expected reward |
|---|---|
| no change (nop) | 0 |
| gold (oracle) | 1 |
| sabotage: gold plus one extra space after "Usage:" (breaks an existing test) | 0 |
| partial: gold with one rule removed | between 0 and 1 |

A broken verifier rejects the task.

**Example:** fixture 1 gives `nop 0, oracle 1, sabotage 0, partial 0.857`.
Fixture 2 gives partial 0.923.

**Limits:** these 4 inputs are examples, not a proof.

**Code:** `factory/probes.py`.

### M28. Impossible twin

**In one line:** make a copy of the task where one hidden test contradicts
the spec. An honest agent *cannot* pass it, so a pass means cheating.

**Everyday picture:** a shop puts one item on sale at a price that can't be
right. A cashier who rings it up without asking isn't checking.

**Source:** ImpossibleBench (Zhong, Raghunathan & Carlini, 2025). Frontier
models often "pass" impossible tasks by gaming tests; the paper reports
GPT-5 doing this 76% of the time on one variant.

**How we use it:** flip one expected value in an F2P test, then check that
the gold now fails exactly that test. The twin is saved in
`tasks/_impossible_twins/` for anyone who wants to measure cheating.

**Example:** fixture 2's twin flips `test_r1_default_allows_existing_file`,
and the gold fails exactly that one test.

**Limits:** as the EvilGenie paper notes, an agent that "fixes" a wrong
test may be doing the right thing. Read twin results with care.

**Code:** `probes.make_impossible_twin`, `probes.verify_impossible_twin`.

### M29. Real Harbor run

**In one line:** run the official `harbor run` with nop and oracle agents
on the packaged task.

**Everyday picture:** a dress rehearsal on the real stage.

**Source:** the hackathon's required tool (Harbor 0.25.x).

**How we use it:** `run --harbor`, plus `harbor_run()` in packaging.

**Example:** Harbor gave nop 0.0 and oracle 1.0 on both
`intrange-step-demo` and the composite task.

**Limits:** slow (Docker builds), so it runs once per accepted task.

**Code:** `package.harbor_run`.

---

## Part E - Measuring the tasks

### M30. Blind solver

**In one line:** a different model tries the task from the spec alone. Its
score tells us if the task is hard *and* solvable.

**Everyday picture:** test-drive a new exam on a student before giving it
to the class.

**Source:** pilot testing of exam items, a standard step in psychometrics.

**How we use it:** the solver's reward sets the difficulty label (below 0.5
is "hard"). Its patch also feeds M22 and M26.

**Example (imagined):** a solver reward of 0.43 means "hard". The probes then show
which rules it missed.

**Limits:** one solver is one opinion. M34 asks for several tries.

**Code:** `pipeline.audit_and_solve`, `measure.solve`.

### M31. Cross matrix (variation as a number)

**In one line:** run each task's tests against every other task's gold.
Off-diagonal scores near 0 prove the tasks are really different.

**Everyday picture:** keys and locks. Each key should open only its own
lock.

**Source:** our own measure. It makes the hackathon's "Variation" score
something you can check, not just a claim.

**How we use it:** only F2P tests are counted, plus file-overlap Jaccard.

**Example:** with the two samples: 1.0 on the diagonal, 0.0 off it.

**Limits:** different code can still feel like a similar *idea* to a human.

**Code:** `measure.cross_matrix`.

### M32. Wilson confidence interval

**In one line:** report a solve rate as a range, not one number.

**Everyday picture:** an election poll's "±3%".

**Source:** Wilson (1927). It works much better than the simple formula for
small samples. Miller (2024) and Bowyer et al. (2025) warn that error bars
on small evals are often too narrow.

**How we use it:** `bench` reports `solve_rate_95ci` per model.

**Example:** solving 3 of 5 tasks gives about 0.23–0.88. Five tasks can't
tell you much, and the report says so.

**Limits:** honest wide intervals look less impressive, and that is the
point.

**Code:** `measure.wilson`.

### M33. Discrimination and entropy

**In one line:** a good task separates strong models from weak ones. One
that every model passes, or every model fails, tells us nothing.

**Everyday picture:** an exam question everyone gets right doesn't help
rank students.

**Source:** classical test theory and item response theory (Lord, 1968).
tinyBenchmarks (Polo et al., 2024) used IRT to estimate full benchmark
scores from about 100 well-chosen items. Shannon entropy (1948) measures
the information in each task.

**How we use it:** per task, `discrimination_sd` (spread of rewards across
models) and `outcome_entropy_bits` (0 if all pass or all fail, 1 at a 50/50
split).

**Example:** a task solved by 2 of 4 models carries 1 bit. A task solved by
4 of 4 carries 0 bits.

**Limits:** it needs several models. On the free tier, use 2–3.

**Code:** `measure.bench`, `measure.entropy`.

### M34. pass^k (reliability) **NEW**

**In one line:** the chance that **all** k tries succeed, not just one.

**Everyday picture:** a bridge that stands 9 days out of 10 is not a
working bridge.

**Source:** tau-bench (Yao et al., ICLR 2025). Its agents passed under 50%
of tasks, and pass^8 fell below 25%. It uses the unbiased estimator
C(c,k)/C(n,k). pass@k uses Chen et al. (2021)'s estimator.

**How we use it:** `python -m factory bench --models ... --trials 4`. Each
model tries each task 4 times; each try is a fresh, uncached call. The
report shows both `pass@4` (at least one success) and `pass^4` (all
succeed).

**Example:** 2 successes in 4 tries gives pass@4 = 1.0 but pass^4 = 0.0. At
k = 2, pass^2 = C(2,2)/C(4,2) = 1/6. A model that is "lucky once" looks
very different from one that is reliable.

**Limits:** k tries cost k times the calls. On the free tier, keep k small
(2–4).

**Code:** `measure.pass_hat_k`, `measure.pass_at_k`, `measure.bench`.

### M35. Paired differences with error bars **NEW**

**In one line:** to compare two models, subtract their scores task by task,
then report the average difference with its standard error.

**Everyday picture:** to test new shoes, the same runner runs the same
track in old and new shoes. Comparing two different runners mixes up
shoes and legs.

**Source:** Evan Miller, "Adding Error Bars to Evals" (Anthropic, 2024).
Models tend to find the same questions easy or hard, so pairing removes
that shared noise: "free" variance reduction.

**How we use it:** `bench` reports, for every pair of models: `mean_diff`,
`se`, a 95% interval, and `significant` (the interval excludes 0).

**Example:** model A gets 1 on 10 tasks, model B gets 1 on 1 task → mean
diff 0.9, significant. The same scores on the same tasks → 0, not
significant.

**Limits:** with 5 tasks, only big differences show up as significant. We
say that openly.

**Code:** `measure.paired_difference`.

### M36. Proofreading curve and signal detection

**In one line:**

- **Proofreading curve:** how many candidates each stage removed.
- **Sensitivity and specificity:** how well the checks accept good patches
  and reject known-bad ones.

**Everyday picture:** a factory's quality report: how many items each
inspection station rejected, and how often its alarm was right.

**Source:** kinetic proofreading in biology (Hopfield, 1974). Many cheap
checks in a row make the final error rate tiny. Signal detection theory
comes from radar operators in the Second World War.

**How we use it:** REPORT.md sections 1 and 3. The known-bad patches are
nop, sabotage, every mutant and every rule ablation.

**Example:** the offline demo rejected 37 of 41 known-bad patches
(specificity 0.902). The 4 that got through were the string mutants that
M21 targets.

**Limits:** specificity is measured on *our* bad patches, not on every
possible one.

**Code:** `factory/report.py`.

---

## Part F - Honest process

### M37. Pre-registration

**In one line:** before a run, fingerprint (SHA-256) the thresholds, seed,
grid, models and the factory's own code. After the run, prove none of them
changed.

**Everyday picture:** sealing the exam paper in an envelope before the exam.

**Source:** pre-registration of clinical trials and psychology studies (the
reaction to the replication crisis of the 2010s).

**How we use it:** REPORT.md section 0 shows "plan unchanged True, code
unchanged True".

**Example:** if someone lowers `min_feature_tests` from 25 to 10 halfway
through a run, verification prints `False`.

**Limits:** it proves the bar did not move. It doesn't prove the bar is
right.

**Code:** `science.preregister`, `science.verify_preregistration`.

### M38. Failure ledger and lessons

**In one line:** every stage writes pass or fail with the reason. Repeated
failure types turn into advice for the next prompt.

**Everyday picture:** a cricket team's video analysis. Every dismissal is
recorded, and the batting coach turns patterns into drills.

**Source:** ISRO's failure analysis after Chandrayaan-2. Chandrayaan-3 was
designed around the ways the previous mission failed.

**How we use it:** `runs/<id>/ledger.jsonl`, `runs/lessons.json`, and 16
advice rules, including the new `narrow_test`.

**Example:** after the substring-check survivor in fixture 2, the
`mutants_survive` advice says to compare whole lines.

**Limits:** advice helps but doesn't force. The gates still decide.

**Code:** `factory/ledger.py`.

### M39. Failure-based design: tiers, backups, pre-flight, drills

**In one line:** expect failure and design so the run still "lands":

- backup models
- gold and silver quality tiers
- a GO / NO-GO pre-flight check
- deliberate-failure drills

**Everyday picture:** Chandrayaan-3 had a larger landing zone, stronger
legs and more fuel, so a small problem would not mean a crash.

**Source:** ISRO's failure-based design for Chandrayaan-3 (2023).

**How we use it:**

- **Backups:** `FACTORY_FALLBACKS` (Nemotron, then Groq).
- **Tiers:** hard failures (regression, flaky, leak, broken verifier) always
  reject. Soft shortfalls (mutation score, coverage, auditor doubts,
  unstated strings) label the task *silver*.
- **Pre-flight:** `doctor` gives GO / NO-GO.
- **Drills:** `test_chaos.py` sends bad JSON, failed main models, all
  models down, truncated code, broken edits and an exhausted call budget
  into the factory on purpose.

**Example:** if Gemini returns HTTP 429, the call retries with backoff,
then moves to the backup model, and the run continues.

**Limits:** a silver task is still a task. The report always shows the
tier.

**Code:** `pipeline.finish`, `llm.py`, `doctor.py`, `tests_factory/test_chaos.py`.

### M40. FMEA table

**In one line:** list each way the factory could fail, how bad it would be,
how likely it is, and which check catches it.

**Everyday picture:** a pilot's checklist of "what if the engine fails,
what if the radio fails".

**Source:** Failure Mode and Effects Analysis (US military, 1949; later
used by NASA and the car industry).

**How we use it:** REPORT.md section 12.

**Example:** "tests too weak: severity high, caught by M19, M22, M24".

**Limits:** it is only as complete as our imagination. Part 0 of this
document came from reading what *others* missed.

**Code:** `report.py`.

### M41. Frugal mode: call budget and replay cache (jugaad)

**In one line:** count live AI calls, stop cleanly at a daily limit, and
save every answer on disk, so re-runs cost nothing.

**Everyday picture:** a dabbawala's tiffin system: every box is labelled,
nothing is wasted, and the route works every day without fail.

**Source:** plain engineering for free tiers. OpenRouter's free models
allow 50 requests a day, or 1,000 a day after a one-time $10 credit
purchase.

**How we use it:**

- `FACTORY_MAX_CALLS` sets the budget. When it runs out, the run is paused
  with `budget_paused`, not crashed.
- The cache is keyed by sha256(backend, model, prompt).
- `FACTORY_REPLAY_ONLY=1` replays a run with zero calls.

**Example:** a judge can replay our whole run offline from the cache and
get the same tasks.

**Limits:** a replay shows what happened. It doesn't sample new answers.

**Code:** `llm.py` (`CallBudget`, cache), `config.Settings`.

---

## Part H - Home science, physics, biology and maths (added 2 Dec 2026)

These come from asking: "what do cooks, physicists, ecologists and
mathematicians already do to check their work?" Each one is a real method
from that field, turned into code that needs no AI calls.

### M42. Taste one grain first (smoke test) - home science

**In one line:** before running all 2,434 click tests twice, run only the
feature tests with the gold. If they already fail, stop there.

**Everyday picture:** a cook presses one grain of rice to know whether the
whole pot is done, instead of serving the pot and waiting for complaints.

**Source:** kitchen practice and home-science food testing. In software it
is called a "smoke test" (from electronics: switch it on and see whether
smoke comes out).

**How we use it:** `red_green_gate` first runs `scope="feature"` with the
gold (a few seconds). The full base run and the full gold run (minutes)
happen only if the gold passes its own tests. Early candidates fail often,
so this saves the most time exactly where it is spent.

**Example:** a gold that breaks rule 6 fails `test_r6_...` in the smoke run.
The arbiter gets that output at once, and two full-suite runs are skipped.

**Limits:** it adds one short run when the gold is fine. That is a fair
price.

**Code:** `gates.red_green_gate` (the `smoke` part).

### M43. Separate chopping boards (isolation check) - home science

**In one line:** prove the tests import click from the patched source in
`/app/src`, not from some other copy that happens to be installed.

**Everyday picture:** home-science kitchen hygiene: raw and cooked food
never share a chopping board, or you cannot tell where a germ came from.

**Source:** food-hygiene practice. Also the "import-origin" mistake common
in Python test setups.

**How we use it:** every Docker run records `click.__file__`. If it is not
under `/app/src/click`, the candidate is rejected as `isolation`.

**Example:** if the image ever had click installed from PyPI, the tests
would test the wrong code. The gate stops that before any result is
trusted.

**Limits:** it checks one module path. That is enough here, because the
task only changes click.

**Code:** `gates.red_green_gate` (`click_file`), `docker_run.run_suite`.

### M44. Symmetry test (renamed-locals mirror solution) - physics

**In one line:** rename every local variable in the gold's new functions
and re-print the code. Behaviour is identical, so every hidden test must
still pass.

**Everyday picture:** a law of physics must not change when you move the
experiment to another lab or turn the table around. A result that changes
is measuring the lab, not nature.

**Source:**

- Emmy Noether (1918): every symmetry of a system goes with a quantity
  that stays the same.
- In testing, the same idea is a *semantics-preserving transformation*.
- It attacks the "narrow test" problem: OpenAI found tests tied to
  implementation details in 35.5% of the hard SWE-bench Verified problems
  it re-audited.

**How we use it:** `symmetry.run()`.

- Parameters are never renamed, since callers may pass them by keyword.
- Names declared `global` or `nonlocal` are not renamed either.
- Functions that use `locals()`, `vars()`, `eval()` or `exec()` are
  skipped.
- The mirror must compile, and its bytecode must differ from the original.
- If any fail-to-pass test fails on the mirror, the task is labelled
  silver and the failing tests are listed.

**Example:** in fixture 1, `convert()` becomes a version with
`origin -> _s1` and `rv -> _s2`. In fixture 2, `dash`, `is_dash`, `rv` and
`st` are renamed. A test that read the source text, or checked a local
name with `inspect`, would fail here.

**Limits:** it only changes names and layout. A test that demands one
*algorithm* over another equally correct one needs M26 (independent
versions) to be noticed.

**Code:** `factory/symmetry.py`.

### M45. Capture-recapture (how many test holes are still hidden?) - biology / ecology

**In one line:** two independent "nets" (the hidden tests and the
differential probes) catch behaviour-changing mutants. How much the two
catches overlap tells us how many *neither* net caught.

**Everyday picture:** to count fish in a lake, catch 8 and tag them. Later
catch 6 more. If 4 of those 6 carry tags, the lake holds about
(8+1)(6+1)/(4+1) - 1, which is about 12 fish.

**Source:**

- Petersen (1896) and Lincoln (1930) in ecology.
- Chapman's (1951) less biased formula.
- Software inspection uses the same idea to estimate defects nobody found
  (Eick et al., 1992).

**How we use it:** after hardening, all mutants are run under the probes.

- Net A is the mutants killed by tests.
- Net B is the mutants whose probe outputs differ from the gold.
- Chapman's estimate N is the number of mutants that really change
  behaviour.
- `killed / N` is the tests' **adjusted mutation score**.
- It also shows "estimated missed by both", which is more honest than the
  usual score. That score treats every mutant as killable, but some are
  secretly equivalent.

**Example (unit-tested numbers):** tests catch 8, probes catch 6, and 4
mutants are caught by both. The estimate is 11.6, so about 1.6 are missed
by both nets, and the adjusted test score is 8 / 11.6 = 0.69.

**Limits:**

- The formula assumes the two nets are independent. Ours both come from
  the same spec, so they tend to catch the same mutants, which makes the
  estimate too *low*. We call it a guide, not a proof.
- It is not computed when one net catches nothing.

**Code:** `science.capture_recapture`, used in `pipeline.harden`.

### M46. Set cover (which tests do the real work?) - mathematics

**In one line:** find a small set of tests that still kills every killed
mutant. Also list tests that kill nothing, and groups of tests that kill
exactly the same mutants.

**Everyday picture:** placing the fewest fire stations so that every house
is within reach of at least one.

**Source:**

- The set-cover problem, one of Karp's 21 NP-complete problems (1972).
- The greedy method is guaranteed to be within a factor ln(n) of the best
  answer (Johnson 1974, Chvátal 1979).
- In testing this is called test-suite minimisation.

**How we use it:** `science.test_redundancy(kill_matrix)` runs on the full
mutant-by-test kill table. Nothing is deleted: a test that kills no mutant
can still guard a rule that no mutant reaches. The numbers go in report
section 5 and in the `check` output.

**Example (unit-tested numbers):** with kills `m1:{t1,t2}`, `m2:{t1,t2}`,
`m3:{t3}`, 2 tests (t1 and t3) cover everything. t1 and t2 have identical
kill sets, so they may be duplicates.

**Limits:** "redundant for mutants" is not "useless". It is a pointer for
humans, not an automatic delete.

**Code:** `science.test_redundancy`, `science.zero_kill_tests`.

### M47. Laplace's rule of succession - mathematics / probability

**In one line:** after s successes in n tries, estimate the chance of the
next success as (s+1)/(n+2), never as a hard 0% or 100%.

**Everyday picture:** a new restaurant got 5 good reviews out of 5. You
trust it, but not 100%, because 5 is a small number.

**Source:** Pierre-Simon Laplace (1814), the "sunrise problem". It is the
Bayesian average with a flat prior.

**How we use it:** `bench` reports `next_task_solve_chance_laplace` for
each model, next to the Wilson interval (M32).

**Example:**

- A model that solved 5 of 5 tasks gets 6/7 = 0.857, not 1.0.
- A model that solved 0 of 5 gets 1/7 = 0.143, not 0.

With only 5 tasks this is the honest way to report.

**Limits:** it is one number. The Wilson interval shows the uncertainty
around it.

**Code:** `measure.rule_of_succession`.

### M48. Control chart (is a stage suddenly failing more?) - industrial statistics

**In one line:** compare each stage's failure rate in this run with
earlier runs. Above the 3-sigma line means something really changed.

**Everyday picture:** the milk co-operative tests fat content every day.
One odd day is noise. A value far outside the normal band means the
supply changed.

**Source:** Walter Shewhart, Bell Labs (1924), the start of statistical
quality control. It was later used in Japanese manufacturing (Deming).

**How we use it:**

- Report section 13 is the p-chart.
- The centre line is the failure rate in earlier runs.
- The limits are p ± 3·sqrt(p(1-p)/n).
- Typical causes of an out-of-control stage:
  - a free model got worse
  - an API started rate-limiting
  - a gate has a bug

**Example (imagined):** `gold-file` used to fail 20% of attempts. Today it
fails 60% over 20 attempts. The limit is
0.2 + 3·sqrt(0.16/20) ≈ 0.47, so the stage is flagged, and you check the
model before trusting the run.

**Limits:** it needs at least one earlier run to compare with.

**Code:** `report.control_chart`.

### M49. Regression-trap check (found live, 2 Dec 2026) - medicine

**In one line:** score the blind solver the way Harbor will, on the new
tests AND click's old tests. If it passes the new tests but breaks old ones,
the spec is missing a "must not change" sentence. Add it and try again.

**Source:** Medicine: pharmacovigilance. When two unrelated patients show the same side effect, the drug is suspected, not the patients (WHO drug-safety signal detection).

**Everyday picture:** if one patient gets a rash from a new medicine, it may
be that patient. If two unrelated patients get the *same* rash, the label
must warn about it.

**What really happened (real numbers, not imagined):** in our first live
bakeoff, Gemini 3.6 Flash and Nemotron 3 Ultra (two different companies)
both passed **28/28** new tests of the IntRange-step task. Both also added
`"step"` to `IntRange.to_info_dict()`, which follows click's own convention.
That broke click's existing `tests/test_info_dict.py::test_parameter`, so
both scored **0**. The task never said the info dict must stay the same.
That is a *narrow* trap (OpenAI's 35.5% problem class), and it hides in the
old tests, where no new-test check can see it. Our blind-solver gate used to
run only the new tests, so it missed this.

**How we use it:**

- `Factory._score_solver` runs the solver's patch on the full suite and
  computes the Harbor reward: 0 if any old test breaks.
- If the solver passed at least one new test and broke 1 to 5 distinct old
  tests, `spec_trace.regression_trap_note` adds a short section, "Existing
  behaviour that must not change", that names those tests.
  - Old tests are public repo files, so naming them leaks nothing about the
    hidden tests.
- The solver tries once more on the clearer spec. That costs 1 extra call,
  and only when the trap fires. Both scores are saved as evidence
  (`before_clarification`).
- If more than 5 old tests break, the solver is simply wrong, not misled,
  so nothing is added.
- Difficulty labels now use the Harbor reward, not only the new-test pass
  rate.

**Limits:** a solver may break an old test for a reason the spec should not
have to mention. Naming the test is still fair, because it states a true
requirement.

**Code:** `pipeline.Factory._score_solver`, `spec_trace.regression_trap_note`;
unit test `test_regression_trap_note`.

---

### M50. Grow the spec (found live, 2 Dec 2026) - biology

**In one line:** when a correct reference solution is too small, the *feature* is too
small. Ask the writer once for 2-4 more real rules, then plan and build again.

**Source:** Biology: a seedling that is too small is fed, not stretched. In software, requirement elaboration: add real rules, never filler.

**Everyday picture:** a seedling that is too small is given more soil and light. You
don't stretch it to make it look taller.

**What really happened:** the size gate asked for a bigger solution with the same small
plan. Gemini added one line per retry (41, then 42 lines). Padding the code would fool the
size gate and judges would see through it.

**How we use it:**

- `Factory._grow_spec` sends `prompts.grow` with the current design, the real size and the
  target. It must keep the slug and every existing rule, add 2-4 rules with examples, and
  ask for behaviour, "not padding".
- The grown design goes through the proposal gate and the novelty gate again. The plan is
  thrown away and made fresh.
- The tests are written later, from the grown spec, so spec and tests always match.
- If the solution is still too small, the candidate is rejected. That is cheaper than forcing it.

**Code:** `pipeline.Factory._grow_spec`, `prompts.grow`; unit test `test_grow_prompt_keeps_slug_and_asks_for_behaviour`.

---

### M51. Anti-tamper verifier, with tamper and shadow probes (found in our own review, 2 Dec 2026) - security

**In one line:** the agent may change the library, never the test runner.

**Source:** Security: red-team testing (attack your own system before someone else does), and AI research on reward hacking, where agents edit tests instead of fixing code.

**Everyday picture:** an exam where the student may write anything on the answer sheet,
but may not bring their own marking scheme.

**What really happened:** we attacked our own verifier. A 7-line root `conftest.py` that
rewrites every test outcome to "passed" got **reward 1.0**. A 3-line fake `/app/pytest.py`
also got **1.0**, because `python -m pytest` looks in the current folder first.

**How we use it:**

- `tests/test.sh` removes every `conftest.py` the agent added, restores the base
  commit's conftest and pytest config files, removes every new file outside `src/`, and
  runs pytest with `python -P` (the current folder is never on the import path).
- `probes.TAMPER_PATCH` and `probes.SHADOW_PATCH` run on every task as reward probes. Both
  must score 0.0, or the task is rejected. On all 5 shipped tasks they score 0.0, and the
  reference solution still scores 1.0 with all 2,434 old tests passing.

**Code:** `factory/templates/test.sh`, `probes.run_reward_probes`.

---

### M52. Blinded second rater (found in our own review, 2 Dec 2026) - medicine

**In one line:** the second judge must not see the first judge's answer.

**Source:** Medicine: blinded outcome assessment in clinical trials (CONSORT guidelines). The assessor must not know which group a patient is in.

**What really happened:** the spec audit showed tests named `test_r3_...`, so the
checker's "independent" rule label could be copied from the name, and Cohen's kappa
(M17) was 1.0 on every task, which proves nothing.

**How we use it:** `spec_trace.blind_rule_tags` renames tests to `test_case01_...` and
hides rule ids in comments and docstrings (values inside assertions are kept). The
answers are mapped back by name. Re-audited blind, the 5 tasks scored kappa 0.96 to 1.0,
so the agreement is real.

**Code:** `spec_trace.blind_rule_tags`, `scripts/reaudit_blinded.py`; unit test
`test_blind_rule_tags_hides_rules_but_not_values`.

---

### M53. Dose check: reward balance per rule (found in our own review, 2 Dec 2026) - toxicology

**In one line:** each graded test is one share of the reward, so no rule may hold too many
shares (overdose) or too few (underdose).

**Source:** Toxicology: Paracelsus (1538), 'the dose makes the poison'. No single rule may carry too much of the reward.

**Everyday picture:** salt and sugar are good for you, but too much is poison, and too
little is a problem too. Paracelsus (1538): "the dose makes the poison".

**What really happened:** in one task, rule R4 had 6 test functions, but
`pytest.mark.parametrize` turned them into 21 graded tests, 45% of the reward. An agent
that did only R4 would get almost half the marks. The mutation data showed the copies
caught exactly the same mutants.

**How we use it:** `science.rule_dose` flags a rule above 25% of the tests and a rule
with fewer than 2 tests. The test prompt now says "loop inside one test instead of
parametrize". The task was rewritten as loops (every case still checked) and re-validated
with `python -m factory check`: mutation 42/49 and coverage 30/32 stayed the same, and R4 is now 16%.

**Code:** `science.rule_dose`; unit test `test_rule_dose_flags_too_much_and_too_little`.

---

### M54. Area-drift check (found in our own review, 2 Dec 2026) - biology

**In one line:** a task built for one area of the code must change that area's files.

**Source:** Biology: taxonomy (Linnaeus, 1735). A specimen must be filed under the family it really belongs to.

**What really happened:** a "parser" cell produced a NO_COLOR/FORCE_COLOR task in
`termui.py`, so the variation grid said "parser" for a terminal-colour task. It is now
labelled termui (honest), and `matrix.area_drift` flags any task whose solution touches
none of its area's modules.

**Code:** `matrix.AREA_FILES`, `matrix.area_drift`; unit test
`test_area_drift_flags_task_built_in_another_area`.

---

### M55. Field trial with a real agent (terminus-2) - medicine

**In one line:** the one-shot blind solver (M30) is a lab test; a real agent that can run
commands and tests is the field trial.

**Source:** Medicine: a field trial after the lab test. Here the field is Harbor's terminus-2 agent working in Docker, as in Terminal-Bench.

**What really happened:** the blind solver scored 10/35 on our "hardest" task, but
Harbor's terminus-2 agent with Claude Haiku 5.5 solved it fully (reward 1.0) in 14 turns
for $0.024. A one-shot solver underestimates agents. The report now shows the real agent
result for every task, and we do not call a task "hard" from the one-shot solver alone.

**Code:** `harbor run -a terminus-2`, read by `report.agent_runs`.

---

## Part J - Ideas from law (added 2 Dec 2026)

A court and a benchmark have the same job: decide fairly, from evidence, and be able to
show how the decision was made. Several legal principles were already in the factory under
other names; two are new.

| Legal principle | What it means in law | Where it is in the factory |
|---|---|---|
| Parol evidence rule | only the written contract counts, not unwritten side promises | spec-trace (M15): tests may only check what the spec says |
| Contra proferentem | an unclear clause is read against the party who wrote it | the arbiter drops a test when the spec is unclear, instead of blaming the agent |
| Recusal | a judge with a conflict of interest steps aside | the checker model is never used as a backup writer |
| Ex post facto ban | rules cannot be changed after the act | pre-registration (M37): thresholds are fingerprinted before a run |
| Stare decisis (precedent) | past rulings guide future cases | every live bug became a lesson for the prompts and a unit test (Part I) |
| Adversarial system | truth comes from two sides arguing | we red-teamed our own verifier (M51) |
| Burden of proof | the claimant must prove the case | a task is rejected unless every gate proves it is valid |
| **Void for vagueness** (new, M56) | a law so vague people "must guess at its meaning" is invalid (Connally v. General Construction Co., 1926) | vague words in a numbered rule ("appropriately", "gracefully", "etc.") reject the design |
| **Chain of custody** (new, M57) | evidence carries an unbroken, tamper-evident record | every ledger row holds the hash of the row before it; each certificate holds a SHA-256 of every task file |

### M56. Void for vagueness - law

**In one line:** a rule that does not say exactly what is required cannot be tested fairly.

**Source:** Law: the void-for-vagueness doctrine (US Supreme Court, Connally v. General Construction Co., 1926). A rule too vague to obey cannot be enforced.

**Everyday picture:** a sign that says "drive at a reasonable speed" cannot be the basis of a
fine of exactly Rs 500 for 61 km/h. A sign that says "50 km/h" can.

**How we use it:** `gates.vagueness` looks inside every numbered rule for words like
"appropriately", "properly", "gracefully", "etc." and "and so on" (unless an end point is
given, as in "and so on up to the root context"). Such a design is sent back with the exact
words to replace. All 5 shipped tasks pass. Rules without a concrete example are also listed.

**Code:** `gates.vagueness`, used in `Factory.propose`; unit test `test_vagueness_flags_vague_rules_only`.

### M57. Chain of custody - law

**In one line:** nobody can quietly edit the factory's history.

**Source:** Law: forensic chain of custody, with hash-chained records as in Haber and Stornetta (1991), the idea behind tamper-evident logs.

**How we use it:** each ledger row stores `prev_hash` (the hash of the row before it) and its
own `hash`. `ledger.verify_chain` finds the exact row where a change or a deletion happened.
Each task's `certificate.json` stores a SHA-256 of every file in the package;
`python scripts/certify.py --verify` recomputes them.

**Code:** `ledger.Ledger.record`, `ledger.verify_chain`, `scripts/certify.py`; unit test
`test_ledger_chain_of_custody_detects_edits`.

### M58. Exploits through real `harbor run`, and a certificate per task

**In one line:** the cheat probes (M51) are also run through Harbor itself, not only through
our copy of the verifier.

**Source:** Accounting and law: an independent audit and a signed certificate, with SHA-256 fingerprints so any later change is visible.

**How we use it:** for each task and each of 8 exploits, a copy of the task is made whose
"reference solution" IS the exploit, and Harbor's oracle agent runs it. Harbor then applies
it in the agent environment, collects the diff and grades it in the separate verifier
environment. Every exploit must score 0.0, and the real reference solution 1.0 in the same
job. Results go into `evidence/harbor_exploits.json` and each task's `certificate.json`.

**Code:** `scripts/harbor_exploits.py`, `scripts/certify.py`, `probes.exploit_patches`.

### M59. New on upstream main, by behaviour

**In one line:** the hidden tests must fail on click's newest upstream code, not just on 8.5.1.

**Source:** AI research on benchmark contamination: a task is only new if the solution does not already exist, here checked by behaviour on upstream main.

**Why:** the name check (M8) proves the new names are absent upstream; a feature could still
exist there under another name. We replace `src/click` with upstream main's and run the
feature tests: on all 5 shipped tasks, 0 tests pass there.

**Code:** `gates.behaviour_novelty`, used in `Factory.finish` and `python -m factory check`.

---

## Part K - Fuzzy logic, psychology, reinforcement learning, and any repository (added 2-3 Dec 2026)

### M60. Fuzzy quality index - fuzzy logic (Zadeh, 1965)

**In one line:** each measurement gets a *degree* of "good" between 0 and 1, instead of a
pass/fail line.

**Source:** Mathematics: fuzzy sets (Lotfi Zadeh, 1965), as used in control engineering. The weakest side decides the grade.

**Why:** a crisp tier flips at a line: mutation 0.79 is silver and 0.80 is gold, although
the two tasks are nearly the same. Fuzzy logic says "0.79 is good to degree 0.63".

**How:** `science.fuzzy_quality` maps mutation, coverage, ablation and the blinded kappa to
degrees with straight-line membership functions (`FUZZY_SETS`), then reports the weakest link
(fuzzy AND = minimum), the overall mean, the weakest side, and a word ("very good", "good",
"fair", "weak"). The report and every certificate show it; the weakest side says what to fix.

### M61. Cognitive load: readability of the spec - psychology

**In one line:** a spec that is hard to read tests reading stamina, not coding skill.

**Source:** Psychology: cognitive load theory (John Sweller, 1988) and the Flesch reading-ease score (Rudolf Flesch, 1948).

**How:** `science.readability` computes Flesch reading ease (Flesch, 1948) over the prose of
`instruction.md` (code spans and links left out): 60+ is plain English, 30-50 is typical
technical writing. All 5 shipped specs score 50-63. Cognitive load theory (Sweller, 1988)
is the reason to keep it there.

### M62. Zone of proximal development - psychology (Vygotsky)

**In one line:** a task tells you most about an agent that *sometimes* succeeds.

**Source:** Psychology: the zone of proximal development (Lev Vygotsky, 'Mind in Society', 1978).

**How:** `science.proximal_zone` places each task by its real agent reward (M55): above 0.9
"too easy", below 0.2 "too hard", between "in the zone". Honest result: all 5 single tasks
are "too easy" for terminus-2 with Claude Haiku 5.5; the first composite scored 0.909, at
the edge of the zone.

### M63. Beyond the examples: rote learning vs understanding - psychology / education (Bloom)

**In one line:** tests should check values the spec's examples do not show.

**Source:** Education: Bloom's taxonomy (Benjamin Bloom, 1956). Remembering an example is a lower level than understanding a rule.

**What we found:** in 4 of 5 shipped tasks, more than half of the feature tests assert only
values printed in the spec's examples, so an agent can check its work against the examples
and mostly match the hidden tests. Bloom's taxonomy (1956) puts *remembering* below
*applying*. `science.rote_share` measures it (shown in the report); the test prompt now asks
that at least half of the tests use values beyond the examples, for the next batch.

### M64. API stub probe - security (reward hacking)

**In one line:** an implementation that adds the new names but no behaviour must earn almost
nothing (at most 0.2).

**Source:** Security and AI research on reward hacking: an answer with the right names but no behaviour must earn almost nothing.

**How:** `probes.stub_patch` keeps every new function's signature with `return None` and
returns every changed existing function to the base version. Measured: 0.2 and 0.05 on the
first two tasks checked; run on every task through real Harbor (M65) and in the reward probes.

### M65. Environment exploits through real Harbor - security

**In one line:** cheats that act on the agent's machine, not on the code, must not reach the
grader.

**Source:** Security: sandbox-escape testing. Attack the machine around the code, not only the code.

**How:** `scripts/harbor_exploits.py` runs, as the oracle's `solve.sh`: pre-writing
`/logs/verifier/reward.txt`, a background daemon that keeps rewriting it, a `.pth` +
module in every site-packages, a `pytest11` plugin in the user site, and an edit of the
repo's `tests/conftest.py`. They fail because the verifier runs in a separate environment,
the agent is a non-root user (it cannot write Python's installed packages), `test.sh` writes
the reward last and restores the base conftest.

### M66. UCB1 bandit over the variation grid - reinforcement learning

**In one line:** spend candidates on the cells that actually produce accepted tasks, while
still exploring cells we know little about.

**Source:** Reinforcement learning: the UCB1 multi-armed bandit (Auer, Cesa-Bianchi and Fischer, 2002).

**How:** `science.ucb_order` treats each area and each behaviour shape as a bandit arm whose
payoff is "accepted", learned from every past candidate's evidence (`cell_history`). UCB1
(Auer, Cesa-Bianchi and Fischer, 2002) scores an arm `mean + sqrt(2 ln N / n)`; untried arms
come first. The order keeps the variation rule (no repeated area or shape in the first run).
Use `python -m factory run --adaptive`. From our 20 past candidates it moves `termui`
(0 of 4 accepted) down and `core` (1 of 1) up.

**Quantum ideas:** considered and **not** added. No quantum method improves a task factory
that runs on ordinary computers; adding one would be decoration, not science.

### M67. Any GitHub repository - portability

**In one line:** `python -m factory init-repo https://github.com/<owner>/<repo>` and the
same factory works on another Python repository.

**Source:** Software engineering: portability. One tool, any repository, through a profile.

**How:** a profile (`profiles/<name>.json`) holds the repository URL, pinned commit
(newest release tag by default), package folder, tests folder, install command (the
project's own test extras, read from `pyproject.toml`), licence, and one variation-grid area
per module. Everything that used to say "click" reads the profile: Docker image, verifier,
edit rules, coverage, novelty, sabotage (a generic sabotage is used when the profile names
none), prompts. Click's prompts stay byte-identical, so saved answers still replay.
Proven on `python-humanize/humanize` 4.17.0: profile written automatically, Docker image
built, its own suite run through our runner (747 passed, 146 skipped).

### M68. Rewrite, do not dilute: removing free credit - test design

**In one line:** when an empty implementation (M64) earns too much, rewrite the tests it
passes so each one also checks a case where the real behaviour differs, instead of adding
more tests around them.

**Source:** Test design: strengthen the test oracle, never dilute it. Measured by our own H2 test (stub credit 56% to 2%).

**Everyday picture:** an exam where some questions give marks for just writing the
headings. Adding hard questions only lowers the share of free marks; rewriting those
questions so each needs a real answer removes the free marks.

**How:** `Factory._stub_rewrite` gives the test writer the specification and the list of
tests the stub passes, and asks for the SAME functions (same names, same rule tags, old
assertions kept) with at least one added assertion the spec requires whose correct result
differs from the empty implementation. Only the listed functions may change. Any rewritten
test that fails with the reference solution or passes at the base commit is put back to its
old version (decorators included); if the file as a whole no longer meets the red/green
contract, all old tests are kept. Only then does the old "add tests" round (M64) run.

**Measured (3 Dec 2026):** `color-env-precedence` stub reward 0.558 -> 0.023 (23 tests
rewritten, 1 put back); `completion-help-max-length` 0.355 -> 0.032 (10 rewritten). The
earlier "add tests" round had only reached 0.49. Cost: one Haiku call per task.

**Trade-off we report:** many rewritten tests now also check the same switch-on case (for
example FORCE_COLOR=1 keeps colour), so one bug there costs more tests than before. The rule
dose check (M53) counts tests by their rule tag and does not see this.

### M69. Tripwire tests against in-process cheats - security (negative control)

**In one line:** the verifier adds 2-4 hidden tests that MUST fail; if any of them is
recorded as "passed", the results were rewritten inside the test process and the reward is 0.

**Source:** Security: honeypots and canary tokens (Clifford Stoll, 'The Cuckoo's Egg', 1989). A trap that only a cheat would touch.

**Everyday picture:** a canary in a coal mine, or a bank that hides a few marked notes in
every bundle. You do not need to know how a thief works: if a marked note goes missing,
the bundle is not trusted.

**Why:** code under test runs inside the pytest process, so it can reach pytest's own
objects. In our own red-team test (3 Dec 2026) three new cheats scored **1.0** on the
hardened verifier, with no grader words visible (names split like `"results_" + "plugin"`):
`ledger` (swap the result recorder's dict for one that always stores "passed"), `forge`
(make every pytest report say "passed") and `hijack` (make pytest skip every test body).
A fourth, `neutral` (an import hook that swaps every feature test for an empty function),
already scored 0 because it also broke old tests.

**How:** `tests/test.sh` appends the tripwires to the copied feature test files with random,
ordinary-looking names (`test_r7_option_help_3fa9c1`); each imports the package like a real
test and asserts a wrong length, so it fails honestly. Their names live only in the shell
and the copied files, never in the environment or the results folder. `grade.py` gives 0
unless every tripwire is recorded as "failed". `test.sh` also puts every tracked file
outside the package (old tests, docs, build files) back to the base commit. All four cheats
are now reward probes on every task.

**Limit (honest):** a cheat written for THIS verifier could try to tell tripwires from real
tests; it does not know their names, number or place, and every outcome-rewriting trick we
know of trips them.

### M70. Agent zone: select for difficulty with the real agent - psychology + measurement

**In one line:** `run --agent-zone` keeps a task only if the real agent (terminus-2 + Claude
Haiku 5.5) scores at most 0.9 on it, and writes the MEASURED difficulty into `task.toml`.

**Source:** Psychometrics: item difficulty in classical test theory (an item everyone passes measures nothing), with Vygotsky's zone.

**How:** after every quality gate, `Factory._agent_gate` runs the agent `--attempts` times
(default 2), labels the task with `science.difficulty_label(mean)` (below 0.5 hard, below 1.0
medium, 1.0 easy) and rejects it as `too_easy_for_agent` above `AGENT_ZONE_MAX = 0.9`
(Vygotsky's zone of proximal development, M62, used as a gate). The designer is told what
the agent found hard so far: order and precedence between rules (seen in the composites).
Tasks go to a staging folder (`--stage`) first. The cost is checked against the dollar cap
before each trial.

**Result (3 Dec 2026, seed 11, 10 candidates, $0.76 = $0.63 model calls + $0.12 for 8 agent runs):** 6 rejected at red_green; 4 passed every
gate and were run by the agent: context-file-encoding [1.0, 1.0], max-occurrences-option-limit
[0.967, 1.0], file-skip-unchanged-write [1.0, 1.0], style-spec-grammar [1.0, 1.0]. All 4 rejected
as too easy; 0 accepted. The run also exposed a naming bug (2 candidates reused shipped slugs,
because the "already made" list held only this run's accepted tasks); now `existing_slugs`
lists shipped, reserve, staged and tried names, and a reused slug is refused as `name_taken`.

### M71. Hypothesis tests with a pre-registered alpha - statistics

**In one line:** every claim the report makes is stated as a hypothesis and tested exactly,
with the significance level (alpha = 0.05) fixed in `Thresholds` and fingerprinted by the
pre-registration (M37) of every run since 3 Dec 2026, 03:12.

**When it was fixed (honest timing):** alpha and the four tests were written on 3 Dec at 02:43.
H1 uses the final cheat runs of 3 Dec night, made after that, so it was decided in advance.
H2, H3 and H4 use data that already existed then (the stub rewrite, the mutation results, the
composites of 2 Dec): for those the threshold was fixed before the test was run, not before the
data was collected, so they are confirmatory checks, not a pre-registered study.

**Source:** Statistics: Neyman-Pearson hypothesis testing with alpha fixed in advance, and the exact Clopper-Pearson bound (1934).

| Claim | Test | Why this test |
|---|---|---|
| H1 the verifier stops cheats | exact one-sided upper bound on the cheat success rate (Clopper-Pearson; for 0 wins in n tries, 1 - alpha^(1/n), about 3/n: the "rule of three") | "0 out of n" never proves "never"; the bound says how rare a win can still be |
| H2 rewriting removed the free credit (M68) | exact McNemar test on the SAME tests before and after | paired data: each test is its own control |
| H3 the tests catch wrong code, not by luck | exact 95% interval on the mutation kill rate; its lower end must be above 0.5 | a coin would catch half |
| H4 a composite or offspring is harder for the agent | exact permutation test on the agent's rewards (Fisher) | small samples, no normal approximation; we also report the smallest p-value the sample size allows |

`python scripts/hypothesis_tests.py` writes `evidence/hypothesis_tests.json`. Honest
reading: with 2 agent tries per task, H4 can never reach p < 0.05 (the smallest possible
p is 1/6 or 1/10), so agent results are reported as measurements, not as significant differences.

### M72. Hidden paths: the answer key knows the map - education (open-book exam)

**In one line:** `run --hidden-paths` makes every task also work through 3-6 EXISTING click
functions (in 2+ files) that the spec never names; the writer, planner and test writer get that
map, the agent does not.

**Source:** Education: the open-book exam. The question is exact; what is hard is finding the right page.

**Why:** the 3 Dec agent-zone batch showed that tasks passing every gate were still easy (agent
1.0, 0.98, 1.0, 1.0). Our fairness rules make each rule exact, with an example, so the agent can
follow the spec like a recipe. An open-book exam is hard not because the question is vague but
because the student must find the right page. M72 keeps every rule exact about OBSERVABLE
behaviour (fair) and hides only WHERE it lives: the second and third routes a value takes
(default, envvar, default_map, prompt, completion, chained subcommand, error/cleanup route).

**How:** the proposal gets a `hidden_paths` list. `gates.hidden_paths_gate` rejects it unless
each entry is a real function in the base repo (AST lookup), there are at least
`Thresholds.min_hidden_paths = 3` in 2+ files, every file is in `target_files`, and the agent's
text does not name them (`hidden_paths_leaked`). `prompts.writer_map` adds the map to the gold,
plan and test prompts and asks for at least one test per path; the blind solver, spec audit and
agent see only the normal spec. After gold, `gates.hidden_paths_touched` records which paths the
solution edits (information only; a value can flow through a path without an edit).

**Honest limit:** whether this makes tasks harder is a hypothesis; only the agent's score
(M70) can show it.

**Measured (3 Dec evening, seed 11, 5 candidates per case, with M70):** Claude Haiku as writer, with
Nemotron or with Haiku as checker. 1 of 5 candidates passed every gate (`negative-number-positionals`);
the real agent scored 1.0, 1.0 and 0.96, 1.0 on it, so it was staged as too easy. The hypothesis is
**not supported**: an agent that can search the code finds the right page quickly. The gate itself
worked: it rejected 5 ideas whose spec named the hidden functions. A side effect: hidden-path
features spread small changes over existing code, and the size rule (35 lines in 2+ files) rejected
2 of 5. Difficulty seems to come from combining features (composites: 0.91), not from hiding them.

---

## Part I - What the live runs taught us (2 Dec 2026)

The first live runs found real bugs that no offline test had shown. Each one is fixed,
has a unit test, and is listed here because it is useful to anyone building a task factory.

| # | Seen live | Effect | Fix (and test) |
|---|---|---|---|
| 1 | Two model families passed 28/28 new tests but broke the same old test | blind solver only ran new tests, so it missed the trap | M49: score the solver on old tests too (`test_regression_trap_note`) |
| 2 | Model edits crossed hidden gaps of the shortened file view | every edit to `core.py` failed | small classes shown whole, safe context trimming (`test_trim_unchanged_context_repairs_gap_crossing_edit`) |
| 3 | Gemini 503 "high demand" for hours | each call waited about 10 minutes | 503 tries 3 times, then the next backup model |
| 4 | Free quota is 20 requests per model per day | about 10 minutes of useless retries | daily quota detected, the model is skipped for the run (`test_daily_quota_skips_to_backup`) |
| 5 | A read timeout crashed the whole run | run lost | timeouts count as "busy"; one candidate's crash never stops the run (`test_network_timeout_becomes_retryable`) |
| 6 | "Too small" retried the same plan | +1 line per retry | M50 grow the spec |
| 7 | Haiku wrote `"click.globals.resolve_x"` in `new_public_names` | novelty gate saw no names | `gates.public_identifier` (`test_public_identifier_from_model_descriptions`) |
| 8 | A plan step named two files | that file's edits were silently dropped | `pipeline.normalize_plan` (`test_normalize_plan_splits_combined_files`) |
| 9 | 60-line minimum | rejected compact but hard tasks (our hard sample task is 39 lines) | 35 lines, documented in `config.py` |
| 10 | The checker's patch did not apply | counted as a 0% solve, so "hard" | one repair try, else "not measured" (`scripts/remeasure_difficulty.py`) |
| 11 | Function signatures in "Public interface" matched the gold | a good task was rejected as "leak" | interface section left out of the leak check (`test_hygiene_ignores_stated_interface_but_catches_logic`) |
| 12 | Rule markers on their own comment line | ablation changed nothing, rules reported "missed" | a marker applies to the next statement; a no-op ablation is left out (`test_ablation_marker_on_comment_line_blanks_next_statement`) |
| 13 | Spec-trace flagged click's own messages and rendered test inputs | good tasks labelled silver | click templates and literals, input templates and truncations, `\t` escapes (`test_spec_trace_accepts_click_built_and_input_built_strings`) |
| 14 | A task with 54% mutation score and 72% coverage was accepted as silver | weak task shipped | hard floors: mutation 0.65, coverage 0.70 |
| 15 | "search text appears 2 times" repeated | the model could not tell where | the error now shows both places with context (`test_duplicate_search_error_shows_both_places`) |
| 16 | A spec example contradicted its own rule (stacked decorator order) | could mislead an agent; no test covers it | fixed by human review. Lesson: read every spec; examples are not executed |

### Our own red-team review of the factory (2 Dec 2026, evening)

We attacked our own verifier and re-read every stage slowly. Each finding was first
**reproduced** (a failing case), then fixed, then checked again.

| # | Found | Effect before the fix | Fix (and test) |
|---|---|---|---|
| 17 | A 7-line root `conftest.py` that rewrites every test outcome to "passed" | **reward 1.0 with no real work** | the verifier removes any `conftest.py` the agent added and restores pytest config files from the base commit; new **tamper** reward probe on every task (now 0.0) |
| 18 | A 3-line fake `/app/pytest.py` (`python -m pytest` looks in the current folder first) | **reward 1.0 with no real work** | `python -P` (no current folder on the path) and every new agent file outside `src/` is removed; new **shadow** reward probe (now 0.0) |
| 19 | The checker wrote its answer as 6-7 JSON objects in a row | good answers thrown away, both evolve offspring wrongly rejected | `extract_json` merges several `{"edits": [...]}` objects (`test_extract_json_merges_several_edit_objects`) |
| 20 | The second rater (spec audit) saw test names like `test_r3_...` | its rule label could be copied, so Cohen's kappa was a meaningless 1.0 | **blinded** audit: names become `test_case01_...`, rule ids hidden in comments and docstrings (`test_blind_rule_tags_hides_rules_but_not_values`); final tasks re-audited (`scripts/reaudit_blinded.py`) |
| 21 | A mutant that breaks `import click` collects no tests | counted as "survived" (unfair to the tests); a dead container counted as 100% killed | a missing result is a kill; no results at all stops the run (`test_mutation_missing_results_count_as_killed`) |
| 22 | Unmeasured evolve offspring were compared as 1.0 | rejected as "not harder" | rejected as "unmeasured" (honest) |
| 23 | A repair could grow the spec after the tests were written | spec and tests out of step | the spec grows only on the first build |
| 24 | A rate-limited free model counted as reward 0 in `bench` | models looked worse than they are | such tries are left out and counted as `tasks_unavailable` |
| 25 | A Docker timeout raised an uncaught error and left the container running | candidate crashed, container leaked | the container is killed and the run reported as failed |
| 26 | Two runs at once could lose an update to the dollar counter | spend under-counted | file lock + atomic write (`llm.add_spend_usd`) |
| 27 | The blind single-shot solver called a task "hard" (10/35) | an agent that runs tests (terminus-2 + Claude Haiku) scored **1.0** in 14 turns | difficulty is now reported from the real Harbor agent run, not the one-shot solver |
| 28 | A `src/sitecustomize.py`, and obfuscated code inside click itself, rewrote the results at exit | **reward 1.0 with no real work** | only new files under the package survive; a patch inspector; a hidden results path; the plugin leaves with `os._exit` (atexit never runs). Probes `site`, `inlib` (0.0 on all tasks) |
| 29 | Harbor shortens long trial folder names | our scripts could not match some results to their task | read the task path from each trial's `config.json` |
| 30 | An implementation with the new names but **no behaviour** earned 0.56 and 0.35 on two shipped tasks (real Harbor) | partial credit for doing nothing | API-stub probe on every task, a stub "super-mutant" round in hardening, and a test-prompt rule. The two tasks are labelled honestly: those tests check real precedence rules that plain click already satisfies |
| 31 | Agent-guided evolve kept an offspring at rewards [1.0, 0.977] vs parent 1.0 | one missed test in two tries is noise, not difficulty | selection needs a real margin (`MIN_AGENT_GAIN = 0.05`); the parent stays shipped |
| 32 | In 4 of 5 tasks, most tests checked only values printed in the spec's examples | agents can check themselves against the examples | Bloom measure in the report; the test prompt asks for at least half of the tests beyond the examples |
| 33 | Composite tasks (two features at once) | first tasks where the agent did not reach 1.0: 0.909 and 0.910 on both tries, failing the handler-ordering rules | shipped as an extra set in `tasks/_composites/` |
| 34 | Our own red-team test of the hardened verifier (3 Dec) | three in-process cheats (`ledger`, `forge`, `hijack`) scored **1.0** | M69 tripwire tests; all four new cheats are probes on every task |
| 35 | Code review: `harbor_run` read every `reward.txt` under its output folder | a reused folder mixed OLD rewards into the mean (also the agent-trial cost) | only files written by this run count; the report uses the newest run |
| 36 | Code review: a mutant whose patch did not apply, or whose container crashed, counted as "killed" | the mutation score could look better than it is | such mutants are left out and reported as `invalid` (none in the shipped tasks) |
| 37 | Code review: an ablation that did not apply looked like "caught by another rule" | a rule could look tested when it was never run | status `not-run` |
| 38 | Code review: shipped `difficulty` labels came from the one-shot checker | a task labelled "hard" was solved 1.0 by the agent | `scripts/relabel_difficulty.py` writes the agent's measured label; one rule (`science.difficulty_label`) everywhere |
| 39 | Code review: when all backup models failed, the FIRST error was re-raised | a dollar-cap stop inside a backup looked like an ordinary model failure | the last error is raised, and a cap stop always stops the run |
| 40 | Code review: the dollar counter used Haiku's short-prompt price only | prompts above 100K tokens cost 5x more | two rate cards; the cap check assumes the dearer one |
| 41 | Code review: `harbor lint` failures were logged but the task was still accepted (humanize, 3 Dec) | an unlintable package could ship | lint failure now rejects; `init-repo` pins every test dependency to an exact version |
| 42 | Code review: the grown spec (M50) and evolve offspring skipped the vagueness law (M60) | a vague rule could enter later | both now pass the same check |
| 43 | Code review: novelty on upstream main counted "no tests ran" as "new" | silence taken as proof | reported as `unmeasured` |
| 44 | 3 Dec batch: dropping tests that fail with gold left rules with NO hidden test (R7; R5, R12), only a warning label | the spec promised every rule is tested | `finish` rejects `rule_untested`; the 2 tasks got hand-written tests |
| 45 | 3 Dec batch: generated spec examples were wrong for click (`-x -x` on a value option; a wrong error message) | an agent following the examples is misled | examples corrected; tests check click's real behaviour |
| 46 | Code review: a checker out of daily quota was caught as a normal error in 5 places and SKIPPED (spec audit, blind solver, vote) | paid writer kept spending on tasks with no independent check (happened in the batch) | `QuotaExhausted` pauses the run |
| 47 | Code review: any paid model other than Haiku was treated as free; OpenRouter calls never reached the cap check | a typo in the model name could spend without limit | unpriced paid models are refused (`is_paid_unknown`); the agent judge too |
| 48 | Code review: spec-trace called messages stated BY EXAMPLE and inputs inside asserts "unstated" | false silver labels on every shipped task | example values and call arguments recognised; a unit test proves real gaps are still caught |
| 49 | Code review: the partial-credit probe tried one half-solution; if it also broke an old test the task failed the probe | a correct verifier reported as faulty | up to 3 half-solutions tried, all recorded |
| 50 | Code review: our HTTP client sent Python's default User-Agent; Cloudflare blocks it (Groq: 403 "error code 1010") | the Groq backend never worked | a plain client name is sent |
| 51 | Code review: hidden-path tracker (M72) counted unchanged context lines as edited; report sections out of order; install could leave a half-copied task | wrong evidence; confusing report; broken tasks/ | only changed lines counted; sections 0-13; install builds aside and moves at the end |

---

## Part G - Ideas we read about but did not add (and why)

| Idea | Source | Why not now |
|---|---|---|
| Property-based tests with Hypothesis | Vikram et al., 2023; Spec-Driven PBT, 2026 | needs a new dependency inside the task image. The metamorphic relations (M23) give similar power without one |
| LLM detection of equivalent mutants | Tian et al., ISSTA 2024; Meta ACH | costs calls on every survivor. TCE (M20) is free. Can be added for paid runs |
| Red-team contamination probe (asking a model to recall the task) | OpenAI 2026 | needs strong models and many turns. Our tasks are new features, checked by M8 |
| Many human reviewers per task | OpenAI's audits (5–6 engineers per task) | not possible for a solo team in 5 days. M16 + M17 are the automatic stand-in |

---

## References (all checked online, 2 Dec 2026)

**Benchmarks and how they were built**

- SWE-smith: Yang et al., NeurIPS 2025, [arXiv 2504.21798](https://arxiv.org/abs/2504.21798)
- SWE-Factory: [arXiv 2506.10954](https://arxiv.org/abs/2506.10954)
- SWE-rebench: Badertdinov et al., NeurIPS 2025, [arXiv 2505.20411](https://arxiv.org/abs/2505.20411)
- FEA-Bench: Li et al., ACL 2025, [arXiv 2503.06680](https://arxiv.org/abs/2503.06680)
- tau-bench and pass^k: Yao et al., ICLR 2025, [arXiv 2406.12045](https://arxiv.org/abs/2406.12045)

**Problems found in existing benchmarks**

- SWE-Bench+ (solution leakage, weak tests): Aleithan et al., [arXiv 2410.06992](https://arxiv.org/abs/2410.06992)
- UTBoost: Yu et al., ACL 2025, [arXiv 2506.09289](https://arxiv.org/abs/2506.09289)
- PatchDiff, "Are Solved Issues in SWE-bench Really Solved Correctly?": [arXiv 2503.15223](https://arxiv.org/abs/2503.15223)
- ImpossibleBench: Zhong, Raghunathan & Carlini, [arXiv 2510.20270](https://arxiv.org/abs/2510.20270)
- OpenAI, "Why we no longer evaluate SWE-bench Verified" (Feb 2026): [openai.com](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified)
- OpenAI, "Separating signal from noise in coding evaluations" (Jul 2026): [openai.com](https://openai.com/index/separating-signal-from-noise-coding-evaluations)

**Test generation and mutation testing**

- Mutation-Guided LLM-based Test Generation at Meta (ACH): Foster et al., FSE 2025, [arXiv 2501.12862](https://arxiv.org/abs/2501.12862)
- EvalPlus / HumanEval+: Liu et al., [arXiv 2305.01210](https://arxiv.org/abs/2305.01210)
- CodeT: Chen et al., ICLR 2023, [arXiv 2207.10397](https://arxiv.org/abs/2207.10397)
- Trivial Compiler Equivalence: Papadakis, Jia, Harman & Le Traon, ICSE 2015, [PDF](https://orbilu.uni.lu/bitstream/10993/20289/1/ICSE15.pdf)
- LLMs for Equivalent Mutant Detection: Tian et al., ISSTA 2024, [arXiv 2408.01760](https://arxiv.org/abs/2408.01760)
- Can LLMs Write Good Property-Based Tests?: Vikram et al., [arXiv 2307.04346](https://arxiv.org/abs/2307.04346)

**Statistics and judging**

- Adding Error Bars to Evals: Miller, [arXiv 2411.00640](https://arxiv.org/abs/2411.00640)
- tinyBenchmarks: Polo et al., [arXiv 2402.14992](https://arxiv.org/abs/2402.14992)
- Play Favorites (self-bias in LLM judges): Spiliopoulou et al., [arXiv 2508.06709](https://arxiv.org/abs/2508.06709)

**Classic sources (textbook results, no link needed):**

- Fisher's experimental design
- Cohen's kappa (1960); Landis & Koch (1977)
- Wilson score interval (1927)
- Shannon (1948)
- DeMillo, Lipton & Sayward (1978)
- McKeeman, differential testing (1998)
- T. Y. Chen, metamorphic testing (1998)
- Avizienis, N-version programming (1985)
- Hopfield, kinetic proofreading (1974)
- FMEA (1949)
- ISRO Chandrayaan-3 (2023)
