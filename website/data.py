"""Everything the website shows, read LIVE from the repository (nothing is copied by hand):
methods from docs/METHODS.md, tasks and certificates from tasks/, results from evidence/.
The only hand-written file is content.json (the flow narration and the method ranking)."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EV = ROOT / "evidence"
TASKS = ROOT / "tasks"
DOCS = {"README": ROOT / "README.md", "METHODS": ROOT / "docs" / "METHODS.md",
        "EXPLAINED": ROOT / "docs" / "EXPLAINED.md",
        "REPORT": EV / "REPORT.md"}


def _load(p: Path, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def profiles() -> list[str]:
    return sorted(p.stem for p in (ROOT / "profiles").glob("*.json"))


def task_names() -> list[str]:
    return sorted(d.name for d in TASKS.iterdir() if d.is_dir() and not d.name.startswith("_")
                  and (d / "task.toml").exists())


def _tidy(v: str) -> str:
    """Join wrapped prose lines, but keep tables and lists on their own lines (they need them)."""
    out: list[str] = []
    for line in v.strip().splitlines():
        t = line.strip()
        if out and t and not t.startswith(("|", "-", "*")) and not out[-1].startswith(("|", "-", "*")) and out[-1]:
            out[-1] += " " + t
        else:
            out.append(t)
    return "\n".join(out)


def methods() -> dict[str, dict]:
    """### Mnn. Title  ->  {title, fields{In one line: ...}, text}"""
    text = (ROOT / "docs" / "METHODS.md").read_text()
    index = {m: (field, typ) for m, field, typ in
             re.findall(r"^\| (M\d+) \| [^|]+\| ([^|]+)\| ([^|]+)\|$", text, flags=re.M)}
    out = {}
    parts = re.split(r"^### (M\d+)\. (.+)$", text, flags=re.M)
    for i in range(1, len(parts) - 2, 3):
        mid, title, body = parts[i], parts[i + 1].strip(), parts[i + 2]
        body = re.split(r"^## ", body, flags=re.M)[0].strip()  # stop at the next Part heading
        fields = dict(re.findall(r"^\*\*([^*]{2,40}):\*\*\s*(.+?)(?=\n\s*\n|\Z)", body, flags=re.M | re.S))
        f, t = index.get(mid, ("", ""))
        out[mid] = {"id": mid, "title": title, "field": f.strip(), "type": t.strip(),
                    "fields": {k.strip(): _tidy(v) for k, v in fields.items()}, "text": body}
    return out


def tasks() -> list[dict]:
    rows = []
    for name in task_names():
        d = TASKS / name
        toml = tomllib.loads((d / "task.toml").read_text())
        meta = toml.get("metadata", {})
        kw = toml.get("task", {}).get("keywords", [])  # [python, click, feature, <area>, <shape>]
        cert = _load(d / "certificate.json", {}) or {}
        f2p = _load(d / "tests" / "fail_to_pass.json", []) or []
        trial = cert.get("agent_trial_terminus2_haiku") or {}
        rows.append({
            "name": name, "description": toml.get("task", {}).get("description", ""),
            "difficulty": meta.get("difficulty", ""), "area": meta.get("area") or (kw[3] if len(kw) > 4 else ""),
            "shape": meta.get("shape") or (kw[4] if len(kw) > 4 else ""),
            "f2p": len(f2p), "p2p": cert.get("regression_tests"),
            "mutation": cert.get("mutation"), "coverage": cert.get("changed_line_coverage"),
            "ablation": cert.get("rule_ablation"), "harbor": cert.get("harbor"),
            "exploits": cert.get("harbor_exploit_runs") or {}, "agent": trial,
            "quality": (cert.get("fuzzy") or {}).get("words"), "readability": cert.get("readability"),
            "zone": (cert.get("zone") or {}).get("zone"), "rote": cert.get("rote"),
            "certified": bool(cert), "instruction": (d / "instruction.md").read_text()[:6000],
        })
    return rows


def composites() -> list[dict]:
    rows = _load(EV / "composites.json", []) or []
    return [{"task": r.get("task"), "parts": r.get("parts"), "f2p": r.get("f2p"), "ok": r.get("ok"),
             "agent": r.get("agent_trial") or r.get("agent")} for r in rows]


