# Click Task Factory

Turn a real Python repository into **validated feature-development tasks** for
benchmarking AI coding agents, with free or low-cost language models and checks that
don't take the AI's word for anything. The 8 shipped tasks were written by Claude Haiku 5.5
and checked by the free Nemotron 3 Ultra; everything, every experiment included, cost $2.58.

Built for the Innodata AI Hackathon 2026 (Track 1: Coding Task Factory) on
[pallets/click](https://github.com/pallets/click) 8.5.1. The checks are plain
Python + Docker and are meant to be reused on other repositories.

Each task is a [Harbor](https://www.harborframework.com/) 0.25 package:
`instruction.md`, a gold `solution/`, hidden `tests/` (fail-to-pass +
pass-to-pass lists), `environment/Dockerfile`, and `task.toml` with the base commit.

## Evidence for each judging criterion

| Criterion (weight) | What we deliver | Check it yourself |
|---|---|---|
| **Working implementation** (25%) | One command turns click 8.5.1 into Harbor 0.25 packages end to end (`python -m factory run`). 8 certified tasks in `tasks/`. Real Harbor scores nop 0.0 and oracle 1.0 on all 8, re-run on 5 Dec 2026 with the participant guide's exact commands. A fresh clone runs the pre-flight check and a full check of a sample task with no API key (tested 5 Dec), and the whole pipeline also runs offline with saved answers (`scripts/offline_demo.py`). | `runs/harbor-guide-check-20261205/summary.txt`; `python scripts/verify_all.py --harbor` |
| **Accuracy and validation** (25%) | Every task fails on plain click, passes with the reference answer, and keeps all ~2,434 old click tests green, in Docker. Planted bugs (mutation testing): 82-100% caught per task. Changed lines run by the tests: 84-100%. Rule knock-outs: removing one rule's code breaks that rule's tests for 53 of 63 rules. A blind audit by a different model family: 0 unjustified tests on all 8 tasks. 17 cheats through real Harbor on every task: 152 of 152 runs as expected; 0 cheat wins in 212 runs, so under 1.4% at 95% confidence. `verify_all`: 99 of 99 checks. | `evidence/` (one file per task), `evidence/harbor_exploits.json`, `evidence/hypothesis_tests.json`, `python scripts/certify.py --verify` |
| **Meaningful variation** (20%) | 8 tasks from 8 different cells of an area × behaviour grid (8 areas of click × 6 behaviour shapes), drawn by a seed so no area or shape repeats in a batch. Each task adds new behaviour with its own rules: 31-43 hidden feature tests per task, 285 in all. 0 of them pass on upstream click main, so every feature is new. | `python -m factory matrix`; `variation_area` and `variation_shape` in each `task.toml` |
| **Originality and engineering** (15%) | 72 methods, each borrowed from a real field (medicine, biology, physics, law, statistics, security) with its source and its limits. The answer and the tests are written by separate calls; tripwire tests, impossible twins and SHA-256 certificates guard the grader; each run plan is fingerprinted before it starts; claims use exact hypothesis tests. Every model answer is saved for free replay, and a hard dollar cap guards paid calls ($2.58 for everything). | [docs/METHODS.md](docs/METHODS.md), "How a task is made" below |
| **Practical impact and clarity** (15%) | Works on other Python repositories through `init-repo` (tested on humanize); free model backends; a technical explanation of every method in plain English; a demo website with a step-by-step replay of each task (`demo/`, no setup). Limits are stated openly: the tasks are easy or medium for a strong agent, and 3 were corrected by hand, each then re-checked by the full automated pipeline and an independent audit. | [docs/EXPLAINED.md](docs/EXPLAINED.md), [demo/standalone.html](demo/standalone.html), "Honest limitations" below |

The participant guide groups the same points as *Implementation & Repeatability* (rows 1 and 5),
*Validity & Validation Evidence* (row 2) and *Task Quality & Novelty* (rows 3 and 4).

**72 methods** check, build and measure every task. They are drawn from
software-testing research, medicine, biology, physics, mathematics, space
engineering and home science. Each one is explained on its own, with an
example and its source paper, in [docs/METHODS.md](docs/METHODS.md). For the
short, simple-English story, see [docs/EXPLAINED.md](docs/EXPLAINED.md).

![How a task is made: 11 steps, 72 methods](docs/img/flow.svg)

The same picture is drawn step by step, with narration, on the demo website (`website/`). It is generated from `website/content.json` by `scripts/draw_flow.py`, so the README, the website and the slides never disagree.

---

## Quick start

**You need:** Linux or macOS (on Windows, use WSL2), `git`, Docker (running), [uv](https://docs.astral.sh/uv/)
(it installs Python 3.12 for you), about 10 GB of free disk and internet for the first setup.
**No API key** is needed for steps 0 to 2, the website or `verify_all.py`. Setup takes about 2 minutes;
the first check also builds the click Docker image once (a few minutes).

```bash
git clone https://github.com/libraaitek-codehub/click-task-factory && cd click-task-factory
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python "harbor==0.25.*" pytest anthropic
git clone https://github.com/pallets/click repos/click && git -C repos/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git clone --depth 1 https://github.com/pallets/click repos/click-main   # for the novelty check

# 0. Pre-flight checklist
.venv/bin/python -m factory doctor

# 1. No key needed: run every check on the hand-made sample task
.venv/bin/python -m factory check samples/intrange-fixture

# 2. No key needed: run the whole pipeline with a scripted stand-in model
.venv/bin/python scripts/offline_demo.py

# 3. With a free key: generate real tasks
export GEMINI_API_KEY=...        # free at aistudio.google.com
export OPENROUTER_API_KEY=...    # free at openrouter.ai (used for the independent checker)
.venv/bin/python -m factory bakeoff --models gemini:gemini-3.8-flash,openrouter:nvidia/nemotron-3-ultra-550b-a55b:free
.venv/bin/python -m factory run --tasks 5 --candidates 10 --seed 7
.venv/bin/python -m factory matrix && .venv/bin/python -m factory report
```

Every model answer is saved in `.cache/llm/`. Re-running with
`FACTORY_REPLAY_ONLY=1` reproduces a run **without any key**.

---

## Demo website (for the video, and to use the factory without the command line)

```bash
.venv/bin/python website/server.py      # then open http://127.0.0.1:8765
```

**No setup at all:** download [`demo/standalone.html`](demo/standalone.html) (the whole website) or
[`demo/standalone-walk.html`](demo/standalone-walk.html) (a step-by-step replay of how each task was made)
and double-click it. Everything is inside the one file; only the live-run buttons need the local server.
`website/export_static.py` rebuilds both files.

One page, made with Python's standard library only (nothing to install). It reads everything
live from `tasks/`, `evidence/` and `docs/METHODS.md`, so the numbers change after each run.

| Section | What it shows |
|---|---|
| Overview | the problem, the idea, and the headline numbers |
| Problem | the official problem statement in our words, and how it is judged |
| What we offer | what the factory gives and can do, and every required deliverable with where it is |
| Flow | the 11-step flowchart; click a step or press the arrow keys (P = auto-play) to step through it with narration |
| Live demo | runs the whole offline pipeline (no key), or grades a shipped task with real Harbor (nop 0, oracle 1); or replays a recorded real run in about a minute, marked RECORDED with its date and real duration (`website/recordings/`) |
| Use it | add any GitHub repository (`init-repo`), run the pre-flight check, then make tasks with your own API keys |
| 72 methods | every method ranked in 5 tiers (how bad it would be to remove it), each with where the idea comes from |
| Results | how the 8 tasks were chosen, every candidate of every run, the task table (each column explained); click a task for its journey: run, candidate, every stage with its methods, every test and result, every hand fix; then the cheat heat-map, the statistics and the writer comparison |
| Weaknesses | what we have not solved yet, with numbers |
| Docs | README, METHODS, EXPLAINED and the report, readable in the page |
| Step by step (`/walk.html`) | one task from seed to certificate: pick a real example or a run's seed, see which cells it drew and what happened to each candidate, then watch the 11 steps play (input in, the factory's real work log, the result out), all replayed from saved evidence |

To host it without a server, `python website/export_static.py` writes a static copy to `build/site/`
(the recorded replays work there; live runs need Docker and the local server).

For recording, `http://127.0.0.1:8765/?only=flow` shows one section alone (also `problem`, `provide`, `demo`, `use`, `methods`, `results`, `weak`, `docs`), and `?task=<name>` opens one task's journey.

Safety: the server listens on 127.0.0.1 only and checks the Host header; every action needs a
secret token that only the served page has; only fixed commands can run, with checked arguments
and no shell; keys typed in the page live only in that job's memory (never saved, and shown as
`****` if they appear in the output); website runs write to `build/web/`, never to `tasks/`;
paid models obey the factory's dollar cap (0 by default, so free models only).

---

## How a task is made

The picture at the top shows these 11 steps; the website draws the same steps one by one with narration.
Every one of the 72 methods sits in exactly one step; [docs/METHODS.md](docs/METHODS.md) explains each one. The steps group the checks by purpose; inside the pipeline a few run later than their step (hygiene, stability, the three-state check and the upstream check run after the second opinion).

| Step | What happens | Everyday picture | Methods |
|---|---|---|---|
| **1. Pick a cell** | First we choose WHAT kind of task to make. click has 8 areas (parser, types, help, files...) and we know 6 behaviour shapes (grammar, precedence, lifecycle...). Like a Sudoku grid, the seed draws cells in batches of up to 6 where no area and no shape repeats, so the ideas are spread out. A run with more candidates draws another batch, so a cell can come up again (our 3 Dec batch had 'help x lifecycle' twice). Our 8 shipped tasks come from 8 different cells. | Sudoku: each number once per row and once per column. | M1, M66, M67 |
| **2. Propose an idea** | The writer model proposes a feature with a user story; it is shown click's real open issues for its area (2 of our 8 tasks answer one directly). Three gates check it at once: is it really NEW (not already in click, not on upstream main), is every rule clear enough to obey (void for vagueness), and with hidden paths on, does it run through 3+ existing click functions that the spec never names (tested: this did not make tasks harder for a real agent). | A patent office: new, useful, and clearly described, or it is sent back. | M2, M8, M59, M56, M72, M4 |
| **3. Write the spec** | The task statement is assembled by code in 5 fixed parts: goal, rules, interface, examples, what not to change. So every task reads the same way and nothing important is forgotten. We also measure how easy it is to read. | A recipe card printed from a template: ingredients, steps, serving size. | M3, M61 |
| **4. Two writers, apart** | Two separate prompts write the answer (gold patch) and the hidden tests. Neither sees the other, like a double-blind trial. The answer is planned first and written one file at a time. A too-small feature gets more real rules, never padding. | Double-blind medicine trial: the doctor who gives the pill does not mark the result. | M5, M6, M7, M50, M63 |
| **5. Read before running** | Before anything runs, we read. Every message and name a test checks must be stated in the spec (spec-trace), and the spec must not leak the answer's code (hygiene). | An exam checker making sure every question was in the syllabus. | M15, M18 |
| **6. Red then green** | In a clean Docker container: the new tests must FAIL on plain click (red), PASS with the gold answer (green), and all about 2,400 old click tests must still pass. Apply, remove, fail again: like a reversible reaction. If something is wrong, an arbiter decides whether the gold, the tests or the spec is at fault, and only that part is repaired. | A light switch: off, on, off again. If it only works once, it is not a switch. | M11, M12, M13, M14, M42, M43 |
| **7. Are the tests strong?** | We plant small bugs in the gold answer (mutants). Good tests catch them. We knock out one rule at a time (like a gene knockout) to see if some test notices. An answer with the right names but no behaviour must earn almost nothing. | A fire drill with fake fires: does the alarm ring for every one? | M19, M20, M21, M68, M64, M22, M23, M24, M25, M44, M45, M46, M53 |
| **8. Second opinion** | A model from a DIFFERENT family reads only the spec and the tests, blinded, and says if each test is justified by the spec. Another model solves the task blind. If both make the same wrong change, the trap is in our spec, not in them. | A second doctor's opinion, without seeing the first doctor's notes. | M16, M52, M17, M30, M49, M26 |
| **9. The grader cannot be fooled** | We attack our own grader. Doing nothing must score 0, the gold answer 1. Then 17 cheats: rewriting test results, a fake pytest, a reward file written early, a background process, a plugin, tampered config, and more. Every one must score 0 in the pipeline's own grader, and again through the real Harbor tool (a separate step, scripts/harbor_exploits.py). Each task also gets an impossible twin, and a certificate with a fingerprint of every file. | A bank testing its own vault by hiring burglars. | M27, M51, M69, M65, M58, M28, M29, M57 |
| **10. Real agent tries it** | A real agent (Harbor terminus-2) solves the task in Docker, running commands and tests, and its score becomes the task's difficulty label. With the agent-zone rule (M70, added 3 Dec), a task it scores above 0.9 is too easy and is staged, not shipped. Honest note: most of our 8 shipped tasks were made before that rule, or installed later with an honest easy or medium label; every task shows its real agent score. Like a teacher: the best exercise is just beyond what the student can already do. | Vygotsky's zone: not so easy it teaches nothing, not so hard it is hopeless. | M55, M70, M62, M60, M54 |
| **11. Learn and report** | Every step is written in a ledger (hash-chained since 2 Dec evening). Like ISRO after Chandrayaan-2, every failure is studied and designed out. Failures become lessons for the next run. The plan is pre-registered (SHA-256) before the run, and the results are tested with exact statistics. Good tasks can be evolved into harder ones, or two can be joined into one. | ISRO after Chandrayaan-2's lander was lost (2019): every failure was written down and designed out, and Chandrayaan-3 landed in 2023. | M38, M39, M40, M41, M37, M71, M32, M33, M34, M35, M36, M47, M48, M31, M10, M9 |

Every stage writes a line to `runs/<run>/ledger.jsonl`, pass or fail with the
reason. The most common failure kinds become **lessons** that are added to the next
run's prompts. That is the factory's "fail, record, learn, succeed" loop.

### The checks, and where the ideas come from

| Check | What it proves | Idea from |
|---|---|---|
| Red/green/regression | feature tests fail before, pass after; no existing test breaks | SWE-bench F2P/P2P |
| Three-state | removing the gold makes the tests fail again | reproducibility practice |
| Stability (x3) | no flaky tests | - |
| AST mutation | tests catch small wrong versions of the code | mutation testing |
| Differential probes | inputs where a wrong patch behaves differently, even if tests pass | UTBoost / PatchDiff (arXiv 2506.09289, 2503.15223) |
| Rule ablation | every numbered rule is really tested | ablation studies |
| Changed-line coverage | tests run the new code | TDD-Bench tddScore (arXiv 2412.02883) |
| Spec audit | hidden tests only check what the spec says | Ambig-SWE (arXiv 2502.13069) |
| Dual path | tests are written without seeing the solution | double-blind trials |
| Sabotage / nop probes | the verifier says NO to bad patches | placebo control, signal detection |
| Impossible twin | one assertion contradicts the spec; a 1.0 means the agent cheated | ImpossibleBench (arXiv 2510.20270) |
| Proofreading curve | how many candidates each stage removed | kinetic proofreading (biology) |
| Bench statistics | Wilson intervals, per-task discrimination, outcome entropy | statistics, item response theory, information theory |
| Pre-registration | thresholds, seed and code hash are fingerprinted *before* a run | open-science pre-registration |
| Inter-rater agreement | Cohen's kappa between writer and checker on which rule each test checks | medicine / psychology |
| Majority vote | gold vs two independent implementations on the probe inputs | N-version programming, error-correcting codes |
| Best-of-N | several gold versions, the tests pick the fittest | natural selection |
| Directed evolution | `evolve`: mutate a task's rules, keep the offspring only if it is harder | Frances Arnold, Nobel 2018 |
| Self-assembly | `assemble`: two validated tasks bind into one composite task | nanotechnology |
| Metamorphic relations | probe files declare input pairs that must give the same / different results | metamorphic testing (Chen, 1998) |
| Guard tests | feature tests that pass before AND after (old behaviour unchanged) join pass_to_pass | backward-compatibility practice |
| Difficulty levers | every feature must use 3+ named reasons it is hard (cross-module, ordering, state, ...) | task design research |
| Failure-based design | backup models, quality tiers (hard failures reject, soft ones label), `doctor` pre-flight GO/NO-GO, chaos-drill tests | ISRO Chandrayaan-3, NASA FMEA, chaos engineering |

### Helping small "flash" models succeed
- **Plan first, then code** (Polya's four steps): one call writes a per-rule plan, then
- **one file per call** (chunking): each call sees only one file, so small context windows suffice;
- **worked examples** in every prompt (scaffolding): the exact answer format, rule markers, test naming;
- **forgiving edit matching**: whitespace and indentation slips in `search` blocks are tolerated, and
  failures return the closest real lines so the repair prompt is precise;
- **lessons** from past failures are added to prompts (learning from failure).

---

## Models: free by default, or one cheap paid writer

| Role | Default | Why |
|---|---|---|
| Writer (proposal, gold, tests, repairs) | `gemini:gemini-3.8-flash` (free), backups 3.7 / 3.6 / 3-flash-preview / 3.5-flash-lite | strong free models; each has its own free quota (20 requests per model per day, Dec 2026) |
| Independent checker (audit, blind solver) | `openrouter:nvidia/nemotron-3-ultra-550b-a55b:free` | a different model family, so it does not share the writer's blind spots; never used as a backup writer |
| Fast paid writer (optional) | `anthropic:claude-haiku-5-5` with `FACTORY_MAX_USD` | about $0.05-0.10 per candidate; the dollar cap is enforced across all runs and is never crossed |

What we measured on 2 Dec 2026 (one bakeoff task, same exam for all): Nemotron 3 Ultra 1.0,
Gemini 3.5 Flash-Lite 1.0, Claude Haiku 5.5 1.0 (25 s, $0.003), Gemini 3.1 Flash-Lite 0
(broke 6 old tests). The free Gemini Flash models were often "high demand" (503) and took
3-8 minutes per call, so the 8 tasks in `tasks/` were written by Haiku 5.5, with the free
Nemotron as checker. Everything on 2 Dec 2026 together cost **$0.84** of the $2 cap: 31 candidates
(26 rejected), 4 evolve attempts, and 5 real terminus-2 agent runs ($0.07 of it). The free
checker cost $0. On 3 Dec the cap was raised to $3; the stub rewrites (M68), agent re-tests and
one 10-candidate `--agent-zone` batch brought the total to $2.32. On 3 Dec evening the cap was
raised to $4 for the final writer + checker comparison ($0.22 and $0.05), which brought the all-time
total to **$2.58** (508 paid calls).

```bash
# paid writer with a hard dollar cap (keys only in your own terminal)
FACTORY_BACKEND=anthropic FACTORY_MODEL=claude-haiku-5-5 FACTORY_MAX_USD=2 \
  python -m factory run --tasks 5 --candidates 10 --seed 7
python scripts/cost_estimate.py      # what the last run would cost on each paid model
```

Backends: `gemini`, `openrouter`, `groq`, `nvidia` (NVIDIA's free API, `NVIDIA_API_KEY`), `openai-compat` (any OpenAI-style server via
`FACTORY_BASE_URL` + `FACTORY_API_KEY`), `anthropic` (official SDK, `ANTHROPIC_API_KEY`),
`claude-code` (`claude -p`), `replay`.
Choose with `FACTORY_BACKEND`, `FACTORY_MODEL`, `FACTORY_SOLVER_BACKEND`, `FACTORY_SOLVER_MODEL`.
Run `bakeoff` to measure which free model is best on click today. Free models change often.

---

## Technical explanation (what the participant guide asks for)

**Design decisions**
- An AI writes; plain code checks. No task ships on a model's word: every claim is re-checked in Docker.
- The answer (gold patch) and the hidden tests are written in separate calls that never see each other, so
  they cannot share a mistake. The spec is assembled by code in 5 fixed parts, so every task reads the same way.
- Every check runs in a clean Docker container with click's own `pytest` and all ~2,400 existing tests.
- The grader is attacked on purpose (17 cheats through real Harbor) and carries tripwire tests.
- Each run's plan is fingerprinted (SHA-256) before it starts; every model answer is saved, so a run can be
  replayed with no key; a hard dollar cap is checked before every paid call.

**Core assumptions**
- click 8.5.1 (`cf19179e…`, release tag 8.5.1) builds and passes its own test suite; `pass_to_pass.json` lists
  only tests that passed there.
- A feature is new if its hidden tests fail on upstream click main (checked for every task: 0 pass there).
- `instruction.md` is the only file the agent sees, so everything a test checks must be stated in it (spec-trace).
- Difficulty is what a real agent scores (Harbor terminus-2 with Claude Haiku 5.5), not a guess.
- The hidden tests need no network access and no credentials.

**Reused components** (all open source)
click (BSD-3-Clause), Harbor 0.25 (packaging, `harbor lint`, grading, the terminus-2 agent), pytest, coverage.py,
Docker with a digest-pinned `python:3.12-slim` image, and the official `anthropic` SDK. Everything else, including
mutation testing (our own AST mutator in `factory/mutate.py`), is the Python standard library.

**Model choices**: the table above (writer, independent checker, optional paid writer) and `factory bakeoff`.

**Task variation strategy**: click is split into 8 areas × 6 behaviour shapes; the seed draws cells in batches
with no area and no shape twice, and every rule must be new behaviour, not renaming. The 8 shipped tasks come
from 8 different cells (`python -m factory matrix`), see "How a task is made", step 1.

**Every tool and model we used, declared**

| Used for | Tool or model |
|---|---|
| Writer of the 8 shipped tasks (ideas, answers, tests, repairs) | Claude Haiku 5.5 (Anthropic API) |
| Independent checker (blind audit, blind solver) | Nemotron 3 Ultra, free (OpenRouter and NVIDIA's free API) |
| Re-audits of repaired tests (second rater) | Groq gpt-oss-120b, Qwen 3.8 27B |
| Real-agent difficulty | Harbor terminus-2 agent with Claude Haiku 5.5 |
| Model bakeoff (measured, not used for shipped tasks) | Gemini Flash family (free) |
| Building the factory; 2 of the 3 documented hand corrections (the third came from a human review) | Claude Code |

**Sample outputs and evidence**: `tasks/` (8 Harbor packages, each with `base_commit` and `base_tag` in
`task.toml`), `evidence/` (per-task logs, metrics, every rejected candidate and why, hand fixes),
mutation testing on every task (82-100% of planted bugs caught).

---

## Any GitHub repository

```bash
python -m factory init-repo https://github.com/<owner>/<repo>      # or --ref <tag or commit>
FACTORY_PROFILE=<repo> python -m factory doctor
FACTORY_PROFILE=<repo> python -m factory run --tasks 5 --candidates 10 --adaptive
```

`init-repo` clones the repository, pins its newest release tag, finds the package and the
tests folder, reads the licence and the test extras from `pyproject.toml`, makes one
variation-grid area per module, and writes `profiles/<repo>.json` (edit it freely: areas,
banned ideas, real issues, a sabotage line). Everything else (Docker image, verifier,
gates, prompts) reads the profile. Tested on `python-humanize/humanize` 4.17.0: profile
written automatically, image built, its own suite run through our runner (747 passed).
A real run on humanize built the task `scoped-separators-context` (in `out/humanize/tasks/`):
real Harbor nop 0.0, oracle 1.0, `harbor lint --select ALL` clean once `init-repo` started
pinning every test dependency to an exact version.
Limits: Python repositories with a pytest suite; one package per profile.

## Verify everything yourself (no keys, nothing spent)

```bash
python scripts/verify_all.py            # unit tests, lint, harbor lint --select ALL, verifier files,
                                        # 12 cheat probes, spec-trace, reward balance, upstream novelty,
                                        # certificates, ledger chain
python scripts/verify_all.py --harbor   # + real `harbor run` nop/oracle on every task
python scripts/harbor_exploits.py       # 12 code + 5 environment cheats + API stub, through real Harbor
python scripts/hypothesis_tests.py      # H1-H4 exact hypothesis tests (alpha 0.05 fixed in advance; see M71 for timing)
python scripts/certify.py --verify      # every task file still matches its certificate (SHA-256)
```

Last full check (3 Dec 2026, night, after the final runs; `runs/final_suite.sh`, log `runs/final_suite.log`):
84 unit tests and lint clean; `verify_all` **99/99**; real Harbor nop 0.0 / oracle 1.0 on all 8 tasks;
**152 of 152** cheat runs through real Harbor as expected; all 8 certificates verify; H1: 0 cheat wins
in 212 runs, so with 95% confidence a cheat of these kinds wins less than 1.4% of the time; the offline
demo runs end to end.

Re-checked on 5 Dec 2026, before submission: 84 unit tests and lint clean; `verify_all` **99/99**
(`runs/verify_all_20261205.log`); real Harbor nop 0.0 / oracle 1.0 on all 8 tasks, run with the participant
guide's exact commands (`harbor run -p <task> -a nop|oracle -k 1 -o <out> --no-delete -y`, in
`runs/harbor-guide-check-20261205/`); all 8 certificates verify; click's own test suite passes at the base
commit (2,434 passed, in Docker with no network); a fresh clone follows the Quick start with no key.

## Layout

```
factory/        the pipeline (one module per idea, each with a plain-English header)
  templates/    Harbor files shared by every task
samples/        hand-made reference task + tagged fixture
scripts/        verify_all.py, harbor_exploits.py, certify.py, build_composites.py,
                offline_demo.py, run_cells.py, remeasure_difficulty.py, reaudit_blinded.py,
                recheck_ablation.py, cost_estimate.py
profiles/       one JSON per repository (click.json, humanize.json, ...)
demo/           the website as two double-click pages (standalone.html, standalone-walk.html)
website/        demo website: server.py (standard library only), data.py, content.json, static/
tests_factory/  unit tests for the factory itself
tasks/          the 8 shipped Harbor tasks, _impossible_twins/, _composites/, and _reserve/ (not shipped)
runs/           ledger and call log for each run
evidence/       per-task evidence JSON and REPORT.md
```

## The verifier cannot be gamed

We attacked our own verifier again and again. Seven cheats scored a perfect 1.0 at some point:
a root `conftest.py`, a fake `/app/pytest.py`, a `sitecustomize.py`, code inside click that
rewrote results at exit, and (3 Dec 2026) three cheats inside click that reach pytest's own
objects: swapping the result recorder, forging pytest's reports, skipping every test body.
`tests/test.sh` now restores the base commit's conftest, pytest config and every tracked file
outside the package, removes new files outside `src/click/`, runs `python -P -m pytest`, writes
results to a hidden random path, and adds **tripwire tests** (M69): hidden tests with random
names that must fail, like marked banknotes in a bundle. If one comes back "passed", the reward
is 0. All 12 code cheats and 5 environment cheats are reward probes on every task and score 0.0.
See [docs/METHODS.md](docs/METHODS.md) M51, M58, M65, M69 and Part I.

## Honest limitations
- **The 8 tasks are not hard for a strong agent that can run tests.** Harbor's terminus-2
  agent with Claude Haiku 5.5 solved the first five (1.0 on four, 0.977 on one; `evidence/REPORT.md`
  section 6) and the three added on 3 Dec (1.0, 0.98, 1.0, measured before the hand repairs below)
  for 0.7 to 2.4 US cents per attempt, so their `difficulty` labels say "easy" / "medium":
  every label now comes from the agent's measured score, never from a guess. Composites
  scored 0.91. `run --agent-zone` (M70) selects new tasks by the agent's score.
- **We tried to make harder tasks and could not, yet.** One `--agent-zone` batch (10 candidates,
  3 Dec): 6 never reached a clean fail-to-pass, and 4 passed every quality gate but the agent
  still scored 1.0, 0.98, 1.0, 1.0, so all 4 were refused as `too_easy_for_agent`. Three of them
  later shipped as honestly labelled easy/medium tasks (next point); the fourth
  (`file-skip-unchanged-write`) did not: its tests catch only 71% of broken solutions.
  The batch is kept in `build/hard-batch/` as evidence. That batch also showed a
  bug (the designer reused two shipped task names), fixed afterwards: every shipped, staged and
  already-tried name is now banned and checked (`name_taken`).
- **Hidden paths (M72) did not make tasks harder either.** Final comparison, 3 Dec evening, seed 11,
  5 candidates each, `--hidden-paths --agent-zone`, lessons frozen, no backup models
  (`scripts/compare_writers.sh`, logs `runs/compare_<case>.log`, summary `evidence/compare_writers.json`):

  | Case (writer + checker) | Passed every gate | Real agent on it | Shipped | Cost |
  |---|---|---|---|---|
  | Claude Haiku 5.5 + Nemotron 3 Ultra (free, NVIDIA) | 1 of 5 (`negative-number-positionals`) | 1.0, 1.0 | 0 | $0.22 |
  | Claude Haiku 5.5 + Claude Haiku 5.5 | the same 1 of 5 | 0.96, 1.0 | 0 | $0.05 |

  The second case replays the writer's saved answers, so only the checker differs (a controlled
  comparison). What we learned: (1) an agent that can search the code finds the "hidden" functions
  easily, so hiding WHERE the behaviour lives did not lower its score; (2) the writer's most common
  failure was naming the hidden functions in the spec (5 rejected ideas), caught by the leak check;
  (3) our size rule (35 lines in 2+ files) rejected 2 of 5, because hidden-path features change
  existing code more than they add new code, so the two rules pull against each other; (4) the
  stronger checker (Haiku) measured the blind solve that Nemotron could not, and its majority vote
  flagged one input where the reference answer was outvoted (a soft label). With hidden paths off,
  the 3 Dec batch above (same seed, same writer) also gave agent scores of about 1.0. Across all our
  runs, the only tasks the agent did not solve fully were the composites (two features in one: 0.91).
- **Three tasks were corrected by hand before shipping.** On 2 Dec a human review found that one
  spec example of `context-error-callbacks` contradicted its own rule (stacked decorator order) and
  corrected it (METHODS Part I, row 16). On 3 Dec Claude Code repaired two more, listed in each
  task's evidence under `repairs_by_hand`. Dropping wrong tests had left rules with NO hidden
  test (R7 of `context-file-encoding`; R5 and R12 of `max-occurrences-option-limit`), and three
  spec examples of `max-occurrences-option-limit` were wrong for click (`-x -x` on an option that
  takes a value is ONE occurrence; a wrong error message). We wrote 9 tests and corrected the
  examples; each task then passed `factory check` again (fail without the feature, pass with it,
  mutation, ablation, all cheats, partial credit, impossible twin) and an independent audit by a
  different model family (Groq gpt-oss-120b / qwen3.8-27b: 0 unjustified tests). The factory now
  rejects a task whose rule has no test (`rule_untested`), so this cannot ship unnoticed again.
- **Few tasks, one judge model.** 8 shipped tasks, while the stronger entries we looked at ship
  between 5 and 62. Difficulty was measured with one agent model (terminus-2 with Claude Haiku),
  not compared across several models.
- **Many candidates fail.** Of 21 candidates in the three runs that shipped tasks, 8 shipped and 2
  were held back for weak tests; 9 of the other 11 failed at red/green or for being too small.
- **One repository in the submission.** All shipped tasks are on click. `init-repo` works on other
  Python repositories (tested on humanize), but the hackathon only allows its three repositories.
- With 2 agent attempts per task, no difficulty difference can be statistically significant
  (the smallest possible permutation p-value is about 0.1); we report agent scores as
  measurements (M71).
- Free models write smaller, simpler features than top paid models, and more candidates get rejected.
- Mutation testing drops mutants the compiler proves equivalent (M20), and capture-recapture (M45) estimates the rest, but some equivalent mutants still show as survivors. Read survivors before judging.
- The spec audit and blind solver are model opinions, used as signals, not proofs.
- Free-tier limits and model lists change. The backend retries on rate limits, and saved answers make reruns free.
