"""Run the WHOLE AI pipeline with no API key, using a scripted stand-in model.

The stand-in answers each prompt with pre-written content built from the
hand-made IntRange fixture, so every stage (proposal gates, dual-path gold
and tests, Docker gates, repair, mutation, differential probes, ablation,
coverage, audit, blind solver, packaging, reward probes, impossible twin,
report) runs for real. Only the "thinking" is canned.

    .venv/bin/python scripts/offline_demo.py

It deliberately sends a BROKEN gold patch first, to show the failure ->
repair -> success loop in the ledger.
"""

from __future__ import annotations

import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import os  # noqa: E402

# the demo builds into build/, never into the shipped tasks/ folder
os.environ.setdefault("FACTORY_TASKS_DIR", str(ROOT / "build" / "offline-demo-tasks"))
# start every demo from an empty folder, otherwise the last demo's task makes its name "taken"
_demo_out = Path(os.environ["FACTORY_TASKS_DIR"]).resolve()
if _demo_out.is_relative_to((ROOT / "build").resolve()) and _demo_out.exists():
    import shutil  # noqa: E402
    shutil.rmtree(_demo_out)

from factory.config import REPO, Settings, Thresholds  # noqa: E402
from factory.matrix import Cell  # noqa: E402
from factory.pipeline import Factory  # noqa: E402
from factory.report import build  # noqa: E402
from factory.workspace import patched  # noqa: E402

FX = ROOT / "samples" / "intrange-fixture"
GOLD = (FX / "gold.diff").read_text()
TESTS = (FX / "test_feature_intrange_step.py").read_text()


def gold_edits() -> list[dict]:
    """Turn the fixture diff into one search/replace edit (what a model would send)."""
    base = (REPO / "src/click/types.py").read_text().splitlines(keepends=True)
    with patched(GOLD) as wt:
        new = (wt / "src/click/types.py").read_text().splitlines(keepends=True)
    ops = [o for o in difflib.SequenceMatcher(a=base, b=new).get_opcodes() if o[0] != "equal"]
    a0, a1 = ops[0][1] - 2, ops[-1][2] + 2
    b0, b1 = ops[0][3] - 2, ops[-1][4] + 2
    return [{"file": "src/click/types.py", "search": "".join(base[a0:a1]), "replace": "".join(new[b0:b1])}]


PROPOSAL = {
    "slug": "intrange-step-demo",
    "title": "Add a `step` option to `click.IntRange`",
    "source_issue": "",
    "user_story": "CLI authors want integer options that only accept values on a fixed grid, "
                  "for example a --volume option that accepts 0, 5, ..., 100 but rejects 7.",
    "summary": "Add a keyword argument `step` to click.IntRange that restricts accepted values "
               "to multiples of `step` counted from `min` (or from 0).",
    "target_files": ["src/click/types.py"],
    "new_public_names": ["intrange_demo_marker"],  # demo only: a name that is surely new
    "contract": [{"where": "click.IntRange", "signature": "IntRange(min=None, max=None, min_open=False, "
                  "max_open=False, clamp=False, step=None)", "meaning": "new keyword `step`"}],
    "rules": [
        {"text": "`step` is optional and defaults to None; with None behaviour is unchanged.", "example": "IntRange(0, 10) accepts 7"},
        {"text": "The value is exposed as the attribute IntRange.step.", "example": "IntRange(step=5).step == 5"},
        {"text": "With step set, a value is valid only if (value - origin) % step == 0, origin = min if set else 0.", "example": "IntRange(0, 100, step=5) rejects 7"},
        {"text": "The normal range check runs first.", "example": "105 -> '105 is not in the range 0<=x<=100.'", "interacts_with_existing": True},
        {"text": "With clamp=True the step check applies after clamping.", "example": "IntRange(0, 98, clamp=True, step=5): 200 -> rejected", "interacts_with_existing": True},
        {"text": "Off-step values fail as a usage error with exactly '{value} is not a valid step of {step} from {origin}.'", "example": "7 is not a valid step of 5 from 0."},
        {"text": "A step that is not a positive integer raises ValueError(\"'step' must be a positive integer.\").", "example": "step=0"},
        {"text": "With both bounds, step > max - min raises ValueError(\"'step' must not be larger than the range (max - min).\").", "example": "IntRange(0, 10, step=20)"},
    ],
    "out_of_scope": ["FloatRange is unchanged."],
    "difficulty": "medium",
    "difficulty_levers": ["ordering", "error-paths", "existing-interaction"],
}

