"""Export the demo website as plain static files (no server needed), for hosting or sharing.

    .venv/bin/python website/export_static.py        -> build/site/  (open build/site/index.html via any web server)
                                                        build/site/standalone.html is ONE file: double-click to open

Everything the page reads is baked in: data.json (tasks, evidence, methods, results), the documents,
the recorded replays and the flow picture. The live buttons (running the factory, live Harbor grading)
need Docker and the local server, so in the static copy they show a short note instead.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import data  # noqa: E402

OUT = ROOT / "build" / "site"


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "doc").mkdir(parents=True)
    shutil.copytree(HERE / "static", OUT / "static", ignore=shutil.ignore_patterns("index.html"))
    html = (HERE / "static" / "index.html").read_text()
    html = (html.replace('<meta name="token" content="__TOKEN__">', '<meta name="token" content=""><meta name="static" content="1">')
                .replace('href="/static/', 'href="static/').replace('src="/static/', 'src="static/'))
    (OUT / "index.html").write_text(html)
    walk = (HERE / "static" / "walk.html").read_text()
    walk = (walk.replace('<meta name="token" content="__TOKEN__">', '<meta name="token" content=""><meta name="static" content="1">')
                .replace('href="/static/', 'href="static/').replace('src="/static/', 'src="static/'))
    (OUT / "walk.html").write_text(walk)
    import time
    (OUT / "data.json").write_text(json.dumps(data.everything() | {"exported_at": time.strftime("%d %b %Y, %H:%M")}, default=str))
    for name, f in data.DOCS.items():
        if f.exists():
            (OUT / "doc" / f"{name}.json").write_text(json.dumps({"name": name, "text": f.read_text()}))
    rec = HERE / "recordings"
    (OUT / "recordings").mkdir()
    index = []
    for f in sorted(rec.glob("*.json")):
        r = json.loads(f.read_text())
        shutil.copy(f, OUT / "recordings" / f.name)
        index.append({k: r[k] for k in ("name", "kind", "command", "recorded_at", "seconds")} | {"count": len(r["lines"])})
    (OUT / "recordings" / "index.json").write_text(json.dumps(index))
    (OUT / "docs" / "img").mkdir(parents=True)
    for f in (ROOT / "docs" / "img").glob("*"):
        shutil.copy(f, OUT / "docs" / "img" / f.name)
    # artifact.html: the same page for hosts that want one self-contained page (CSS and script inline,
    # no <html>/<head>/<body> wrapper); data, docs, replays and the picture stay as files beside it
    import re
    body = re.search(r"<body>(.*)</body>", html, flags=re.S).group(1)
    body = re.sub(r'<script src="static/app.js"></script>', "", body)
    css = (HERE / "static" / "style.css").read_text()
    js = (HERE / "static" / "app.js").read_text().replace("</script", "<\\/script")
    (OUT / "artifact.html").write_text(
        "<title>Click Task Factory</title>\n<meta name=\"token\" content=\"\"><meta name=\"static\" content=\"1\">\n"
        f"<style>\n{css}\n</style>\n{body}\n<script>\n{js}\n</script>\n")
    # standalone.html: ONE file with everything inside (page, style, script, data, documents, replays,
    # picture), so it opens by double-click with no server and can be emailed or uploaded anywhere
    import base64
    bundle = {}
    for f in OUT.rglob("*.json"):
        bundle[f.relative_to(OUT).as_posix()] = json.loads(f.read_text())
    for f in (OUT / "docs" / "img").glob("*"):
        mime = "image/svg+xml" if f.suffix == ".svg" else "image/png"
        bundle[f"docs/img/{f.name}"] = f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode()
    blob = json.dumps(bundle, default=str).replace("</", "<\\/")
    (OUT / "standalone.html").write_text(
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Click Task Factory</title>\n<meta name=\"token\" content=\"\"><meta name=\"static\" content=\"1\">\n"
        f"<style>\n{css}\n</style>\n</head><body>\n{body}\n<script>window.BUNDLE = {blob};</script>\n"
        f"<script>\n{js}\n</script>\n</body></html>\n")
    # standalone-walk.html: the step-by-step page as ONE file too (it only needs data.json)
    wbody = re.search(r"<body[^>]*>(.*)</body>", walk, flags=re.S).group(1).replace('<script src="static/walk.js"></script>', "")
    wjs = (HERE / "static" / "walk.js").read_text().replace("</script", "<\\/script")
    wcss = (HERE / "static" / "walk.css").read_text()
    wblob = json.dumps({"data.json": bundle["data.json"]}, default=str).replace("</", "<\\/")
    (OUT / "standalone-walk.html").write_text(
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Task Factory · step by step</title>\n<meta name=\"token\" content=\"\"><meta name=\"static\" content=\"1\">\n"
        f"<style>\n{css}\n{wcss}\n</style>\n</head><body class=\"walk\">\n{wbody}\n<script>window.BUNDLE = {wblob};</script>\n"
        f"<script>\n{wjs}\n</script>\n</body></html>\n")
    # demo/: the two single-file pages, kept in the repository so anyone can download one and double-click it
    demo = ROOT / "demo"
    demo.mkdir(exist_ok=True)
    for name in ("standalone.html", "standalone-walk.html"):
        shutil.copy(OUT / name, demo / name)
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"static site written to {OUT.relative_to(ROOT)} ({len(list(OUT.rglob('*')))} files, {size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
