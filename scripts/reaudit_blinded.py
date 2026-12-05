"""Re-run the spec audit with the BLINDED second rater on finished tasks.

Why: the first audits showed the checker names like test_r3_..., so its rule label could
be copied from the name and Cohen's kappa was a meaningless 1.0 (found in our review,
2 Dec 2026). Now the checker sees test_case01_... with rule ids hidden. Updates
inter_rater and spec_audit in the task's accepted evidence file (old values kept as
*_unblinded for comparison).

    python scripts/reaudit_blinded.py context-error-callbacks cli-runner-env-scope ...
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory import prompts, science, spec_trace  # noqa: E402
from factory.config import EVIDENCE, TASKS, Settings  # noqa: E402
from factory.llm import LLM, LLMError  # noqa: E402

s = Settings()
checker = LLM(s.solver_backend, s.solver_model, EVIDENCE / "reaudit_calls.jsonl")
for name in sys.argv[1:]:
    d = TASKS / name
    ev = [p for p in sorted(EVIDENCE.glob(f"*-{name}.json")) if json.loads(p.read_text()).get("accepted")][-1]
    e = json.loads(ev.read_text())
    tests = next((d / "tests").glob("test_feature_*.py")).read_text()
    blind, back = spec_trace.blind_rule_tags(tests)
    try:
        ans = checker.ask_json(prompts.SYSTEM_REVIEWER, prompts.spec_audit((d / "instruction.md").read_text(), blind),
                               f"reaudit:{name}")
    except LLMError as err:
        print(f"{name}: audit failed ({str(err)[:120]})")
        continue
    rows = [r for r in (ans.get("tests", []) if isinstance(ans, dict) else []) if isinstance(r, dict)]
    for r in rows:
        r["name"] = back.get(r.get("name", ""), r.get("name", ""))
    agree = science.rule_agreement(rows)
    agree["interpretation"] = science.interpret_kappa(agree["cohen_kappa"])
    unjust = [r for r in rows if r.get("justified") is False]
    if "inter_rater_unblinded" not in e:
        e["inter_rater_unblinded"] = e.get("inter_rater")
        e["spec_audit_unblinded"] = e.get("spec_audit")
    e["inter_rater"] = agree
    e["spec_audit"] = {"tests_reviewed": len(rows), "unjustified": unjust[:20], "blinded": True}
    e["audit_blinded"] = True
    ev.write_text(json.dumps(e, indent=1, default=str))
    old = (e.get("inter_rater_unblinded") or {}).get("cohen_kappa")
    print(f"{name}: kappa {old} (unblinded) -> {agree['cohen_kappa']} blinded ({agree['interpretation']}), "
          f"{agree['tests_compared']} tests compared, {len(unjust)} not justified by the spec")
