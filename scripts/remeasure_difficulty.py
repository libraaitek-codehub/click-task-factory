"""Re-measure a finished task's difficulty with the blind solver (spec only), the way
Harbor scores: reward = 0 if any old test breaks, else the share of new tests passed.
One repair try if the solver's patch does not apply. Updates task.toml and evidence."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory import prompts  # noqa: E402
from factory.config import EVIDENCE, TASKS, Settings  # noqa: E402
from factory.docker_run import run_verifier  # noqa: E402
from factory.llm import LLM, LLMError  # noqa: E402
from factory.repo_map import read_files  # noqa: E402
from factory.workspace import EditError, edits_to_patch  # noqa: E402

s = Settings()
solver = LLM(s.solver_backend, s.solver_model, EVIDENCE / "remeasure_calls.jsonl")
for name in sys.argv[1:]:
    d = TASKS / name
    ev = [p for p in sorted(EVIDENCE.glob(f"*-{name}.json")) if json.loads(p.read_text()).get("accepted")][-1]
    e = json.loads(ev.read_text())
    instruction = (d / "instruction.md").read_text()
    prompt = prompts.solver(instruction, read_files(e["proposal"]["target_files"]))
    result = {"model": solver.name}
    try:
        ans = solver.ask_json(prompts.SYSTEM_DEVELOPER, prompt, f"remeasure:{name}")
        try:
            patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
        except EditError as err:
            ans = solver.ask_json(prompts.SYSTEM_DEVELOPER, prompt + f"\n\nYOUR PREVIOUS ANSWER COULD NOT BE "
                                  f"APPLIED: {err}\nFix it: every search block must be copied exactly and be unique.",
                                  f"remeasure-fix:{name}")
            patch, _ = edits_to_patch(ans.get("edits", []) if isinstance(ans, dict) else [])
        v = run_verifier(d, patch)
        result.update(v)
        result["score"] = round(v.get("feature_tests_passed", 0) / max(1, v.get("feature_tests_total", 1)), 3)
        difficulty = "hard" if v["reward"] < 0.5 else "medium"
    except (LLMError, EditError, RuntimeError, ValueError) as err:
        result.update({"unmeasured": True, "error": str(err)[:300]})
        difficulty = "unmeasured"
    e["blind_solver_remeasured"] = result
    ev.write_text(json.dumps(e, indent=1, default=str))
    toml = d / "task.toml"
    toml.write_text(re.sub(r'^difficulty = ".*"$', f'difficulty = "{difficulty}"', toml.read_text(), flags=re.M))
    print(f"{name}: {difficulty} | reward {result.get('reward')} | new tests "
          f"{result.get('feature_tests_passed')}/{result.get('feature_tests_total')} | old broken "
          f"{result.get('regression_tests_broken')} | {result.get('error', '')[:120]}", flush=True)
