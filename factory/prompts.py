"""Every prompt the factory sends, in one file, written in parts.

Free models do better with short, clearly separated parts, so each prompt is
built as PART 1, PART 2, ... with one job per part and an explicit output
format at the end.
"""

from __future__ import annotations

import json

SYSTEM_DESIGNER = (
    "You are a senior maintainer of the Python library click (pallets/click). "
    "You design realistic, well-specified new features and write precise requirements. "
    "Answer with exactly the format requested, nothing else."
)
SYSTEM_DEVELOPER = (
    "You are an expert Python developer working on the click library. You write correct, "
    "complete, backward-compatible code that follows the project's existing style. "
    "Answer with exactly the format requested, nothing else."
)
SYSTEM_TESTER = (
    "You are a meticulous test engineer. You write pytest tests that check exactly what a "
    "specification says - no more, no less. Answer with exactly the format requested."
)
SYSTEM_REVIEWER = (
    "You are an impartial reviewer. You compare code and tests against a written "
    "specification and decide which one is wrong. Answer with JSON only."
)

PROPOSAL_SCHEMA = {
    "slug": "short-kebab-case-name",
    "title": "Add ... to click",
    "source_issue": "URL of the real click GitHub issue this answers, or empty string",
    "user_story": "2-4 sentences: who needs this, what problem it solves in real CLIs",
    "summary": "one paragraph describing the feature",
    "target_files": ["src/click/<file>.py", "src/click/<other>.py"],
    "new_public_names": ["every NEW public identifier as a BARE name only, e.g. \"color_env\" or \"ColorMode\" (no descriptions)"],
    "contract": [{"where": "click.<module>.<Name> or keyword on an existing call",
                  "signature": "exact Python signature",
                  "meaning": "one sentence"}],
    "rules": [{"id": "R1", "text": "one precise, testable requirement",
               "example": "concrete input -> exact expected result",
               "interacts_with_existing": False}],
    "out_of_scope": ["things the feature must NOT do"],
    "difficulty": "medium or hard",
    "difficulty_levers": ["at least 3 lever names from PART 4b"],
}


HIDDEN_PATHS_PART = """
PART 4c - HIDDEN PATHS (the answer key knows the map; the agent must read the code)
List in "hidden_paths" 3-6 EXISTING click functions, in at least 2 different files, that the
feature must also work through, although the requirements never name them. Each rule still
states the exact OBSERVABLE behaviour (inputs and outputs), so the task stays fair; only WHERE
in click's code that behaviour lives is left for the agent to find. Good hidden paths are the
second and third routes a value or event takes (a default, an environment variable, a
default_map entry, a prompt, shell completion, a chained or nested subcommand, the
error/cleanup route) - not the obvious first one.
- "function" format: "src/click/<file>.py::Class.method" or "src/click/<file>.py::function".
- Every listed file must also be in "target_files".
- Never write these function names in "summary", "rules", "example" or "contract".
"""

HIDDEN_PATHS_SCHEMA = [{"function": "src/click/<file>.py::Class.method",
                        "why": "which rule needs it and what the agent must notice there"}]


def writer_map(p: dict) -> str:
    """The map given to the writer, the planner and the test writer, never to the agent."""
    hp = p.get("hidden_paths") or []
    if not hp:
        return ""
    rows = "\n".join(f"- {h.get('function', '')}: {h.get('why', '')}" for h in hp if isinstance(h, dict))
    return ("\n\nWRITER-ONLY MAP (the agent does NOT see this; do not copy these names into code "
            "comments or test names): the feature must also work through these existing functions. "
            "Every one needs at least one test whose result depends on it.\n" + rows + "\n")


