"""Measurements across tasks and models, using ideas borrowed from science.

cross_matrix   tests of task i vs gold of task j (variation, as a number)
               + Jaccard overlap of the files each task changes
solve()        one model tries a task from the spec alone (one shot), scored by
               the real verifier script
bench()        several models x several tasks, reported like a psychometric test:
                 - solve rate with a Wilson 95% confidence interval (statistics)
                 - per-task discrimination = spread of rewards across models
                   (classical test theory / item response theory: a good item
                   separates strong from weak test-takers)
                 - Shannon entropy of the pass/fail outcomes (information theory:
                   a task every model passes, or every model fails, carries 0 bits)
                 - pass^k (tau-bench, Yao et al. 2024): the chance that ALL k
                   tries succeed. pass@k rewards luck, pass^k rewards reliability.
                 - paired differences between models with a standard error
                   (Miller 2024, "Adding Error Bars to Evals"): compare two
                   models task by task, not by their averages, which removes
                   the task-difficulty noise that both share.
"""

from __future__ import annotations

import json
import math
import re
from itertools import combinations
from pathlib import Path

from .docker_run import run_patches, run_verifier
from .llm import LLM, LLMError
from .prompts import SYSTEM_DEVELOPER, solver as solver_prompt
from .repo_map import read_files
from .workspace import EditError, edits_to_patch, patch_files


def _task_parts(d: Path) -> tuple[str, str, dict[str, str]]:
    gold = (d / "solution" / "patch.diff").read_text()
    tests = {p.name: p.read_text() for p in (d / "tests").glob("test_feature_*.py")}
    return (d / "instruction.md").read_text(), gold, tests


def cross_matrix(task_dirs: list[Path]) -> dict:
    names = [d.name for d in task_dirs]
    parts = {d.name: _task_parts(d) for d in task_dirs}
    m: dict[str, dict[str, float]] = {}
    for i in names:
        _, _, tests_i = parts[i]
        res = run_patches(tests_i, {j: parts[j][1] for j in names})
        m[i] = {}
        f2p_file = next(d for d in task_dirs if d.name == i) / "tests" / "fail_to_pass.json"
        f2p_i = set(json.loads(f2p_file.read_text())) if f2p_file.exists() else None
        for j in names:
            r = res[j]
            # count only task i's fail-to-pass tests (guard tests pass everywhere by design)
            feats = [k for k in r if "/test_feature_" in k and (f2p_i is None or k in f2p_i)]
            m[i][j] = round(sum(r[k] == "passed" for k in feats) / len(feats), 3) if feats else 0.0
    files = {n: set(patch_files(parts[n][1])) for n in names}
    jacc = {i: {j: round(len(files[i] & files[j]) / max(1, len(files[i] | files[j])), 2)
                for j in names} for i in names}
    off = [m[i][j] for i in names for j in names if i != j]
    return {"tasks": names, "tests_i_vs_gold_j": m, "file_jaccard": jacc,
            "max_off_diagonal": max(off) if off else None,
            "mean_off_diagonal": round(sum(off) / len(off), 3) if off else None}


def solve(llm: LLM, task_dir: Path, target_files: list[str] | None = None, trial: int = 0) -> dict:
    instruction, gold, _ = _task_parts(task_dir)
    files = target_files or patch_files(gold)
    prompt = solver_prompt(instruction, read_files(files))
    if trial:  # a different prompt text = a fresh (uncached) independent try
        prompt += f"\n\n(Independent attempt number {trial + 1}.)"
    try:
        ans = llm.ask_json(SYSTEM_DEVELOPER, prompt, f"solve:{task_dir.name}:{trial}")
        patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
    except (LLMError, EditError, RuntimeError, ValueError) as err:
        msg = str(err)
        # an overloaded / rate-limited free server says nothing about coding skill
        unavailable = bool(re.search(r"HTTP (429|503)|rate.?limit|high demand", msg, re.I))
        return {"model": llm.name, "reward": 0.0, "error": msg[:300], "unavailable": unavailable}
    return {"model": llm.name, **run_verifier(task_dir, patch)}


def wilson(successes: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))


