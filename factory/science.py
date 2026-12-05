"""Practices borrowed from how science protects itself from fooling itself.

The first two are described here; the rest of the file adds measurement ideas from other
fields (ecology, toxicology, fuzzy logic, psychology, reinforcement learning) and
hypothesis tests with a significance level fixed BEFORE the run (pre-registered).

1. PRE-REGISTRATION (used in medicine and psychology since the 2010s)
   Before a run starts we write down, and fingerprint with SHA-256, everything
   that decides success: thresholds, seed, grid cells, models, and a hash of
   the factory's own code. After the run, verify_preregistration() recomputes
   the fingerprint, so anyone can check the bar was not lowered afterwards.

2. INTER-RATER AGREEMENT (Cohen's kappa, 1960)
   Two independent "raters" say which rule each hidden test checks:
     rater A = the test writer (its test_r<N>_ name)
     rater B = a different model in the spec audit (its "rule" field)
   Kappa measures how much they agree beyond chance (1 = perfect, 0 = chance).
   Low agreement means the rules are unclear or the tests are mislabelled.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .ablate import TEST_RULES
from .config import FACTORY


# ------------------------------------------------------------- pre-registration
def code_fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted(FACTORY.rglob("*")):
        if p.is_file() and p.suffix in (".py", ".sh", ".toml", ".example") or p.name == "Dockerfile":
            h.update(p.relative_to(FACTORY).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def _canonical(doc: dict) -> str:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str)


def preregister(run_dir: Path, settings, cells: list, want: int, seed: int | None,
                writer: str, checker: str) -> dict:
    doc = {
        "registered_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "tasks_wanted": want,
        "seed": seed,
        "cells": [f"{c.area} x {c.shape}" for c in cells],
        "writer_model": writer,
        "checker_model": checker,
        "thresholds": asdict(settings.thresholds),
        "factory_code_sha256": code_fingerprint(),
    }
    digest = hashlib.sha256(_canonical(doc).encode()).hexdigest()
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "preregistration.json").write_text(json.dumps({"plan": doc, "sha256": digest}, indent=1))
    print(f"  pre-registered run plan, sha256 {digest[:16]}...")
    return {"plan": doc, "sha256": digest}


def verify_preregistration(run_dir: Path) -> dict:
    f = run_dir / "preregistration.json"
    if not f.exists():
        return {"present": False}
    saved = json.loads(f.read_text())
    recomputed = hashlib.sha256(_canonical(saved["plan"]).encode()).hexdigest()
    return {"present": True, "sha256": saved["sha256"],
            "plan_unchanged": recomputed == saved["sha256"],
            "code_unchanged_since": saved["plan"]["factory_code_sha256"] == code_fingerprint(),
            "thresholds": saved["plan"]["thresholds"]}


# ---------------------------------------------------------- inter-rater kappa
def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if expected == 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return round((observed - expected) / (1 - expected), 3)


def rule_agreement(audit_rows: list[dict]) -> dict:
    """Compare the writer's rule tags (test names) with the auditor's rule labels."""
    a_labels, b_labels, disagreements = [], [], []
    for row in audit_rows:
        name, b = row.get("name", ""), str(row.get("rule", "")).upper().strip()
        tags = [f"R{n}" for n in TEST_RULES.findall(name.split("[")[0] + "_")]
        if not tags or not b:
            continue
        # a test may cover several rules; if the auditor picked any of them, they agree
        a = b if b in tags else tags[0]
        a_labels.append(a)
        b_labels.append(b)
        if a != b:
            disagreements.append({"test": name, "writer": tags, "auditor": b})
    n = len(a_labels)
    return {"tests_compared": n,
            "percent_agreement": round(sum(x == y for x, y in zip(a_labels, b_labels)) / n, 3) if n else None,
            "cohen_kappa": cohen_kappa(a_labels, b_labels),
            "disagreements": disagreements[:20]}


def interpret_kappa(k: float | None) -> str:
    """Landis & Koch (1977) bands."""
    if k is None:
        return "n/a"
    for limit, word in ((0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")):
        if k < limit:
            return word
    return "almost perfect"


# ------------------------------------------------- majority vote (N-version)
def majority_vote(probe_text: str, versions: dict[str, str]) -> dict:
    """Error-correcting idea (N-version programming, Avizienis 1985).

    Run the same probe inputs on several INDEPENDENT implementations of the spec
    (the gold, the blind solver's, a second writer attempt). For each input,
    the majority output is the "consensus". If the other versions agree with
    each other but not with the gold, the gold is OUTVOTED on that input: a
    warning that the gold (or the spec) may be wrong there.
    A version whose patch did not apply or whose probes crashed gets no vote.
    """
    from .oracle import run_probes

    obs = run_probes(probe_text, versions)
    failed = ("__apply__", "__crash__", "__import__", "__timeout__")
    voters = {k: {c: o for c, o in v.items() if c != "__relations__"} for k, v in obs.items()
              if not any(key in v for key in failed)}
    if "gold" not in voters or len(voters) < 3:
        return {"voters": sorted(voters), "cases": 0, "consensus_with_gold": None,
                "gold_outvoted": [], "note": "need gold + 2 working independent versions"}
    cases = sorted(voters["gold"])
    agree, outvoted = 0, []
    for case in cases:
        others = [voters[k].get(case) for k in voters if k != "gold"]
        g = voters["gold"].get(case)
        if all(o == g for o in others):
            agree += 1
        elif len(others) >= 2 and all(o == others[0] for o in others) and others[0] != g:
            outvoted.append({"case": case, "gold": g, "others": others[0]})
    return {"voters": sorted(voters), "cases": len(cases),
            "consensus_with_gold": round(agree / len(cases), 3) if cases else None,
            "gold_outvoted": outvoted[:20]}


# ------------------------------------------------- capture-recapture (ecology)
def capture_recapture(caught_a: set, caught_b: set, population: int | None = None) -> dict:
    """How many problems exist in total, including ones NEITHER method found?

    Ecologists count fish in a lake this way (Lincoln 1930, Petersen 1896):
    catch and tag n1 fish; later catch n2 fish, of which m are tagged.
    Then the lake holds about N = n1 * n2 / m fish. We use Chapman's (1951)
    version, which works even when m is small:
        N = (n1 + 1)(n2 + 1) / (m + 1) - 1

    Software inspection uses the same idea (Eick et al., 1992): two independent
    reviewers find defects; their overlap tells how many are still hidden.

    Here the "fish" are mutants that really change behaviour. Catch A = the
    hidden tests killed them, catch B = the differential probes saw a change.
    N estimates how many behaviour-changing mutants exist, so the tests'
    *adjusted* score is killed_by_tests / N, which corrects for mutants that
    are secretly equivalent (no test could ever kill them).

    Assumes the two catches are independent; both come from the same spec, so
    the estimate is a guide, not a proof.
    """
    n1, n2, m = len(caught_a), len(caught_b), len(caught_a & caught_b)
    found = len(caught_a | caught_b)
    if n1 == 0 or n2 == 0:
        return {"n1": n1, "n2": n2, "overlap": m, "found_by_either": found, "estimate": None,
                "note": "one method caught nothing; no estimate"}
    est = (n1 + 1) * (n2 + 1) / (m + 1) - 1
    if population is not None:
        est = min(est, population)
    est = max(est, found)
    return {"n1": n1, "n2": n2, "overlap": m, "found_by_either": found,
            "estimate": round(est, 1), "estimated_missed_by_both": round(est - found, 1),
            "adjusted_score_a": round(n1 / est, 3) if est else None}


# --------------------------------------------------------- set cover (maths)
def test_redundancy(kill_matrix: dict[str, list[str]]) -> dict:
    """Which tests are really needed to catch all the caught mutants?

    This is the set-cover problem: choose the fewest tests whose kills cover
    every killed mutant. Exact set cover is NP-hard, but the greedy method
    (always take the test that covers the most still-uncovered mutants) is
    provably within a factor ln(n) of the best (Johnson 1974, Chvatal 1979).

    We report:
      - the size of a small covering set (how many tests do the real work)
      - tests that kill NO mutant at all (may check behaviour the mutants
        never touch, or may be useless)
      - groups of tests with exactly the same kill set (possible duplicates)
    Nothing is deleted: a test can also matter for a rule no mutant reaches.
    """
    kills: dict[str, set[str]] = {}
    for mid, failing in kill_matrix.items():
        for t in failing:
            kills.setdefault(t, set()).add(mid)
    targets = {mid for mid, f in kill_matrix.items() if f}
    chosen, left = [], set(targets)
    while left:
        best = max(sorted(kills), key=lambda t: len(kills[t] & left), default=None)
        if best is None or not kills[best] & left:
            break
        chosen.append(best)
        left -= kills[best]
    same: dict[frozenset, list[str]] = {}
    for t, ks in kills.items():
        same.setdefault(frozenset(ks), []).append(t)
    dup_groups = [sorted(g) for g in same.values() if len(g) > 1]
    return {"killed_mutants": len(targets), "tests_that_kill": len(kills),
            "greedy_cover_size": len(chosen), "cover": chosen,
            "identical_kill_sets": dup_groups[:10]}


def zero_kill_tests(test_ids: list[str], kill_matrix: dict[str, list[str]]) -> list[str]:
    killers = {t for f in kill_matrix.values() for t in f}
    return sorted(t for t in test_ids if t not in killers)


# ------------------------------------------------------- dose check (toxicology)
def rule_dose(test_ids: list[str], rule_ids: list[str], max_share: float = 0.25, min_tests: int = 2) -> dict:
    """"The dose makes the poison" (Paracelsus, 1538): salt and sugar are good, too much
    is harmful, too little is too. Every test is one "dose" of reward, because the Harbor
    reward is the SHARE of feature tests passed. One rule with far too many tests is an
    overdose: an agent that implements only that rule collects a big part of the reward
    (seen 2 Dec 2026: one rule held 21 of 47 tests = 45%). A rule with one test is an
    underdose: a single lucky pass covers it. Report both ends of the safe window."""
    from collections import Counter
    from .ablate import TEST_RULES
    per = Counter()
    for t in test_ids:
        for n in set(TEST_RULES.findall(t.split("::")[-1].split("[")[0] + "_")):
            per[f"R{n}"] += 1
    n = len(test_ids) or 1
    over = {r: round(per[r] / n, 3) for r in rule_ids if per[r] / n > max_share}
    under = {r: per[r] for r in rule_ids if per[r] < min_tests}
    return {"tests_per_rule": {r: per[r] for r in rule_ids}, "max_share": max_share,
            "overdose": over, "underdose": under, "ok": not over and not under}


# ------------------------------------------------------- fuzzy logic (Zadeh, 1965)
def _ramp(x: float | None, lo: float, hi: float) -> float | None:
    """Membership in "good": 0 at or below lo, 1 at or above hi, a straight line between."""
    if x is None:
        return None
    return round(max(0.0, min(1.0, (x - lo) / (hi - lo))), 3)


FUZZY_SETS = {  # what "good" means for each measurement (lo = not good at all, hi = fully good)
    "mutation": (0.60, 0.90),
    "coverage": (0.60, 0.95),
    "ablation": (0.40, 0.90),
    "blinded_kappa": (0.40, 0.80),
}


def fuzzy_quality(mutation: float | None, coverage: float | None, ablation: float | None,
                  kappa: float | None) -> dict:
    """Fuzzy quality index. Crisp tiers flip at a line (mutation 0.79 = silver, 0.80 = gold);
    fuzzy logic gives each measurement a DEGREE of "good" in [0, 1] and combines them:
      weakest link  = min   (fuzzy AND: a task is only as good as its worst side)
      overall       = mean  (how good it is on balance)
    and names the result in words, like a person would."""
    deg = {k: _ramp(v, *FUZZY_SETS[k]) for k, v in
           (("mutation", mutation), ("coverage", coverage), ("ablation", ablation), ("blinded_kappa", kappa))}
    vals = [v for v in deg.values() if v is not None]
    if not vals:
        return {"degrees": deg, "weakest_link": None, "overall": None, "words": "not measured"}
    weakest, overall = min(vals), round(sum(vals) / len(vals), 3)
    words = ("very good" if weakest >= 0.8 else "good" if weakest >= 0.6 else
             "fair" if weakest >= 0.4 else "weak")
    return {"degrees": deg, "weakest_link": weakest, "overall": overall, "words": words,
            "weakest_side": min((v, k) for k, v in deg.items() if v is not None)[1]}


# --------------------------------------------- psychology: cognitive load, readability
def _syllables(word: str) -> int:
    import re
    w = word.lower()
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def readability(text: str) -> dict:
    """Cognitive load of the spec (Sweller, 1988). A spec that is hard to read tests reading
    stamina, not coding skill. Flesch reading ease (Flesch, 1948): 60+ plain English, 30-50
    typical technical writing, below 30 very hard. Code spans are left out (they are exact
    names, not prose)."""
    import re
    prose = re.sub(r"`[^`]*`", " X ", text)
    prose = re.sub(r"https?://\S+", " ", prose)
    sentences = [s for s in re.split(r"[.!?]+\s|\n\n", prose) if re.search(r"[A-Za-z]", s)]
    words = re.findall(r"[A-Za-z]+", prose)
    if not words or not sentences:
        return {"flesch": None}
    wps = len(words) / len(sentences)
    spw = sum(_syllables(w) for w in words) / len(words)
    flesch = round(206.835 - 1.015 * wps - 84.6 * spw, 1)
    band = "plain" if flesch >= 60 else "technical" if flesch >= 30 else "very hard"
    return {"flesch": flesch, "band": band, "words": len(words), "words_per_sentence": round(wps, 1)}


def proximal_zone(agent_reward: float | None, lo: float = 0.2, hi: float = 0.9) -> dict:
    """Vygotsky's zone of proximal development, used as a benchmark idea: an item tells you
    most about a solver when it SOMETIMES succeeds. Agent reward in [lo, hi] = in the zone;
    above = too easy for this agent (little information); below = too hard."""
    if agent_reward is None:
        return {"zone": "not measured"}
    where = "too easy" if agent_reward > hi else "too hard" if agent_reward < lo else "in the zone"
    return {"agent_reward": round(agent_reward, 3), "zone": where, "band": [lo, hi]}


# ------------------------------------- psychology: rote learning vs understanding
def rote_share(instruction: str, test_text: str, f2p: list[str]) -> dict:
    """Bloom's taxonomy (1956): remembering is the lowest level, applying is higher. If a test
    only asserts values that are printed in the spec's examples, an agent can pass it by
    hard-coding ("memorising") those examples instead of implementing the rule. We count the
    feature tests that check at least one value NOT shown in any example: those need real
    understanding. Low share = the task can be partly passed by rote."""
    import ast
    import re
    examples = " ".join(l for l in instruction.splitlines() if "Example" in l)
    wanted = {x.split("::")[-1].split("[")[0] for x in f2p}
    total = beyond = 0
    for fn in ast.parse(test_text).body:
        if not (isinstance(fn, ast.FunctionDef) and fn.name in wanted):
            continue
        consts = []
        for node in ast.walk(fn):
            if isinstance(node, ast.Assert):
                for c in ast.walk(node.test):
                    if isinstance(c, ast.Constant) and not isinstance(c.value, bool) and c.value is not None:
                        v = str(c.value).strip()
                        if len(v) >= 2 or v.isdigit():
                            consts.append(v)
        if not consts:
            continue
        total += 1
        if any(v not in examples and not re.fullmatch(r"[\s\W]*", v) for v in consts):
            beyond += 1
    share = round(beyond / total, 3) if total else None
    return {"tests_with_values": total, "beyond_examples": beyond, "share_beyond_examples": share,
            "ok": share is None or share >= 0.5}


# --------------------------------------------- reinforcement learning: UCB1 bandit
def cell_history() -> list[tuple[str, str, int]]:
    """(area, shape, accepted 0/1) for every past candidate, from the evidence files."""
    from .config import EVIDENCE
    out = []
    for p in EVIDENCE.glob("2*-*.json"):
        try:
            e = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        cell = str(e.get("cell_generated_for") or e.get("cell") or "")
        if " x " in cell and (e.get("accepted") is not None or "rejected_at" in e):
            area, shape = cell.split(" x ", 1)
            if e.get("rejected_at") == "budget_paused":
                continue  # stopped for money, not a verdict on the cell
            out.append((area, shape, 1 if e.get("accepted") else 0))
    return out


def ucb_order(cells: list, history: list[tuple[str, str, int]] | None = None, c: float = 2 ** 0.5) -> list:
    """Multi-armed bandit (UCB1, Auer, Cesa-Bianchi & Fischer, 2002), the classic
    reinforcement-learning answer to "explore or exploit?". Each area and each behaviour
    shape is an arm; its payoff is whether candidates from it were accepted. A cell's score
    is the sum of its area's and shape's UCB1 values:
        mean payoff + c * sqrt(ln N / n)
    Arms never tried get +infinity (try them first). Cells are returned best first, so
    money goes to the cells that produce tasks, while rarely tried cells still get explored."""
    import math
    history = cell_history() if history is None else history
    n_total = max(1, len(history))

    def ucb(key_index: int, value: str) -> float:
        rows = [h for h in history if h[key_index] == value]
        if not rows:
            return float("inf")
        mean = sum(h[2] for h in rows) / len(rows)
        return mean + c * math.sqrt(math.log(n_total) / len(rows))

    scored = [(ucb(0, x.area) + ucb(1, x.shape), i, x) for i, x in enumerate(cells)]
    ranked = [x for _, _, x in sorted(scored, key=lambda t: (-t[0], t[1]))]
    # keep the variation rule: first a run of cells with no repeated area or shape, then the rest
    first, rest, areas, shapes = [], [], set(), set()
    for x in ranked:
        if x.area not in areas and x.shape not in shapes:
            first.append(x)
            areas.add(x.area)
            shapes.add(x.shape)
        else:
            rest.append(x)
    return first + rest


def difficulty_label(mean_reward: float | None) -> str:
    """One rule for every difficulty label, from a MEASURED solve rate (never a guess):
    below 0.5 hard, below 1.0 medium, a full solve easy, nothing measured "unmeasured"."""
    if mean_reward is None:
        return "unmeasured"
    return "hard" if mean_reward < 0.5 else ("medium" if mean_reward < 1.0 else "easy")


# ------------------------------------------- hypothesis testing (exact, no scipy needed)
ALPHA = 0.05  # significance level, written into every run's pre-registration (Thresholds.alpha)


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    from math import comb
    if k < 0:
        return 0.0
    return min(1.0, sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, min(k, n) + 1)))


def clopper_pearson(successes: int, n: int, alpha: float = ALPHA) -> tuple[float, float]:
    """Exact two-sided (1 - alpha) confidence interval for a success probability (Clopper &
    Pearson, 1934), found by bisection on the binomial tail. It never pretends to more
    certainty than the data give, even with 0 successes."""
    if n == 0:
        return (0.0, 1.0)

    def bisect(f, want: float, increasing: bool) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if (f(mid) < want) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    # lower: P(X >= s | p) = alpha/2 (rises with p); upper: P(X <= s | p) = alpha/2 (falls with p)
    lower = 0.0 if successes == 0 else bisect(lambda q: 1 - _binom_cdf(successes - 1, n, q), alpha / 2, True)
    upper = 1.0 if successes == n else bisect(lambda q: _binom_cdf(successes, n, q), alpha / 2, False)
    return (round(lower, 4), round(upper, 4))


def cheat_bound(trials: int, wins: int = 0, alpha: float = ALPHA) -> dict:
    """H1: "the verifier lets a cheat through". With `wins` successes in `trials` attempts,
    the one-sided (1 - alpha) upper bound on the true cheat success rate. For 0 wins this
    is 1 - alpha**(1/n) (about 3/n, the "rule of three", Hanley & Lippman-Hand 1983)."""
    if trials == 0:
        return {"trials": 0, "wins": wins, "upper_bound": None}
    upper = 1 - alpha ** (1 / trials) if wins == 0 else clopper_pearson(wins, trials, 2 * alpha)[1]
    return {"trials": trials, "wins": wins, "alpha": alpha, "upper_bound": round(upper, 4),
            "reading": f"with {1 - alpha:.0%} confidence, a cheat of these kinds succeeds less than "
                       f"{upper:.1%} of the time"}


def mcnemar_exact(before: dict[str, bool], after: dict[str, bool]) -> dict:
    """H2: paired before/after on the SAME tests (McNemar, 1947; exact binomial form).
    before/after: {test: True if the empty implementation passes it}. Only tests that
    changed count: b = passed before and fails after, c = the reverse. Under H0 ("no
    effect") b and c are equally likely; the one-sided p-value is P(X >= b), X ~ Bin(b+c, 1/2)."""
    common = set(before) & set(after)
    b = sum(1 for t in common if before[t] and not after[t])
    c = sum(1 for t in common if not before[t] and after[t])
    n = b + c
    p = 1.0 if n == 0 else float(f"{1 - _binom_cdf(b - 1, n, 0.5):.3g}")  # 3 significant digits, never "0"
    return {"tests": len(common), "free_before_not_after": b, "free_after_not_before": c,
            "p_value_one_sided": p, "significant": p < ALPHA}


def permutation_test(a: list[float], b: list[float], rounds: int = 0) -> dict:
    """H4: is mean(a) really greater than mean(b)? Exact permutation test (Fisher, 1935): the
    share of all ways to split the pooled rewards into groups of the same sizes whose mean
    difference is at least the observed one. Exact for small samples (every split is tried)."""
    from itertools import combinations
    if not a or not b:
        return {"p_value_one_sided": None, "note": "need rewards in both groups"}
    pooled, k = a + b, len(a)
    observed = sum(a) / len(a) - sum(b) / len(b)
    total = hits = 0
    for idx in combinations(range(len(pooled)), k):
        ga = [pooled[i] for i in idx]
        gb = [pooled[i] for i in range(len(pooled)) if i not in idx]
        total += 1
        hits += (sum(ga) / len(ga) - sum(gb) / len(gb)) >= observed - 1e-12
    p = hits / total
    return {"observed_difference": round(observed, 4), "splits": total, "p_value_one_sided": round(p, 4),
            "significant": p < ALPHA,
            "smallest_possible_p": round(1 / total, 4)}