def proposal(cell_brief: str, outline: str, banned: list[str], taken: list[str],
             issues: list[dict], lessons: str, t, hidden: bool = False) -> str:
    from .matrix import DIFFICULTY_LEVERS as levers, HARD_PATTERNS as hard_patterns
    issue_text = "\n".join(f"- {i['url']} ({i['area']}): {i['title']}" for i in issues) or "- (none)"
    return f"""PART 1 - YOUR GOAL
Design ONE new feature for click 8.5.1. It will become a benchmark task: an AI agent will
get only your written requirements and must implement the feature; hidden tests check it.

PART 2 - WHERE AND WHAT KIND
{cell_brief}

PART 3 - REAL USER DEMAND (prefer grounding the feature in one of these open click issues)
{issue_text}

PART 4 - HARD CONSTRAINTS
- It must NOT exist in click already (check the outline in PART 6) and must not be any of:
{chr(10).join('  - ' + b for b in banned)}
- Different from these tasks already made: {', '.join(taken) or 'none'}
- Backward compatible: when the new feature is not used, click behaves exactly as before.
- Deterministic: no time, randomness, network, environment-dependent terminal width.
- Real logic: changes in at least {t.min_target_files} files of src/click, roughly 80-200 new lines.
- At least {t.min_rules} numbered rules; at least {t.min_interaction_rules} of them describe how the
  feature interacts with EXISTING click behaviour (set "interacts_with_existing": true).
- Every rule must be checkable from its text alone, with a concrete example and exact
  messages/outputs where relevant (exact error message text, exact output layout).

PART 4b - MAKE IT GENUINELY HARD (not just long)
Use at least 3 of these difficulty levers and name them in "difficulty_levers":
{chr(10).join(f'- {k}: {v}' for k, v in levers.items())}
Patterns of hard click features for inspiration:
{chr(10).join('- ' + h for h in hard_patterns)}
{HIDDEN_PATHS_PART if hidden else ''}
PART 5 - LESSONS FROM EARLIER ATTEMPTS
{lessons or '(none yet)'}

PART 6 - OUTLINE OF CLICK'S SOURCE (public classes and functions)
{outline}

PART 7 - OUTPUT FORMAT
Reply with ONE JSON object with exactly these keys:
{json.dumps({**PROPOSAL_SCHEMA, **({"hidden_paths": HIDDEN_PATHS_SCHEMA} if hidden else {})}, indent=1)}
"""


def render_instruction(p: dict) -> str:
    """The task text the agent sees. Built from the proposal by code (not by the model),
    so the numbered rules in the spec and in the tests can never drift apart."""
    lines = [f"# {p['title']}", "",
             "The repository in `/app` is the [click](https://github.com/pallets/click) library "
             "(version 8.5.1).", "", "## Part 1 - Why this is needed", "", p["user_story"].strip(), ""]
    if p.get("source_issue"):
        lines += [f"This feature was requested by click users: {p['source_issue']}", ""]
    lines += ["## Part 2 - What to build", "", p["summary"].strip(), "", "Public interface:", ""]
    for c in p["contract"]:
        lines.append(f"- `{c['signature']}` in `{c['where']}` - {c['meaning']}")
    lines += ["", "## Part 3 - Requirements", "",
              "Each numbered rule is checked by hidden tests.", ""]
    for r in p["rules"]:
        lines.append(f"{r['id'].lstrip('R')}. {r['text'].strip()}")
        if r.get("example"):
            lines.append(f"   - Example: {r['example'].strip()}")
    lines += ["", "## Part 4 - Out of scope", ""]
    lines += [f"- {x}" for x in p.get("out_of_scope", [])] or ["- Nothing else needs to change."]
    lines += ["", "## Part 5 - Constraints", "",
              "- Keep every existing click behaviour unchanged when the new feature is not used.",
              "- Do not add third-party dependencies.",
              "- All of click's existing tests must keep passing.", ""]
    return "\n".join(lines)


def gold(instruction: str, files_text: str, lessons: str, previous_error: str = "") -> str:
    retry = f"""
PART 5 - YOUR PREVIOUS ATTEMPT FAILED. FIX THIS:
{previous_error}
""" if previous_error else ""
    return f"""PART 1 - THE TASK (implement all of it)
{instruction}

PART 2 - CURRENT SOURCE OF THE FILES YOU MAY CHANGE
{files_text}

PART 3 - HOW TO ANSWER
Reply with ONE JSON object: {{"edits": [{{"file": "src/click/...", "search": "...", "replace": "..."}}]}}
- "search" must be copied EXACTLY from the current file (same indentation), 3-12 lines,
  and must appear only once in that file. "replace" is the new text for that block.
- To create a new file, use "search": "" and put the whole file in "replace".
- Apply edits in file order. Do not edit tests.
- TRACEABILITY: on the first line of each block of code that implements a rule, add a
  trailing comment "# [rule R<n>]" (for example `if x > limit:  # [rule R4]`).
{WORKED_EXAMPLE_EDIT}

PART 4 - CHECKLIST
- Every numbered rule implemented, with the exact messages given.
- Existing behaviour unchanged when the feature is not used.
- Export new public names from src/click/__init__.py if they are meant to be `click.<Name>`.
{lessons}
{retry}"""


