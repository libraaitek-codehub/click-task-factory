"""Run the factory on chosen cells (area x shape), e.g. to fill gaps in variety.

    python scripts/run_cells.py files:grammar types:api testing:precedence --want 3

Accepted task names already in tasks/ are passed as "taken" so ideas do not repeat.
Uses the same settings (env vars), dollar cap and gates as `python -m factory run`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory import science  # noqa: E402
from factory.config import TASKS, Settings  # noqa: E402
from factory.matrix import Cell  # noqa: E402
from factory.pipeline import Candidate, Factory  # noqa: E402
from factory.report import build  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("cells", nargs="+", help="area:shape")
ap.add_argument("--want", type=int, default=1)
args = ap.parse_args()
cells = [Cell(*c.split(":", 1)) for c in args.cells]
f = Factory(Settings())
science.preregister(f.run_dir, f.s, cells, args.want, None, f.llm.name, f.solver.name)
taken = sorted(d.name for d in TASKS.iterdir() if (d / "task.toml").exists() and not d.name.startswith("_"))
made = []
for i, cell in enumerate(cells, 1):
    if len(made) >= args.want or getattr(f, "stop_reason", ""):
        break
    try:
        d = f.run_candidate(Candidate(cell, i), taken + [p.name for p in made], False)
    except Exception as err:  # one broken candidate never stops the batch
        print(f"  ! candidate {i} crashed ({type(err).__name__}: {str(err)[:200]})")
        d = None
    if d:
        made.append(d)
print(f"\nrun {f.run_id}: {len(made)} task(s) accepted -> {[p.name for p in made]}")
print(f"report: {build()}")
