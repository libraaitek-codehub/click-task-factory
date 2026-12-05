"""Score the tasks that compare_writers.sh staged with Harbor's terminus-2 agent (M55/M70).
By default each case is judged by terminus-2 + that case's OWN writer model (user's choice,
3 Dec 2026): haiku+nemotron -> Haiku, nemotron+nemotron -> Nemotron, ernie+* -> ERNIE.
Free OpenRouter judges cost $0; a paid judge is checked against FACTORY_MAX_USD.

    python scripts/judge_staged.py                 # free: list staged tasks and the worst-case cost
    source ~/.factory_keys
    python scripts/judge_staged.py --go nemotron+nemotron      # free judge: terminus-2 + Nemotron
    FACTORY_MAX_USD=3 python scripts/judge_staged.py --go haiku+nemotron   # paid judge: Haiku

--judge writer (default) uses terminus-2 + the case's own writer model as the judge.

Writes the measured difficulty into each staged task.toml and a summary per case to
evidence/compare_writers.json (gate funnel from the run log + agent rewards). Nothing is copied
into tasks/. The dollar cap is checked before every trial and is never crossed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import science  # noqa: E402
from factory.config import EVIDENCE  # noqa: E402
from factory.pipeline import AGENT_ZONE_MAX, JUDGE_MODEL, agent_trial  # noqa: E402

STAGE = ROOT / "build" / "compare"
# --judge writer (default): each case is judged by terminus-2 + that case's own writer model
WRITER_JUDGE = {"haiku": JUDGE_MODEL,
                # same model, served free by NVIDIA (per-minute limit, no daily cap; 3 Dec 2026)
                "nemotron": "nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b",
                "ernie": "openrouter/baidu/ernie-5.5-flash-preview:free"}


def judge_for(case: str, choice: str) -> str:
    return WRITER_JUDGE[case.split("+")[0]] if choice == "writer" else choice


def staged(case: Path) -> list[Path]:
    if not case.is_dir():
        print(f"  ({case.name}: nothing staged; the case has not run, or no candidate passed every gate)")
        return []
    return sorted(d for d in case.iterdir() if (d / "task.toml").exists())


def funnel(case: str) -> dict:
    """Outcome of every candidate, read from runs/compare_<case>.log."""
    log = ROOT / "runs" / f"compare_{case}.log"
    if not log.exists():
        return {}
    text = log.read_text()
    rejected = re.findall(r"\[FAIL\] (\S+) :: REJECTED \((\w+)\)", text)
    acc = re.search(r"task\(s\) accepted -> (\[.*\])", text)
    return {"candidates": len(re.findall(r"^=== candidate", text, flags=re.M)),
            "rejected": [{"task": t, "why": w} for t, w in rejected],
            "accepted": acc.group(1) if acc else "(run did not finish)",
            "hidden_path_rejections": len(re.findall(r"propose \(hidden_paths", text))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--go", action="store_true", help="really run the agent judge")
    ap.add_argument("--attempts", type=int, default=2)
    ap.add_argument("--judge", default="writer",
                    help="'writer' = terminus-2 + the case's writer model, or a Harbor model name")
    a = ap.parse_args()
    cases = [STAGE / c for c in a.cases] if a.cases else \
        sorted(p for p in STAGE.iterdir() if p.is_dir()) if STAGE.is_dir() else []
    out_file = EVIDENCE / "compare_writers.json"
    summary = json.loads(out_file.read_text()) if out_file.exists() else {}
    todo = [(c, d) for c in cases for d in staged(c)]
    print(f"{len(todo)} staged task(s); worst case ${0.10 * a.attempts * len(todo):.2f} "
          f"(observed about $0.03 per attempt)")
    for c, d in todo:
        print(f"  {c.name}: {d.name}  (judge {judge_for(c.name, a.judge)})")
    for c in cases:
        summary.setdefault(c.name, {}).update({"funnel": funnel(c.name)})
    if a.go:
        for c, d in todo:
            res = agent_trial(d, ROOT / "runs" / "compare-judge" / c.name / d.name, a.attempts,
                              model=judge_for(c.name, a.judge))
            mean = res["mean_reward"]
            label = science.difficulty_label(mean)
            if mean is not None:  # a failed run (quota, timeout) measured nothing: keep the file as it is
                toml = d / "task.toml"
                toml.write_text(re.sub(r'^difficulty = ".*"$', f'difficulty = "{label}"', toml.read_text(), flags=re.M))
            row = {**res, "difficulty": label, "agent_zone_ok": mean is not None and mean <= AGENT_ZONE_MAX}
            summary[c.name].setdefault("judged", {})[d.name] = row
            print(f"  {c.name}/{d.name}: rewards {res['rewards']} mean {mean} -> {label} (${res['cost_usd']})")
            out_file.write_text(json.dumps(summary, indent=1))  # save after every trial
    out_file.write_text(json.dumps(summary, indent=1))
    print("written", out_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