def tests(instruction: str, contract: list[dict], style_example: str, rule_ids: list[str],
          t, lessons: str, previous_error: str = "") -> str:
    retry = f"""
PART 6 - YOUR PREVIOUS TEST FILE HAD PROBLEMS. FIX THEM:
{previous_error}
""" if previous_error else ""
    return f"""PART 1 - THE SPECIFICATION (you have NOT seen any implementation)
{instruction}

PART 2 - THE PUBLIC INTERFACE YOU MAY USE
{json.dumps(contract, indent=1)}

PART 3 - HOW CLICK'S OWN TESTS LOOK
{style_example}

PART 4 - RULES FOR YOUR TEST FILE
- One pytest module. Import inside the module: `import click`, `import pytest`,
  `from click.testing import CliRunner` as needed.
- Name every test `test_r<N>_<what>` where N is the rule number it checks
  (several rules: `test_r3_r5_<what>`). Rules: {', '.join(rule_ids)}.
- At least {t.min_feature_tests} test functions; at least {t.min_tests_per_rule} per rule.
- One behaviour per test. Use exact values and exact messages ONLY where the spec states them.
  For error messages stated in the spec, compare the full message (e.g. `str(excinfo.value) == ...`
  or `"exact text" in result.output`), not a loose regex.
- Test boundaries (min/max, empty, one, many), every branch, and the interaction rules.
- No credit for an empty shell: every test's expected result must DIFFER from what an
  implementation that only adds the new names (functions returning None, old behaviour
  everywhere else) would give. "Default behaviour is unchanged" checks belong in at most a few tests.
- Beyond the examples: at least HALF of the tests must use inputs and expected values that are
  NOT shown in the spec's examples (derive them from the rule's wording), so the tests check
  understanding of the rule, not memory of the examples.
- Balance: each test is one share of the reward, so no rule may get more than about a quarter
  of all tests. Do NOT use @pytest.mark.parametrize to multiply one behaviour over many inputs
  (each case becomes a separate graded test); loop over the inputs inside ONE test instead.
- Deterministic: no sleep, time, randomness, network, real files outside tmp_path.
- Every test must FAIL on the current click (the feature does not exist yet).

{WORKED_EXAMPLE_TESTS}

PART 5 - OUTPUT FORMAT
Reply with the complete test module in ONE ```python code block.
{lessons}
{retry}"""


def probes(instruction: str, contract: list[dict]) -> str:
    return f"""PART 1 - THE SPECIFICATION
{instruction}

PART 2 - PUBLIC INTERFACE
{json.dumps(contract, indent=1)}

PART 3 - WHAT TO WRITE
A Python module that defines CASES: a dict mapping a short case name to a zero-argument
lambda (or small function) that USES the new feature and RETURNS what happened (a value, or
a click.testing.CliRunner().invoke(...) result). Do not assert anything; we only record
results. Cover 30-60 varied inputs: normal cases, boundaries, invalid inputs, combinations
with existing options, and every numbered rule. Each case must be independent.

Example shape:
```python
import click
from click.testing import CliRunner

def _run(args):
    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        click.echo(repr(n))
    return CliRunner().invoke(cli, args)

CASES = {{
    "plain": lambda: _run(["--n", "3"]),
}}
```

PART 3b - METAMORPHIC RELATIONS (optional but valuable)
Also define RELATIONS: a list of (case_a, case_b, "same") or (case_a, case_b, "different")
tuples for pairs of cases whose results the spec says must be identical (e.g. the same value
written two ways) or must differ (e.g. valid vs invalid). Use only relations the spec implies.

PART 4 - OUTPUT FORMAT
Reply with the complete module in ONE ```python code block.
"""


