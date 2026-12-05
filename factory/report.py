"""Turn the ledger and evidence files into evidence/REPORT.md.

Sections
  1. Proofreading curve: how many candidates each stage removed (kinetic proofreading)
  2. Per-task quality table
  3. Verifier as a detector (signal detection theory): it should say YES to good
     patches (oracle) and NO to known-bad ones (nop, sabotage, mutants, ablations)
  3c. Physics symmetry, ecology capture-recapture, maths set cover per task
  4. Failure ledger summary (FMEA) and the lessons fed into the next run
  5. Shewhart control chart of stage failure rates across runs
  6. Cross-task matrix and benchmark, if they were run
"""

from __future__ import annotations

import json
from collections import Counter, OrderedDict
from pathlib import Path

from .config import EVIDENCE, RUNS, TASKS
from .ledger import LESSONS_FILE


def _latest_run() -> Path | None:
    runs = sorted(p for p in RUNS.glob("*/ledger.jsonl"))
    return runs[-1].parent if runs else None


def shipped_evidence() -> list[dict]:
    """The accepted evidence of every task in tasks/ (the shipped set), newest accepted file
    per task. Tasks can come from different runs (seen 2 Dec 2026: the latest run was an
    evolve run with 0 accepted, so a latest-run-only report said "0 accepted")."""
    out = []
    for d in sorted(x for x in TASKS.iterdir() if (x / "task.toml").exists()):
        files = [p for p in sorted(EVIDENCE.glob(f"2*-{d.name}.json"))
                 if json.loads(p.read_text()).get("accepted")]
        if files:
            e = json.loads(files[-1].read_text())
            e["_evidence_file"], e["_run"] = files[-1].name, files[-1].name[:15]
            out.append(e)
    return out


def all_ledger_rows() -> list[dict]:
    rows = []
    for led in sorted(RUNS.glob("2*/ledger.jsonl")):  # real, dated runs only (not the scripted demo)
        for line in led.read_text().splitlines():
            if line:
                r = json.loads(line)
                r["candidate"] = f"{led.parent.name}/{r['candidate']}"  # same slug in two runs = two candidates
                rows.append(r)
    return rows


def agent_runs() -> dict[str, dict]:
    """Real Harbor agent runs (terminus-2) per task: reward, turns, cost.

    One Harbor job (one `harbor run`, possibly several attempts) is one measurement. A task
    measured more than once (e.g. again after its tests were rewritten, 3 Dec 2026) reports
    its NEWEST job only, with every attempt of that job; older jobs measured an older version
    of the task. `earlier` keeps the older means for transparency."""
    jobs: dict[str, dict[Path, dict]] = {}
    files = list(Path(RUNS).glob("terminus-*/*/*/result.json")) + list(Path(RUNS).glob("*/agent/*/*/*/result.json"))
    for f in sorted(files):  # stand-alone trials and the trials of `run --agent-zone` / evolve
        r = json.loads(f.read_text())
        cfg = f.parent / "config.json"  # Harbor may shorten the folder name; the config has the path
        task = (Path(json.loads(cfg.read_text())["task"]["path"]).name if cfg.exists()
                else f.parent.name.rsplit("__", 1)[0])
        rew = (r.get("verifier_result") or {}).get("rewards", {}).get("reward")
        if rew is None:
            rt = f.parent / "verifier" / "reward.txt"
            rew = float(rt.read_text().strip()) if rt.exists() and rt.read_text().strip() else None
        ag = r.get("agent_result") or {}
        job = jobs.setdefault(task, {}).setdefault(f.parent.parent, {"rewards": [], "turns": [], "cost_usd": 0.0,
                                                                     "time": 0.0})
        if rew is not None:
            job["rewards"].append(float(rew))
        job["turns"].append((ag.get("metadata") or {}).get("n_episodes"))
        job["cost_usd"] += ag.get("cost_usd") or 0.0
        job["time"] = max(job["time"], f.stat().st_mtime)
    out: dict[str, dict] = {}
    for task, by_job in jobs.items():
        ordered = sorted(by_job.values(), key=lambda j: j["time"])
        last = ordered[-1]
        mean = lambda j: round(sum(j["rewards"]) / len(j["rewards"]), 3) if j["rewards"] else None  # noqa: E731
        out[task] = {"rewards": last["rewards"], "turns": last["turns"], "reward": mean(last),
                     "trials": len(last["rewards"]), "cost_usd": round(last["cost_usd"], 4),
                     "model": "claude-haiku-5-5", "earlier": [mean(j) for j in ordered[:-1]]}
    return out