def rule_of_succession(successes: int, n: int) -> float:
    """Laplace (1814): after s successes in n tries, the chance the NEXT try
    succeeds is (s + 1) / (n + 2). It never says 0% or 100% from a few tries,
    which is exactly right for a 5-task benchmark (the sunrise problem)."""
    return round((successes + 1) / (n + 2), 3)


def entropy(p: float) -> float:
    return 0.0 if p in (0.0, 1.0) else round(-(p * math.log2(p) + (1 - p) * math.log2(1 - p)), 3)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """Unbiased estimate of P(all k of k tries succeed) from c successes in n tries."""
    if k > n:
        raise ValueError("need at least k trials")
    return math.comb(c, k) / math.comb(n, k)


def pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased estimate of P(at least one of k tries succeeds) (Chen et al. 2021)."""
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def paired_difference(a: list[float], b: list[float], z: float = 1.96) -> dict:
    """Mean of per-task differences a_i - b_i, with standard error and 95% interval."""
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    if n == 0:
        return {"n": 0}
    mean = sum(d) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1)) if n > 1 else 0.0
    se = sd / math.sqrt(n)
    return {"n": n, "mean_diff": round(mean, 3), "se": round(se, 3),
            "ci95": (round(mean - z * se, 3), round(mean + z * se, 3)),
            "significant": n > 1 and abs(mean) > z * se}


def _valid(tries: list[dict]) -> list[dict]:
    """Tries that measured skill. An overloaded or rate-limited free server (HTTP 429/503)
    says nothing about coding, so such a try is left out, never counted as a 0."""
    return [r for r in tries if not r.get("unavailable")]


def bench(llms: list[LLM], task_dirs: list[Path], trials: int = 1) -> dict:
    rows = {d.name: {llm.name: [solve(llm, d, trial=t) for t in range(trials)] for llm in llms}
            for d in task_dirs}
    per_model = {}
    for llm in llms:
        measured = [d.name for d in task_dirs if _valid(rows[d.name][llm.name])]
        rewards = [per_model_reward(rows, t, llm.name) for t in measured]
        solved = sum(r == 1.0 for r in rewards)
        succ = [(len(_valid(rows[t][llm.name])), sum(r["reward"] == 1.0 for r in _valid(rows[t][llm.name])))
                for t in measured]
        k = min((n for n, _ in succ), default=0)
        per_model[llm.name] = {"mean_reward": round(sum(rewards) / len(rewards), 3) if rewards else None,
                               "fully_solved": solved, "tasks": len(rewards),
                               "tasks_unavailable": len(task_dirs) - len(measured),
                               "solve_rate_95ci": wilson(solved, len(rewards)),
                               "next_task_solve_chance_laplace": rule_of_succession(solved, len(rewards)),
                               "trials_per_task": trials,
                               f"pass@{k}": round(sum(pass_at_k(n, c, k) for n, c in succ) / len(succ), 3) if succ and k else None,
                               f"pass^{k}": round(sum(pass_hat_k(n, c, k) for n, c in succ) / len(succ), 3) if succ and k else None}
    pairs = {}
    for a, b in combinations(llms, 2):
        both = [d.name for d in task_dirs if _valid(rows[d.name][a.name]) and _valid(rows[d.name][b.name])]
        pairs[f"{a.name} - {b.name}"] = paired_difference([per_model_reward(rows, t, a.name) for t in both],
                                                          [per_model_reward(rows, t, b.name) for t in both])
    per_task = {}
    for d in task_dirs:
        rs = [per_model_reward(rows, d.name, m.name) for m in llms if _valid(rows[d.name][m.name])]
        if not rs:
            per_task[d.name] = {"mean_reward": None, "note": "no model could be measured"}
            continue
        mean = sum(rs) / len(rs)
        sd = math.sqrt(sum((r - mean) ** 2 for r in rs) / len(rs))
        p_solved = sum(r == 1.0 for r in rs) / len(rs)
        per_task[d.name] = {"mean_reward": round(mean, 3), "discrimination_sd": round(sd, 3),
                            "outcome_entropy_bits": entropy(p_solved), "models_measured": len(rs)}
    return {"rows": rows, "per_model": per_model, "per_task": per_task, "paired": pairs}


def per_model_reward(rows: dict, task: str, model: str) -> float:
    tries = _valid(rows[task][model])
    return sum(r["reward"] for r in tries) / len(tries)


def save(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str))
