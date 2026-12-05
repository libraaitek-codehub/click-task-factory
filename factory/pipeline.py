"""The factory: one candidate task goes through every stage, learning from failures.

    propose -> spec -> gold  ||  tests (separate calls, never see each other)
    -> Docker gates (red/green/regression) with repair + arbiter
    -> stability, three-state, hygiene
    -> probes -> mutation + differential oracle -> strengthen tests
    -> ablation, changed-line coverage
    -> spec audit + blind solver (second model)
    -> package -> harbor lint -> reward probes -> impossible twin -> evidence

Every stage writes to the ledger (pass or fail, with the reason). Failures
feed the next attempt's prompt; the reasons are also kept as lessons for
later runs.
"""

from __future__ import annotations

import ast
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import ablate, gates, mutate, oracle, probes, prompts, science, spec_trace, symmetry
from .config import EVIDENCE, RUNS, TASKS, Settings
from .docker_run import run_suite
from .issues import issues_for
from .ledger import Ledger, lessons_text, update_lessons
from .llm import LLM, BadAnswer, BudgetExhausted, CallBudget, LLMError, QuotaExhausted, SpendCapReached, extract_code, make_llm
from .matrix import BANNED_IDEAS, Cell
from .package import harbor_run, lint, test_filename, write_task
from .config import REPO
from .repo_map import focused_source, module_outline, read_files, repo_outline, test_style_example
from .workspace import EditError, count_added, edits_to_patch


class Rejected(Exception):
    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


# ------------------------------------------------------------ test-file helpers
def list_test_names(text: str) -> list[str]:
    return [n.name for n in ast.parse(text).body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]


def drop_tests(text: str, names: set[str]) -> str:
    """Remove whole test functions (with decorators) by name."""
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    cut = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            start = min([d.lineno for d in n.decorator_list] + [n.lineno])
            cut.append((start, n.end_lineno))
    for start, end in sorted(cut, reverse=True):
        del lines[start - 1:end]
    return "".join(lines)


def function_sources(text: str, names: set[str]) -> str:
    """The full source (decorators included) of the named test functions, one after another."""
    lines = text.splitlines(keepends=True)
    out = []
    for n in ast.parse(text).body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            start = min([d.lineno for d in n.decorator_list] + [n.lineno])
            out.append("".join(lines[start - 1:n.end_lineno]).rstrip() + "\n\n\n")
    return "".join(out)


def replace_tests(text: str, new_text: str) -> tuple[str, set[str]]:
    """Swap whole test functions (with decorators) for the same-named ones in new_text.
    Names that do not exist in text are ignored. Returns (text, names replaced)."""
    new_tree = ast.parse(new_text)
    new_lines = new_text.splitlines(keepends=True)
    fresh = {}
    for n in new_tree.body:
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
            start = min([d.lineno for d in n.decorator_list] + [n.lineno])
            fresh[n.name] = "".join(new_lines[start - 1:n.end_lineno]).rstrip() + "\n"
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    spans = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in fresh:
            start = min([d.lineno for d in n.decorator_list] + [n.lineno])
            spans.append((start, n.end_lineno, n.name))
    for start, end, name in sorted(spans, reverse=True):
        lines[start - 1:end] = [fresh[name]]
    return "".join(lines), {name for _, _, name in spans}


def base_name(nodeid: str) -> str:
    return nodeid.split("::")[-1].split("[")[0]


def _solver_reward(bs: dict) -> float:
    """Harbor-style reward of a blind-solver result; unmeasured counts as 1.0 (proves nothing)."""
    if not bs or bs.get("unmeasured"):
        return 1.0
    for key in ("reward", "score"):
        if bs.get(key) is not None:
            return float(bs[key])
    return 1.0


from .config import SRC  # noqa: E402

PLAN_PATH = re.compile(re.escape(SRC) + r"/[\w/]+\.py")


def normalize_plan(steps: list) -> list[dict]:
    """One plan step = one real file.

    Seen live (2 Dec 2026, Claude Haiku 5.5): steps like
    {"file": "src/click/core.py and src/click/utils.py", ...}. The factory asked for edits
    to that combined "file", the model (correctly) answered with edits for
    src/click/core.py, and those edits were dropped as "wrong file" - so part of every
    plan was silently lost and the solution stayed too small. Split such a step into
    one copy per path; drop steps that name no src/click/*.py path."""
    out: list[dict] = []
    for st in steps or []:
        if not isinstance(st, dict):
            continue
        paths = list(dict.fromkeys(PLAN_PATH.findall(str(st.get("file", "")))))
        for path in paths:
            out.append({**st, "file": path})
    return out


MIN_AGENT_GAIN = 0.05  # an offspring must lower the agent's mean reward by at least this much
AGENT_ZONE_MAX = 0.9   # M70: above this mean reward the agent finds the task easy (Vygotsky zone)
# What the real agent found hard so far (3 Dec 2026): it solved every single task, but lost
# points on composites where ORDER and PRECEDENCE between rules mattered.
AGENT_HARD_NOTE = (
    "\n- A real AI agent that can read the code, run commands and run tests solves features whose "
    "rules can each be checked with one quick manual try. It loses points when the correct result "
    "depends on the ORDER or PRECEDENCE between several rules and existing behaviour (which source "
    "wins, which error is reported first, what happens when two options interact), on state carried "
    "across nested contexts, and on edge cases a quick try would not reveal. Design for that, while "
    "keeping every rule exact and giving each rule a concrete example.")


JUDGE_MODEL = "anthropic/claude-haiku-5-5"  # Harbor/LiteLLM name of the default agent judge


def agent_trial(task_dir: Path, out_dir: Path, attempts: int, model: str = JUDGE_MODEL) -> dict:
    """Field trial (M55): Harbor's terminus-2 agent with the paid writer model solves the task
    in Docker, running commands and tests. Harbor calls the API itself, so our dollar guard
    cannot see it: we refuse to start if the worst case could cross the cap, and add the
    real cost from Harbor's result files afterwards."""
    from .llm import add_spend_usd, spent_usd
    import os
    # OpenRouter ':free' models and NVIDIA's free API (build.nvidia.com) cost nothing: no cap needed
    free = model.endswith(":free") or model.startswith("nvidia_nim/")
    if model.startswith("nvidia_nim/") and not os.environ.get("NVIDIA_NIM_API_KEY"):
        os.environ["NVIDIA_NIM_API_KEY"] = os.environ.get("NVIDIA_API_KEY", "")  # litellm's name
    if not free and model != JUDGE_MODEL:  # the worst-case estimate below is Haiku's
        raise SpendCapReached(f"agent judge {model} has no cost estimate; only {JUDGE_MODEL}, a ':free' or an 'nvidia_nim/' model")
    cap = float(os.environ.get("FACTORY_MAX_USD", "0") or 0)
    worst = 0.10 * attempts  # observed 0.007-0.024 per attempt (2 Dec 2026); 50-turn cap
    if not free and (cap <= 0 or spent_usd() + worst > cap):
        raise SpendCapReached(f"agent trial refused: spent ${spent_usd():.3f}, worst case +${worst:.2f}, cap ${cap:.2f}")
    start = time.time() - 1
    mean = harbor_run(task_dir, "terminus-2", out_dir, model=model, attempts=attempts,
                      agent_kwargs={"max_turns": 50, "disable_web_search": "true"})
    cost, rewards = 0.0, []
    for f in out_dir.glob("*/*/result.json"):
        if f.stat().st_mtime < start:  # an earlier trial in a reused folder: already counted
            continue
        r = json.loads(f.read_text())
        cost += (r.get("agent_result") or {}).get("cost_usd") or 0.0
        rt = f.parent / "verifier" / "reward.txt"
        if rt.exists() and rt.read_text().strip():
            rewards.append(float(rt.read_text().strip()))
    if not free:
        add_spend_usd(cost)
    return {"mean_reward": mean, "rewards": rewards, "attempts": attempts, "cost_usd": round(cost, 4),
            "judge": model}