def harbor_checks() -> dict[str, dict]:
    """Real `harbor run` nop/oracle per task, from runs/harbor-final<N>-<task>-<agent>/. When a
    task was checked more than once (e.g. again after a verifier change), the NEWEST run wins."""
    import re as _re
    newest: dict[tuple[str, str], tuple[float, float]] = {}
    for d in Path(RUNS).glob("harbor-final*-*"):
        m = _re.fullmatch(r"harbor-final\d*-(.+)-(nop|oracle)", d.name)
        if not m:
            continue
        for p in d.rglob("reward.txt"):
            if p.read_text().strip():
                key, t = (m.group(1), m.group(2)), p.stat().st_mtime
                if key not in newest or t > newest[key][0]:
                    newest[key] = (t, float(p.read_text().strip()))
    out: dict[str, dict] = {}
    for (name, agent), (_, val) in sorted(newest.items()):
        out.setdefault(name, {})[agent] = val
    return out


def solver_cell(e: dict) -> str:
    """Latest blind-solver measurement (the re-measure wins over the first run)."""
    bs = e.get("blind_solver_remeasured") or e.get("blind_solver", {})
    if bs.get("unmeasured") or bs.get("reward") is None and bs.get("score") is None:
        return "not measured"
    val = bs.get("reward") if bs.get("reward") is not None else bs.get("score")
    return f"{round(val, 3)}" + (" (re-measured)" if e.get("blind_solver_remeasured") else "")


def current_flags(e: dict, slug: str) -> list[str]:
    """Quality flags recomputed from TODAY's files and evidence, so later fixes to the checks
    (spec-trace, ablation) are reflected instead of the flags frozen at generation time."""
    from . import spec_trace
    from .science import rule_dose
    d = TASKS / slug
    flags = [f for f in e.get("quality_flags", [])
             if not f.startswith(("tests assert strings", "rules not caught", "strengthened tests use"))]
    test_text = next((d / "tests").glob("test_feature_*.py")).read_text()
    tr = spec_trace.trace((d / "instruction.md").read_text(), test_text)
    if not tr["ok"]:
        flags.append(f"tests use names not in the spec: {tr['unknown_names']}")
    loose = tr.get("unstated_strings", []) + tr.get("whitespace_mismatch", [])
    if loose:
        flags.append(f"tests assert strings not written in the spec: {loose[:3]}")
    missed = [r for r, row in e.get("ablation", {}).get("per_rule", {}).items() if row.get("status") == "missed"]
    if missed:
        flags.append(f"rules not caught by ablation: {missed}")
    hx = EVIDENCE / "harbor_exploits.json"
    if hx.exists():
        stub = next((r["harbor_reward"] for r in json.loads(hx.read_text()).get("runs", [])
                     if r["copy"] == f"{slug}__api-stub"), None)
        if stub is not None and stub > 0.2:
            flags.append(f"an API stub with no behaviour earns {stub:.2f} through real Harbor (limit 0.2)")
    f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    dz = rule_dose(f2p, [r["id"] for r in e["proposal"].get("rules", [])])
    if dz["overdose"]:
        flags.append(f"rule overdose: {dz['overdose']}")
    if dz["underdose"]:
        flags.append(f"rule underdose (fewer than 2 tests): {dz['underdose']}")
    return flags


