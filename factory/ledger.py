"""The failure ledger: "fail, record, learn, succeed".

Every stage of every candidate writes one line here: what was tried, whether
it passed, and why not. Nothing is thrown away silently.

lessons() turns past failures into short rules ("tests asserted a message the
spec never stated"), which are fed into the next prompts, so the factory gets
better from its own failures across runs.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from .config import LESSONS_ROOT, ROOT, RUNS

LESSONS_FILE = LESSONS_ROOT / "lessons.json"  # shared by every repository

# failure kind -> advice we give the model next time
ADVICE = {
    "edit_not_found": "Each `search` text must be copied exactly from the current file, including indentation; keep search blocks short (3-8 lines).",
    "syntax_error": "Return complete, syntactically valid Python; do not truncate code.",
    "gold_fails_tests": "Implement every numbered rule exactly as written, including exact error messages.",
    "tests_wrong": "Only assert behaviour the spec states explicitly; never assert unstated messages, ordering or formatting.",
    "regression_broken": "Keep all existing behaviour unchanged when the new option/argument is not used.",
    "tests_pass_at_base": "Every test must exercise the NEW feature, so it fails on the original code.",
    "too_few_tests": "Write at least the required number of tests, at least two per rule, each test checking one behaviour.",
    "rule_not_covered": "Every numbered rule needs its own tests named test_r<N>_...",
    "weak_tests": "Write tests that check exact values and every branch of each rule, not just that no error is raised.",
    "unmeasured": "Copy each search block exactly from the file and make it unique (add a nearby line).",
    "too_small": "Design a feature that needs changes in at least two source files and real logic, not a thin wrapper.",
    "not_novel": "Pick a feature whose public names do not exist in click or its upstream main branch.",
    "flaky": "Tests must be deterministic: no time, randomness, network or ordering of dicts/sets.",
    "mutants_survive": "Add tests for boundary values and for each branch of the new code. For exact messages, compare the whole line (e.g. `line in result.output.splitlines()` or `==`), not a substring: `'msg' in output` also accepts 'XXmsg'.",
    "too_easy": "Use at least 3 difficulty levers (cross-module, existing-interaction, ordering, state, exact-output, backward-compat, error-paths, resource-lifecycle, grammar) and name them.",
    "relation_broken": "Make sure the reference behaviour satisfies every relation the spec implies.",
    "narrow_test": "Tests may only import or call names that already exist in click or are written in the spec; every exact string a test compares must be quoted in the spec.",
    "stub_rewarded": "Some tests pass for an implementation that has the new names but no behaviour: every test must expect a result that only the real behaviour gives.",
    "rule_overdose": "Keep rules balanced: no rule above a quarter of the tests; loop over inputs inside one test instead of pytest.mark.parametrize.",
    "vague_spec": "Every rule must state exact behaviour: no 'appropriately', 'properly', 'gracefully', 'etc.'; give the exact value, message or order.",
    "unclear_spec": "Each rule must be checkable from the text alone, with a concrete example.",
}


GENESIS = "0" * 64


def _row_hash(row: dict) -> str:
    import hashlib
    body = {k: v for k, v in row.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def verify_chain(path: Path) -> dict:
    """Check a ledger's chain of custody. Rows written before the chain existed are counted
    as 'unchained' (honest: they cannot be verified), and the chain must hold after them."""
    prev, n, unchained = None, 0, 0
    for i, line in enumerate(l for l in path.read_text().splitlines() if l.strip()):
        row = json.loads(line)
        if "hash" not in row:
            unchained += 1
            continue
        if row["hash"] != _row_hash(row):
            return {"ok": False, "broken_at_row": i + 1, "why": "row content changed"}
        if prev is not None and row["prev_hash"] != prev:
            return {"ok": False, "broken_at_row": i + 1, "why": "a row before it was removed or changed"}
        prev, n = row["hash"], n + 1
    return {"ok": True, "chained_rows": n, "unchained_old_rows": unchained}


class Ledger:
    def __init__(self, run_dir: Path):
        self.path = run_dir / "ledger.jsonl"
        run_dir.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str:
        if not self.path.exists():
            return GENESIS
        last = ""
        for line in self.path.read_text().splitlines():
            if line.strip():
                last = line
        return json.loads(last).get("hash", GENESIS) if last else GENESIS

    def record(self, candidate: str, stage: str, ok: bool, kind: str = "", detail: str = "",
               attempt: int = 0, **extra) -> None:
        row = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "candidate": candidate,
               "stage": stage, "ok": ok, "kind": kind, "attempt": attempt,
               "detail": detail[:2000], **extra}
        # Chain of custody (forensic law): every row carries the hash of the row before it,
        # so deleting or editing any earlier row breaks the chain (verify_chain finds where).
        row["prev_hash"] = self._last_hash()
        row["hash"] = _row_hash(row)
        with self.path.open("a") as f:
            f.write(json.dumps(row) + "\n")
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {candidate} :: {stage}" + (f" ({kind})" if kind else "")
              + (f" - {detail[:160]}" if detail and not ok else ""))

    def rows(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line]


def update_lessons() -> dict:
    """Count failure kinds over all runs and store the top ones as lessons."""
    counts: Counter[str] = Counter()
    ledgers = set(LESSONS_ROOT.glob("*/ledger.jsonl")) | set(RUNS.glob("*/ledger.jsonl")) | \
        set((ROOT / "out").glob("*/runs/*/ledger.jsonl"))
    for ledger in sorted(ledgers):
        if ledger.parent.name.startswith("offline-demo"):
            continue  # the scripted demo fails on purpose; it must not teach real runs
        for line in ledger.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if not row["ok"] and row.get("kind"):
                counts[row["kind"]] += 1
    lessons = {"counts": dict(counts.most_common()),
               "advice": [ADVICE[k] for k, _ in counts.most_common(6) if k in ADVICE]}
    LESSONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    LESSONS_FILE.write_text(json.dumps(lessons, indent=2))
    return lessons


def lessons_text() -> str:
    if not LESSONS_FILE.exists():
        return ""
    advice = json.loads(LESSONS_FILE.read_text()).get("advice", [])
    if not advice:
        return ""
    return "Lessons from earlier failed attempts (avoid these mistakes):\n" + "\n".join(
        f"- {a}" for a in advice)
