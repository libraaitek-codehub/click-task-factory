"""What would a run cost on a PAID model? Measured, not guessed.

Reads the real token counts that factory/llm.py logs for every live call
(runs/*/calls.jsonl, "tokens": input / output / thinking) and prices them.

Prices: Gemini API paid tier, Standard, USD per 1M tokens, read from
https://aistudio.google.com/docs/pricing on 2 Dec 2026 (thinking tokens are
billed as output). Edit PRICES if they change.

Usage:  python scripts/cost_estimate.py [runs/<run-id>]   (default: newest run)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PRICES = {  # model: (input, output incl. thinking)
    "gemini-3.8-flash": (0.75, 3.75),        # until 31 Dec 2026; $1.50 / $7.50 from 1 Jan 2027
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3-flash-preview": (0.50, 3.00),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
}


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    run = Path(sys.argv[1]) if len(sys.argv) > 1 else max((root / "runs").glob("2*/"), key=lambda p: p.name)
    rows = [json.loads(line) for line in (run / "calls.jsonl").read_text().splitlines() if line.strip()]
    live = [r for r in rows if not r.get("replayed") and r.get("tokens")]
    if not live:
        print(f"{run}: no live calls with token counts yet")
        return 1
    tin = sum(r["tokens"].get("input", 0) for r in live)
    tout = sum(r["tokens"].get("output", 0) + r["tokens"].get("thinking", 0) for r in live)
    print(f"{run.name}: {len(live)} live calls measured, {tin:,} input tokens, {tout:,} output+thinking tokens")
    print(f"average per call: {tin // len(live):,} in, {tout // len(live):,} out\n")
    print("If the same calls ran on a paid model:")
    for model, (pi, po) in PRICES.items():
        cost = tin / 1e6 * pi + tout / 1e6 * po
        print(f"  {model:24} ${cost:6.2f} for these calls   (${cost / len(live) * 100:5.2f} per 100 calls)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