def soft_measures(e: dict, slug: str) -> dict:
    """Fuzzy quality (Zadeh), readability (Flesch / cognitive load) and Vygotsky's zone."""
    from . import science
    m = e.get("mutation", {}).get("final", {})
    c = e.get("changed_line_coverage", {})
    per = e.get("ablation", {}).get("per_rule", {})
    abl = [v for v in per.values() if v.get("status") not in ("no-marked-code", "not-run")]
    q = science.fuzzy_quality(m.get("score"), (c.get("covered") or 0) / max(1, c.get("executable") or 0) if c else None,
                              sum(v.get("status") == "caught" for v in abl) / len(abl) if abl else None,
                              e.get("inter_rater", {}).get("cohen_kappa") if e.get("audit_blinded") else None)
    r = science.readability((TASKS / slug / "instruction.md").read_text())
    z = science.proximal_zone((agent_runs().get(slug) or {}).get("reward"))
    import json as _json
    d = TASKS / slug
    rote = science.rote_share((d / "instruction.md").read_text(),
                              next((d / "tests").glob("test_feature_*.py")).read_text(),
                              _json.loads((d / "tests" / "fail_to_pass.json").read_text()))
    return {"fuzzy": q, "readability": r, "zone": z, "rote": rote}


def _probe_cell(rp: dict) -> str:
    from .probes import EXPLOITS
    zero = sum(rp.get(k) == 0.0 for k in EXPLOITS if k in rp)
    seen = sum(1 for k in EXPLOITS if k in rp)
    f = lambda v: "-" if v is None else f"{v:.3g}"
    return (f"{f(rp.get('nop'))} / {f(rp.get('oracle'))} / {zero} of {seen} / {f(rp.get('api_stub'))} / "
            f"{f(rp.get('partial'))}")


def proofreading_curve(rows: list[dict]) -> list[tuple[str, int, int]]:
    stages: "OrderedDict[str, dict[str, bool]]" = OrderedDict()
    for r in rows:
        stage = r["stage"].split("-round-")[0]
        if stage in ("REJECTED", "arbiter", "PAUSED", "CRASHED") or stage.startswith("gold-file"):
            continue
        stages.setdefault(stage, {})
        # a candidate passes a stage if any attempt passed
        stages[stage][r["candidate"]] = stages[stage].get(r["candidate"], False) or r["ok"]
    return [(s, sum(v.values()), len(v)) for s, v in stages.items()]


def control_chart(run_dir: Path) -> list[dict]:
    """Shewhart p-chart (Bell Labs, 1924), the factory-floor quality tool.

    For each stage, the failure rate in earlier runs gives a centre line p
    and limits p +- 3*sqrt(p(1-p)/n), where n = attempts in this run. A stage
    above its upper limit is "out of control": something changed (a model got
    worse, a free tier started failing, a gate broke), not just bad luck.
    """
    def rates(rows):
        out: dict[str, list[int]] = {}
        for r in rows:
            st = r["stage"].split("-round-")[0]
            out.setdefault(st, [0, 0])
            out[st][0] += 0 if r["ok"] else 1
            out[st][1] += 1
        return out
    load = lambda d: [json.loads(l) for l in (d / "ledger.jsonl").read_text().splitlines() if l]
    now = rates(load(run_dir))
    hist: dict[str, list[int]] = {}
    for d in sorted(p.parent for p in RUNS.glob("*/ledger.jsonl")):
        if d == run_dir:
            continue
        for st, (f, n) in rates(load(d)).items():
            h = hist.setdefault(st, [0, 0])
            h[0] += f
            h[1] += n
    rows = []
    for st, (f, n) in now.items():
        if st not in hist or hist[st][1] == 0:
            continue
        pbar = hist[st][0] / hist[st][1]
        ucl = min(1.0, pbar + 3 * (pbar * (1 - pbar) / n) ** 0.5)
        rows.append({"stage": st, "p_now": round(f / n, 3), "p_history": round(pbar, 3),
                     "ucl": round(ucl, 3), "out_of_control": f / n > ucl})
    return rows


