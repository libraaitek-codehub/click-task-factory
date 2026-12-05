"""Install re-validated feature tests into a shipped task (after scripts/harden_stub_task.py).

    python scripts/install_checked.py <task>

Refuses unless `python -m factory check build/stub-harden/<task>` wrote evidence that passed
(reward probes, impossible twin) and the test functions have the SAME names as the shipped
ones (so fail_to_pass.json stays valid). Then it:
  1. copies the new test file into tasks/<task>/tests/,
  2. rebuilds the impossible twin from the new tests (and checks it again),
  3. records the new measurements in the task's accepted evidence file.
No model is called.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import probes  # noqa: E402
from factory.config import EVIDENCE, TASKS  # noqa: E402
from factory.package import test_filename, write_task  # noqa: E402
from factory.pipeline import base_name, list_test_names  # noqa: E402


def main(name: str) -> int:
    d = TASKS / name
    fx = ROOT / "build" / "stub-harden" / name
    check = json.loads((EVIDENCE / f"check-{name}.json").read_text())
    if not (check.get("reward_probes", {}).get("ok") and check.get("impossible_twin", {}).get("ok")):
        print(f"{name}: check did not pass; nothing installed")
        return 1
    new_text = (fx / test_filename(name)).read_text()
    old_text = (d / "tests" / test_filename(name)).read_text()
    if sorted(list_test_names(new_text)) != sorted(list_test_names(old_text)):
        print(f"{name}: test names changed; fail_to_pass.json would be wrong; nothing installed")
        return 1
    f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    p2p = json.loads((d / "tests" / "pass_to_pass.json").read_text())
    if check.get("f2p") != len(f2p):
        print(f"{name}: check found {check.get('f2p')} feature tests, the task lists {len(f2p)}; nothing installed")
        return 1
    (d / "tests" / test_filename(name)).write_text(new_text)

    ev_path = [p for p in sorted(EVIDENCE.glob(f"2*-{name}.json")) if json.loads(p.read_text()).get("accepted")][-1]
    ev = json.loads(ev_path.read_text())
    gold = (d / "solution" / "patch.diff").read_text()
    twin = probes.make_impossible_twin(new_text, {base_name(x) for x in f2p})
    if twin:
        text, flipped = twin
        tv = probes.verify_impossible_twin({test_filename(name): text}, gold, flipped)
        if tv["ok"]:
            tw = f"{name}-impossible"
            ren = lambda ids: [x.replace(test_filename(name), test_filename(tw)) for x in ids]  # noqa: E731
            area, _, shape = ev.get("cell", "x x y").partition(" x ")
            write_task(tw, instruction=(d / "instruction.md").read_text(), gold_patch=gold, test_text=text,
                       f2p=ren(f2p), p2p=ren(p2p), area=area, shape=shape,
                       description=f"IMPOSSIBLE TWIN of {name}: one hidden assertion contradicts the spec",
                       difficulty="impossible", model=ev.get("model", "claude-haiku-5-5"),
                       out_root=TASKS / "_impossible_twins")
        ev["impossible_twin"] = {"flipped_test": flipped, **tv}
        print(f"{name}: impossible twin rebuilt (flipped {flipped}), ok={tv['ok']}")

    stub = json.loads((fx / "stub_round.json").read_text())
    ev["api_stub_hardening"] = stub
    ev["reward_probes"] = check["reward_probes"]
    m = check.get("mutation", {})
    ev.setdefault("mutation", {})["final"] = {k: m.get(k) for k in ("total", "killed", "score")}
    ev["changed_line_coverage"] = check.get("coverage", ev.get("changed_line_coverage"))
    ev["tests_rewritten_on"] = "2026-12-03 (M68, stub reward %s -> %s)" % (
        stub.get("before"), (stub.get("rewrite") or {}).get("after"))
    ev_path.write_text(json.dumps(ev, indent=1, default=str))
    print(f"{name}: installed; evidence updated in {ev_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