def funnel() -> dict:
    """Every evidence file, grouped by where it came from, with its real outcome.

    One file per candidate attempt, so this counts FILES: a task re-installed after a repair has two,
    two candidates with the same name share one, and most ideas rejected at the proposal stage write
    none (they are in the run logs). The two comparison runs share the writer's answers, so their
    candidates are the same ideas judged twice."""
    shipped = {}
    for d in TASKS.iterdir():
        c = _load(d / "certificate.json", {}) if d.is_dir() and not d.name.startswith("_") else {}
        if c:
            shipped[c.get("evidence_file", "")] = d.name
    names = set(shipped.values())
    compare_runs = {(_load(EV / "compare_writers.json", {}) or {}).get(k, {}).get("live", {}).get("run")
                    for k in (_load(HERE / "content.json", {}) or {}).get("public_cases", [])}
    for log in (ROOT / "runs").glob("compare_*.log"):
        m = re.search(r"^\s*run (\d{8}-\d{6}):", log.read_text(errors="replace"), flags=re.M)
        if m:
            compare_runs.add(m.group(1))
    groups: dict[str, dict[str, int]] = {}
    for f in sorted(EV.glob("2*.json")):
        e = _load(f, {}) or {}
        run, slug = f.stem[:15], f.stem[16:]
        if slug.endswith("-evo"):
            g = "Evolution attempts (a harder version of a shipped task)"
            kind = e.get("rejected_at") or next((x["kind"] for x in reversed(e.get("stages", [])) if x["stage"] == "REJECTED"), "")
            out = ("passed selection, but the parent stayed shipped (later rule: a real margin is required)"
                   if e.get("accepted") else {"not_harder": "offspring was not harder than its parent",
                                              "unmeasured": "offspring could not be measured",
                                              "red_green": "offspring failed red/green"}.get(kind, kind.replace("_", " ")))
        elif run in compare_runs:
            g = "Final comparison runs (5 + 5 candidates, the same writer answers judged by two checkers)"
            out = (e.get("rejected_at") or "accepted").replace("_", " ")
        elif not e.get("stages") or "accepted" not in e and not e.get("rejected_at"):
            g = "First test runs (2 Dec morning, before outcomes were recorded)"
            out = "no outcome recorded"
        else:
            g = "Main runs (the runs that made the shipped tasks)"
            kind = e.get("rejected_at") or ""
            if f.name in shipped:
                out = "shipped" + (" (installed after staging, labelled honestly)" if e.get("installed_from") else "")
            elif e.get("accepted"):
                out = "passed, but held back for weak tests (tasks/_reserve)"
            elif kind == "too_easy_for_agent":
                out = ("staged as too easy, later shipped (see the shipped row)" if slug in names
                       else "staged as too easy, not shipped")
            else:
                out = "rejected: " + kind.replace("_", " ")
        groups.setdefault(g, {})
        groups[g][out] = groups[g].get(out, 0) + 1
    order = ("Main", "Evolution", "Final", "First")
    return {g: dict(sorted(v.items(), key=lambda kv: -kv[1]))
            for g, v in sorted(groups.items(), key=lambda kv: next((i for i, o in enumerate(order) if kv[0].startswith(o)), 9))}


def _private(line: str) -> str:
    """No home-folder paths on the page (they contain the owner's user name)."""
    return line.replace(str(ROOT) + "/", "").replace(str(ROOT), ".").replace(str(Path.home()), "~")


def compare_cases() -> dict:
    """Writer x solver comparison: the judged results plus the live gate funnel from each log."""
    public = set((_load(HERE / "content.json", {}) or {}).get("public_cases", []))
    saved = {k: v for k, v in (_load(EV / "compare_writers.json", {}) or {}).items() if k in public}
    for log in sorted((ROOT / "runs").glob("compare_*.log")):
        case = log.stem[len("compare_"):]
        if "+" not in case or case not in public:  # only the comparison runs chosen for publication
            continue
        t = log.read_text(errors="replace")
        row = saved.setdefault(case, {})
        row["live"] = {
            "candidates_started": len(re.findall(r"^=== candidate", t, flags=re.M)),
            "rejected": [{"task": a, "why": b} for a, b in re.findall(r"\[FAIL\] (\S+) :: REJECTED \((\w+)\)", t)],
            "finished": bool(re.search(r"task\(s\) accepted ->", t)),
            "void_quota": "daily free quota" in t,  # a run killed by a free-tier limit measured nothing
            "run": (re.search(r"^\s*run (\d{8}-\d{6}):", t, flags=re.M) or [None, ""])[1],
            "tail": [_private(x) for x in t.strip().splitlines()[-12:]]}
    for case, row in saved.items():  # the real agent's scores on tasks that passed every gate
        run = (row.get("live") or {}).get("run")
        for f in sorted(EV.glob(f"{run}-*.json")) if run else []:
            e = _load(f, {}) or {}
            if e.get("agent_trial"):
                a = e["agent_trial"]
                row.setdefault("judged", {})[f.stem[len(run) + 1:]] = {
                    "judge": a.get("judge"), "rewards": a.get("rewards"), "difficulty": a.get("difficulty"),
                    "cost_usd": a.get("cost_usd"), "blind_solver": (e.get("blind_solver") or {}).get("reward"),
                    "majority_vote": (e.get("majority_vote") or {}).get("consensus_with_gold")}
    return saved


