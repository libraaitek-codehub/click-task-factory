"""Write certificate.json into every shipped task: the proof, in one file, with fingerprints.

Each certificate collects the measured numbers (Harbor nop/oracle, every exploit, mutation,
coverage, ablation, symmetry, blinded agreement, upstream novelty, reward balance, the real
agent trial) and a SHA-256 of every file in the package, so anyone can check the task has not
changed since it was certified:

    python scripts/certify.py            # write tasks/<task>/certificate.json
    python scripts/certify.py --verify   # recompute the fingerprints and compare
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import science  # noqa: E402
from factory.config import BASE_COMMIT, EVIDENCE, TASKS  # noqa: E402
from factory.report import agent_runs, harbor_checks, shipped_evidence, soft_measures  # noqa: E402

CERT = "certificate.json"


def fingerprints(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file() and p.name != CERT}


def novelty(e: dict, slug: str, n_f2p: int):
    """Upstream-main novelty of the SHIPPED tests: a later `factory check` (run after hand repairs
    added tests) supersedes the build-time count when it covers exactly the shipped test list."""
    ck = EVIDENCE / f"check-{slug}.json"
    if ck.exists():
        nv = json.loads(ck.read_text()).get("behaviour_novelty") or {}
        if nv.get("total") == n_f2p:
            return nv
    return e.get("behaviour_novelty") or "see evidence"


def build(e: dict, exploits: dict) -> dict:
    slug = e["proposal"]["slug"]
    d = TASKS / slug
    f2p = json.loads((d / "tests" / "fail_to_pass.json").read_text())
    p2p = json.loads((d / "tests" / "pass_to_pass.json").read_text())
    mut = e.get("mutation", {}).get("final", {})
    ab = e.get("ablation", {})
    ablatable = {r: v for r, v in ab.get("per_rule", {}).items() if v.get("status") not in ("no-marked-code", "not-run")}
    cov = e.get("changed_line_coverage", {})
    ir = e.get("inter_rater", {})
    dose = science.rule_dose(f2p, [r["id"] for r in e["proposal"].get("rules", [])])
    hx = [r for r in exploits.get("runs", []) if r["copy"].startswith(slug + "__")]
    return {
        "task": slug, "base_commit": BASE_COMMIT, "certified_with": "click-task-factory",
        "feature_tests": len(f2p), "regression_tests": len(p2p),
        "harbor": harbor_checks().get(slug, {}),
        "local_reward_probes": e.get("reward_probes", {}),
        "harbor_exploit_runs": {r["copy"].split("__", 1)[1]: r["harbor_reward"] for r in hx},
        "mutation": {"killed": mut.get("killed"), "total": mut.get("total"), "score": mut.get("score")},
        "changed_line_coverage": {"covered": cov.get("covered"), "executable": cov.get("executable")},
        "rule_ablation": {"caught": sum(v.get("status") == "caught" for v in ablatable.values()),
                          "ablatable_rules": len(ablatable)},
        "symmetry_renamed_locals": e.get("symmetry", {}).get("status"),
        "blinded_inter_rater_kappa": ir.get("cohen_kappa") if e.get("audit_blinded") else None,
        "upstream_main_novelty": novelty(e, slug, len(f2p)),
        "reward_balance": {"overdose": dose["overdose"], "underdose": dose["underdose"]},
        "agent_trial_terminus2_haiku": agent_runs().get(slug, {}),
        **{k: v for k, v in soft_measures(e, slug).items()},
        "evidence_file": e.get("_evidence_file"),
        "files_sha256": fingerprints(d),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        bad = 0
        for c in sorted(TASKS.glob(f"*/{CERT}")):
            want = json.loads(c.read_text())["files_sha256"]
            now = fingerprints(c.parent)
            diff = sorted(k for k in set(want) | set(now) if want.get(k) != now.get(k))
            bad += bool(diff)
            print(f"{'OK ' if not diff else 'CHANGED'} {c.parent.name} {diff[:5]}")
        return 1 if bad else 0
    hx_file = EVIDENCE / "harbor_exploits.json"
    exploits = json.loads(hx_file.read_text()) if hx_file.exists() else {}
    for e in shipped_evidence():
        cert = build(e, exploits)
        (TASKS / cert["task"] / CERT).write_text(json.dumps(cert, indent=1) + "\n")
        print(f"wrote {cert['task']}/{CERT}: harbor {cert['harbor']}, exploits via harbor "
              f"{cert['harbor_exploit_runs'] or 'not run yet'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
