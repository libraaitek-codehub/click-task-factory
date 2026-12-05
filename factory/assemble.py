"""Self-assembly (idea from nanotechnology): build a bigger task from two finished ones.

Two accepted tasks are "atoms". They can bind only if their gold patches apply
together cleanly (compatible "binding sites") and the combined suite still has
zero regressions. The composite task asks the agent to implement BOTH features
in one go: a longer horizon, more files, more rules, with every piece already
validated. Rules of the second task are renumbered after the first task's, in
the spec, in the gold's [rule R<n>] markers and in the test names.

No AI is used here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import gates, probes
from .config import EVIDENCE, TASKS, Thresholds
from .package import lint, test_filename, write_task
from .prompts import render_instruction
from .workspace import git, patched, diff


def renumber_tests(text: str, offset: int) -> str:
    def fix(m):
        nums = re.findall(r"r(\d+)_", m.group(1))
        return "def test_" + "".join(f"r{int(n) + offset}_" for n in nums)
    return re.sub(r"def test_((?:r\d+_)+)", fix, text)


def renumber_markers(patch: str, offset: int) -> str:
    return re.sub(r"\[rule R(\d+)\]", lambda m: f"[rule R{int(m.group(1)) + offset}]", patch)


def combine_patches(a: str, b: str) -> str | None:
    """Apply A then B on a fresh checkout. None if the binding sites clash."""
    with patched(a) as wt:
        try:
            git("apply", "--whitespace=nowarn", "-", cwd=wt, input=b)
        except RuntimeError:
            try:
                git("apply", "--3way", "--whitespace=nowarn", "-", cwd=wt, input=b)
            except RuntimeError:
                return None
        return diff(wt)


def merge_proposals(pa: dict, pb: dict, offset: int) -> dict:
    rules = [dict(r) for r in pa["rules"]] + [
        {**r, "id": f"R{int(r['id'].lstrip('R')) + offset}"} for r in pb["rules"]]
    return {
        "slug": f"{pa['slug']}--{pb['slug']}",
        "title": f"{pa['title']} and {pb['title'][0].lower()}{pb['title'][1:]}",
        "source_issue": " ; ".join(x for x in (pa.get("source_issue"), pb.get("source_issue")) if x),
        "user_story": pa["user_story"] + "\n\nSecond part: " + pb["user_story"],
        "summary": "This task has two independent parts. Part A: " + pa["summary"]
                   + "\n\nPart B (its rules are numbered after Part A's): " + pb["summary"],
        "contract": pa["contract"] + pb["contract"],
        "rules": rules,
        "out_of_scope": pa.get("out_of_scope", []) + pb.get("out_of_scope", []),
        "target_files": sorted(set(pa["target_files"]) | set(pb["target_files"])),
    }


def assemble(task_a: Path, task_b: Path, evidence_a: Path, evidence_b: Path,
             out_root: Path | None = None) -> dict:
    """out_root: where the composite is written (default tasks/_composites, never the main
    tasks/ folder). Difficulty is "unmeasured" until a real agent trial (M55) measures it."""
    ea, eb = json.loads(evidence_a.read_text()), json.loads(evidence_b.read_text())
    pa, pb = ea["proposal"], eb["proposal"]
    offset = len(pa["rules"])
    gold_a = (task_a / "solution" / "patch.diff").read_text()
    gold_b = renumber_markers((task_b / "solution" / "patch.diff").read_text(), offset)
    gold = combine_patches(gold_a, gold_b)
    if gold is None:
        return {"ok": False, "reason": "binding sites clash: the two gold patches do not apply together"}
    merged = merge_proposals(pa, pb, offset)
    slug = merged["slug"]
    tests = {test_filename(f"{slug}-a"): (task_a / "tests" / test_filename(task_a.name)).read_text(),
             test_filename(f"{slug}-b"): renumber_tests((task_b / "tests" / test_filename(task_b.name)).read_text(), offset)}
    t = Thresholds()
    v = gates.red_green_gate(tests, gold, Thresholds(min_feature_tests=t.min_feature_tests))
    if not v.ok:
        return {"ok": False, "reason": f"combined suite failed: {v.kind}: {v.detail}"}
    instruction = render_instruction(merged)
    d = write_task(slug, instruction=instruction, gold_patch=gold, test_text="", extra_tests=tests,
                   f2p=v.data["f2p"], p2p=v.data["p2p"], area="composite", shape="composite",
                   description=merged["title"], difficulty="unmeasured", model="assembled (no AI)",
                   out_root=out_root or TASKS / "_composites")
    ok, out = lint(d)
    rp = probes.run_reward_probes(d, gold, None)
    result = {"ok": ok and rp["verifier_ok"], "task_dir": str(d), "f2p": len(v.data["f2p"]),
              "p2p": len(v.data["p2p"]), "lint": ok, "reward_probes": rp,
              "parts": [task_a.name, task_b.name], "accepted": ok and rp["verifier_ok"], "proposal": merged,
              "cell": "composite"}
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / f"assembled-{slug}.json").write_text(json.dumps(result, indent=1, default=str))
    return result