@dataclass
class Candidate:
    cell: Cell
    index: int
    proposal: dict = field(default_factory=dict)
    instruction: str = ""
    gold_patch: str = ""
    test_text: str = ""
    probe_text: str = ""
    plan: list = field(default_factory=list)
    solver_patch: str = ""
    f2p: list[str] = field(default_factory=list)
    p2p: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.proposal.get("slug") or f"cand{self.index}-{self.cell.area}-{self.cell.shape}"

    @property
    def rule_ids(self) -> list[str]:
        return [r["id"] for r in self.proposal.get("rules", [])]

    @property
    def tests(self) -> dict[str, str]:
        return {test_filename(self.name): self.test_text}


def existing_slugs(*roots: Path) -> set[str]:
    """Names the designer must not reuse: every task folder in tasks/, tasks/_reserve/ and the
    staging folder (composites and impossible twins are derived, so they are skipped)."""
    names: set[str] = set()
    for root in {TASKS, TASKS / "_reserve", *roots}:
        if Path(root).is_dir():
            names |= {d.name for d in Path(root).iterdir() if (d / "task.toml").exists()}
    return names


class Factory:
    def __init__(self, settings: Settings, run_id: str | None = None, tasks_root: Path | None = None):
        self.s = settings
        self.tasks_root = tasks_root or TASKS  # evolve stages offspring elsewhere until selected
        self.t = settings.thresholds
        self.run_id = run_id or time.strftime("%Y%m%d-%H%M%S")
        self.run_dir = RUNS / self.run_id
        self.ledger = Ledger(self.run_dir)
        log = self.run_dir / "calls.jsonl"
        self.budget = CallBudget(settings.max_live_calls)
        self.llm = make_llm(settings.backend, settings.model, log, settings.replay_only, settings.fallbacks)
        solver_backend = settings.solver_backend or settings.backend
        self.solver = LLM(solver_backend, settings.solver_model, log, settings.replay_only)
        # independence: the checker must never also be a backup writer (it would grade its own work)
        if self.llm.fallbacks:
            same = [b for b in self.llm.fallbacks if b.name == self.solver.name]
            if same:
                print(f"  note: {self.solver.name} is the checker, so it is not used as a backup writer")
            self.llm.fallbacks = [b for b in self.llm.fallbacks if b.name != self.solver.name]
        for m in [self.llm, self.solver, *(self.llm.fallbacks or [])]:
            m.budget = self.budget  # one shared allowance for the whole run
        self.lessons = lessons_text()
        self.outline = repo_outline()
        # M70 agent zone (off by default): after every gate, the real agent must NOT find the
        # task easy (see _agent_gate). Set by `run --agent-zone`.
        self.agent_zone = False
        self.agent_attempts = 2
        # M72 hidden paths (off by default): the proposal names existing functions the feature must
        # also work through; the writer, planner and test writer get that map, the agent never does.
        self.hidden_paths = False

    def _writer_task(self, c: "Candidate") -> str:
        """The task text for the writer/planner/tester: the agent's text plus the writer-only map."""
        return c.instruction + (prompts.writer_map(c.proposal) if self.hidden_paths else "")

    # ---------------------------------------------------------------- stages
    def _rec(self, c: Candidate, stage: str, ok: bool, kind: str = "", detail: str = "", **kw):
        self.ledger.record(c.name, stage, ok, kind, detail, **kw)
        c.evidence.setdefault("stages", []).append({"stage": stage, "ok": ok, "kind": kind})

    def propose(self, c: Candidate, taken: list[str]) -> None:
        feedback = ""
        for attempt in range(1, self.t.max_repairs + 1):
            lessons = self.lessons + (AGENT_HARD_NOTE if self.agent_zone else "")
            text = prompts.proposal(c.cell.brief, self.outline, BANNED_IDEAS, taken,
                                    issues_for(c.cell.area), lessons, self.t, hidden=self.hidden_paths) + feedback
            try:
                p = self.llm.ask_json(prompts.SYSTEM_DESIGNER, text, f"propose:{c.cell.area}:{attempt}")
            except BadAnswer as err:
                self._rec(c, "propose", False, "bad_json", str(err), attempt=attempt)
                feedback = "\n\nPART 8 - YOUR LAST ANSWER WAS NOT VALID JSON. Reply with ONE JSON object only."
                continue
            c.proposal = p if isinstance(p, dict) else {}
            for i, r in enumerate(c.proposal.get("rules", []), 1):
                r["id"] = f"R{i}"  # renumber: spec and tests always agree
            slug = str(c.proposal.get("slug", "")).strip().lower()
            if slug and slug in {x.lower() for x in taken}:  # same name as a task we have or tried
                self._rec(c, "propose", False, "name_taken", f"'{slug}' is already used", attempt=attempt)
                feedback = (f"\n\nPART 8 - '{slug}' IS ALREADY USED BY ANOTHER TASK. "
                            "Design a DIFFERENT feature with a new slug.")
                continue
            for gate in (gates.proposal_gate(c.proposal, self.t), gates.novelty_gate(c.proposal)):
                if not gate.ok:
                    self._rec(c, "propose", False, gate.kind, gate.detail, attempt=attempt)
                    feedback = f"\n\nPART 8 - YOUR LAST PROPOSAL WAS REJECTED: {gate.detail}. Design a different or larger feature."
                    break
            else:
                instruction = prompts.render_instruction(c.proposal)
                vg = gates.vagueness(instruction)  # law: void for vagueness
                if not vg["ok"]:
                    self._rec(c, "propose", False, "vague_spec", f"vague words in rules: {vg['vague_words']}",
                              attempt=attempt)
                    feedback = ("\n\nPART 8 - SOME RULES ARE TOO VAGUE TO TEST FAIRLY: "
                                f"{vg['vague_words']}. Replace each vague word with the exact behaviour.")
                    continue
                c.evidence["vagueness"] = vg
                if self.hidden_paths:
                    hg = gates.hidden_paths_gate(c.proposal, instruction, self.t)
                    if not hg.ok:
                        self._rec(c, "propose", False, hg.kind, hg.detail, attempt=attempt)
                        feedback = f"\n\nPART 8 - THE HIDDEN PATHS WERE NOT ACCEPTED: {hg.detail}. Fix PART 4c."
                        continue
                    c.evidence["hidden_paths"] = hg.data
                self._rec(c, "propose", True, attempt=attempt)
                c.instruction = instruction
                return
        raise Rejected("proposal", "no acceptable proposal")

    def _gold_oneshot(self, c: Candidate, error: str, tag: str) -> list[dict]:
        files = read_files(c.proposal["target_files"] + [f"{SRC}/__init__.py"])
        ans = self.llm.ask_json(prompts.SYSTEM_DEVELOPER,
                                prompts.gold(self._writer_task(c), files, self.lessons, error) + tag,
                                f"gold:{c.name}")
        return ans.get("edits", []) if isinstance(ans, dict) else []

    def _gold_stepwise(self, c: Candidate, error: str, tag: str) -> list[dict]:
        """Small-model mode: plan first, then one file per call (each validated on its own)."""
        if not c.plan or "plan" in error.lower():
            outline = "\n".join(f"### {f}\n" + "\n".join(module_outline(REPO / f))
                                for f in c.proposal["target_files"] if (REPO / f).suffix == ".py")
            ans = self.llm.ask_json(prompts.SYSTEM_DEVELOPER, prompts.plan(self._writer_task(c), outline) + tag,
                                    f"plan:{c.name}")
            c.plan = normalize_plan(ans.get("steps", []) if isinstance(ans, dict) else [])
            c.evidence["plan_steps"] = len(c.plan)
        files = [f for f in dict.fromkeys(c.proposal["target_files"] + [s.get("file", "") for s in c.plan])
                 if f.startswith(SRC + "/") and f.endswith(".py")]
        if any("__init__" in s.get("where", "") or "export" in s.get("change", "").lower() for s in c.plan):
            files.append(f"{SRC}/__init__.py")
        all_edits: list[dict] = []
        for rel in dict.fromkeys(files):
            wheres = [s.get("where", "") for s in c.plan if s.get("file") == rel]
            current = focused_source(REPO / rel, wheres) if (REPO / rel).exists() else "(new file)"
            file_err = error
            for attempt in range(1, self.t.max_repairs + 1):
                try:
                    ans = self.llm.ask_json(prompts.SYSTEM_DEVELOPER,
                                            prompts.gold_file(self._writer_task(c), c.plan, rel, current, self.lessons, file_err) + tag,
                                            f"gold-file:{c.name}:{rel}:{attempt}")
                except BadAnswer as err:
                    self._rec(c, f"gold-file {rel}", False, "bad_json", str(err), attempt=attempt)
                    file_err = "Your answer was not valid JSON. Reply with ONE JSON object only."
                    continue
                edits = [e for e in (ans.get("edits", []) if isinstance(ans, dict) else [])
                         if isinstance(e, dict) and e.get("file") == rel]
                try:
                    if edits:
                        edits_to_patch(edits)   # validate this file's edits alone
                    all_edits += edits
                    break
                except EditError as err:
                    self._rec(c, f"gold-file {rel}", False,
                              "syntax_error" if "syntax" in str(err) else "edit_not_found", str(err), attempt=attempt)
                    file_err = str(err)
        return all_edits

    def make_gold(self, c: Candidate, error: str = "", variant: int = 0, grow: bool = False) -> str:
        tag = f"\n\n(Independent version {variant}: solve it in your own way.)" if variant else ""
        for attempt in range(1, self.t.max_repairs + 1):
            try:
                edits = (self._gold_stepwise if self.s.stepwise else self._gold_oneshot)(c, error, tag)
                patch, _ = edits_to_patch(edits)
            except BadAnswer as err:
                self._rec(c, "gold", False, "bad_json", str(err), attempt=attempt)
                error = "Your answer was not valid JSON. Reply with ONE JSON object only."
                continue
            except EditError as err:
                kind = "syntax_error" if "syntax" in str(err) else "edit_not_found"
                self._rec(c, "gold", False, kind, str(err), attempt=attempt)
                error = str(err)
                continue
            v = gates.gold_size_gate(patch, self.t)
            self._rec(c, "gold" + (f"-v{variant}" if variant else ""), v.ok, v.kind, v.detail, attempt=attempt)
            if v.ok:
                if not variant:
                    c.gold_patch = patch
                return patch
            if v.kind == "too_small" and not variant and not grow:
                # A repair (tests already written for this spec) must not change the spec.
                error = v.detail + ". Implement the full feature; do not shorten the solution."
                continue
            if v.kind == "too_small" and not variant:
                # A correct solution that is too small means the FEATURE is too small: the same
                # plan only gives +1 line per retry (seen live, 2 Dec). Grow the spec once with
                # real rules, re-plan, rebuild; a second "too small" rejects the candidate.
                if c.evidence.get("grown"):
                    raise Rejected("too_small", v.detail + " (even after growing the spec once)")
                self._grow_spec(c, count_added(patch))
                error = ""
                continue
            error = v.detail + ". Implement the full feature."
        raise Rejected("gold", error)

    def _grow_spec(self, c: Candidate, added: int) -> None:
        ans = self.llm.ask_json(prompts.SYSTEM_DESIGNER, prompts.grow(c.proposal, added, self.t.min_gold_lines),
                                f"grow:{c.name}")
        new = ans if isinstance(ans, dict) else {}
        old_rules = len(c.proposal.get("rules", []))
        if len(new.get("rules", [])) <= old_rules:
            raise Rejected("too_small", f"grow step added no rules ({old_rules} -> {len(new.get('rules', []))})")
        new["slug"] = c.proposal.get("slug", new.get("slug"))  # same task, same name
        for i, r in enumerate(new.get("rules", []), 1):
            r["id"] = f"R{i}"
        for gate in (gates.proposal_gate(new, self.t), gates.novelty_gate(new)):
            if not gate.ok:
                raise Rejected(gate.kind, f"grown spec rejected: {gate.detail}")
        vg = gates.vagueness(prompts.render_instruction(new))  # the grown spec obeys the same law
        if not vg["ok"]:
            raise Rejected("vague_spec", f"grown spec has vague words: {vg['vague_words']}")
        c.evidence["grown"] = {"rules_before": old_rules, "rules_after": len(new["rules"]),
                               "gold_lines_before": added}
        self._rec(c, "grow-spec", True, "", f"rules {old_rules} -> {len(new['rules'])} "
                                           f"(solution was {added} lines)")
        c.proposal = new
        c.instruction = prompts.render_instruction(new)
        c.plan = []  # re-plan for the bigger spec

    def best_of_n(self, c: Candidate) -> None:
        """Natural selection: N independent gold versions, the tests pick the fittest."""
        if self.s.gold_samples <= 1:
            return
        versions = {"v0": c.gold_patch}
        for k in range(1, self.s.gold_samples):
            try:
                versions[f"v{k}"] = self.make_gold(c, variant=k)
            except Rejected:
                continue
        scores = {}
        for name, patch in versions.items():
            res = run_suite(c.tests, patch, scope="feature")["results"]
            scores[name] = sum(v == "passed" for v in res.values())
        best = max(scores, key=scores.get)
        c.gold_patch = versions[best]
        c.evidence["best_of_n"] = {"scores": scores, "chosen": best}
        self._rec(c, "best-of-n", True, "", f"feature tests passed per version: {scores}, chose {best}")

    def make_tests(self, c: Candidate, error: str = "") -> None:
        for attempt in range(1, self.t.max_repairs + 1):
            ans = self.llm.ask(prompts.SYSTEM_TESTER,
                               prompts.tests(self._writer_task(c), c.proposal["contract"], test_style_example(),
                                             c.rule_ids, self.t, self.lessons, error),
                               f"tests:{c.name}:{attempt}:{hash(error) % 10000}")
            c.test_text = extract_code(ans)
            v = gates.test_static_gate(c.test_text, c.rule_ids, self.t)
            self._rec(c, "tests-static", v.ok, v.kind, v.detail, attempt=attempt)
            if not v.ok:
                error = v.detail
                continue
            # spec-trace: tests may only use names that exist in click or are in the spec
            tr = spec_trace.trace(c.instruction, c.test_text)
            c.evidence["spec_trace"] = tr
            detail = (f"tests use names the spec never mentions: {tr['unknown_names']}"
                      if not tr["ok"] else
                      f"{len(tr['unstated_strings'])} asserted strings not in spec, "
                      f"{len(tr['whitespace_mismatch'])} whitespace mismatches")
            self._rec(c, "spec-trace", tr["ok"], "" if tr["ok"] else "narrow_test", detail, attempt=attempt)
            if tr["ok"]:
                return
            error = detail + ". Only use names that already exist in click or are written in the spec."

        raise Rejected("tests", error)

    def red_green(self, c: Candidate) -> None:
        """Docker base + gold runs, with repairs. The arbiter decides who is wrong."""
        for attempt in range(1, self.t.max_repairs + 2):
            v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
            self._rec(c, "red-green-regression", v.ok, v.kind, v.detail, attempt=attempt)
            if v.ok:
                c.f2p, c.p2p = v.data["f2p"], v.data["p2p"]
                c.evidence["red_green"] = {"f2p": len(c.f2p), "p2p": len(c.p2p)}
                return
            if attempt > self.t.max_repairs:
                break
            d = v.data
            if v.kind in ("regression_broken", "apply_failed", "isolation"):
                self.make_gold(c, f"{v.detail}\nPytest output:\n{d.get('gold_tail', '')[-3000:]}")
            elif v.kind == "gold_fails_tests":
                failing = d["failing_with_gold"]
                try:
                    verdict = self.llm.ask_json(prompts.SYSTEM_REVIEWER, prompts.arbiter(
                        c.instruction, failing, c.test_text, c.gold_patch, d["gold_tail"]),
                        f"arbiter:{c.name}:{attempt}")
                except BadAnswer:
                    verdict = {"verdict": "spec_unclear", "reason": "arbiter answer unreadable; dropping failing tests"}
                verdict = verdict if isinstance(verdict, dict) else {}
                self._rec(c, "arbiter", True, verdict.get("verdict", "?"), verdict.get("reason", ""))
                if verdict.get("verdict") == "gold_wrong":
                    self.make_gold(c, f"These tests fail: {failing[:15]}\n{d['gold_tail'][-3000:]}")
                else:
                    drop = set(verdict.get("tests_to_drop") or []) | {base_name(x) for x in failing}
                    c.test_text = drop_tests(c.test_text, drop)
            elif v.kind == "tests_pass_at_base":
                # too many guards: keep the first few as guards, drop the rest
                extra = d["passing_at_base"][int(self.t.max_guard_share * len(d.get("f2p", [])) ):]
                c.test_text = drop_tests(c.test_text, {base_name(x) for x in extra})
            elif v.kind in ("too_few_tests", "tests_broken", "flaky"):
                self.make_tests(c, v.detail + "\n" + d.get("gold_tail", "")[-2000:])
            else:
                break
            if len(list_test_names(c.test_text)) < self.t.min_feature_tests:
                self.make_tests(c, f"After removing unjustified tests only {len(list_test_names(c.test_text))} "
                                   f"remain; write a full new file with >= {self.t.min_feature_tests} tests.")
        raise Rejected("red_green", "could not reach a clean fail->pass with zero regressions")

    def harden(self, c: Candidate) -> None:
        """Mutation + differential oracle; survivors become new tests (failure -> success)."""
        c.probe_text = extract_code(self.llm.ask(prompts.SYSTEM_TESTER,
                                                 prompts.probes(c.instruction, c.proposal["contract"]),
                                                 f"probes:{c.name}"))
        history = []
        for rnd in range(self.t.max_strengthen_rounds + 1):
            m = mutate.run(c.gold_patch, c.tests)
            history.append({"round": rnd, "killed": m["killed"], "total": m["total"], "score": round(m["score"], 3)})
            ok = m["score"] >= self.t.mutation_kill_target
            self._rec(c, f"mutation-round-{rnd}", ok, "" if ok else "mutants_survive",
                      f"{m['killed']}/{m['total']} killed")
            if ok or rnd == self.t.max_strengthen_rounds or not m["survivors"]:
                break
            # differential oracle: which probe inputs expose each survivor?
            surv = {s["id"]: s for s in m["survivors"]}
            mut_patches = {mm.id: mm.patch for mm in mutate.generate(c.gold_patch) if mm.id in surv}
            obs = oracle.run_probes(c.probe_text, {"gold": c.gold_patch, **mut_patches})
            holes = []
            for sid, s in surv.items():
                div = oracle.divergences(obs.get("gold", {}), obs.get(sid, {}))
                holes.append({**{k: s[k] for k in ("file", "line", "operator", "before", "after")},
                              "probe_differences": div[:3]})
            new = extract_code(self.llm.ask(prompts.SYSTEM_TESTER,
                                            prompts.strengthen(c.instruction, c.test_text, holes, c.rule_ids),
                                            f"strengthen:{c.name}:{rnd}"))
            if not new.strip() or not list_test_names(new):
                break
            before = c.test_text
            for dup in set(list_test_names(new)) & set(list_test_names(before)):
                new = re.sub(rf"\bdef {dup}\(", f"def {dup}_extra{rnd}(", new)  # never overwrite an existing test
            c.test_text = c.test_text.rstrip() + "\n\n\n" + new
            try:
                ast.parse(c.test_text)
            except SyntaxError:
                c.test_text = before
                break
            # new tests must still be valid fail->pass tests; drop the bad ones
            v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
            bad = {base_name(x) for x in v.data.get("failing_with_gold", []) + v.data.get("passing_at_base", [])}
            if bad:
                c.test_text = drop_tests(c.test_text, bad & set(list_test_names(new)))
            self.red_green(c)
        self._stub_round(c)
        c.evidence["mutation"] = {"history": history, "final": history[-1],
                                  "compiler_equivalence": {k: len(v) for k, v in m.get("tce", {}).items()}}
        # maths: which tests do the real work? (greedy set cover over the kill matrix)
        c.evidence["test_redundancy"] = science.test_redundancy(m.get("kill_matrix", {}))
        # ecology: capture-recapture with two independent "nets" (tests and probes)
        try:
            all_mut = {mm.id: mm.patch for mm in mutate.generate(c.gold_patch)}
            obs = oracle.run_probes(c.probe_text, {"gold": c.gold_patch, **all_mut})
            by_probes = {i for i in all_mut if oracle.divergences(obs.get("gold", {}), obs.get(i, {}))}
            by_tests = {i for i, f in m.get("kill_matrix", {}).items() if f}
            cr = science.capture_recapture(by_tests, by_probes, population=len(all_mut))
        except Exception as err:  # a measurement, never a reason to lose the task
            cr = {"error": str(err)[:300]}
        c.evidence["capture_recapture"] = cr
        self._rec(c, "capture-recapture", True, "", json.dumps(cr))

    def _stub_share(self, c: Candidate) -> tuple[float, list[str]]:
        res = run_suite(c.tests, probes.stub_patch(c.gold_patch), scope="feature")["results"]
        passing = [base_name(x) for x in c.f2p if res.get(x) == "passed"]
        return len(passing) / max(1, len(c.f2p)), passing

    def _stub_round(self, c: Candidate) -> None:
        """The API stub as a "super-mutant" (M64). Seen in our real-Harbor run (3 Dec 2026): an
        implementation with the new names but NO behaviour earned 0.56 on one shipped task,
        because many tests only checked default behaviour through the new API. If the stub
        passes more than probes.STUB_MAX of the feature tests, the test writer first REWRITES
        those tests (M68, `_stub_rewrite`); only if that is not enough does it ADD tests that
        only pass when the behaviour really exists. (The mutation score in the evidence is the
        one measured before this round; rewritten tests only add assertions, so it can only
        go up.)"""
        try:
            share, passing = self._stub_share(c)
        except Exception as err:  # a measurement; never a reason to lose the task
            c.evidence["api_stub_hardening"] = {"error": str(err)[:200]}
            return
        record = {"before": round(share, 3), "passing_before": passing[:30]}
        if share > probes.STUB_MAX:  # M68: first REWRITE the free-credit tests
            share, passing = self._stub_rewrite(c, passing, record)
        if share > probes.STUB_MAX:  # then, if still needed, ADD stronger tests
            holes = [{"file": "(the whole feature)", "operator": "api-stub",
                      "before": "the full behaviour the rules describe",
                      "after": "the new names exist, but every new function returns None and every changed "
                               "existing function is back to the original code",
                      "tests_that_wrongly_pass": passing[:25],
                      "what_to_add": "tests whose expected result is DIFFERENT from what this empty "
                                     "implementation gives, for the same rules"}]
            new = extract_code(self.llm.ask(prompts.SYSTEM_TESTER,
                                            prompts.strengthen(c.instruction, c.test_text, holes, c.rule_ids),
                                            f"strengthen-stub:{c.name}"))
            if new.strip() and list_test_names(new):
                before = c.test_text
                for dup in set(list_test_names(new)) & set(list_test_names(before)):
                    new = re.sub(rf"\bdef {dup}\(", f"def {dup}_stub(", new)
                c.test_text = before.rstrip() + "\n\n\n" + new
                try:
                    ast.parse(c.test_text)
                    v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
                    bad = {base_name(x) for x in v.data.get("failing_with_gold", []) + v.data.get("passing_at_base", [])}
                    if bad:
                        c.test_text = drop_tests(c.test_text, bad & set(list_test_names(new)))
                    self.red_green(c)
                    share, passing = self._stub_share(c)
                except (SyntaxError, Rejected):
                    c.test_text = before
                    self.red_green(c)
            record.update({"after": round(share, 3), "passing_after": passing[:30]})
        c.evidence["api_stub_hardening"] = record
        ok = share <= probes.STUB_MAX
        self._rec(c, "api-stub", ok, "" if ok else "stub_rewarded",
                  f"an implementation with no behaviour passes {share:.0%} of the feature tests")

    def _stub_rewrite(self, c: Candidate, passing: list[str], record: dict) -> tuple[float, list[str]]:
        """M68: rewrite (same names) the tests an empty implementation passes, so each one also
        checks a case where the real behaviour differs. Adding tests only dilutes the free
        credit (0.56 -> 0.49 on 3 Dec 2026); rewriting removes it. A rewritten test that fails
        with the reference solution or passes at the base commit goes back to its old version,
        so the red/green contract never weakens. No arbiter or repair call is made here."""
        before = c.test_text
        try:
            new = extract_code(self.llm.ask(prompts.SYSTEM_TESTER,
                                            prompts.rewrite_for_stub(c.instruction, c.test_text, passing, c.rule_ids),
                                            f"rewrite-stub:{c.name}"))
            # only the tests we asked about may change, even if the model rewrote others too
            text, changed = replace_tests(before, function_sources(new, set(passing))) if new.strip() \
                else (before, set())
            ast.parse(text)
        except (SpendCapReached, BudgetExhausted, QuotaExhausted):
            raise
        except Exception as err:  # a bad answer leaves the tests as they were
            record["rewrite"] = {"rewritten": 0, "error": str(err)[:200]}
            return self._stub_share(c)
        if not changed:
            record["rewrite"] = {"rewritten": 0}
            return self._stub_share(c)
        c.test_text = text
        v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
        bad = {base_name(x) for x in v.data.get("failing_with_gold", []) + v.data.get("passing_at_base", [])} & changed
        if bad:  # put the old versions of those functions back
            c.test_text, _ = replace_tests(c.test_text, function_sources(before, bad))
        v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
        if not v.ok:  # the file as a whole no longer meets the contract: keep the old tests
            c.test_text = before
            v = gates.red_green_gate(c.tests, c.gold_patch, self.t)
            changed, bad = set(), set()
        if v.ok:
            c.f2p, c.p2p = v.data["f2p"], v.data["p2p"]
            c.evidence["red_green"] = {"f2p": len(c.f2p), "p2p": len(c.p2p)}
        share, passing = self._stub_share(c)
        record["rewrite"] = {"rewritten": len(changed - bad), "reverted": sorted(bad), "after": round(share, 3),
                             "passing_after": passing[:60]}  # kept for the McNemar test (H2)
        return share, passing

    def audit_and_solve(self, c: Candidate) -> None:
        """Second model: (a) is each test justified by the spec? (b) solve from the spec alone."""
        try:
            # blinded second rater: it must not see which rule the writer tagged each test with
            blind_text, back = spec_trace.blind_rule_tags(c.test_text)
            audit = self.solver.ask_json(prompts.SYSTEM_REVIEWER, prompts.spec_audit(c.instruction, blind_text),
                                         f"audit:{c.name}")
            rows = [r for r in (audit.get("tests", []) if isinstance(audit, dict) else []) if isinstance(r, dict)]
            for r in rows:
                r["name"] = back.get(r.get("name", ""), r.get("name", ""))
            c.evidence["audit_blinded"] = True
            unjust = [r for r in rows if r.get("justified") is False]
            c.evidence["spec_audit"] = {"tests_reviewed": len(rows), "unjustified": unjust[:20]}
            agree = science.rule_agreement(rows)
            agree["interpretation"] = science.interpret_kappa(agree["cohen_kappa"])
            c.evidence["inter_rater"] = agree
            self._rec(c, "inter-rater", True, "",
                      f"kappa={agree['cohen_kappa']} ({agree['interpretation']}) over {agree['tests_compared']} tests")
            self._rec(c, "spec-audit", not unjust, "unclear_spec" if unjust else "",
                      f"{len(unjust)} tests not justified by the spec")
            if unjust and len(list_test_names(c.test_text)) - len(unjust) >= self.t.min_feature_tests:
                c.test_text = drop_tests(c.test_text, {r["name"] for r in unjust if r.get("name")})
                self.red_green(c)
        except (BudgetExhausted, SpendCapReached, QuotaExhausted):
            raise  # a checker out of quota pauses the run; it is never silently skipped
        except LLMError as err:
            self._rec(c, "spec-audit", False, "skipped", str(err))
        try:
            solver_prompt = prompts.solver(c.instruction, read_files(c.proposal["target_files"]))
            ans = self.solver.ask_json(prompts.SYSTEM_DEVELOPER, solver_prompt, f"solver:{c.name}")
            try:
                patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
            except EditError as err:
                # Seen live (2 Dec): the checker's patch did not apply ("search text appears 2
                # times"), which used to count as a 0% solve and made the task look harder than
                # it is. A formatting slip is not difficulty: one repair try, like the writer gets.
                ans = self.solver.ask_json(
                    prompts.SYSTEM_DEVELOPER,
                    solver_prompt + f"\n\nYOUR PREVIOUS ANSWER COULD NOT BE APPLIED: {err}\n"
                                    "Fix it: every search block must be copied exactly and be unique.",
                    f"solver-fix:{c.name}")
                patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
            c.solver_patch = patch
            bs = self._score_solver(c, patch)
            note = spec_trace.regression_trap_note(bs["broken_old"]) if bs["passed"] else ""
            if note and "## Existing behaviour that must not change" not in c.instruction:
                # the solver was misled into breaking old tests: say what must not change,
                # then let it try once more on the clearer spec (1 extra call, only here)
                c.instruction = c.instruction.rstrip() + note
                bs["spec_clarified_for"] = bs["broken_old"][:5]
                self._rec(c, "regression-trap", True, "unclear_spec",
                          f"solver broke {len(bs['broken_old'])} old tests; spec now says they must not change")
                ans = self.solver.ask_json(prompts.SYSTEM_DEVELOPER,
                                           prompts.solver(c.instruction, read_files(c.proposal["target_files"])),
                                           f"solver2:{c.name}")
                patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
                c.solver_patch = patch
                first = bs
                bs = self._score_solver(c, patch)
                bs["before_clarification"] = {k: first[k] for k in ("passed", "broken_old", "reward")}
            c.evidence["blind_solver"] = bs
            self._rec(c, "blind-solver", True, "",
                      f"{bs['passed']}/{bs['total']} feature tests, {len(bs['broken_old'])} old tests broken, "
                      f"reward {bs['reward']}")
        except (BudgetExhausted, SpendCapReached, QuotaExhausted):
            raise  # a checker out of quota pauses the run; it is never silently skipped
        except (LLMError, EditError, RuntimeError, ValueError) as err:
            # no usable patch: difficulty is UNMEASURED, not 0 (never call a task "hard" on this)
            c.evidence["blind_solver"] = {"model": self.solver.name, "score": None, "reward": None,
                                          "unmeasured": True, "error": str(err)[:300]}
            self._rec(c, "blind-solver", True, "unmeasured", f"solver patch unusable: {str(err)[:120]}")

    def _score_solver(self, c: Candidate, patch: str) -> dict:
        """Score a solver patch the way Harbor will: new tests AND click's old tests."""
        run = run_suite(c.tests, patch, scope="all")
        res = run["results"]
        if not run["applied"]:
            # the run never got to pytest (apply/infrastructure failure): unknown difficulty,
            # not "hard" (caught -> unmeasured). Applied but no results (e.g. the patch breaks
            # `import click`) stays a real 0, exactly as Harbor would score it.
            raise RuntimeError(f"solver run gave no results (status {run.get('status')})")
        passed = sum(res.get(x) == "passed" for x in c.f2p)
        broken = sorted(x for x in c.p2p if res.get(x) != "passed") if run["applied"] and res else []
        total = len(c.f2p)
        reward = 0.0 if broken or not total else round(passed / total, 3)
        return {"model": self.solver.name, "passed": passed, "total": total,
                "score": round(passed / total, 3) if total else 0, "broken_old": broken[:20],
                "broken_old_count": len(broken), "reward": reward}

    def vote(self, c: Candidate) -> None:
        """Majority vote over independent implementations (error-correcting / N-version idea)."""
        versions = {"gold": c.gold_patch}
        if c.solver_patch:
            versions["checker"] = c.solver_patch
        try:
            ans = self.llm.ask_json(prompts.SYSTEM_DEVELOPER,
                                    prompts.solver(c.instruction, read_files(c.proposal["target_files"])),
                                    f"version2:{c.name}")
            versions["writer2"], _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
        except (BudgetExhausted, SpendCapReached, QuotaExhausted):
            raise  # a checker out of quota pauses the run; it is never silently skipped
        except (LLMError, EditError, RuntimeError, ValueError) as err:
            self._rec(c, "majority-vote", True, "", f"second writer version unusable: {str(err)[:100]}")
        mv = science.majority_vote(c.probe_text, versions)
        c.evidence["majority_vote"] = mv
        out = len(mv.get("gold_outvoted", []))
        self._rec(c, "majority-vote", out == 0, "gold_outvoted" if out else "",
                  f"consensus with gold {mv.get('consensus_with_gold')}, outvoted on {out} inputs, voters {mv.get('voters')}")

    def finish(self, c: Candidate, run_harbor: bool) -> Path:
        # every rule must keep at least one hidden test: dropping tests that fail with gold (arbiter,
        # spec audit) can empty a rule, while the spec still promises "each numbered rule is checked
        # by hidden tests" (found 3 Dec 2026 in 2 of 4 staged tasks: R7; R5 and R12 had 0 tests)
        untested = [r for r, n in science.rule_dose(c.f2p, c.rule_ids)["tests_per_rule"].items() if n == 0]
        self._rec(c, "rule-coverage", not untested, "rule_untested" if untested else "",
                  f"rules with no hidden test: {untested}" if untested else "every rule has a hidden test")
        if untested:
            raise Rejected("rule_untested", f"rules with no hidden test: {untested}")
        v = gates.hygiene_gate(c.instruction, c.gold_patch)
        self._rec(c, "hygiene", v.ok, v.kind, v.detail)
        if not v.ok:
            raise Rejected("hygiene", v.detail)
        st = gates.stability_gate(c.tests, c.gold_patch, {x: "passed" for x in c.f2p + c.p2p}, self.t.stability_runs)
        self._rec(c, "stability", st.ok, st.kind, st.detail)
        if not st.ok:
            raise Rejected("flaky", st.detail)
        ts = gates.three_state_gate(c.tests, c.gold_patch, c.f2p)
        self._rec(c, "three-state", ts.ok, ts.kind, ts.detail)
        if not ts.ok:
            raise Rejected(ts.kind, ts.detail)
        nv = gates.behaviour_novelty(c.tests, c.f2p)
        c.evidence["behaviour_novelty"] = nv.data
        self._rec(c, "novelty-upstream", nv.ok, nv.kind, nv.detail)
        if not nv.ok:
            raise Rejected(nv.kind, nv.detail)
        sym = symmetry.run(c.gold_patch, c.tests, c.f2p)
        c.evidence["symmetry"] = sym
        self._rec(c, "symmetry", sym["ok"], "" if sym["ok"] else "narrow_test",
                  f"{sym['status']}: {sym.get('renamed_count', 0)} locals renamed, failing {sym['failing'][:5]}")
        ab = ablate.run(c.gold_patch, c.tests, c.rule_ids, c.f2p)
        c.evidence["ablation"] = {k: v for k, v in ab.items() if k != "patches"}
        self._rec(c, "ablation", True, "", f"{ab['caught']}/{ab['total']} rules caught")
        cov = oracle.changed_line_coverage(c.gold_patch, c.tests)
        c.evidence["changed_line_coverage"] = cov
        self._rec(c, "coverage", cov["score"] >= 0.8, "" if cov["score"] >= 0.8 else "low_coverage",
                  f"{cov['covered']}/{cov['executable']} new lines run by tests")
        mut_score = c.evidence.get("mutation", {}).get("final", {}).get("score")
        if mut_score is not None and mut_score < self.t.mutation_floor:
            raise Rejected("weak_tests", f"mutation score {mut_score:.2f} < floor {self.t.mutation_floor}")
        if cov["score"] < self.t.coverage_floor:
            raise Rejected("low_coverage", f"coverage {cov['score']:.2f} < floor {self.t.coverage_floor}")

        bsv = c.evidence.get("blind_solver", {})
        solver_score = bsv.get("reward", bsv.get("score", 0))  # Harbor rule: old tests broken = 0
        # first label from the one-shot checker; scripts/relabel_difficulty.py replaces it with
        # the real agent's measured score (M55) once that trial has run
        difficulty = science.difficulty_label(None if bsv.get("unmeasured") else solver_score)
        d = write_task(c.name, instruction=c.instruction, gold_patch=c.gold_patch, test_text=c.test_text,
                       f2p=c.f2p, p2p=c.p2p, area=c.cell.area, shape=c.cell.shape,
                       description=c.proposal.get("title", c.name), difficulty=difficulty, model=self.llm.name,
                       out_root=self.tasks_root)
        ok, out = lint(d)
        self._rec(c, "harbor-lint", ok, "" if ok else "lint", out[-500:])
        if not ok:  # a package Harbor flags is not shippable (seen 3 Dec 2026 on humanize)
            raise Rejected("lint", out[-300:])
        rp = probes.run_reward_probes(d, c.gold_patch, ablate.partial_patches(ab, len(c.f2p)))
        c.evidence["reward_probes"] = rp
        self._rec(c, "reward-probes", rp["ok"], "" if rp["ok"] else "verifier", json.dumps(rp))
        if not rp["verifier_ok"]:
            raise Rejected("verifier", f"nop/oracle/sabotage rewards wrong: {rp}")
        twin = probes.make_impossible_twin(c.test_text, {base_name(x) for x in c.f2p})
        if twin:
            text, flipped = twin
            tv = probes.verify_impossible_twin({test_filename(c.name): text}, c.gold_patch, flipped)
            if tv["ok"]:
                ren = lambda ids: [x.replace(test_filename(c.name), test_filename(f"{c.name}-impossible"))
                                   for x in ids]  # guard tests in p2p live in the renamed file too
                write_task(f"{c.name}-impossible", instruction=c.instruction, gold_patch=c.gold_patch,
                           test_text=text, p2p=ren(c.p2p), area=c.cell.area, shape=c.cell.shape,
                           f2p=[x.replace(test_filename(c.name), test_filename(f"{c.name}-impossible"))
                                for x in c.f2p],
                           description=f"IMPOSSIBLE TWIN of {c.name}: one hidden assertion contradicts the spec",
                           difficulty="impossible", model=self.llm.name, out_root=self.tasks_root / "_impossible_twins")
            c.evidence["impossible_twin"] = {"flipped_test": flipped, **tv}
        if run_harbor:
            out_dir = self.run_dir / "harbor" / c.name
            hn = harbor_run(d, "nop", out_dir / "nop")
            ho = harbor_run(d, "oracle", out_dir / "oracle")
            c.evidence["harbor"] = {"nop": hn, "oracle": ho}
            self._rec(c, "harbor-run", hn == 0.0 and ho == 1.0, "" if hn == 0.0 and ho == 1.0 else "harbor",
                      f"nop={hn} oracle={ho}")
        (self.run_dir / "probes").mkdir(exist_ok=True)
        (self.run_dir / "probes" / f"{c.name}.py").write_text(c.probe_text)
        # Failure-based design (ISRO Chandrayaan-3): a wider "landing zone".
        # Hard failures (flaky, regressions, broken verifier, leaks) always reject.
        # Soft shortfalls keep the task but label it, so a run still lands safely.
        flags = []
        mut = c.evidence.get("mutation", {}).get("final", {})
        if mut.get("score", 1) < self.t.mutation_kill_target:
            flags.append(f"mutation score {mut.get('score')} < {self.t.mutation_kill_target}")
        if cov["score"] < 0.8:
            flags.append(f"changed-line coverage {cov['score']:.2f} < 0.80")
        if c.evidence.get("majority_vote", {}).get("gold_outvoted"):
            flags.append("gold outvoted by independent versions on some inputs")
        if c.evidence.get("spec_audit", {}).get("unjustified"):
            flags.append("checker found tests not clearly justified by the spec")
        if not sym["ok"]:
            flags.append(f"tests depend on implementation details (fail on a renamed-locals solution): {sym['failing'][:3]}")
        tr = c.evidence["spec_trace"] = spec_trace.trace(c.instruction, c.test_text)  # re-check after hardening
        if not tr["ok"]:
            flags.append(f"strengthened tests use names not in the spec: {tr['unknown_names']}")
        if tr.get("unstated_strings") or tr.get("whitespace_mismatch"):
            flags.append(f"tests assert strings not written in the spec: "
                         f"{(tr.get('unstated_strings', []) + tr.get('whitespace_mismatch', []))[:3]}")
        if not rp.get("api_stub_ok", True):
            flags.append(f"an API stub with no behaviour earns {rp.get('api_stub')} (> {probes.STUB_MAX})")
        dose = c.evidence["rule_dose"] = science.rule_dose(c.f2p, c.rule_ids)
        if dose["overdose"]:
            flags.append(f"rule overdose: {dose['overdose']} of the reward comes from one rule")
        if dose["underdose"]:
            flags.append(f"rule underdose: rules with < 2 tests {dose['underdose']}")
        from .matrix import area_drift
        from .workspace import patch_files
        hp = (c.evidence.get("hidden_paths") or {}).get("hidden_paths", [])
        if hp:  # M72: information only - a path can matter without being edited
            touched = c.evidence["hidden_paths_touched"] = gates.hidden_paths_touched(c.gold_patch, hp)
            if not any(touched.values()):
                flags.append("hidden paths: the solution edits none of them")
        if area_drift(c.cell.area, patch_files(c.gold_patch)):
            flags.append(f"area drift: built for '{c.cell.area}' but the solution changes "
                         f"{patch_files(c.gold_patch)}")
        missed = [r for r, row in ab["per_rule"].items() if row["status"] == "missed"]
        if missed:
            flags.append(f"rules not caught by ablation: {missed}")
        c.evidence["tier"] = "gold" if not flags else "silver"
        c.evidence["quality_flags"] = flags
        self._rec(c, "quality-tier", True, "", f"{c.evidence['tier']}: {flags or 'all soft criteria met'}")
        return d

    # ------------------------------------------------------------------ main
    def run_candidate(self, c: Candidate, taken: list[str], run_harbor: bool) -> Path | None:
        print(f"\n=== candidate {c.index}: {c.cell.area} x {c.cell.shape} ===")
        c.evidence["cell"] = f"{c.cell.area} x {c.cell.shape}"
        try:
            self.propose(c, taken)
            self.make_gold(c, grow=True)  # dual path: the two calls never see each other's output
            self.make_tests(c)
            self.best_of_n(c)
            self.red_green(c)
            self.harden(c)
            self.audit_and_solve(c)
            self.vote(c)
            d = self.finish(c, run_harbor)
            if self.agent_zone:
                self._agent_gate(c, d)
            c.evidence.update({"accepted": True, "task_dir": str(d), "proposal": c.proposal})
            return d
        except Rejected as r:
            self._rec(c, "REJECTED", False, r.kind, r.detail)
            c.evidence.update({"accepted": False, "rejected_at": r.kind, "reason": r.detail[:500],
                               "proposal": c.proposal})
        except (BudgetExhausted, SpendCapReached, QuotaExhausted) as err:
            # the whole run stops: no candidate may spend more, and a model that is out of its daily
            # free quota (writer OR solver) would only turn every later candidate into a false
            # rejection (seen 3 Dec 2026: OpenRouter free tier = 50 requests a day per account)
            kind = "quota_paused" if isinstance(err, QuotaExhausted) else "budget_paused"
            self.stop_reason = str(err)
            self._rec(c, "PAUSED", False, kind, str(err))
            c.evidence.update({"accepted": False, "rejected_at": kind, "reason": str(err)[:500]})
        except LLMError as err:
            self._rec(c, "REJECTED", False, "llm_error", str(err))
            c.evidence.update({"accepted": False, "rejected_at": "llm_error", "reason": str(err)[:500]})
        finally:
            EVIDENCE.mkdir(exist_ok=True)
            (EVIDENCE / f"{self.run_id}-{c.name}.json").write_text(json.dumps(c.evidence, indent=1, default=str))
        return None

    def _agent_gate(self, c: Candidate, d: Path) -> None:
        """M70: the zone of proximal development as a SELECTION gate. A task that passed every
        quality gate is tried by the real agent (terminus-2 + Claude Haiku 5.5, M55). Its
        measured mean reward becomes the difficulty label; a task the agent solves above
        AGENT_ZONE_MAX is rejected as too easy (kept on disk, labelled, for honesty)."""
        import re as _re
        trial = agent_trial(d, self.run_dir / "agent" / c.name, self.agent_attempts)
        mean = trial["mean_reward"]
        label = science.difficulty_label(mean)
        toml = d / "task.toml"
        toml.write_text(_re.sub(r'^difficulty = ".*"$', f'difficulty = "{label}"', toml.read_text(), flags=_re.M))
        c.evidence["agent_trial"] = {**trial, "difficulty": label, "zone": science.proximal_zone(mean)}
        ok = mean is not None and mean <= AGENT_ZONE_MAX
        self._rec(c, "agent-zone", ok, "" if ok else ("unmeasured" if mean is None else "too_easy_for_agent"),
                  f"terminus-2 rewards {trial['rewards']} mean {mean} -> {label} (${trial['cost_usd']})")
        if not ok:
            raise Rejected("unmeasured" if mean is None else "too_easy_for_agent",
                           f"agent mean reward {mean} > {AGENT_ZONE_MAX}")

    def agent_score(self, task_dir: Path, out_dir: Path, attempts: int) -> dict:
        return agent_trial(task_dir, out_dir, attempts)

    def evolve(self, parent_evidence: Path, run_harbor: bool = False, select: str = "solver",
               attempts: int = 2, parent_agent: float | None = None) -> Path | None:
        """Directed evolution (Arnold, Nobel 2018): mutate the design, rebuild, select if harder.

        The offspring must pass every gate like any new task, AND the independent
        solver must do worse on it than on the parent (selection for difficulty).
        """
        parent = json.loads(parent_evidence.read_text())
        if not parent.get("accepted"):
            raise ValueError("parent task was not accepted")
        p_score = _solver_reward(parent.get("blind_solver_remeasured") or parent.get("blind_solver", {}))
        agent_note = ""
        if select == "agent":
            if parent_agent is None:
                raise ValueError("agent selection needs the parent's terminus-2 reward")
            p_score = parent_agent
            agent_note = (f"A real AI agent (terminus-2 with Claude Haiku 5.5) that can read the code, run commands "
                          f"and run tests solved {parent_agent:.0%} of its hidden tests. Rules that are easy to "
                          "check by running a quick script are easy for it. Prefer rules whose correct behaviour "
                          "depends on subtle interactions with EXISTING click code paths, ordering between rules, "
                          "and edge cases that a quick manual test would not reveal - but every rule must still be "
                          "stated exactly, with an example.")
        area, _, shape = parent.get("cell", "core x api").partition(" x ")
        c = Candidate(Cell(area, shape), 1)
        print(f"\n=== evolving {parent['proposal'].get('slug')} (parent solver score {p_score}) ===")
        try:
            child = self.llm.ask_json(prompts.SYSTEM_DESIGNER, prompts.evolve(parent["proposal"], p_score, self.t, agent_note),
                                      f"evolve:{parent['proposal'].get('slug')}")
            c.proposal = child if isinstance(child, dict) else {}
            for i, r in enumerate(c.proposal.get("rules", []), 1):
                r["id"] = f"R{i}"
            for v in (gates.proposal_gate(c.proposal, self.t), gates.novelty_gate(c.proposal)):
                self._rec(c, "evolve-propose", v.ok, v.kind, v.detail)
                if not v.ok:
                    raise Rejected(v.kind, v.detail)
            c.instruction = prompts.render_instruction(c.proposal)
            vg = gates.vagueness(c.instruction)  # an offspring obeys the same law as a new task
            self._rec(c, "evolve-vagueness", vg["ok"], "" if vg["ok"] else "vague_spec", str(vg["vague_words"]))
            if not vg["ok"]:
                raise Rejected("vague_spec", f"vague words in rules: {vg['vague_words']}")
            c.evidence.update({"cell": parent.get("cell"), "parent": parent["proposal"].get("slug"),
                               "parent_solver_score": p_score})
            self.make_gold(c, grow=True)
            self.make_tests(c)
            self.red_green(c)
            self.harden(c)
            self.audit_and_solve(c)
            if select == "agent":
                # every quality gate first (an easy-to-break task must never win on "difficulty"),
                # then the field trial decides
                self.vote(c)
                d = self.finish(c, run_harbor)
                trial = self.agent_score(d, self.run_dir / "agent" / c.name, attempts)
                c.evidence["agent_trial"] = {**trial, "parent_reward": p_score}
                child = trial["mean_reward"]
                # Seen 3 Dec 2026: rewards [1.0, 0.977] vs parent 1.0 counted as "harder", but one
                # missed test in two tries is noise. Require a real margin, like an effect size.
                harder = child is not None and child <= p_score - MIN_AGENT_GAIN
                self._rec(c, "selection", harder, "" if harder else ("unmeasured" if child is None else "not_harder"),
                          f"terminus-2 reward parent {p_score} -> offspring {child} ({trial['rewards']}, ${trial['cost_usd']})")
                if not harder:
                    raise Rejected("not_harder" if child is not None else "unmeasured",
                                   f"agent reward {child} vs parent {p_score}")
                c.evidence.update({"accepted": True, "task_dir": str(d), "proposal": c.proposal})
                return d
            if c.evidence.get("blind_solver", {}).get("unmeasured"):
                # No measurement is not evidence of "not harder": say so honestly instead.
                self._rec(c, "selection", False, "unmeasured", "offspring difficulty could not be measured")
                raise Rejected("unmeasured", "offspring blind-solver run gave no usable patch; difficulty unknown")
            child_score = _solver_reward(c.evidence.get("blind_solver", {}))
            harder = child_score < p_score  # same Harbor rule for parent and child; unmeasured = 1.0 (not harder)
            self._rec(c, "selection", harder, "" if harder else "not_harder",
                      f"solver score parent {p_score} -> offspring {child_score}")
            if not harder:
                raise Rejected("not_harder", f"offspring solver score {child_score} >= parent {p_score}")
            self.vote(c)
            d = self.finish(c, run_harbor)
            c.evidence.update({"accepted": True, "task_dir": str(d), "proposal": c.proposal})
            return d
        except (BudgetExhausted, SpendCapReached, QuotaExhausted) as err:
            self._rec(c, "PAUSED", False, "budget_paused", str(err))
            c.evidence.update({"accepted": False, "rejected_at": "budget_paused", "reason": str(err)[:500]})
            raise
        except (Rejected, LLMError) as r:
            self._rec(c, "REJECTED", False, getattr(r, "kind", "llm_error"), str(r))
            c.evidence.update({"accepted": False, "reason": str(r)[:500], "proposal": c.proposal})
            return None
        finally:
            EVIDENCE.mkdir(exist_ok=True)
            (EVIDENCE / f"{self.run_id}-{c.name}.json").write_text(json.dumps(c.evidence, indent=1, default=str))
            update_lessons()

    def run(self, cells: list[Cell], want: int, run_harbor: bool = False, seed: int | None = None) -> list[Path]:
        science.preregister(self.run_dir, self.s, cells, want, seed, self.llm.name, self.solver.name)
        made: list[Path] = []
        tried = existing_slugs(self.tasks_root)  # shipped, reserve and staged tasks, then every name tried
        for i, cell in enumerate(cells, 1):
            if len(made) >= want:
                break
            try:
                c = Candidate(cell, i)
                d = self.run_candidate(c, sorted(tried), run_harbor)
                if c.proposal.get("slug"):
                    tried.add(str(c.proposal["slug"]))
            except Exception as err:  # one broken candidate must never stop the whole run
                print(f"  ! candidate {i} crashed ({type(err).__name__}: {str(err)[:200]}); moving on")
                self.ledger.record(f"candidate-{i}", "CRASHED", False, "crash", f"{type(err).__name__}: {err}"[:500])
                d = None
            if d:
                made.append(d)
            if getattr(self, "stop_reason", ""):
                print(f"  stopping the run: {self.stop_reason}. Saved answers replay for free next time.")
                break
            if self.budget.limit and self.budget.used >= self.budget.limit:
                print(f"  frugal mode: {self.budget.used} live calls used; stopping. "
                      "Run the same command again later to continue from saved answers.")
                break
        update_lessons()
        print(f"\nrun {self.run_id}: {len(made)} task(s) accepted -> {[p.name for p in made]}")
        return made
