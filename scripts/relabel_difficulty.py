"""Set every shipped task's `difficulty` from the REAL agent trial (terminus-2 + Claude Haiku).

    python scripts/relabel_difficulty.py

The first label comes from a one-shot checker model, which is a weak proxy (found in the
3 Dec 2026 code review: a task labelled "hard" was solved 1.0 by the agent). This script
writes science.difficulty_label(mean agent reward) into task.toml for every task that has
an agent trial; tasks without one keep their label. No model is called.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import science  # noqa: E402
from factory.config import TASKS  # noqa: E402
from factory.report import agent_runs  # noqa: E402


def main() -> int:
    runs = agent_runs()
    for toml in sorted(list(TASKS.glob("*/task.toml")) + list(TASKS.glob("_composites/*/task.toml"))):
        name = toml.parent.name
        mean = (runs.get(name) or {}).get("reward")
        if mean is None:
            print(f"{name}: no agent trial, label kept")
            continue
        label = science.difficulty_label(mean)
        text = toml.read_text()
        new = re.sub(r'^difficulty = ".*"$', f'difficulty = "{label}"', text, flags=re.M)
        toml.write_text(new)
        print(f"{name}: agent mean {mean} over {runs[name]['trials']} trial(s) -> {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
