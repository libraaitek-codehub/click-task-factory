"""Demo website for the task factory: flow chart, ranked methods, live results, and a
runner that starts the real factory (offline demo, Harbor check, or a run on any GitHub repo).

    cd task-factory
    .venv/bin/python website/server.py          # then open http://127.0.0.1:8765

Only Python's standard library is used. Safety:
  - the server listens on 127.0.0.1 only and checks the Host header (no DNS rebinding);
  - every POST needs a random token that only the served page knows (no cross-site requests);
  - API keys typed in the page live only in the job's environment: never written to disk,
    never logged, and replaced by '****' in the job's output;
  - only fixed commands run (an allow-list), arguments are checked and passed as a list
    (no shell); a website run always writes to build/web/<job>/, never to tasks/;
  - paid models obey the factory's own dollar cap (FACTORY_MAX_USD, default 0 = free only);
  - one job at a time (Docker is heavy);
  - a key-less job that worked (demo, Harbor grading, pre-flight) is saved with its timing in
    website/recordings/, so the page can replay it in about a minute, clearly marked as a recording.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import data  # noqa: E402

PY = str(ROOT / ".venv" / "bin" / "python") if (ROOT / ".venv" / "bin" / "python").exists() else sys.executable
HARBOR = str(ROOT / ".venv" / "bin" / "harbor")
TOKEN = secrets.token_urlsafe(24)
PORT = int(os.environ.get("WEB_PORT", "8765"))
KEY_NAMES = ["ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY"]
BACKENDS = {"anthropic", "openrouter", "groq", "gemini", "nvidia"}
SAFE = re.compile(r"^[\w./:@+-]{1,120}$")
REPO_URL = re.compile(r"^https://github\.com/[\w.-]{1,100}/[\w.-]{1,100}?(\.git)?/?$")
JOBS: dict[str, dict] = {}
RECORDINGS = HERE / "recordings"   # saved runs of key-less jobs, replayed for the video
RECORDED = {"demo", "harbor", "doctor"}
LOCK = threading.Lock()


def build_command(kind: str, p: dict) -> tuple[list[str], dict]:
    """The allow-list. Returns (argv, extra env). Raises ValueError on bad input."""
    def safe(name: str, default: str = "") -> str:
        v = str(p.get(name, default) or default).strip()
        if v and (not SAFE.match(v) or v.startswith("-")):  # a leading dash would read as an option
            raise ValueError(f"bad value for {name}")
        return v

    def num(name: str, default: int, lo: int, hi: int) -> int:
        try:
            v = int(p.get(name, default))
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be a number") from None
        if not lo <= v <= hi:
            raise ValueError(f"{name} must be {lo}-{hi}")
        return v

    env: dict[str, str] = {}
    profile = safe("profile", "click")
    if profile not in data.profiles():
        raise ValueError(f"unknown profile {profile}: add the repository first")
    env["FACTORY_PROFILE"] = profile
    if kind == "demo":  # whole pipeline, scripted model, no key, writes to build/offline-demo-tasks
        return [PY, "-u", "scripts/offline_demo.py"], {}
    if kind == "doctor":
        return [PY, "-u", "-m", "factory", "doctor"], env
    if kind == "harbor":  # grade one shipped task with the real Harbor tool
        task, agent = safe("task"), safe("agent", "oracle")
        if task not in data.task_names() or agent not in ("nop", "oracle"):
            raise ValueError("pick a shipped task and nop or oracle")
        out = f"build/web/harbor-{task}-{agent}-{int(time.time())}"
        return [HARBOR, "run", "-p", f"tasks/{task}", "-a", agent, "-k", "1", "-o", out, "--no-delete", "-y"], {}
    if kind == "init-repo":
        url = str(p.get("repo", "")).strip()
        parts = url.rstrip("/").removesuffix(".git").split("/")[-2:]
        if not REPO_URL.match(url) or any(x.strip(".") == "" for x in parts):  # no "." or ".." names
            raise ValueError("give a GitHub link like https://github.com/owner/repo")
        argv = [PY, "-u", "-m", "factory", "init-repo", url]
        if p.get("ref"):
            argv += ["--ref", safe("ref")]
        return argv, {}
    if kind == "run":
        backend, model = safe("backend", "openrouter"), safe("model")
        sbackend, smodel = safe("solver_backend", "openrouter"), safe("solver_model")
        if backend not in BACKENDS or sbackend not in BACKENDS or not model or not smodel:
            raise ValueError("choose a writer and a checker model")
        n = num("tasks", 1, 1, 10)
        c = num("candidates", 2 * n, n, 20)
        seed = num("seed", 7, 0, 10_000)
        try:
            cap = float(p.get("max_usd", 0) or 0)
        except (TypeError, ValueError):
            raise ValueError("max_usd must be a number") from None
        env.update({"FACTORY_BACKEND": backend, "FACTORY_MODEL": model,
                    "FACTORY_SOLVER_BACKEND": sbackend, "FACTORY_SOLVER_MODEL": smodel,
                    "FACTORY_FALLBACKS": "", "FACTORY_MAX_USD": str(max(cap, 0))})
        argv = [PY, "-u", "-m", "factory", "run", "--tasks", str(n), "--candidates", str(c),
                "--seed", str(seed), "--stage", f"build/web/run-{int(time.time())}"]
        if p.get("hidden_paths"):
            argv.append("--hidden-paths")
        return argv, env
    raise ValueError(f"unknown job {kind}")


def start_job(kind: str, p: dict) -> dict:
    with LOCK:
        if any(j["state"] == "running" for j in JOBS.values()):
            raise ValueError("a job is already running: stop it or wait")
        argv, extra = build_command(kind, p)
        keys = {k: str(v).strip() for k, v in (p.get("keys") or {}).items()
                if k in KEY_NAMES and str(v).strip()}
        env = {**os.environ, **extra, **keys, "PYTHONUNBUFFERED": "1"}
        jid = secrets.token_hex(4)
        (ROOT / "build" / "web").mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1, start_new_session=True)
        secret_values = [v for v in keys.values() if len(v) >= 6]
        job = {"id": jid, "kind": kind, "state": "running", "lines": [], "times": [], "started": time.time(),
               "command": " ".join(a if not a.startswith(str(ROOT)) else a.replace(str(ROOT) + "/", "")
                                   for a in argv), "proc": proc, "exit": None}
        JOBS[jid] = job

    def pump() -> None:
        for line in proc.stdout:
            line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line)  # terminal colour codes
            for s in secret_values:  # a key never reaches the page or the log
                line = line.replace(s, "****")
            line = line.replace(str(ROOT) + "/", "").replace(str(ROOT), ".").replace(str(Path.home()), "~")
            line = line.rstrip("\n")
            if is_repeat_spinner(line, job):  # a progress animation frame that says nothing new
                continue
            job["lines"].append(line)
            job["times"].append(round(time.time() - job["started"], 2))
        job["exit"] = proc.wait()
        if kind == "harbor" and "-o" in argv:  # Harbor prints little: show the grade it wrote
            for r in sorted((ROOT / argv[argv.index("-o") + 1]).rglob("verifier/reward.txt")):
                job["lines"].append(f"REWARD ({p.get('agent')}): {r.read_text().strip()}"
                                    "   expected: nop 0.0, oracle 1.0")
        job["state"] = "finished" if job["exit"] == 0 else "failed"
        log = ROOT / "build" / "web" / f"job-{jid}-{kind}.log"
        log.write_text(job["command"] + "\n\n" + "\n".join(job["lines"]) + "\n")
        if kind in RECORDED and job["exit"] == 0:  # a free, key-less job that worked: keep it for replay
            while len(job["times"]) < len(job["lines"]):
                job["times"].append(round(time.time() - job["started"], 2))
            name = kind + (f"-{p.get('task')}-{p.get('agent')}" if kind == "harbor" else "")
            RECORDINGS.mkdir(exist_ok=True)
            (RECORDINGS / f"{name}.json").write_text(json.dumps({
                "name": name, "kind": kind, "command": job["command"], "exit": job["exit"],
                "recorded_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(job["started"])),
                "seconds": round(time.time() - job["started"], 1), "lines": job["lines"], "times": job["times"]}))

    threading.Thread(target=pump, daemon=True).start()
    return public(job)


SPINNER = re.compile(r"^[\u2800-\u28ff]\s*")


def is_repeat_spinner(line: str, job: dict) -> bool:
    """Harbor redraws its spinner lines many times a second; keep each progress message only the
    first time it appears (e.g. 'starting environment', then '1/1'), ignoring the glyph and clock."""
    if not SPINNER.match(line):
        return False
    key = re.sub(r"\d+:\d\d:\d\d|-:--:--", "", SPINNER.sub("", line)).strip()
    seen = job.setdefault("_spin", set())
    if key in seen:
        return True
    seen.add(key)
    return False


def public(job: dict, since: int = 0) -> dict:
    return {k: v for k, v in job.items() if k not in ("proc", "lines", "times", "_spin")} | {
        "lines": job["lines"][since:], "total": len(job["lines"])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet: no request lines in the terminal
        pass

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode(), "application/json")

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        if u.path in ("/", "/index.html", "/walk.html"):  # walk.html: the step-by-step replay of one task
            page = "walk.html" if u.path == "/walk.html" else "index.html"
            html = (HERE / "static" / page).read_text().replace("__TOKEN__", TOKEN)
            return self._send(200, html.encode(), "text/html; charset=utf-8")
        if u.path.startswith("/static/"):
            f = (HERE / "static" / u.path[len("/static/"):]).resolve()
            if f.is_relative_to(HERE / "static") and f.is_file():
                ctype = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(f.suffix, "text/plain")
                return self._send(200, f.read_bytes(), ctype + "; charset=utf-8")
            return self._send(404, b"not found", "text/plain")
        if u.path.startswith("/docs/img/"):  # pictures used by the README, shown in the Docs viewer
            f = (ROOT / u.path.lstrip("/")).resolve()
            if f.parent == (ROOT / "docs" / "img").resolve() and f.suffix in (".svg", ".png") and f.is_file():
                return self._send(200, f.read_bytes(), "image/svg+xml" if f.suffix == ".svg" else "image/png")
            return self._send(404, b"not found", "text/plain")
        if u.path == "/api/data":
            return self._json(data.everything())
        if u.path == "/api/doc":  # read-only, fixed list of documents
            name = parse_qs(u.query).get("name", [""])[0]
            f = data.DOCS.get(name)
            if not (f and f.exists()):
                return self._json({"error": "no such document"}, 404)
            return self._json({"name": name, "text": f.read_text()})
        if u.path.startswith("/api/jobs/"):
            job = JOBS.get(u.path.split("/")[3])
            if not job:
                return self._json({"error": "no such job"}, 404)
            since = parse_qs(u.query).get("since", ["0"])[0]
            since = int(since) if since.isdigit() else 0
            return self._json(public(job, since))
        if u.path == "/api/jobs":
            return self._json([public(j, len(j["lines"])) for j in JOBS.values()])
        if u.path == "/api/recordings":
            out = []
            for f in sorted(RECORDINGS.glob("*.json")):
                r = json.loads(f.read_text())
                out.append({k: r[k] for k in ("name", "kind", "command", "recorded_at", "seconds")} | {"count": len(r["lines"])})
            return self._json(out)
        if u.path.startswith("/api/recordings/"):
            f = RECORDINGS / (u.path.split("/")[3] + ".json")
            if f.resolve().parent == RECORDINGS.resolve() and f.exists():
                return self._json(json.loads(f.read_text()))
            return self._json({"error": "no such recording"}, 404)
        return self._send(404, b"not found", "text/plain")

    def do_POST(self):  # noqa: N802
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN:
            return self._json({"error": "forbidden"}, 403)
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 100_000)
            p = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(p, dict):
                raise ValueError("expected a JSON object")
        except ValueError:
            return self._json({"error": "bad request"}, 400)
        u = urlparse(self.path)
        try:
            if u.path == "/api/jobs":
                return self._json(start_job(str(p.get("kind", "")), p))
            if u.path.endswith("/stop"):
                job = JOBS.get(u.path.split("/")[3])
                if job and job["state"] == "running":
                    os.killpg(job["proc"].pid, signal.SIGTERM)  # the job and its children
                    job["lines"].append("[stopped from the website]")
                return self._json({"ok": True})
        except (ValueError, ProcessLookupError) as e:
            return self._json({"error": str(e)}, 400)
        return self._json({"error": "not found"}, 404)


def main() -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"task factory website: http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
