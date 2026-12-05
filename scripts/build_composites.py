"""Build composite tasks (M9 self-assembly) from two finished tasks, then measure them.

For each pair A + B:
  1. assemble: both gold patches must apply together; the combined feature tests must pass
     red/green with ZERO broken old tests (all 2,434); harbor lint; reward probes (nop, oracle,
     sabotage, tamper, shadow). No AI is used.
  2. dose check (M53): no rule above 25% of the graded tests.
  3. field trial (M55): Harbor's terminus-2 agent with Claude Haiku 5.5, capped by
     FACTORY_MAX_USD (the trial refuses to start if the worst case could cross the cap).

Composites are written to tasks/_composites/ and are shipped as an EXTRA set next to the
5 main tasks. Their difficulty is "unmeasured" until the agent trial measures it.

    FACTORY_MAX_USD=2 python scripts/build_composites.py [--attempts 2] [--no-agent]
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
from factory.assemble import assemble  # noqa: E402
from factory.config import EVIDENCE, TASKS  # noqa: E402
from factory.llm import SpendCapReached  # noqa: E402
from factory.pipeline import agent_trial  # noqa: E402

PAIRS = [  # chosen so the two solutions touch different files ("binding sites" do not clash)
    ("context-error-callbacks", "completion-help-max-length"),
    ("cli-runner-env-scope", "help-variables-command-path"),
    ("color-env-precedence", "context-error-callbacks"),
]
OUT = TASKS / "_composites"


def accepted_evidence(name: str) -> Path:
    files = [p for p in sorted(EVIDENCE.glob(f"2*-{name}.json")) if json.loads(p.read_text()).get("accepted")]
    return files[-1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--attempts", type=int, default=2)
    ap.add_argument("--no-agent", action="store_true")
    args = ap.parse_args()
    summary = []
    for a, b in PAIRS:
        print(f"\n=== composite {a} + {b} ===", flush=True)
        res = assemble(TASKS / a, TASKS / b, accepted_evidence(a), accepted_evidence(b), out_root=OUT)
        row = {"parts": [a, b], "ok": res.get("ok"), "reason": res.get("reason", "")}
        if not res.get("ok"):
            print(f"  REJECTED: {res.get('reason') or res.get('reward_probes')}")
            summary.append(row)
            continue
        d = Path(res["task_dir"])
        f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
        dose = science.rule_dose(f2p, [r["id"] for r in res["proposal"]["rules"]])
        row.update({"task": d.name, "f2p": res["f2p"], "p2p": res["p2p"],
                    "reward_probes": res["reward_probes"], "rule_dose": dose})
        print(f"  built {d.name}: {res['f2p']} feature tests, {res['p2p']} old tests, probes {res['reward_probes']}")
        print(f"  dose: overdose {dose['overdose'] or 'none'}, underdose {dose['underdose'] or 'none'}")
        if not args.no_agent:
            try:
                trial = agent_trial(d, ROOT / "runs" / f"terminus-composite-{d.name}", args.attempts)
            except SpendCapReached as err:
                print(f"  agent trial not run: {err}")
                trial = {"mean_reward": None, "error": str(err)}
            row["agent_trial"] = trial
            print(f"  terminus-2: mean reward {trial.get('mean_reward')} {trial.get('rewards')} "
                  f"cost ${trial.get('cost_usd')}")
            mean = trial.get("mean_reward")
            if mean is not None:  # write the MEASURED difficulty, never a guess
                toml = d / "task.toml"
                label = science.difficulty_label(mean)
                toml.write_text(re.sub(r'^difficulty = ".*"$', f'difficulty = "{label}"', toml.read_text(), flags=re.M))
                row["difficulty"] = label
        ev = EVIDENCE / f"assembled-{d.name}.json"
        full = json.loads(ev.read_text())
        full.update({k: v for k, v in row.items() if k in ("rule_dose", "agent_trial", "difficulty")})
        ev.write_text(json.dumps(full, indent=1, default=str))
        summary.append(row)
    (EVIDENCE / "composites.json").write_text(json.dumps(summary, indent=1, default=str))
    print("\nsummary:")
    for r in summary:
        print(f"  {' + '.join(r['parts'])}: ok={r['ok']} f2p={r.get('f2p')} "
              f"agent={(r.get('agent_trial') or {}).get('mean_reward')} {r.get('reason', '')[:100]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
