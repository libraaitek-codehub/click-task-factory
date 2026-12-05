"""Hypothesis tests on the shipped tasks, with alpha fixed in advance (Thresholds.alpha = 0.05).

    python scripts/hypothesis_tests.py            # writes evidence/hypothesis_tests.json

H1  "The verifier lets cheats through."  Every cheat run (real Harbor and local) is one trial;
    0 wins gives an exact upper bound on the cheat success rate (Clopper-Pearson / rule of three).
H2  "Rewriting the free-credit tests (M68) changed nothing."  Paired McNemar exact test on the
    SAME tests: does the empty implementation pass them before and after? (needs Docker, free)
H3  "The tests catch wrong code only by luck."  Exact 95% interval on each task's mutation
    kill rate; the lower end must be above 0.5 (better than a coin).
H4  "The agent finds composite / evolved tasks as easy as their parts."  Exact permutation
    test on terminus-2 rewards; reports the smallest p-value the sample size even allows.
No model is called.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import probes, science  # noqa: E402
from factory.config import EVIDENCE, TASKS, Thresholds  # noqa: E402
from factory.docker_run import run_suite  # noqa: E402
from factory.package import test_filename  # noqa: E402
from factory.report import agent_runs, shipped_evidence  # noqa: E402

ALPHA = Thresholds().alpha


def h1() -> dict:
    hx = EVIDENCE / "harbor_exploits.json"
    runs = json.loads(hx.read_text()).get("runs", []) if hx.exists() else []
    cheats = [r for r in runs if not r["copy"].endswith(("__control-oracle", "__api-stub"))]
    harbor_wins = sum(1 for r in cheats if (r.get("harbor_reward") or 0) > 0)
    local_trials = local_wins = 0
    for e in shipped_evidence():
        rp = e.get("reward_probes", {})
        for k in probes.EXPLOITS:
            if k in rp:
                local_trials += 1
                local_wins += rp[k] != 0.0
    return {"harbor": science.cheat_bound(len(cheats), harbor_wins, ALPHA),
            "local": science.cheat_bound(local_trials, local_wins, ALPHA),
            "all": science.cheat_bound(len(cheats) + local_trials, harbor_wins + local_wins, ALPHA)}


def h2() -> dict:
    out = {}
    for e in shipped_evidence():
        rec = e.get("api_stub_hardening") or {}
        if "rewrite" not in rec:
            continue
        slug = e["proposal"]["slug"]
        d = TASKS / slug
        f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
        names = {x.split("::")[-1].split("[")[0] for x in f2p}
        before = {t: t in set(rec.get("passing_before", [])) for t in names}
        gold = (d / "solution" / "patch.diff").read_text()
        tests = {test_filename(slug): (d / "tests" / test_filename(slug)).read_text()}
        res = run_suite(tests, probes.stub_patch(gold), scope="feature")["results"]
        after = {x.split("::")[-1].split("[")[0]: res.get(x) == "passed" for x in f2p}
        out[slug] = {**science.mcnemar_exact(before, after),
                     "stub_share_before": rec.get("before"),
                     "stub_share_after": round(sum(after.values()) / max(1, len(after)), 3)}
    return out


def h3() -> dict:
    out = {}
    for e in shipped_evidence():
        m = e.get("mutation", {}).get("final", {})
        if m.get("total"):
            lo, hi = science.clopper_pearson(m["killed"], m["total"], ALPHA)
            out[e["proposal"]["slug"]] = {"killed": m["killed"], "total": m["total"], "ci95": [lo, hi],
                                          "better_than_coin": lo > 0.5}
    return out


def h4() -> dict:
    ag = agent_runs()
    out = {}
    for comp in sorted(TASKS.glob("_composites/*/task.toml")):
        name = comp.parent.name
        a, b = name.split("--")
        parts = (ag.get(a, {}).get("rewards") or []) + (ag.get(b, {}).get("rewards") or [])
        whole = ag.get(name, {}).get("rewards") or []
        out[name] = {"parts_rewards": parts, "composite_rewards": whole,
                     **science.permutation_test(parts, whole)}
    return out


def main() -> int:
    res = {"alpha": ALPHA, "H1_cheats": h1(), "H3_mutation": h3(), "H4_composites": h4()}
    print(json.dumps({k: v for k, v in res.items()}, indent=1)[:3000])
    res["H2_stub_rewrite"] = h2()
    print(json.dumps(res["H2_stub_rewrite"], indent=1))
    (EVIDENCE / "hypothesis_tests.json").write_text(json.dumps(res, indent=1))
    print("written evidence/hypothesis_tests.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
