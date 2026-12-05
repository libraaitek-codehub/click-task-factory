"""Command line for the click task factory.

  python -m factory run --tasks 5 --candidates 10 --seed 7 [--harbor]
      Generate tasks with the AI (needs a free API key, or replays saved answers).

  python -m factory check samples/intrange-fixture
      Run every NON-AI check on a hand-made task: gates, mutation, ablation,
      coverage, packaging, reward probes. Works with no key at all.

  python -m factory bakeoff --models gemini:gemini-3.8-flash,openrouter:google/gemma-4-31b-it:free
      Which free model codes best on click? Each one solves the Day-1 task.

  python -m factory bench --models ...      solve every task in tasks/ with each model
  python -m factory matrix                  cross-task matrix over tasks/
  python -m factory report                  write evidence/REPORT.md
  python -m factory cells --tasks 5 --seed 7  show which matrix cells a seed picks
  python -m factory doctor                  pre-flight GO / NO-GO checklist
  python -m factory init-repo https://github.com/<owner>/<repo>   use ANY Python repository
      (then FACTORY_PROFILE=<repo> before any command)
  python -m factory evolve evidence/<run>-<task>.json   directed evolution: a harder offspring
  python -m factory assemble tasks/A tasks/B evidence/A.json evidence/B.json   self-assembly
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import EVIDENCE, ROOT, TASKS, Settings, Thresholds


def _models(spec: str):
    from .llm import LLM
    out = []
    for item in spec.split(","):
        backend, _, model = item.strip().partition(":")
        out.append(LLM(backend, model, EVIDENCE / "bench_calls.jsonl"))
    return out


def cmd_check(args) -> int:
    """Non-AI pipeline on a fixture dir containing gold.diff, instruction.md, test_feature_*.py."""
    from . import ablate, gates, mutate, oracle, probes, science, spec_trace, symmetry
    from .ablate import TEST_RULES
    from .package import lint, test_filename, write_task

    fx = Path(args.fixture)
    gold = (fx / "gold.diff").read_text()
    instruction = (fx / "instruction.md").read_text()
    test_file = next(fx.glob("test_feature_*.py"))
    slug = fx.name
    tests = {test_filename(slug): test_file.read_text()}  # same file name the package will use
    t = Thresholds(min_feature_tests=args.min_tests, min_gold_lines=20, min_target_files=1)
    rules = sorted({f"R{n}" for n in TEST_RULES.findall(test_file.read_text())}, key=lambda r: int(r[1:]))
    report: dict = {"fixture": str(fx)}

    def show(name, v):
        print(f"[{'PASS' if v.ok else 'FAIL'}] {name}" + (f" - {v.kind}: {v.detail[:200]}" if not v.ok else ""))

    v = gates.red_green_gate(tests, gold, t); show("red/green/regression", v)
    if not v.ok:
        return 1
    f2p, p2p = v.data["f2p"], v.data["p2p"]
    report["f2p"], report["p2p"] = len(f2p), len(p2p)
    print(f"       fail_to_pass={len(f2p)} pass_to_pass={len(p2p)}")
    show("hygiene", gates.hygiene_gate(instruction, gold))
    dose = science.rule_dose(f2p, rules)
    report["rule_dose"] = dose
    print(f"[{'PASS' if dose['ok'] else 'FAIL'}] rule dose (Paracelsus): overdose {dose['overdose']}, "
          f"underdose {dose['underdose']}")
    tr = spec_trace.trace(instruction, test_file.read_text())
    report["spec_trace"] = tr
    print(f"[{'PASS' if tr['ok'] else 'FAIL'}] spec-trace: unknown names {tr['unknown_names']}, "
          f"unstated strings {len(tr['unstated_strings'])}, whitespace mismatches {len(tr['whitespace_mismatch'])}")
    show("three-state", gates.three_state_gate(tests, gold, f2p))
    nv = gates.behaviour_novelty(tests, f2p)
    report["behaviour_novelty"] = nv.data
    show(f"novelty on upstream main ({nv.data.get('count')}/{nv.data.get('total')} tests pass there)", nv)
    if not args.quick:
        show("stability", gates.stability_gate(tests, gold, {x: "passed" for x in f2p + p2p}, 2))
    m = mutate.run(gold, tests)
    report["mutation"] = {k: m[k] for k in ("total", "killed", "score", "survivors")}
    print(f"[INFO] mutation: {m['killed']}/{m['total']} killed ({m['score']:.0%})")
    tce = m.get("tce", {})
    print(f"       compiler-equivalence filter dropped {len(tce.get('equivalent', []))} equivalent "
          f"and {len(tce.get('duplicate', []))} duplicate mutants")
    report["mutation"]["tce"] = tce
    red = science.test_redundancy(m.get("kill_matrix", {}))
    report["test_redundancy"] = red
    zero = science.zero_kill_tests(f2p, m.get("kill_matrix", {}))
    print(f"[INFO] set cover: {red['greedy_cover_size']} of {len(f2p)} tests already catch all "
          f"{red['killed_mutants']} caught mutants; {len(zero)} tests catch none; "
          f"{len(red['identical_kill_sets'])} groups with identical kill sets")
    sym = symmetry.run(gold, tests, f2p)
    report["symmetry"] = sym
    print(f"[{'PASS' if sym['ok'] else 'FAIL'}] symmetry ({sym['status']}): "
          f"{sym.get('renamed_count', 0)} locals renamed, failing tests {sym['failing'][:5]}")
    for s in m["survivors"]:
        print(f"       survived {s['id']} {s['file']}:{s['line']} {s['operator']}: {s['before']!r} -> {s['after']!r}")
    ab = ablate.run(gold, tests, rules, f2p)
    report["ablation"] = ab["per_rule"]
    for r, row in ab["per_rule"].items():
        print(f"       rule {r}: {row['status']}")
    cov = oracle.changed_line_coverage(gold, tests)
    report["coverage"] = cov
    print(f"[INFO] changed-line coverage: {cov['covered']}/{cov['executable']}")
    d = write_task(slug, instruction=instruction, gold_patch=gold, test_text=test_file.read_text(),
                   f2p=f2p, p2p=p2p, area="fixture", shape="fixture", description=f"fixture {slug}",
                   difficulty="easy", model="hand-written", out_root=ROOT / "build")
    ok, out = lint(d)
    print(f"[{'PASS' if ok else 'FAIL'}] harbor lint" + ("" if ok else f"\n{out}"))
    rp = probes.run_reward_probes(d, gold, ablate.partial_patches(ab, len(f2p)))
    report["reward_probes"] = rp
    print(f"[{'PASS' if rp['ok'] else 'FAIL'}] reward probes: {json.dumps(rp)}")
    twin = probes.make_impossible_twin(test_file.read_text(), {x.split("::")[-1].split("[")[0] for x in f2p})
    if twin:
        tv = probes.verify_impossible_twin({test_filename(slug): twin[0]}, gold, twin[1])
        report["impossible_twin"] = {"flipped_test": twin[1], **tv}
        print(f"[{'PASS' if tv['ok'] else 'FAIL'}] impossible twin (flipped {twin[1]})")
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / f"check-{slug}.json").write_text(json.dumps(report, indent=1, default=str))
    print(f"evidence written to evidence/check-{slug}.json, package at {d}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m factory", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--tasks", type=int, default=5)
    r.add_argument("--candidates", type=int, default=0, help="max candidates (default 2x tasks)")
    r.add_argument("--seed", type=int, default=7); r.add_argument("--harbor", action="store_true")
    r.add_argument("--replay-only", action="store_true")
    r.add_argument("--adaptive", action="store_true",
                   help="order cells with a UCB1 bandit learned from past runs (reinforcement learning)")
    r.add_argument("--agent-zone", action="store_true",
                   help="M70: keep a task only if the real agent (terminus-2 + Haiku) scores <= 0.9 on it")
    r.add_argument("--attempts", type=int, default=2, help="agent attempts per task with --agent-zone")
    r.add_argument("--hidden-paths", action="store_true",
                   help="M72: each task must also work through 3+ existing click functions the spec never "
                        "names (the writer gets the map, the agent must read the code)")
    r.add_argument("--stage", default="", help="write tasks here instead of tasks/ (e.g. build/hard-batch)")
    c = sub.add_parser("check"); c.add_argument("fixture")
    c.add_argument("--min-tests", type=int, default=10); c.add_argument("--quick", action="store_true")
    b = sub.add_parser("bakeoff"); b.add_argument("--models", required=True)
    be = sub.add_parser("bench"); be.add_argument("--models", required=True)
    be.add_argument("--trials", type=int, default=1, help="tries per task and model (for pass^k)")
    mx = sub.add_parser("matrix"); mx.add_argument("--dirs", nargs="*", help="task dirs (default: tasks/*)")
    sub.add_parser("report"); sub.add_parser("doctor")
    ev = sub.add_parser("evolve"); ev.add_argument("evidence", help="evidence/<run>-<task>.json of an accepted task")
    ev.add_argument("--select", choices=["solver", "agent"], default="solver",
                    help="agent = keep the offspring only if Harbor's terminus-2 agent does worse (M55)")
    ev.add_argument("--attempts", type=int, default=2, help="terminus-2 attempts on the offspring")
    ev.add_argument("--stage", default="", help="write offspring here instead of tasks/ (default build/evolve)")
    asm = sub.add_parser("assemble"); asm.add_argument("task_a"); asm.add_argument("task_b")
    asm.add_argument("evidence_a"); asm.add_argument("evidence_b")
    ir = sub.add_parser("init-repo", help="clone ANY GitHub Python repository and write its profile")
    ir.add_argument("url"); ir.add_argument("--ref", default="", help="tag or commit (default: newest tag)")
    ir.add_argument("--name", default="", help="profile name (default: repository name)")
    ce = sub.add_parser("cells"); ce.add_argument("--tasks", type=int, default=5); ce.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)

    if args.cmd == "check":
        return cmd_check(args)
    if args.cmd == "init-repo":
        from .profile import init_repo
        prof = init_repo(args.url, args.ref, args.name)
        print(f"profile written: profiles/{prof.name}.json")
        print(f"  repository  {prof.repo_name} at {prof.base_tag} ({prof.base_commit[:12]})")
        print(f"  package     {prof.package} in {prof.src}/, tests in {prof.tests_dir}/, licence {prof.license}")
        print(f"  areas       {', '.join(prof.areas)}")
        print("next:")
        print(f"  FACTORY_PROFILE={prof.name} python -m factory doctor")
        print(f"  FACTORY_PROFILE={prof.name} python -m factory run --tasks 5 --candidates 10")
        return 0
    if args.cmd == "doctor":
        from .doctor import main as doctor
        return doctor()
    if args.cmd == "evolve":
        from .pipeline import Factory
        kw = {}
        if args.select == "agent":
            from .report import agent_runs
            slug = json.loads(Path(args.evidence).read_text())["proposal"]["slug"]
            kw = {"select": "agent", "attempts": args.attempts,
                  "parent_agent": (agent_runs().get(slug) or {}).get("reward")}
        stage = Path(args.stage) if args.stage else ROOT / "build" / "evolve"
        d = Factory(Settings(), tasks_root=stage).evolve(Path(args.evidence), **kw)
        print(f"offspring: {d}")
        return 0 if d else 1
    if args.cmd == "assemble":
        from .assemble import assemble
        res = assemble(Path(args.task_a), Path(args.task_b), Path(args.evidence_a), Path(args.evidence_b))
        print(json.dumps({k: v for k, v in res.items() if k != "proposal"}, indent=1))
        return 0 if res.get("ok") else 1
    if args.cmd == "cells":
        from .matrix import pick_cells
        for cell in pick_cells(args.tasks, args.seed):
            print(f"{cell.area:<11} x {cell.shape}")
        return 0
    if args.cmd == "run":
        from .matrix import AREAS, SHAPES, pick_cells
        from .pipeline import Factory
        from .report import build
        s = Settings()
        s.replay_only = s.replay_only or args.replay_only
        n_cand = args.candidates or 2 * args.tasks
        # extra candidates reuse the grid with a shifted seed, keeping rows/columns varied;
        # a batch holds at most as many cells as fit without a repeated row or column
        # (3 Dec 2026 review: a repository with 5 areas crashed on a batch of 6)
        per_batch = min(len(AREAS), len(SHAPES))
        cells, seed = [], args.seed
        while len(cells) < n_cand:
            cells += pick_cells(min(per_batch, n_cand - len(cells)), seed)
            seed += 1000
        if args.adaptive:
            from .science import ucb_order
            cells = ucb_order(cells)
            print("  UCB1 bandit order:", ", ".join(f"{c.area} x {c.shape}" for c in cells[:args.tasks]))
        f = Factory(s, tasks_root=Path(args.stage) if args.stage else None)
        f.agent_zone, f.agent_attempts = args.agent_zone, args.attempts
        f.hidden_paths = args.hidden_paths
        f.run(cells, args.tasks, run_harbor=args.harbor, seed=args.seed)
        print(f"report: {build()}")
        return 0
    if args.cmd == "bakeoff":
        from .measure import save, solve
        sample = ROOT / "samples" / "click-intrange-step"
        out = EVIDENCE / "bakeoff.json"
        # keep earlier results for models not re-run now (re-run one model without losing the rest)
        old_rows = json.loads(out.read_text()).get("results", []) if out.exists() else []
        rows = [solve(m, sample, ["src/click/types.py"]) for m in _models(args.models)]
        new_names = {r["model"] for r in rows}
        rows += [r for r in old_rows if r["model"] not in new_names]
        for row in sorted(rows, key=lambda x: (x.get("unavailable", False), -x["reward"],
                                               -x.get("feature_tests_passed", 0))):
            if row.get("unavailable"):
                detail = "UNAVAILABLE (server busy / rate limit, not a coding score)"
            elif "feature_tests_total" in row:
                detail = (f"new tests {row['feature_tests_passed']}/{row['feature_tests_total']}, "
                          f"old tests broken {row.get('regression_tests_broken', 0)} "
                          f"{row.get('broken_examples', [])[:2]}")
            else:
                detail = row.get("error", "")[:80]
            print(f"{row['model']:<55} reward={row['reward']:.3f} {detail}")
        save({"task": sample.name, "results": rows}, out)
        return 0
    if args.cmd == "bench":
        from .measure import bench, save
        dirs = sorted(d for d in TASKS.iterdir() if (d / "task.toml").exists())
        res = bench(_models(args.models), dirs, trials=args.trials)
        save(res, EVIDENCE / "bench.json")
        print(json.dumps({"per_model": res["per_model"], "per_task": res["per_task"],
                          "paired": res["paired"]}, indent=1, default=str))
        return 0
    if args.cmd == "matrix":
        from .measure import cross_matrix, save
        dirs = [Path(d) for d in args.dirs] if args.dirs else sorted(
            d for d in TASKS.iterdir() if (d / "task.toml").exists())
        res = cross_matrix(dirs)
        save(res, EVIDENCE / "cross_matrix.json")
        print(json.dumps(res, indent=1))
        return 0
    if args.cmd == "report":
        from .report import build
        print(build())
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
