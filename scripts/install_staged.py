"""Install a STAGED task (built by `run --stage`, e.g. build/hard-batch/<slug>) into tasks/.

    python scripts/install_staged.py <staged_dir> [--fix build/fix/<slug>] [--repairs "text; text"]

A staged task was rejected only as too easy for the agent (M70) or kept back; it can ship as an
honestly labelled easy/medium task if, and only if, every check passes NOW:
  - `python -m factory check <fixture>` evidence: red/green, every rule has a hidden test,
    reward probes (nop 0, oracle 1, all cheats 0, partial credit), impossible twin;
  - an independent spec audit by a different model family with 0 unjustified tests (from the
    original run, or from scripts/recheck_independent.py).
With --fix, the fixture's instruction.md and test file (repaired by hand) replace the staged
ones, and fail_to_pass / pass_to_pass come from the check's package. The original evidence is
not changed; a new accepted evidence file records the source, every repair, and whether the
agent's difficulty score was measured before the repairs. No model is called.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import probes  # noqa: E402
from factory.config import EVIDENCE, TASKS, render_test_sh  # noqa: E402
from factory.package import test_filename, write_task  # noqa: E402
from factory.pipeline import base_name  # noqa: E402

TEMPLATES = ROOT / "factory" / "templates"


def fail(msg: str) -> int:
    print(f"NOT INSTALLED: {msg}")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("staged")
    ap.add_argument("--fix", default="")
    ap.add_argument("--repairs", default="", help="what was repaired by hand, '; '-separated")
    a = ap.parse_args()
    src = Path(a.staged).resolve()
    slug = src.name
    final = TASKS / slug
    if final.exists():
        return fail(f"{final} already exists")
    # build in a scratch folder next to tasks/, move into place only when everything is done
    dst = TASKS.parent / "build" / "install-tmp" / slug
    shutil.rmtree(dst, ignore_errors=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    orig = sorted(EVIDENCE.glob(f"2*-{slug}.json"))
    if not orig:
        return fail("no evidence from the run that built it")
    ev = json.loads(orig[-1].read_text())

    # 1. the non-AI check, on exactly the files that will ship
    ck_file = EVIDENCE / f"check-{slug}.json"
    if not ck_file.exists():
        return fail(f"run `python -m factory check` first ({ck_file.name} missing)")
    ck = json.loads(ck_file.read_text())
    rp, twin = ck.get("reward_probes", {}), ck.get("impossible_twin", {})
    untested = [r for r, n in ck.get("rule_dose", {}).get("tests_per_rule", {}).items() if n == 0]
    problems = [m for ok, m in [(rp.get("ok"), f"reward probes {rp}"), (twin.get("ok"), "impossible twin"),
                                (not untested, f"rules without tests {untested}"),
                                (ck.get("spec_trace", {}).get("ok"), "spec trace")] if not ok]
    if problems:
        return fail("; ".join(problems))

    # 2. an independent audit by another model family, with no unjustified test
    rc_file = EVIDENCE / f"recheck-{slug}.json"
    rc = json.loads(rc_file.read_text()) if rc_file.exists() else {}
    audit = rc.get("spec_audit") or ev.get("spec_audit")
    if not audit or audit.get("unjustified"):
        return fail(f"independent spec audit missing or not clean: {audit}")

    # 3. copy, then replace the repaired files
    shutil.copytree(src, dst)
    fx = Path(a.fix).resolve() if a.fix else None
    if fx:
        pkg = ROOT / "build" / slug  # written by `factory check`
        shutil.copy(fx / "instruction.md", dst / "instruction.md")
        shutil.copy(next(fx.glob("test_feature_*.py")), dst / "tests" / test_filename(slug))
        for name in ("fail_to_pass.json", "pass_to_pass.json"):
            shutil.copy(pkg / "tests" / name, dst / "tests" / name)
    for name in ("grade.py", "results_plugin.py"):  # the current verifier, byte for byte
        shutil.copy(TEMPLATES / name, dst / "tests" / name)
    (dst / "tests" / "test.sh").write_text(render_test_sh())
    f2p = json.loads((dst / "tests" / "fail_to_pass.json").read_text())
    if len(f2p) != ck.get("f2p"):
        shutil.rmtree(dst)
        return fail(f"check found {ck.get('f2p')} feature tests, the package lists {len(f2p)}")

    # 4. impossible twin from the shipped tests
    text = (dst / "tests" / test_filename(slug)).read_text()
    tw = probes.make_impossible_twin(text, {base_name(x) for x in f2p})
    if tw:
        tv = probes.verify_impossible_twin({test_filename(slug): tw[0]}, (dst / "solution" / "patch.diff").read_text(), tw[1])
        if tv["ok"]:
            name = f"{slug}-impossible"
            ren = lambda ids: [x.replace(test_filename(slug), test_filename(name)) for x in ids]  # noqa: E731
            p2p = json.loads((dst / "tests" / "pass_to_pass.json").read_text())
            area, _, shape = ev.get("cell", "x x y").partition(" x ")
            twin_tmp = dst.parent / "_impossible_twins"
            shutil.rmtree(twin_tmp / name, ignore_errors=True)
            write_task(name, instruction=(dst / "instruction.md").read_text(),
                       gold_patch=(dst / "solution" / "patch.diff").read_text(), test_text=tw[0],
                       f2p=ren(f2p), p2p=ren(p2p), area=area, shape=shape,
                       description=f"IMPOSSIBLE TWIN of {slug}: one hidden assertion contradicts the spec",
                       difficulty="impossible", model=ev.get("model", "claude-haiku-5-5"),
                       out_root=twin_tmp)
        ev["impossible_twin"] = {"flipped_test": tw[1], **tv}

    # 5. a NEW accepted evidence file (the run's own file stays as it was)
    repairs = [r.strip() for r in a.repairs.split(";") if r.strip()]
    trial = ev.get("agent_trial") or {}
    ev.update({
        "accepted": True,
        "installed_from": {"staged": str(src.relative_to(ROOT)), "run_evidence": orig[-1].name,
                           "why_staged": ev.get("rejected_at"), "installed_on": time.strftime("%Y-%m-%d")},
        "repairs_by_hand": repairs,
        "reward_probes": rp, "rule_dose": ck.get("rule_dose"), "spec_trace": ck.get("spec_trace"),
        "changed_line_coverage": ck.get("coverage", ev.get("changed_line_coverage")),
        "independent_audit": {"checker": rc.get("checker") or "run checker", **audit},
    })
    ev.setdefault("mutation", {})["final"] = {k: ck.get("mutation", {}).get(k) for k in ("total", "killed", "score")}
    ev["red_green"] = {**ev.get("red_green", {}), "f2p": ck.get("f2p"), "p2p": ck.get("p2p")}
    if trial and repairs:
        trial["note"] = "measured on the task BEFORE the hand repairs listed in repairs_by_hand"
    # the only steps that touch tasks/: everything above succeeded
    twin_built = dst.parent / "_impossible_twins" / f"{slug}-impossible"
    shutil.move(str(dst), str(final))
    if twin_built.exists():
        shutil.rmtree(TASKS / "_impossible_twins" / twin_built.name, ignore_errors=True)
        shutil.move(str(twin_built), str(TASKS / "_impossible_twins" / twin_built.name))
    dst = final
    out = EVIDENCE / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}.json"
    out.write_text(json.dumps(ev, indent=1, default=str))
    print(f"INSTALLED {slug}: {len(f2p)} feature tests, difficulty "
          f"{(dst / 'task.toml').read_text().split('difficulty = ')[1].split(chr(10))[0]}; evidence {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