def arbiter(instruction: str, failing: list[str], test_text: str, gold_patch: str, output: str) -> str:
    return f"""PART 1 - SPECIFICATION
{instruction}

PART 2 - THESE TESTS FAIL AGAINST THE REFERENCE IMPLEMENTATION
{chr(10).join(failing[:30])}

PART 3 - PYTEST OUTPUT
{output[-5000:]}

PART 4 - TEST FILE
```python
{test_text}
```

PART 5 - REFERENCE IMPLEMENTATION (diff)
```diff
{gold_patch[:30000]}
```

PART 6 - DECIDE, using ONLY the specification as the source of truth.
Reply with JSON: {{"verdict": "gold_wrong" | "tests_wrong" | "spec_unclear",
"reason": "short explanation", "tests_to_drop": ["test function names that check
behaviour the spec does not state (only if verdict is tests_wrong or spec_unclear)"]}}
"""


def strengthen(instruction: str, test_text: str, holes: list[dict], rule_ids: list[str]) -> str:
    return f"""PART 1 - SPECIFICATION
{instruction}

PART 2 - CURRENT TESTS
```python
{test_text}
```

PART 3 - HOLES FOUND
The reference code was deliberately broken in the ways below and the current tests did NOT
notice. Where the probe column shows a difference, that input reveals the bug.
{json.dumps(holes[:25], indent=1)}

PART 4 - WHAT TO WRITE
NEW test functions (do not repeat existing ones) that would catch these bugs, but ONLY if
the specification clearly requires the correct behaviour. Skip holes the spec does not
cover. Name them test_r<N>_<what> (rules: {', '.join(rule_ids)}), one behaviour each.
Reply with ONLY the new functions (no imports needed beyond those already in the file)
in ONE ```python code block. If no new test is justified, reply with an empty code block.
"""


def rewrite_for_stub(instruction: str, test_text: str, passing: list[str], rule_ids: list[str]) -> str:
    """M68: REWRITE the tests an empty implementation passes (adding more only dilutes them)."""
    return f"""PART 1 - SPECIFICATION
{instruction}

PART 2 - CURRENT TESTS
```python
{test_text}
```

PART 3 - THE PROBLEM
An EMPTY implementation (every new name exists, every new function returns None, every
changed function is back to the original code) PASSES these tests, so it earns credit
without doing the work:
{json.dumps(passing, indent=1)}

PART 4 - WHAT TO WRITE
Rewrite EACH listed test function, keeping its EXACT name, so that it passes only when the
behaviour really exists. Keep its original assertions, and ADD at least one assertion that
the specification clearly requires and whose correct result is DIFFERENT from what the
empty implementation gives (for example the opposite input of the same rule: the case
where the new behaviour must switch on). Prefer the test's own rule; use the closest
rule only if the own rule has no such case. Use only names and values the specification
states. One test per function, no parametrize. Rules: {', '.join(rule_ids)}.
Reply with ONLY the rewritten functions in ONE ```python code block (no imports needed
beyond those already in the file). Leave out any function you cannot rewrite honestly.
"""


def spec_audit(instruction: str, test_text: str) -> str:
    return f"""PART 1 - SPECIFICATION
{instruction}

PART 2 - HIDDEN TESTS
```python
{test_text}
```

PART 3 - TASK
For EVERY test function, decide whether a careful developer who reads ONLY the
specification would know that this exact behaviour is required (values, messages, order).
Reply with JSON: {{"tests": [{{"name": "...", "rule": "R<n>", "justified": true|false,
"missing_from_spec": "what the spec would need to say (empty if justified)"}}]}}
"""


def solver(instruction: str, files_text: str) -> str:
    return f"""PART 1 - YOUR TASK
{instruction}

PART 2 - CURRENT SOURCE OF RELEVANT FILES
{files_text}

PART 3 - HOW TO ANSWER
Reply with ONE JSON object: {{"edits": [{{"file": "src/click/...", "search": "...", "replace": "..."}}]}}
"search" must be copied exactly from the file and be unique; "search": "" creates a new file.
"""


