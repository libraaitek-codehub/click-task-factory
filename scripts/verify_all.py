"""One command that re-checks everything, in order, and prints a pass/fail table.

    python scripts/verify_all.py            # all checks except the slow real-Harbor runs
    python scripts/verify_all.py --harbor   # also real `harbor run` nop/oracle on every task

Checks:
  1. factory unit tests (pytest tests_factory)
  2. every Python file compiles; lint for undefined names / unused code (ruff, if available)
  3. every shipped task, twin and composite: harbor lint (and --select ALL)
  4. every shipped task: verifier copies are identical to the template
  5. every shipped task: local reward probes (nop 0, oracle 1, 8 exploits 0)
  6. every shipped task: spec-trace, reward balance, upstream-main novelty
  7. certificates: file fingerprints unchanged
  8. (--harbor) real harbor nop = 0.0 and oracle = 1.0
No model is called; nothing is spent.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import gates, probes, science, spec_trace  # noqa: E402
from factory.config import TASKS, TEMPLATES  # noqa: E402
from factory.package import harbor_bin, harbor_run  # noqa: E402

rows: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "", warn_only: bool = False) -> None:
    """warn_only: a quality LABEL we report honestly (shown as WARN), not a broken check."""
    if warn_only and not ok:
        print(f"[WARN] {name}" + (f" - {detail}" if detail else ""), flush=True)
        warns.append(name)
        return
    rows.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""), flush=True)


warns: list[str] = []


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--harbor", action="store_true")
    args = ap.parse_args()
    py = sys.executable
    tasks = sorted(d for d in TASKS.iterdir() if (d / "task.toml").exists())
    twins = sorted(d for d in (TASKS / "_impossible_twins").iterdir() if (d / "task.toml").exists())
    comps = sorted(d for d in (TASKS / "_composites").glob("*") if (d / "task.toml").exists())

    p = run([py, "-m", "pytest", "-q", "tests_factory"])
    check("1. factory unit tests", p.returncode == 0, p.stdout.strip().splitlines()[-1] if p.stdout else p.stderr[-200:])
    p = run([py, "-m", "compileall", "-q", "factory", "scripts", "tests_factory"])
    check("2a. all Python compiles", p.returncode == 0, p.stdout[-200:])
    if shutil.which("uvx"):
        p = run(["uvx", "ruff", "check", "--select", "F,E9,B", "--ignore", "B008,B905,B007", "factory", "scripts",
                 "tests_factory", "--output-format", "concise"])
        check("2b. lint (ruff: undefined names, unused code, bug patterns)", p.returncode == 0,
              p.stdout.strip().splitlines()[-1] if p.stdout else "")

    for d in tasks + twins + comps:
        p = run([harbor_bin(), "lint", str(d)])
        q = run([harbor_bin(), "lint", "--select", "ALL", str(d)])
        check(f"3. harbor lint {d.name}", p.returncode == 0 and q.returncode == 0,
              "" if q.returncode == 0 else (q.stdout + q.stderr).strip().splitlines()[-1][-160:])

    for d in tasks + twins + comps:
        same = all((d / "tests" / f).read_bytes() == (TEMPLATES / f).read_bytes()
                   for f in ("test.sh", "grade.py", "results_plugin.py"))
        same &= (d / "environment" / "Dockerfile").read_bytes() == (TEMPLATES / "Dockerfile").read_bytes()
        check(f"4. verifier files = template: {d.name}", same)

    for d in tasks:
        gold = (d / "solution" / "patch.diff").read_text()
        rp = probes.run_reward_probes(d, gold, None)
        bad = {k: rp[k] for k in ("nop", "oracle", *probes.EXPLOITS) if rp[k] != (1.0 if k == "oracle" else 0.0)}
        check(f"5. reward probes {d.name}", rp["verifier_ok"], f"unexpected {bad}" if bad else
              f"nop 0, oracle 1, {len(probes.EXPLOITS)} exploits 0")
        check(f"5b. API stub earns <= {probes.STUB_MAX} {d.name}", rp.get("api_stub_ok", False),
              f"stub reward {rp.get('api_stub')} (labelled in the report)", warn_only=True)

    for d in tasks:
        tests = {f.name: f.read_text() for f in (d / "tests").glob("test_feature_*.py")}
        test_text = next(iter(tests.values()))
        f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
        tr = spec_trace.trace((d / "instruction.md").read_text(), test_text)
        check(f"6a. spec-trace names {d.name}", tr["ok"], f"loose strings {len(tr['unstated_strings'])}")
        rules = sorted({f"R{n}" for t in f2p for n in __import__("re").findall(r"_r(\d+)(?=_)", t.split('::')[-1] + "_")},
                       key=lambda r: int(r[1:]))
        dz = science.rule_dose(f2p, rules)
        check(f"6b. no rule overdose {d.name}", not dz["overdose"], f"underdose {dz['underdose'] or 'none'}")
        vg = gates.vagueness((d / "instruction.md").read_text())
        check(f"6d. no vague rules {d.name}", vg["ok"], f"{vg['vague_words'] or 'none'}")
        nv = gates.behaviour_novelty(tests, f2p)
        check(f"6c. new vs upstream main {d.name}", nv.ok, f"{nv.data.get('count')}/{nv.data.get('total')} pass on main")

    if any(d.joinpath("certificate.json").exists() for d in tasks):
        p = run([py, "scripts/certify.py", "--verify"])
        check("7. certificates: files unchanged since certification", p.returncode == 0, p.stdout.strip()[-200:])

    from factory.config import RUNS
    from factory.ledger import verify_chain
    chained = [led for led in sorted(RUNS.glob("*/ledger.jsonl")) if '"hash"' in led.read_text()]
    for led in chained:
        v = verify_chain(led)
        check(f"9. ledger chain of custody {led.parent.name}", v["ok"], str(v))

    if args.harbor:
        out = ROOT / "runs" / "verify-all-harbor"
        for d in tasks:
            n = harbor_run(d, "nop", out / f"{d.name}-nop")
            o = harbor_run(d, "oracle", out / f"{d.name}-oracle")
            check(f"8. real harbor {d.name}", n == 0.0 and o == 1.0, f"nop {n}, oracle {o}")

    bad = [r for r in rows if not r[1]]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} checks passed, {len(warns)} quality labels (WARN)")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