def everything() -> dict:
    content = _load(HERE / "content.json", {})
    ms = methods()
    src = content.get("sources", {})
    ranked = [{**ms.get(mid, {"id": mid, "title": "?"}), "rank": i + 1, "tier": tier, "why_rank": why,
               "source": (ms.get(mid, {}).get("fields") or {}).get("Source") or src.get(mid, "")}
              for i, (mid, tier, why) in enumerate(content["rank"])]
    ex = _load(EV / "harbor_exploits.json", {}) or {}
    runs = ex.get("runs", [])
    return {
        "flow": content["flow"], "phases": content.get("phases", []), "gate_line": content.get("gate_line", ""), "tiers": content["tiers"], "rank_rule": content["rank_rule"],
        "methods": ranked, "tasks": tasks(), "composites": composites(),
        "exploits": {"total": len(runs), "as_expected": sum(1 for r in runs if r.get("ok"))},
        "hypothesis": _load(EV / "hypothesis_tests.json", {}),
        "funnel": funnel(), "compare": compare_cases(),
        "spend": _load(ROOT / ".cache" / "spend.json", {}), "profiles": profiles(),
        "journeys": {n: journey(n) for n in task_names()}, "runs": runs_summary(),
        "story": content.get("story", {}),
        "docs": [k for k, f in DOCS.items() if f.exists()],  # a removed document simply disappears
        "walk": {n: walk(n) for n in task_names()},
        "simple": simple_case(),
        "draws": draws(),
    }


def draws(seeds: range = range(1, 31), most: int = 12) -> dict:
    """The cells `factory run --seed S --candidates N` tries, for the start of walk.html.
    Computed with the factory's own code (same batches as factory/__main__.py), so the page
    shows exactly what a real run would draw. Keyed "seed" -> {"N": [cells]}."""
    import sys
    sys.path.insert(0, str(ROOT))
    from factory.matrix import AREAS, SHAPES, pick_cells
    per = min(len(AREAS), len(SHAPES))
    out = {}
    for seed in seeds:
        out[str(seed)] = {}
        for n in range(1, most + 1):
            cells, s = [], seed
            while len(cells) < n:
                cells += pick_cells(min(per, n - len(cells)), s)
                s += 1000
            out[str(seed)][str(n)] = [f"{c.area} x {c.shape}" for c in cells]
    return out


SIMPLE = ("intrange-step-demo", ROOT / "samples" / "offline-demo-output" / "intrange-step-demo",
          EV / "offline-demo-intrange-step-demo.json")


def simple_case() -> dict:
    """The offline demo's task (IntRange gets a `step` option): a small, easy-to-follow example that
    went through every pipeline stage with saved (scripted) model answers, no key and no cost."""
    name, d, f = SIMPLE
    ev = _load(f, {}) or {}
    if not ev or not d.exists():
        return {}
    j = journey(name, d, ev)
    j["run"], j["evidence_file"] = "offline demo", f.name
    j["numbers"]["mutation"] = (ev.get("mutation") or {}).get("final")
    j["numbers"]["coverage"] = ev.get("changed_line_coverage")
    ab = (ev.get("ablation") or {}).get("per_rule") or {}
    j["numbers"]["ablation"] = {"caught": sum(1 for r in ab.values() if r.get("status") == "caught"),
                                "ablatable_rules": sum(1 for r in ab.values() if r.get("status") != "no-marked-code")}
    j["numbers"]["novel_on_main"] = ev.get("behaviour_novelty")
    j["plan"] = {"writer_model": "saved answers (scripted, no key)", "checker_model": "saved answers (scripted, no key)"}
    rp = ev.get("reward_probes") or {}
    area, shape = (ev.get("cell") or "types x grammar").split(" x ")
    task = {"name": name, "description": (ev.get("proposal") or {}).get("title", "").replace("`", ""),
            "area": area, "shape": shape, "difficulty": "not measured", "f2p": (ev.get("red_green") or {}).get("f2p"),
            "exploits": {k: v for k, v in rp.items() if isinstance(v, (int, float)) and not isinstance(v, bool)
                         and k not in ("oracle", "partial")}}
    return {"journey": j | {"simple": True}, "walk": walk(name, d), "task": task}