# --------------------------------------------------------------------------
# Help for SMALL / FLASH models (scaffolding):
#   - a worked example of the answer format (few-shot)
#   - plan first, then code (Polya: understand, plan, carry out, look back)
#   - one file per call (chunking: small working memory)
# --------------------------------------------------------------------------
WORKED_EXAMPLE_EDIT = '''Example of a correct answer for a different, tiny feature
("IntRange gets step=; off-step values fail with an exact message"):
{"edits": [{"file": "src/click/types.py",
  "search": "    name = \\"integer range\\"\\n",
  "replace": "    name = \\"integer range\\"\\n\\n    def __init__(self, min=None, max=None, min_open=False, max_open=False, clamp=False, step=None):\\n        super().__init__(min=min, max=max, min_open=min_open, max_open=max_open, clamp=clamp)\\n        if step is not None and (isinstance(step, bool) or not isinstance(step, int) or step < 1):  # [rule R7]\\n            raise ValueError(\\"'step' must be a positive integer.\\")\\n        self.step = step  # [rule R2]\\n"}]}'''

WORKED_EXAMPLE_TESTS = '''Example of the expected test style (for a different feature):
```python
import click
import pytest
from click.testing import CliRunner


def _run(type_, args):
    @click.command()
    @click.option("--n", type=type_)
    def cli(n):
        click.echo(repr(n))
    return CliRunner().invoke(cli, args)


def test_r3_rejects_value_off_step():
    result = _run(click.IntRange(0, 100, step=5), ["--n", "7"])
    assert result.exit_code == 2
    assert "7 is not a valid step of 5 from 0." in result.output


def test_r7_zero_step_raises():
    with pytest.raises(ValueError) as excinfo:
        click.IntRange(step=0)
    assert str(excinfo.value) == "'step' must be a positive integer."
```'''


def plan(instruction: str, outline: str) -> str:
    return f"""PART 1 - THE TASK
{instruction}

PART 2 - OUTLINE OF THE FILES INVOLVED
{outline}

PART 3 - MAKE A PLAN (no code yet)
For every numbered rule, say which file and which class/function must change, and how,
in one or two short sentences. Add a step for exporting new names if needed.
Reply with JSON: {{"steps": [{{"rule": "R1", "file": "src/click/...", "where": "Class.method",
"change": "what to do"}}]}}
"""


def gold_file(instruction: str, plan_steps: list[dict], rel: str, file_text: str,
              lessons: str, previous_error: str = "") -> str:
    mine = [s for s in plan_steps if s.get("file") == rel]
    retry = f"\nPART 6 - YOUR PREVIOUS ANSWER FOR THIS FILE FAILED. FIX THIS:\n{previous_error}\n" if previous_error else ""
    return f"""PART 1 - THE TASK (the whole feature, for context)
{instruction}

PART 2 - THE PLAN STEPS FOR THIS FILE ONLY ({rel})
{json.dumps(mine, indent=1)}

PART 3 - CURRENT SOURCE OF {rel}
{file_text}

PART 4 - HOW TO ANSWER
Edit ONLY {rel}. Reply with ONE JSON object: {{"edits": [{{"file": "{rel}", "search": "...", "replace": "..."}}]}}
- "search" is copied EXACTLY from PART 3 (3-12 lines, unique in the file).
- Never let a "search" block cross a "# (not shown ...)" line: code is hidden there, so
  text on both sides of it is NOT next to each other in the real file.
- Mark the first line of each block that implements a rule with "# [rule R<n>]".
{WORKED_EXAMPLE_EDIT}

PART 5 - CHECKLIST
- Every plan step for this file done; exact messages as in the task.
- Behaviour unchanged when the feature is not used.
{lessons}
{retry}"""


def evolve(proposal: dict, solver_score: float, t, agent_note: str = "") -> str:
    how = agent_note or f"An independent AI solved {solver_score:.0%} of its hidden tests from the text alone."
    return f"""PART 1 - AN EXISTING TASK DESIGN
{json.dumps(proposal, indent=1)}

PART 2 - HOW HARD IT IS NOW
{how}

PART 3 - YOUR JOB: MAKE ONE HARDER "OFFSPRING"
Keep the same feature and keep ALL existing rules (you may sharpen their wording).
Add 2-4 NEW rules that make it harder in a fair way, for example:
- interactions with existing click behaviour (defaults, envvars, multiple=True, prompts, help output),
- interactions between two of the existing rules (which one wins, in what order),
- precise edge cases (empty, boundary, invalid combinations) with exact messages.
Every new rule needs a concrete example. Stay deterministic and backward compatible.
Use a new slug: "{proposal.get('slug', 'task')}-evo".
Mark new rules that touch existing behaviour with "interacts_with_existing": true.

PART 4 - OUTPUT FORMAT
Reply with the complete new design as ONE JSON object with the same keys as PART 1.
"""