PROBES = '''import click
from click.testing import CliRunner

def _run(t, args):
    @click.command()
    @click.option("--n", type=t)
    def cli(n):
        click.echo(repr(n))
    return CliRunner().invoke(cli, args)

def _make(**kw):
    return click.IntRange(**kw).step

CASES = {f"v{v}": (lambda v=v: _run(click.IntRange(0, 100, step=5), ["--n", str(v)])) for v in (0, 1, 5, 7, 99, 100, 105)}
CASES.update({f"min3_v{v}": (lambda v=v: _run(click.IntRange(3, 30, step=4), ["--n", str(v)])) for v in (3, 7, 8, 11)})
CASES.update({f"nomin_v{v}": (lambda v=v: _run(click.IntRange(max=50, step=10), ["--n", str(v)])) for v in (-20, -15, 40)})
CASES.update({f"size_{a}_{b}_{s}": (lambda a=a, b=b, s=s: _make(min=a, max=b, step=s)) for a, b, s in ((0, 10, 10), (0, 10, 11), (5, 10, 6), (5, 10, 5), (2, 20, 18), (2, 20, 19))})
CASES.update({f"bad_{i}": (lambda s=s: _make(step=s)) for i, s in enumerate((0, -1, 2.5, "5", True))})
CASES["v5_again"] = lambda: _run(click.IntRange(0, 100, step=5), ["--n", "05"])

# metamorphic relations: "5" and "05" are the same number; 5 and 7 must be treated differently
RELATIONS = [("v5", "v5_again", "same"), ("v5", "v7", "different")]
'''


class ScriptedLLM:
    """Stands in for a real model. Answers by prompt purpose."""

    def __init__(self, name: str):
        self.name = name
        self.gold_calls = 0

    def ask(self, system, user, purpose):
        kind = purpose.split(":")[0]
        if kind == "tests":
            return f"```python\n{TESTS}```"
        if kind == "probes":
            return f"```python\n{PROBES}```"
        if kind in ("strengthen", "strengthen-stub", "rewrite-stub"):
            return "```python\n```"  # nothing to add or rewrite: the fixture tests already hold
        raise KeyError(kind)

    def ask_json(self, system, user, purpose):
        kind = purpose.split(":")[0]
        if kind == "propose":
            return json.loads(json.dumps(PROPOSAL))
        if kind == "plan":
            return {"steps": [{"rule": r, "file": "src/click/types.py", "where": "IntRange",
                               "change": "see rule"} for r in ("R1", "R2", "R3", "R7", "R8")]}
        if kind in ("gold", "gold-file", "solver", "solver-fix", "solve", "version2"):
            self.gold_calls += 1
            edits = gold_edits()
            if kind in ("gold", "gold-file") and self.gold_calls == 1:
                # first attempt: a typical model mistake (search text not in the file)
                edits[0]["search"] = edits[0]["search"].replace("name = ", "nam = ")
            return {"edits": edits}
        if kind == "grow":
            return {}  # keep the spec as it is (the fixture is already big enough)
        if kind == "arbiter":
            return {"verdict": "tests_wrong", "reason": "demo", "tests_to_drop": []}
        if kind == "audit":
            import re
            names = re.findall(r"def (test_\w+)\(", TESTS)
            return {"tests": [{"name": n, "rule": "R" + re.findall(r"_r(\d+)", n)[0], "justified": True}
                              for n in names]}
        raise KeyError(kind)


def main() -> None:
    s = Settings(backend="replay", solver_backend="replay")
    s.thresholds = Thresholds(min_target_files=1, min_gold_lines=20, min_feature_tests=10,
                              min_interaction_rules=2, max_strengthen_rounds=1, stability_runs=2,
                              min_tests_per_rule=1)  # the hand-made fixture has 1 test for some rules
    f = Factory(s, run_id="offline-demo")
    f.llm = ScriptedLLM("scripted:writer")
    f.solver = ScriptedLLM("scripted:checker")
    f.run([Cell("types", "grammar")], want=1)
    print("report:", build(f.run_dir, ROOT / "build" / "offline-demo-REPORT.md"))


if __name__ == "__main__":
    main()