def walk(name: str, d: Path | None = None) -> dict:
    """Small real excerpts of one shipped task for the step-by-step demo page (walk.html):
    the spec's parts, what the answer changes, one hidden test and the certificate."""
    d = d or TASKS / name
    inst = (d / "instruction.md").read_text() if (d / "instruction.md").exists() else ""
    parts = dict(re.findall(r"^## Part \d+ - (.+?)\n(.*?)(?=^## |\Z)", inst, flags=re.M | re.S))
    rules = [(f"R{n}", t) for n, t in re.findall(r"^(\d+)\.\s+(.+)$", parts.get("Requirements", ""), flags=re.M)]
    patch = (d / "solution" / "patch.diff").read_text() if (d / "solution" / "patch.diff").exists() else ""
    files, cur = [], None
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            cur = {"path": line.split(" b/")[-1], "added": 0, "removed": 0}
            files.append(cur)
        elif cur and line.startswith("+") and not line.startswith("+++"):
            cur["added"] += 1
        elif cur and line.startswith("-") and not line.startswith("---"):
            cur["removed"] += 1
    added = [ln[1:] for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    tf = sorted((d / "tests").glob("test_feature_*.py"))
    tsrc = tf[0].read_text() if tf else ""
    tests = re.findall(r"^def (test_\w+)", tsrc, flags=re.M)
    m = re.search(r"^def test_\w+.*?(?=^def |^# -|\Z)", tsrc, flags=re.M | re.S)
    cert = _load(d / "certificate.json", {}) or {}
    toml = (d / "task.toml").read_text() if (d / "task.toml").exists() else ""
    bc = re.search(r'base_commit\s*=\s*"(\w+)"', toml)
    return {
        "title": inst.splitlines()[0].lstrip("# ") if inst else name,
        "why": parts.get("Why this is needed", "").strip()[:700],
        "build": parts.get("What to build", "").strip().split("\n\n")[0][:700],
        "rules": [{"id": r, "text": t.strip()[:220]} for r, t in rules][:20],
        "parts": list(parts),
        "out_of_scope": parts.get("Out of scope", "").strip()[:500],
        "files": files, "snippet": "\n".join(added[:22]),
        "test_names": tests, "test_sample": re.sub(r"(\n\s*@[^\n]*)+\s*$", "", (m.group(0).strip() if m else ""))[:900],
        "base_commit": bc.group(1) if bc else "",
        "certificate": {k: v[:16] for k, v in (cert.get("files_sha256") or {}).items()},
    }


# ---------------------------------------------------------------- one task's full story
STAGES = {  # pipeline stage -> (methods, what it checks, in plain words)
    "propose": (["M2", "M8", "M56", "M72"], "the idea: grounded in a real issue, new in click, every rule clear"),
    "gold": (["M5", "M6", "M4"], "the reference answer is written (plan first, one file per call) and is big enough"),
    "grow-spec": (["M50"], "the feature was too small, so real rules were added (never padding)"),
    "gold-file": (["M6"], "one file of the answer written in its own call"),
    "tests-static": (["M5", "M12"], "hidden tests written apart from the answer; guard tests capped at 20%"),
    "spec-trace": (["M15"], "every string and name a test checks is stated in the spec"),
    "red-green-regression": (["M11", "M42", "M43"], "in Docker: new tests fail on click, pass with the answer, ~2,400 old tests still pass"),
    "arbiter": (["M5"], "a failure was judged: is the answer, the tests or the spec wrong? only that part is repaired"),
    "mutation-round": (["M19", "M20", "M21"], "small bugs planted in the answer; the tests must catch them"),
    "api-stub": (["M64", "M68"], "an answer with the new names but no behaviour must earn almost nothing"),
    "capture-recapture": (["M45"], "estimate how many bugs the tests still cannot see"),
    "inter-rater": (["M17", "M52"], "two blinded judges agree on which rule each test checks"),
    "spec-audit": (["M16", "M52"], "a model from another family checks every test is justified by the spec"),
    "blind-solver": (["M30", "M49"], "a model solves from the spec alone: a first difficulty signal and a trap check"),
    "majority-vote": (["M26"], "independent versions vote on the right behaviour"),
    "hygiene": (["M18"], "the spec does not leak the answer's code"),
    "stability": (["M14"], "every result repeats: no flaky test"),
    "three-state": (["M13"], "apply, remove, apply again: the tests follow the feature"),
    "novelty-upstream": (["M59"], "the feature does not already exist on upstream main"),
    "symmetry": (["M44"], "renaming local variables does not change any result"),
    "ablation": (["M24"], "remove one rule's code: that rule's tests must fail"),
    "coverage": (["M25"], "the tests run every changed line"),
    "harbor-lint": (["M29"], "Harbor's own checker accepts the package"),
    "reward-probes": (["M27", "M51", "M69", "M28"], "nop 0, answer 1, every cheat 0, half an answer gets part credit, impossible twin"),
    "quality-tier": (["M60", "M39"], "hard failures reject, soft ones lower the tier"),
    "agent-zone": (["M70", "M55"], "a real agent tries it; above 0.9 is too easy"),
    "selection": (["M10"], "evolution: keep the offspring only if it is really harder"),
    "evolve-propose": (["M10"], "evolution: propose a harder offspring"),
    "REJECTED": ([], "the candidate was refused here"),
}


def _candidate_from_logs(slug: str, run: str) -> dict:
    """Which candidate of which run produced this task. The run's console log is found by the
    fingerprint of its pre-registered plan (two runs can propose the same name)."""
    pre = _load(ROOT / "runs" / run / "preregistration.json", {}) or {}
    sha = str(pre.get("sha256", ""))[:16]
    logs = sorted(list(ROOT.glob("runs_*.log")) + list((ROOT / "runs").glob("*.log")))
    for log in logs:
        t = log.read_text(errors="replace")
        if f"] {slug} :: propose" not in t or (sha and f"sha256 {sha}" not in t):
            continue
        heads = list(re.finditer(r"^=== candidate (\d+): (.+?) ===$", t, flags=re.M))
        for k, h in enumerate(heads):
            seg = t[h.end(): heads[k + 1].start() if k + 1 < len(heads) else len(t)]
            if f"] {slug} :: propose" in seg:
                tried = list(dict.fromkeys(re.findall(r"\] (\S+) :: propose", seg)))
                return {"log": log.name, "number": int(h.group(1)), "of": len(heads), "cell": h.group(2),
                        "ideas_tried": tried}
    return {}


def journey(name: str, d: Path | None = None, ev: dict | None = None) -> dict:
    d = d or TASKS / name
    cert = _load(d / "certificate.json", {}) or {}
    ev = ev or _load(EV / cert.get("evidence_file", "-"), {}) or {}
    if not ev:  # fall back to the newest accepted evidence
        for f in sorted(EV.glob(f"2*-{name}.json"), reverse=True):
            e = _load(f, {}) or {}
            if e.get("accepted"):
                ev, cert["evidence_file"] = e, f.name
                break
    content = _load(HERE / "content.json", {}) or {}
    stages = []
    for s in ev.get("stages", []):
        key = "mutation-round" if s["stage"].startswith("mutation") else s["stage"]
        ms, what = STAGES.get(key, ([], ""))
        if key == "propose" and "M72" in ms and not ev.get("hidden_paths"):
            ms = [m for m in ms if m != "M72"]
        stages.append({**s, "methods": ms, "what": what})
    prop = ev.get("proposal") or {}
    inst = ev.get("installed_from") or {}
    run_file = inst.get("run_evidence") or cert.get("evidence_file", "")
    rp = ev.get("reward_probes") or cert.get("local_reward_probes") or {}
    return {
        "name": name, "title": prop.get("title", ""), "source_issue": prop.get("source_issue", ""),
        "issue_note": (_load(HERE / "content.json", {}) or {}).get("issue_notes", {}).get(name, ""),
        "user_story": prop.get("user_story", ""), "summary": prop.get("summary", ""),
        "rules": len(prop.get("rules", []) or []) or (ev.get("vagueness") or {}).get("rules"),
        "cell": ev.get("cell"), "cell_note": ev.get("cell_note", ""),
        "plan": (_load(ROOT / "runs" / run_file[:15] / "preregistration.json", {}) or {}).get("plan", {}),
        "run": run_file[:15], "evidence_file": cert.get("evidence_file"),
        "candidate": _candidate_from_logs(name, run_file[:15]),
        "installed_from": inst, "manual_fixes": (ev.get("repairs_by_hand") or []) + content.get("manual_fixes", {}).get(name, []),
        "made_by": "factory, then corrected by hand" if (ev.get("repairs_by_hand") or content.get("manual_fixes", {}).get(name)) else "factory (no hand edits)",
        "stages": stages,
        "tests": {"feature": (ev.get("red_green") or {}).get("f2p") or cert.get("feature_tests"),
                  "regression": (ev.get("red_green") or {}).get("p2p") or cert.get("regression_tests"),
                  "per_rule": (ev.get("rule_dose") or {}).get("tests_per_rule", {}),
                  "beyond_examples": (cert.get("rote") or {}).get("share_beyond_examples")},
        "numbers": {"mutation": cert.get("mutation"), "coverage": cert.get("changed_line_coverage"),
                    "ablation": cert.get("rule_ablation"), "audit": ev.get("independent_audit") or ev.get("spec_audit"),
                    "kappa": (ev.get("inter_rater") or {}).get("cohen_kappa"), "blind_solver": ev.get("blind_solver"),
                    "probes": rp, "twin": ev.get("impossible_twin"), "harbor": cert.get("harbor"),
                    "agent": cert.get("agent_trial_terminus2_haiku"),
                    # a later `factory check` on the shipped (repaired) tests supersedes the build-time count
                    "novel_on_main": ((_load(EV / f"check-{name}.json", {}) or {}).get("behaviour_novelty")
                                      or cert.get("upstream_main_novelty")),
                    "stub_hardening": ev.get("api_stub_hardening"), "tests_rewritten_on": ev.get("tests_rewritten_on")},
        "flags": ev.get("quality_flags", []), "tier": ev.get("tier"),
    }


def runs_summary() -> list[dict]:
    """The runs that produced shipped tasks: their pre-registered plan and how each candidate ended."""
    out, seen = [], set()
    for n in task_names():
        j = journey(n)
        run, c = j["run"], j["candidate"]
        if not run or run in seen or not c.get("log"):
            continue
        seen.add(run)
        log = next((p for p in [ROOT / c["log"], ROOT / "runs" / c["log"]] if p.exists()), None)
        t = log.read_text(errors="replace") if log else ""
        heads = list(re.finditer(r"^=== candidate (\d+): (.+?) ===$", t, flags=re.M))
        cands = []
        for k, h in enumerate(heads):
            seg = t[h.end(): heads[k + 1].start() if k + 1 < len(heads) else len(t)]
            rej = re.search(r"\[FAIL\] (\S+) :: REJECTED \((\w+)\) - (.*)", seg)
            names = list(dict.fromkeys(re.findall(r"\] (\S+) :: propose", seg)))
            shipped = [x for x in names if x in task_names() and journey_run(x) == run]
            if shipped and rej:  # staged by the agent-zone rule, installed later with an honest label
                outcome, detail = "staged (too easy for the agent), later shipped with its measured difficulty label", rej.group(3)[:160]
            elif shipped:
                outcome, detail = "shipped", ""
            elif rej:
                outcome, detail = "rejected: " + rej.group(2).replace("_", " "), rej.group(3)[:160]
            else:  # passed the run's gates but we held it back
                ev = _load(EV / f"{run}-{names[-1]}.json", {}) if names else {}
                flags = (ev or {}).get("quality_flags") or []
                outcome, detail = "accepted, but held back (tasks/_reserve)", "; ".join(flags[:2])
            cands.append({"number": int(h.group(1)), "cell": h.group(2), "ideas": names, "outcome": outcome,
                          "detail": detail, "task": shipped[0] if shipped else ""})
        plan = j["plan"]
        out.append({"run": run, "seed": plan.get("seed"), "writer": plan.get("writer_model"),
                    "checker": plan.get("checker_model") or plan.get("solver_model"), "cells": plan.get("cells", []),
                    "tasks_wanted": plan.get("tasks_wanted"), "candidates": cands, "log": c["log"]})
    return out


def journey_run(name: str) -> str:
    cert = _load(TASKS / name / "certificate.json", {}) or {}
    ev = _load(EV / cert.get("evidence_file", "-"), {}) or {}
    return ((ev.get("installed_from") or {}).get("run_evidence") or cert.get("evidence_file", ""))[:15]