def grow(proposal: dict, added_lines: int, need_lines: int) -> str:
    """The reference solution came out too small: the FEATURE is too small. Ask for more
    real behaviour (never padding), keeping every existing rule and the same slug."""
    return f"""PART 1 - AN EXISTING TASK DESIGN
{json.dumps(proposal, indent=1)}

PART 2 - WHY IT NEEDS TO GROW
A correct implementation of this design adds only about {added_lines} lines of code.
A good task needs real logic worth at least {need_lines} added lines across 2+ source files.
Do NOT ask for padding, comments, or duplicated code: ask for more BEHAVIOUR.

PART 3 - YOUR JOB
Keep the same feature, the same slug and ALL existing rules (you may sharpen wording).
Add 2-4 NEW rules, each with a concrete example, for example:
- how the feature meets existing click behaviour (defaults, envvars, multiple=True,
  prompts, help output, nested contexts),
- which of two rules wins when both apply, and in what order checks happen,
- exact errors for invalid combinations (with the exact message text).
Stay deterministic and backward compatible. Mark rules that touch existing behaviour
with "interacts_with_existing": true.

PART 4 - OUTPUT FORMAT
Reply with the complete new design as ONE JSON object with the same keys as PART 1.
"""


# ------------------------------------------------------------ other repositories
# The prompts above are written for click (and kept byte-identical for it, so saved answers
# still replay). For any other repository from a profile, the repository-specific phrases are
# swapped, and the click code in the worked examples is marked as a FORMAT example only.
def _for_profile(text: str) -> str:
    from .config import BASE_TAG, PROFILE, SRC
    if PROFILE.name == "click" or not isinstance(text, str):
        return text
    pkg, repo = PROFILE.package, PROFILE.repo_name
    for old, new in (("pallets/click", repo), ("https://github.com/pallets/click", PROFILE.repo_url),
                     ("click 8.5.1", f"{pkg} {BASE_TAG}"), ("src/click", SRC),
                     ("the Python library click", f"the Python library {pkg}"),
                     ("the click library", f"the {pkg} library"), ("[click]", f"[{pkg}]"),
                     ("open click issues", f"open {pkg} issues"), ("real click GitHub issue", f"real {repo} GitHub issue"),
                     ("existing click behaviour", f"existing {pkg} behaviour"), ("click behaves", f"{pkg} behaves"),
                     ("in click already", f"in {pkg} already"), ("current click", f"current {pkg}"),
                     ("click users", f"{pkg} users"), ("All of click's", f"All of {pkg}'s"),
                     ("hard click features", f"hard {pkg} features"),
                     ("Add ... to click", f"Add ... to {pkg}"), ("click.<module>.<Name>", f"{pkg}.<module>.<Name>"),
                     ("`click.<Name>`", f"`{pkg}.<Name>`"),
                     ("`import click`, `import pytest`,\n  `from click.testing import CliRunner` as needed.",
                      f"`import {pkg}`, `import pytest` as needed.")):
        text = text.replace(old, new)
    note = f" (taken from the click library, only to show the FORMAT; your code is for {pkg})"
    text = text.replace("Example of a correct answer for a different, tiny feature",
                        "Example of a correct answer for a different, tiny feature" + note)
    text = text.replace("Example of the expected test style (for a different feature)",
                        "Example of the expected test style (for a different feature)" + note)
    return text


def _wrap_all() -> None:
    import functools
    g = globals()
    for name, obj in list(g.items()):
        if name.startswith("SYSTEM_") and isinstance(obj, str):
            g[name] = _for_profile(obj)
        elif callable(obj) and getattr(obj, "__module__", "") == __name__ and not name.startswith("_"):
            @functools.wraps(obj)
            def wrapped(*a, _f=obj, **k):
                return _for_profile(_f(*a, **k))
            g[name] = wrapped


_wrap_all()
