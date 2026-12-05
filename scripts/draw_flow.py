"""Draw the factory flow chart as a static SVG (docs/img/flow.svg) from website/content.json,
the same steps, order and phase colours as the website, so the README, a PDF, a slide deck
and the video all show one picture. No dependencies; run again after editing content.json.

    python scripts/draw_flow.py
"""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "img" / "flow.svg"
NW, NH, SX, SY, COLS, TOP = 252, 88, 296, 152, 4, 78   # node size, step, columns, title space
FONT = "font-family='Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif'"


def pos(i: int) -> tuple[float, float, int, int]:
    """Snake layout: left to right, then right to left, so arrows stay short."""
    r, k = divmod(i, COLS)
    c = COLS - 1 - k if r % 2 else k
    return c * SX, TOP + r * SY, r, c


def main() -> None:
    content = json.loads((ROOT / "website" / "content.json").read_text())
    flow, phases = content["flow"], {p["id"]: p for p in content["phases"]}
    p: list[str] = []
    for i in range(len(flow) - 1):                       # arrows between steps
        (ax, ay, ar, ac), (bx, by, _, bc) = pos(i), pos(i + 1)
        if ar == pos(i + 1)[2]:
            y = ay + NH / 2
            d = f"M{ax + NW} {y} L{bx - 4} {y}" if ac < bc else f"M{ax} {y} L{bx + NW + 4} {y}"
        else:
            d = f"M{ax + NW / 2} {ay + NH} L{ax + NW / 2} {by - 4}"
        ac_ = phases[flow[i]["phase"]]["color"]
        p.append(f"<path d='{d}' stroke='{ac_}' stroke-opacity='0.75' stroke-width='2.5' fill='none' marker-end='url(#m{flow[i]['phase']})'/>")
    ids = [s["id"] for s in flow]
    ax, ay, *_ = pos(ids.index("redgreen"))
    bx, by, *_ = pos(ids.index("dual"))
    p.append(f"<path d='M{ax + 70} {ay} C {ax + 70} {ay - 44}, {bx + 40} {by + NH + 30}, {bx + 60} {by + NH + 4}' "
             "stroke='#a65d00' stroke-width='2' stroke-dasharray='6 5' fill='none' marker-end='url(#w)'/>")
    p.append(f"<text x='{ax + 58}' y='{ay - 12}' text-anchor='end' {FONT} font-size='12' font-weight='600' fill='#a65d00'>"
             "↺ repair loop: fix only the part that is wrong</text>")
    for i, s in enumerate(flow):                          # the steps
        x, y, *_ = pos(i)
        col = phases[s["phase"]]["color"]
        title = re.sub(r"^\d+\.\s*", "", s["title"])
        p.append(f"<g transform='translate({x},{y})'><rect width='{NW}' height='{NH}' rx='14' fill='#fff'/>"
                 f"<rect width='{NW}' height='{NH}' rx='14' fill='{col}' fill-opacity='0.10' stroke='{col}' stroke-opacity='0.55' stroke-width='1.6'/>"
                 f"<circle cx='28' cy='28' r='15' fill='{col}'/>"
                 f"<text x='28' y='32.5' text-anchor='middle' {FONT} font-size='13' font-weight='700' fill='#ffffff'>{i + 1}</text>"
                 f"<text x='50' y='33' {FONT} font-size='14' font-weight='650' fill='#17181c'>{escape(title)}</text>"
                 f"<text x='50' y='56' {FONT} font-size='12.5' fill='#5d6270'>{escape(s['short'])}</text>"
                 f"<text x='50' y='76' {FONT} font-size='11' fill='{col}' fill-opacity='0.85'>{', '.join(s['methods'][:6])}"
                 f"{' +' + str(len(s['methods']) - 6) if len(s['methods']) > 6 else ''}</text></g>")
    lx, ly, *_ = pos(len(flow) - 1)                       # the three endings
    oy, cx = ly + NH + 62, lx + NW / 2
    outs = [("SHIPPED", "tasks/ + certificate + impossible twin", "#16803c", "#e5f4ea", 30),
            ("STAGED", "passed every gate, agent found it too easy", "#a65d00", "#fdf1df", 405),
            ("REJECTED", "a gate failed: the reason becomes a lesson", "#c42b1c", "#fde9e6", 780)]
    p.append(f"<path d='M{cx} {ly + NH} L{cx} {oy - 26} M{outs[0][4] + 165} {oy - 26} L{outs[2][4] + 165} {oy - 26}' "
             "stroke='#b9bfcf' stroke-width='2' fill='none'/>")
    for t, sub, fg, bg, x in outs:
        p.append(f"<path d='M{x + 165} {oy - 26} L{x + 165} {oy - 4}' stroke='#b9bfcf' stroke-width='2' marker-end='url(#a)'/>"
                 f"<g transform='translate({x},{oy})'><rect width='330' height='64' rx='12' fill='{bg}' stroke='{fg}' stroke-opacity='0.4'/>"
                 f"<text x='18' y='27' {FONT} font-size='13' font-weight='700' fill='{fg}'>{t}</text>"
                 f"<text x='18' y='48' {FONT} font-size='12' fill='{fg}'>{escape(sub)}</text></g>")
    ly2 = oy + 98                                          # legend and the gate line
    lg, x = [], 0
    for ph in content["phases"]:
        lg.append(f"<rect x='{x}' y='{ly2 - 10}' width='12' height='12' rx='3' fill='{ph['color']}'/>"
                  f"<text x='{x + 18}' y='{ly2}' {FONT} font-size='12.5' fill='#3f4453'>{escape(ph['name'])}</text>")
        x += 22 + 7.1 * len(ph["name"]) + 24
    p += lg
    words, lines = content["gate_line"].split(" · "), [""]
    for w in words:  # wrap at about 150 characters
        lines[-1:] = [lines[-1] + (" · " if lines[-1] else "") + w] if len(lines[-1]) + len(w) < 150 else [lines[-1], w]
    for k, line in enumerate(lines):
        p.append(f"<text x='0' y='{ly2 + 28 + 18 * k}' {FONT} font-size='12' fill='#5d6270'>{escape(line)}</text>")
    h = ly2 + 46 + 18 * (len(lines) - 1)
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='-20 0 1180 {h}' width='1180' height='{h}'>"
           "<defs><marker id='a' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
           "<path d='M0,0 L10,5 L0,10 z' fill='#b9bfcf'/></marker>"
           + "".join(f"<marker id='m{ph['id']}' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
                     f"<path d='M0,0 L10,5 L0,10 z' fill='{ph['color']}'/></marker>" for ph in content["phases"]) +
           "<marker id='w' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
           "<path d='M0,0 L10,5 L0,10 z' fill='#a65d00'/></marker></defs>"
           f"<rect x='-20' y='0' width='1180' height='{h}' fill='#ffffff'/>"
           f"<text x='0' y='34' {FONT} font-size='22' font-weight='800' fill='#17181c'>How a task is made: 11 steps, 72 methods</text>"
           f"<text x='0' y='56' {FONT} font-size='13' fill='#5d6270'>Every method sits in exactly one step (codes under each step). "
           "Full explanations: docs/METHODS.md</text>" + "".join(p) + "</svg>")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg)
    print("written", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