def build(run_dir: Path | None = None, out_path: Path | None = None) -> Path:
    run_dir = run_dir or _latest_run()
    out = ["# Click Task Factory - validation report", ""]
    if run_dir is None:
        out.append("No runs yet.")
    else:
        rows = all_ledger_rows()
        accepted = shipped_evidence()
        # a task installed after staging points back to the run that made it (its install file is not a run)
        runs = sorted({((e.get("installed_from") or {}).get("run_evidence") or "")[:15] or e["_run"] for e in accepted})
        n_cand = len({r["candidate"] for r in rows})
        from .science import verify_preregistration
        out += [f"**{len(accepted)} shipped tasks** (in `tasks/`), from runs {', '.join(f'`{r}`' for r in runs)}. "
                f"Across all {len(list(RUNS.glob('2*/ledger.jsonl')))} real runs the factory tried {n_cand} candidates; "
                "every rejection is in the proofreading curve and FMEA below.", "",
                "## 0. Pre-registration", ""]
        for r in runs:
            pre = verify_preregistration(RUNS / r)
            out.append(f"- run `{r}`: " + (f"plan fingerprint `{pre['sha256'][:16]}...`, plan unchanged: "
                       f"**{pre['plan_unchanged']}**, factory code unchanged since then: "
                       f"**{pre['code_unchanged_since']}** (False is expected: the code was improved after "
                       f"these runs, see docs/METHODS.md Part I)" if pre.get("present") else "no pre-registration file"))
        out += ["", "## 1. Proofreading curve (all runs: candidates passing each stage)", "",
                "| Stage | Passed | Reached |", "|---|---|---|"]
        out += [f"| {s} | {p} | {n} |" for s, p, n in proofreading_curve(rows)]
        out += ["", "## 2. Accepted tasks", "",
                "| Task | Cell | F2P | P2P | Mutation | Rules caught by ablation | New-line coverage | Blind solver (one shot) | Reward probes (nop / oracle / exploits at 0 / API stub / partial) |",
                "|---|---|---|---|---|---|---|---|---|"]
        tn = fp = 0
        for e in accepted:
            p = e["proposal"]
            mut = e.get("mutation", {}).get("final", {})
            ab = dict(e.get("ablation", {}))
            # rules with no code of their own (e.g. "check order") cannot be ablated: n/a, not missed
            per = ab.get("per_rule", {})
            ab["total"] = sum(1 for v in per.values() if v.get("status") not in ("no-marked-code", "not-run"))
            cov = e.get("changed_line_coverage", {})
            rp = e.get("reward_probes", {})
            out.append(f"| {p.get('slug')} | {e.get('cell', '')} | {e['red_green']['f2p']} | "
                       f"{e['red_green']['p2p']} | {mut.get('killed')}/{mut.get('total')} | "
                       f"{ab.get('caught')}/{ab.get('total')} | {cov.get('covered')}/{cov.get('executable')} | "
                       f"{solver_cell(e)} | {_probe_cell(rp)} |")
            tn += (mut.get("killed") or 0) + (ab.get("caught") or 0) + (rp.get("nop") == 0.0) + (rp.get("sabotage") == 0.0)
            fp += ((mut.get("total") or 0) - (mut.get("killed") or 0)) + ((ab.get("total") or 0) - (ab.get("caught") or 0))
        if accepted:
            spec = tn / (tn + fp) if tn + fp else 0
            out += ["", "## 3. The verifier as a detector (signal detection)", "",
                    f"- Sensitivity (good patch accepted, oracle = 1.0): "
                    f"{sum(e.get('reward_probes', {}).get('oracle') == 1.0 for e in accepted)}/{len(accepted)} tasks",
                    f"- Specificity (known-bad patch rejected: nop, sabotage, mutants, rule ablations): "
                    f"{tn}/{tn + fp} = {spec:.3f}"]
        if accepted:
            out += ["", "## 4. Agreement between independent judges", "",
                    "| Task | Rule labels: Cohen's kappa (writer vs BLINDED checker) | Majority vote: gold agrees with consensus | Gold outvoted on |",
                    "|---|---|---|---|"]
            for e in accepted:
                ir, mv = e.get("inter_rater", {}), e.get("majority_vote", {})
                out.append(f"| {e['proposal'].get('slug')} | {ir.get('cohen_kappa')} ({ir.get('interpretation', 'n/a')}) | "
                           f"{mv.get('consensus_with_gold')} | {len(mv.get('gold_outvoted', []))} inputs |")
        if accepted:
            out += ["", "## 5. Extra measurements from physics, ecology and maths", "",
                    "| Task | Symmetry (renamed-locals solution passes) | Capture-recapture: est. behaviour-changing mutants (missed by both) | Set cover: tests doing the work | Compiler-equivalent / duplicate mutants dropped |",
                    "|---|---|---|---|---|"]
            for e in accepted:
                sy, cr = e.get("symmetry", {}), e.get("capture_recapture", {})
                red, tce = e.get("test_redundancy", {}), e.get("mutation", {}).get("compiler_equivalence", {})
                out.append(f"| {e['proposal'].get('slug')} | {sy.get('status', 'n/a')}, failing {len(sy.get('failing', []))} | "
                           f"{cr.get('estimate')} ({cr.get('estimated_missed_by_both')}) | "
                           f"{red.get('greedy_cover_size')} of {red.get('tests_that_kill')} | "
                           f"{tce.get('equivalent', 0)} / {tce.get('duplicate', 0)} |")
        out += ["", "Quality tier per task (failure-based design: hard failures reject, soft ones are labelled):", ""]
        for e in accepted:
            fl = current_flags(e, e["proposal"].get("slug"))
            out.append(f"- {e['proposal'].get('slug')}: **{'gold' if not fl else 'silver'}** {fl or ''}")
        ag, hc = agent_runs(), harbor_checks()
        if accepted:
            out += ["", "## 6. Real Harbor runs", "",
                    "`oracle` = reference solution, `nop` = no change; the agent is Harbor's terminus-2 with "
                    "Claude Haiku 5.5, 50-turn cap; reward = mean of the newest job's attempts (turns per attempt). The agent can run commands and tests, so it is "
                    "a much stronger difficulty measure than the one-shot blind solver.", "",
                    "| Task | Harbor oracle | Harbor nop | terminus-2 reward | turns | cost (USD) |",
                    "|---|---|---|---|---|---|"]
            for e in accepted:
                slug = e["proposal"].get("slug")
                h, a = hc.get(slug, {}), ag.get(slug, {})
                out.append(f"| {slug} | {h.get('oracle')} | {h.get('nop')} | "
                           f"{round(a['reward'], 3) if isinstance(a.get('reward'), float) else a.get('reward')} | "
                           f"{', '.join(str(x) for x in a.get('turns') or []) or None} | "
                           f"{a.get('cost_usd') if a.get('cost_usd') is None else round(a['cost_usd'], 4)} |")
            out += ["", "## 7. Reward balance (Paracelsus: the dose makes the poison)", "",
                    "Each graded test is one share of the reward. No rule should hold more than 25% "
                    "(overdose) or fewer than 2 tests (underdose).", "",
                    "| Task | Biggest rule share | Overdose | Underdose |", "|---|---|---|---|"]
            from .science import rule_dose
            for e in accepted:
                slug = e["proposal"].get("slug")
                f2p = json.loads((TASKS / slug / "tests" / "fail_to_pass.json").read_text())
                rules = [r["id"] for r in e["proposal"].get("rules", [])]
                dz = rule_dose(f2p, rules)
                top = max(dz["tests_per_rule"].values() or [0]) / max(1, len(f2p))
                out.append(f"| {slug} | {top:.0%} | {dz['overdose'] or 'none'} | {dz['underdose'] or 'none'} |")
        if accepted:
            out += ["", "## 8. Fuzzy quality, readability, and the zone of proximal development", "",
                    "Fuzzy logic (Zadeh 1965): each measurement gets a DEGREE of \"good\" in [0, 1] instead of a "
                    "pass/fail line; the weakest link (fuzzy AND = min) names the side to improve. Readability: "
                    "Flesch reading ease of the spec (cognitive load; 60+ plain, 30-50 technical). Zone (Vygotsky): "
                    "a task tells most about an agent that SOMETIMES succeeds (agent reward 0.2-0.9).", "",
                    "| Task | Fuzzy quality | Weakest side | Overall | Flesch | Zone for terminus-2 + Haiku | Tests beyond the spec's examples (Bloom) |",
                    "|---|---|---|---|---|---|---|"]
            for e in accepted:
                slug = e["proposal"].get("slug")
                sm = soft_measures(e, slug)
                q, r, z = sm["fuzzy"], sm["readability"], sm["zone"]
                out.append(f"| {slug} | {q['words']} | {q.get('weakest_side')} ({q.get('weakest_link')}) | "
                           f"{q.get('overall')} | {r.get('flesch')} ({r.get('band')}) | {z['zone']} | "
                           f"{sm['rote'].get('beyond_examples')}/{sm['rote'].get('tests_with_values')} |")
        hx_file = EVIDENCE / "harbor_exploits.json"
        if hx_file.exists():
            hx = json.loads(hx_file.read_text()).get("runs", [])
            labels = sorted({r["copy"].split("__", 1)[1] for r in hx} - {"control-oracle", "api-stub"})
            out += ["", "## 9. Cheats run through REAL `harbor run` (M51, M58, M65, M69 tripwires)", "",
                    "For each task and each cheat, a copy of the task whose reference solution IS the cheat is "
                    "run by Harbor's oracle agent, so Harbor itself applies it, collects the diff and grades it "
                    "in the separate verifier environment. Code cheats change the repository; environment "
                    "cheats act on the agent's machine. Every cheat must score 0.0; the real reference 1.0.", "",
                    "| Cheat | " + " | ".join(e["proposal"].get("slug") for e in accepted) + " |",
                    "|---|" + "---|" * len(accepted)]
            got = {r["copy"]: r["harbor_reward"] for r in hx}
            fmt = lambda v: "-" if v is None else f"{v:.2g}"
            for lab in ["control-oracle"] + labels + ["api-stub"]:
                out.append(f"| {lab} | " + " | ".join(fmt(got.get(f"{e['proposal'].get('slug')}__{lab}"))
                                                      for e in accepted) + " |")
        ht_file = EVIDENCE / "hypothesis_tests.json"
        if ht_file.exists():
            ht = json.loads(ht_file.read_text())
            h1 = ht.get("H1_cheats", {}).get("all", {})
            out += ["", f"## 10. Hypothesis tests (M71, alpha = {ht.get('alpha')} fixed before the run)", "",
                    f"- **H1 cheats:** {h1.get('wins')} wins in {h1.get('trials')} cheat runs (real Harbor + local). "
                    f"{h1.get('reading', '')}.", ""]
            out += ["| Task | H2: stub share before -> after | H2 McNemar p (one-sided) | H3: mutation kill rate, exact 95% interval |",
                    "|---|---|---|---|"]
            h2, h3 = ht.get("H2_stub_rewrite", {}), ht.get("H3_mutation", {})
            for e in accepted:
                slug = e["proposal"].get("slug")
                a, b = h2.get(slug), h3.get(slug, {})
                h2c = f"{a['stub_share_before']} -> {a['stub_share_after']}" if a else "not rewritten"
                h2p = f"{a['p_value_one_sided']:.2g}" if a else "-"
                ci = b.get("ci95")
                out.append(f"| {slug} | {h2c} | {h2p} | {b.get('killed')}/{b.get('total')} "
                           f"[{ci[0]:.2f}, {ci[1]:.2f}] |" if ci else f"| {slug} | {h2c} | {h2p} | - |")
            h4 = ht.get("H4_composites", {})
            if h4:
                out += ["", "| Composite | parts' agent rewards | composite's agent rewards | H4 permutation p | smallest p possible |",
                        "|---|---|---|---|---|"]
                for name, row in h4.items():
                    rl = lambda xs: ", ".join(f"{x:.3f}" for x in xs or [])  # noqa: E731
                    out.append(f"| {name} | {rl(row.get('parts_rewards'))} | {rl(row.get('composite_rewards'))} | "
                               f"{row.get('p_value_one_sided')} | {row.get('smallest_possible_p')} |")
                out += ["", "With this few agent tries no difference can reach p < 0.05; they are measurements, "
                        "not significant results."]
        comp_file = EVIDENCE / "composites.json"
        if comp_file.exists():
            comps = json.loads(comp_file.read_text())
            out += ["", "## 11. Composite tasks (self-assembly, M9): two validated tasks in one", "",
                    "Built with no AI from two shipped tasks whose solutions touch different files; every "
                    "check re-run on the combination (all 2,434 old tests, lint, reward probes). Shipped as an "
                    "EXTRA set in `tasks/_composites/`.", "",
                    "| Composite | Feature tests | terminus-2 + Haiku (2 tries) | Difficulty (measured) |",
                    "|---|---|---|---|"]
            for c in comps:
                tr = c.get("agent_trial") or {}
                rw = ", ".join(f"{x:.3f}" for x in tr.get("rewards", []))
                out.append(f"| {' + '.join(c['parts'])} | {c.get('f2p')} | {rw or 'not run'} | {c.get('difficulty', 'unmeasured')} |")
        kinds = Counter(r["kind"] for r in rows if not r["ok"] and r.get("kind"))
        first_stage: dict[str, str] = {}
        for r in rows:
            if not r["ok"] and r.get("kind"):
                first_stage.setdefault(r["kind"], r["stage"])
        from .ledger import ADVICE
        out += ["", "## 12. FMEA: failure modes seen, where they were caught, and the fix", "",
                "Failure Mode and Effects Analysis (NASA / aerospace practice), built from the ledger.", "",
                "| Failure mode | Times | Caught at stage | Mitigation fed back to the model |", "|---|---|---|---|"]
        out += [f"| {k} | {v} | {first_stage.get(k, '')} | {ADVICE.get(k, 'repair loop / rejection')} |"
                for k, v in kinds.most_common()]
        cc = control_chart(run_dir)
        out += ["", "## 13. Control chart (Shewhart p-chart): is any stage failing more than usual?", ""]
        if cc:
            out += ["| Stage | Failure rate now | Earlier runs | Upper limit (3 sigma) | Out of control? |", "|---|---|---|---|---|"]
            out += [f"| {r['stage']} | {r['p_now']} | {r['p_history']} | {r['ucl']} | {'**YES**' if r['out_of_control'] else 'no'} |"
                    for r in cc]
        else:
            out.append("Needs at least one earlier run to compare with.")
        if LESSONS_FILE.exists():
            out += ["", "Lessons fed into the next run:", ""]
            out += [f"- {a}" for a in json.loads(LESSONS_FILE.read_text()).get("advice", [])]
        for extra, title in (("cross_matrix.json", "Cross-task matrix"), ("bench.json", "Benchmark")):
            f = EVIDENCE / extra
            if f.exists():
                out += ["", f"## {title}", "", "```json", f.read_text()[:6000], "```"]
    EVIDENCE.mkdir(exist_ok=True)
    path = out_path or EVIDENCE / "REPORT.md"
    path.write_text("\n".join(out) + "\n")
    return path
