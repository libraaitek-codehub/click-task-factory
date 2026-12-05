"""Fast unit tests for the factory's own logic (no Docker, no AI)."""

import ast

import pytest

from factory import ablate, mutate, probes, prompts
from factory.llm import extract_code, extract_json
from factory.matrix import pick_cells
from factory.pipeline import drop_tests, list_test_names
from factory.workspace import EditError, added_lines, apply_edits, count_added

PATCH = """diff --git a/src/click/x.py b/src/click/x.py
--- a/src/click/x.py
+++ b/src/click/x.py
@@ -1,3 +1,5 @@
 a = 1
+b = 2  # [rule R1]
+c = 3
 d = 4
-e = 5
+e = 6  # [rule R2]
"""


def test_extract_json_handles_fences_and_noise():
    assert extract_json('blah ```json\n{"a": 1}\n``` tail') == {"a": 1}
    assert extract_json('Sure! {"edits": []} done') == {"edits": []}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_extract_code():
    assert extract_code("x\n```python\nprint(1)\n```\n") == "print(1)\n"


def test_apply_edits_exact_unique_and_create(tmp_path):
    f = tmp_path / "src/click/m.py"
    f.parent.mkdir(parents=True)
    f.write_text("a = 1\nb = 2\n")
    apply_edits(tmp_path, [{"file": "src/click/m.py", "search": "b = 2", "replace": "b = 3"}])
    assert f.read_text() == "a = 1\nb = 3\n"
    apply_edits(tmp_path, [{"file": "src/click/new.py", "search": "", "replace": "x = 1\n"}])
    assert (tmp_path / "src/click/new.py").exists()
    with pytest.raises(EditError, match="not found"):
        apply_edits(tmp_path, [{"file": "src/click/m.py", "search": "zzz", "replace": ""}])
    with pytest.raises(EditError, match="under src/click"):
        apply_edits(tmp_path, [{"file": "tests/t.py", "search": "", "replace": ""}])


def test_added_lines_and_count():
    assert added_lines(PATCH) == {"src/click/x.py": {2, 3, 5}}
    assert count_added(PATCH) == 3


def test_rule_marks_and_tags():
    assert ablate.rule_marks(PATCH) == {"R1": [("src/click/x.py", 2)], "R2": [("src/click/x.py", 5)]}
    ids = ["t.py::test_r1_a", "t.py::test_r12_b", "t.py::test_r2_r1_c[x]", "t.py::test_other"]
    assert ablate.tests_for_rule(ids, "R1") == ["t.py::test_r1_a", "t.py::test_r2_r1_c[x]"]
    assert ablate.tests_for_rule(ids, "R12") == ["t.py::test_r12_b"]


def test_blank_statements_keeps_valid_python():
    src = "def f(x):\n    if x > 1:  # [rule R1]\n        return 2\n    return 3\n"
    out = ablate._blank_statements(src, {2})
    compile(out, "f", "exec")
    assert "if x > 1" not in out and "return 3" in out


def test_mutant_variants_are_valid():
    tree = ast.parse("def f(a, b):\n    '''doc'''\n    if a < b and a:\n        raise ValueError('bad')\n    return a + 1\n")
    docs = mutate._docstring_ids(tree)
    ops = {op for node in ast.walk(tree) for op, _ in mutate._variants(node, docs)}
    assert {"flip-comparison", "swap-and-or", "drop-raise", "return-none", "swap-arithmetic",
            "change-number", "change-string", "negate-if"} <= ops


def test_pick_cells_never_repeats_row_or_column():
    for seed in range(20):
        cells = pick_cells(5, seed)
        assert len({c.area for c in cells}) == 5 and len({c.shape for c in cells}) == 5


def test_drop_tests_removes_decorated_functions():
    text = "import pytest\n\n@pytest.mark.parametrize('x', [1])\ndef test_a(x):\n    pass\n\ndef test_b():\n    pass\n"
    out = drop_tests(text, {"test_a"})
    assert list_test_names(out) == ["test_b"] and "parametrize" not in out


def test_impossible_twin_flips_one_expected_value():
    text = "def test_r1_x():\n    assert 1 + 1 == 2\n\ndef test_r2_y():\n    assert 'a' == 'a'\n"
    new, name = probes.make_impossible_twin(text)
    assert name == "test_r1_x" and "== 3" in new and "'a' == 'a'" in new


def test_render_instruction_numbers_rules_in_parts():
    p = {"title": "Add X", "user_story": "Users need X.", "summary": "Adds X.",
         "source_issue": "https://github.com/pallets/click/issues/1",
         "contract": [{"where": "click.X", "signature": "X()", "meaning": "does X"}],
         "rules": [{"id": "R1", "text": "A.", "example": "a -> b"}, {"id": "R2", "text": "B."}],
         "out_of_scope": ["Y"]}
    md = prompts.render_instruction(p)
    assert "## Part 1" in md and "## Part 3 - Requirements" in md
    assert "1. A." in md and "2. B." in md and "issues/1" in md


def test_fuzzy_edit_tolerates_indentation_mistakes(tmp_path):
    f = tmp_path / "src/click/m.py"
    f.parent.mkdir(parents=True)
    f.write_text("class A:\n    def f(self):\n        return 1\n\n    def g(self):\n        return 2\n")
    # model forgot the indentation entirely
    apply_edits(tmp_path, [{"file": "src/click/m.py", "search": "def g(self):\nreturn 2\n",
                            "replace": "    def g(self):\n        return 3\n"}])
    assert "return 3" in f.read_text() and "return 1" in f.read_text()
    with pytest.raises(EditError, match="Closest lines"):
        apply_edits(tmp_path, [{"file": "src/click/m.py", "search": "def h(self):", "replace": ""}])


def test_focused_source_keeps_only_planned_classes_verbatim():
    from factory.config import REPO
    from factory.repo_map import focused_source
    full = (REPO / "src/click/core.py").read_text()
    out = focused_source(REPO / "src/click/core.py", ["Option.__init__"])
    assert len(out) < len(full) / 2
    assert "class Option(Parameter):" in out and "(not shown:" in out
    start = full.index("class Option(Parameter):")
    chunk = full[start:start + 2000]
    assert chunk in out  # verbatim, so search blocks copied from it still match


def test_metamorphic_relations_and_divergence_ignore_bookkeeping():
    from factory.oracle import divergences, relation_report
    gold = {"a": {"value": "1"}, "b": {"value": "1"}, "__relations__": [{"a": "a", "b": "b", "kind": "same", "holds": True}]}
    bad = {"a": {"value": "1"}, "b": {"value": "2"}, "__relations__": [{"a": "a", "b": "b", "kind": "same", "holds": False}]}
    assert relation_report(gold)["broken"] == []
    assert len(relation_report(bad)["broken"]) == 1
    assert [d["case"] for d in divergences(gold, bad)] == ["b"]


def test_cohen_kappa_known_values():
    from factory.science import cohen_kappa, rule_agreement
    assert cohen_kappa(["R1", "R2", "R1", "R2"], ["R1", "R2", "R1", "R2"]) == 1.0
    assert cohen_kappa(["R1", "R1", "R2", "R2"], ["R1", "R2", "R1", "R2"]) == 0.0
    rows = [{"name": "test_r1_r2_x", "rule": "R2"}, {"name": "test_r3_y", "rule": "R4"}]
    r = rule_agreement(rows)
    assert r["tests_compared"] == 2 and r["percent_agreement"] == 0.5


def test_preregistration_detects_tampering(tmp_path):
    import json
    from factory.config import Settings
    from factory.matrix import Cell
    from factory.science import preregister, verify_preregistration
    preregister(tmp_path, Settings(), [Cell("types", "grammar")], 1, 7, "w", "c")
    assert verify_preregistration(tmp_path)["plan_unchanged"] is True
    f = tmp_path / "preregistration.json"
    doc = json.loads(f.read_text())
    doc["plan"]["thresholds"]["min_feature_tests"] = 1   # someone lowers the bar afterwards
    f.write_text(json.dumps(doc))
    assert verify_preregistration(tmp_path)["plan_unchanged"] is False


# ---------------------------------------------------------------- methods added 2 Dec
def test_spec_trace_catches_narrow_and_whitespace():
    from factory import spec_trace
    spec = "Rule 1: fails with `{value} is too big.`\nPrints `  done` (two spaces)."
    tests = (
        "import click\nfrom click.core import _hidden_helper\n"
        "def test_r1_a():\n    assert out == '7 is too big.'\n"
        "def test_r1_b():\n    assert out == ' done'\n"
        "def test_r1_c():\n    assert click.Option\n"
        "def test_r1_d():\n    assert msg == 'An invented message'\n")
    tr = spec_trace.trace(spec, tests, known=frozenset({"Option"}), click_text="")
    assert tr["unknown_names"] == ["_hidden_helper"] and not tr["ok"]
    assert tr["unstated_strings"] == ["An invented message"]       # the template covers '7 is too big.'
    assert " done" not in tr["unstated_strings"]                    # ' done' is inside '  done'


def test_spec_trace_input_strings_explain_output():
    from factory import spec_trace
    tests = "def test_x(runner):\n    r = runner.invoke(cli, ['new_file.txt'])\n    assert r.output == 'new_file.txt\\n'\n"
    assert spec_trace.trace("No messages.", tests, known=frozenset(), click_text="")["unstated_strings"] == []


def test_trivial_compiler_equivalence():
    fp = mutate.bytecode_fingerprint
    assert fp("def f(a, b):\n    return not a in b\n") == fp("def f(a, b):\n    return a not in b\n")
    assert fp("def f(a, b):\n    return a in b\n") != fp("def f(a, b):\n    return a not in b\n")
    # line numbers do not matter, only what runs
    assert fp("x = 1\n") == fp("\n\nx = 1\n")


def test_pass_hat_k_and_paired_difference():
    from factory.measure import paired_difference, pass_at_k, pass_hat_k
    assert pass_hat_k(4, 4, 4) == 1.0 and pass_hat_k(4, 3, 4) == 0.0
    assert pass_hat_k(4, 2, 2) == pytest.approx(1 / 6)
    assert pass_at_k(4, 1, 4) == 1.0 and pass_at_k(4, 0, 2) == 0.0
    same = paired_difference([1, 0, 1, 0], [1, 0, 1, 0])
    assert same["mean_diff"] == 0 and not same["significant"]
    better = paired_difference([1] * 10, [0] * 9 + [1])
    assert better["mean_diff"] == 0.9 and better["significant"]


def test_hygiene_catches_long_copied_code():
    from factory import gates
    line = "+        if value is not None and self.must_not_exist and os.path.exists(rv): raise_error_now(x)"
    gold = "diff --git a/a b/a\n--- a/a\n+++ b/a\n" + "\n".join([line, line.replace("rv", "rv2")])
    spec = "Implement this: " + line[1:].strip() + " " + line[1:].strip().replace("rv", "rv2")
    assert not gates.hygiene_gate(spec, gold).ok
    assert gates.hygiene_gate("Add a must_not_exist flag to Path.", gold).ok


def test_capture_recapture_chapman():
    from factory.science import capture_recapture
    r = capture_recapture({1, 2, 3, 4, 5, 6, 7, 8}, {5, 6, 7, 8, 9, 10})
    # Chapman: (8+1)(6+1)/(4+1) - 1 = 11.6 behaviour-changing mutants; 10 seen by either net
    assert r["estimate"] == 11.6 and r["estimated_missed_by_both"] == 1.6
    assert r["adjusted_score_a"] == round(8 / 11.6, 3)
    assert capture_recapture(set(), {1})["estimate"] is None


def test_set_cover_finds_needed_and_duplicate_tests():
    from factory.science import test_redundancy, zero_kill_tests
    km = {"m1": ["t1", "t2"], "m2": ["t1", "t2"], "m3": ["t3"], "m4": []}
    r = test_redundancy(km)
    assert r["killed_mutants"] == 3 and r["greedy_cover_size"] == 2
    assert ["t1", "t2"] in r["identical_kill_sets"]
    assert zero_kill_tests(["t1", "t2", "t3", "t4"], km) == ["t4"]


def test_symmetry_mirror_keeps_behaviour_and_params():
    from factory.symmetry import mirror_source
    src = ("def f(x, *, scale=2):\n"
           "    total = x * scale  # comment\n"
           "    for item in range(3):\n"
           "        total += item\n"
           "    return total\n\n\n"
           "def g():\n    return locals()\n")
    new, renamed = mirror_source(src, {2})
    assert "scale=2" in new and "def f(x, *, scale=2)" in new        # parameters untouched
    assert "total" not in new.split("def g")[0] and len(renamed) == 2
    ns_old, ns_new = {}, {}
    exec(src, ns_old); exec(new, ns_new)
    assert ns_old["f"](5) == ns_new["f"](5) == 13
    assert mirror_source(src, {9})[1] == []                          # locals() user is skipped


def test_rule_of_succession():
    from factory.measure import rule_of_succession
    assert rule_of_succession(5, 5) == round(6 / 7, 3)
    assert rule_of_succession(0, 5) == round(1 / 7, 3)


def test_regression_trap_note():
    from factory.spec_trace import regression_trap_note
    note = regression_trap_note(["tests/test_info_dict.py::test_parameter[IntRange ParamType]",
                                 "tests/test_info_dict.py::test_parameter[FloatRange ParamType]"])
    assert "`tests/test_info_dict.py::test_parameter`" in note and note.count("test_parameter") == 1
    assert regression_trap_note([]) == ""
    assert regression_trap_note([f"tests/t.py::test_{i}" for i in range(6)]) == ""  # solver just wrong


def test_spec_template_in_quotes():
    from factory.spec_trace import trace
    spec = "6. Off-step values fail with exactly '{value} is not a valid step of {step} from {origin}.'"
    test = "def test_x():\n    assert r.output == '-15 is not a valid step of 10 from 0.'\n"
    out = trace(spec, test, known=frozenset(), click_text="")
    assert out["unstated_strings"] == []


def test_daily_quota_skips_to_backup(monkeypatch):
    from factory import llm as L
    calls = []
    a = L.LLM("gemini", "a-model", None); b = L.LLM("gemini", "b-model", None)
    a.fallbacks = [b]
    def fake(self, system, user):
        calls.append(self.model)
        if self.model == "a-model":
            raise L.QuotaExhausted("HTTP 429 daily quota")
        return "ok-" + self.model
    monkeypatch.setattr(L.LLM, "_call", fake)
    monkeypatch.setattr(L, "CACHE", __import__("pathlib").Path(__import__("tempfile").mkdtemp()))
    L.EXHAUSTED.discard("gemini:a-model")
    assert a.ask("s", "u1", "t") == "ok-b-model"
    assert a.ask("s", "u2", "t") == "ok-b-model"
    assert calls == ["a-model", "b-model", "b-model"]  # exhausted model not tried again, no waiting
    L.EXHAUSTED.discard("gemini:a-model")


def test_trim_unchanged_context_repairs_gap_crossing_edit():
    from factory.workspace import trim_unchanged_context
    text = "X = 1\n\n\ndef hidden():\n    pass\n\n\nclass Context:\n    pass\n"
    search = "X = 1\n\n\nclass Context:\n"          # crosses the hidden def
    replace = "X = 1\nY = 2\n\n\nclass Context:\n"
    s2, r2 = trim_unchanged_context(text, search, replace)
    assert text.count(s2) == 1 and "class Context" not in s2
    assert text.replace(s2, r2, 1).count("def hidden") == 1 and "Y = 2" in text.replace(s2, r2, 1)
    # a real change is never trimmed away
    assert trim_unchanged_context(text, "nothing like it\n", "x\n") is None


def test_focused_source_shows_small_nodes():
    import tempfile, pathlib
    from factory.repo_map import focused_source
    body = "import os\n\n" + "class Small:\n    a = 1\n\n" + "def big():\n" + "    x = 1\n" * 800
    p = pathlib.Path(tempfile.mkdtemp()) / "m.py"; p.write_text(body)
    assert focused_source(p, ["nothing"]) == body  # no wanted names: whole file
    out2 = focused_source(p, ["Small"])
    assert "class Small:\n    a = 1" in out2 and "not shown: lines" in out2


def test_network_timeout_becomes_retryable(monkeypatch):
    import urllib.request
    import pytest
    from factory import llm as L
    def hang(*a, **k):
        raise TimeoutError("The read operation timed out")
    monkeypatch.setattr(urllib.request, "urlopen", hang)
    with pytest.raises(L.RateLimited, match="HTTP 503"):
        L.LLM("gemini", "x", None)._post("https://example.invalid", {}, {})


def test_grow_prompt_keeps_slug_and_asks_for_behaviour():
    from factory.prompts import grow
    text = grow({"slug": "color-system-env-vars", "rules": [{"id": "R1"}]}, 41, 60)
    assert "color-system-env-vars" in text and "41" in text and "60" in text
    assert "Do NOT ask for padding" in text


def _fake_anthropic(monkeypatch, tmp_path, out_tokens=1000, stop="end_turn"):
    import types, anthropic
    from factory import llm as L
    monkeypatch.setattr(L, "SPEND_FILE", tmp_path / "spend.json")
    sent = {}

    class _Stream:
        def __init__(self, **kw): sent.update(kw)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self):
            return types.SimpleNamespace(
                stop_reason=stop, content=[types.SimpleNamespace(type="text", text='{"ok": 1}')],
                usage=types.SimpleNamespace(input_tokens=10_000, output_tokens=out_tokens,
                                            cache_read_input_tokens=0, cache_creation_input_tokens=0))

    class _Client:
        def __init__(self, **kw):
            self.messages = types.SimpleNamespace(stream=lambda **kw: _Stream(**kw))
    monkeypatch.setattr(anthropic, "Anthropic", _Client)
    return L, sent


def test_anthropic_backend_counts_dollars_and_sends_no_temperature(monkeypatch, tmp_path):
    L, sent = _fake_anthropic(monkeypatch, tmp_path)
    monkeypatch.setenv("FACTORY_MAX_USD", "2")
    llm = L.LLM("anthropic", "claude-haiku-5-5", None)
    assert llm._call("sys", "user") == '{"ok": 1}'
    assert "temperature" not in sent and sent["output_config"] == {"effort": "medium"}
    # 10k in * $0.10/M + 1k out * $0.50/M = $0.0015
    assert abs(L.spent_usd() - 0.0015) < 1e-9


def test_dollar_cap_is_never_crossed(monkeypatch, tmp_path):
    import pytest
    L, _ = _fake_anthropic(monkeypatch, tmp_path)
    llm = L.LLM("anthropic", "claude-haiku-5-5", None)
    monkeypatch.delenv("FACTORY_MAX_USD", raising=False)
    with pytest.raises(L.SpendCapReached):      # no cap set: refuse to spend at all
        llm._call("s", "u")
    monkeypatch.setenv("FACTORY_MAX_USD", "2")
    (tmp_path / "spend.json").write_text('{"total_usd": 1.99}')
    with pytest.raises(L.SpendCapReached):      # worst case of next call would pass $2
        llm._call("s", "u")
    assert L.spent_usd() == 1.99                # nothing was spent


def test_refusal_is_an_error_not_an_answer(monkeypatch, tmp_path):
    import pytest
    L, _ = _fake_anthropic(monkeypatch, tmp_path, stop="refusal")
    monkeypatch.setenv("FACTORY_MAX_USD", "2")
    with pytest.raises(L.LLMError, match="refusal"):
        L.LLM("anthropic", "claude-haiku-5-5", None)._call("s", "u")


def test_public_identifier_from_model_descriptions():
    from factory.gates import public_identifier
    assert public_identifier("respect_color_env (context_settings key, Context keyword argument, bool)") == "respect_color_env"
    assert public_identifier("click.globals.resolve_color_env") == "resolve_color_env"
    assert public_identifier("Context.color_env attribute") == "color_env"
    assert public_identifier("Context keyword argument color_env") == "color_env"
    assert public_identifier("ColorMode") == "ColorMode"
    assert public_identifier("") == "" and public_identifier(None) == ""


def test_normalize_plan_splits_combined_files():
    from factory.pipeline import normalize_plan
    steps = [{"rule": "R1", "file": "src/click/core.py and src/click/utils.py", "where": "x", "change": "y"},
             {"rule": "R2", "file": "src/click/globals.py", "where": "a", "change": "b"},
             {"rule": "R3", "file": "the docs", "where": "", "change": ""}, "junk"]
    out = normalize_plan(steps)
    assert [s["file"] for s in out] == ["src/click/core.py", "src/click/utils.py", "src/click/globals.py"]
    assert out[0]["rule"] == out[1]["rule"] == "R1"


def test_hygiene_ignores_stated_interface_but_catches_logic():
    from factory.gates import hygiene_gate
    sig = ["class FileSpec(ParamType[t.IO[t.Any]]):", "        encoding: str | None = None,",
           "        value: str | os.PathLike[str] | t.IO[t.Any],"]
    logic = ["        if value.startswith('@') and len(value) > 1:", "            mode, _, rest = value.partition(':')",
             "            return self._open_with_mode(mode, rest)"]
    patch = "\n".join("+" + x for x in sig + logic)
    spec_ok = "## Part 2\n\nPublic interface:\n\n- " + "\n- ".join(sig) + "\n\n## Part 3\n\n1. rule"
    assert hygiene_gate(spec_ok, patch).ok
    spec_bad = spec_ok + "\n" + "\n".join(logic)
    assert not hygiene_gate(spec_bad, patch).ok


def test_spec_trace_accepts_click_built_and_input_built_strings():
    from factory.spec_trace import trace
    spec = ("4. Names are checked; otherwise raise ValueError with the exact message "
            "\"invalid help variable name 'NAME'\".\n"
            "   - Example: -> 'plain,deploy\\tDeploy th...'\n")
    test = ("def test_x():\n"
            "    cmd = click.Command('sub', help='Owned by {org}.')\n"
            "    assert 'Owned by Acme.' in out\n"
            "    assert \"invalid help variable name ''\" in str(e)\n"
            "    assert r == 'plain,deploy\\tDeploy th...'\n")
    assert trace(spec, test, known=frozenset({"Command"}))["unstated_strings"] == []
    # a string from nowhere is still flagged
    bad = "def test_y():\n    assert out == 'Totally unexplained banana output'\n"
    assert trace(spec, bad, known=frozenset())["unstated_strings"] == ["Totally unexplained banana output"]


def test_ablation_marker_on_comment_line_blanks_next_statement():
    from factory.ablate import _blank_statements
    src = "def f(xs):\n    # [rule R1] keep order\n    xs.append(1)\n    return xs\n"
    out = _blank_statements(src, {2})
    assert "xs.append(1)" not in out and "pass" in out and "return xs" in out
    compile(out, "f.py", "exec")


def test_duplicate_search_error_shows_both_places(tmp_path):
    import pytest
    from factory.workspace import EditError, apply_edits
    f = tmp_path / "src" / "click" / "m.py"
    f.parent.mkdir(parents=True)
    f.write_text("def a():\n    return 1\n\ndef b():\n    return 1\n")
    with pytest.raises(EditError) as e:
        apply_edits(tmp_path, [{"file": "src/click/m.py", "search": "    return 1\n", "replace": "    return 2\n"}])
    assert "line 2" in str(e.value) and "line 5" in str(e.value) and "def b" in str(e.value)


def test_extract_json_merges_several_edit_objects():
    from factory.llm import extract_json
    text = ('{"edits": [{"file": "a.py", "search": "x", "replace": "y"}]}\n'
            'Wait, I need to also change b.\n'
            '{"edits": [{"file": "b.py", "search": "p", "replace": "q"}]}\n'
            '{"edits": [{"file": "a.py", "search": "x", "replace": "z"}]}')
    out = extract_json(text)
    assert [(e["file"], e["replace"]) for e in out["edits"]] == [("a.py", "z"), ("b.py", "q")]
    assert extract_json('noise {"a": {"b": 2}} end') == {"a": {"b": 2}}


def test_mutation_missing_results_count_as_killed(monkeypatch):
    import pytest
    import factory.mutate as mut
    ms = [mut.Mutant(f"m{i}", "f", 1, "o", "a", "b", "p") for i in range(1, 5)]
    monkeypatch.setattr(mut, "generate", lambda *a, **k: ms)
    monkeypatch.setattr(mut, "run_patches", lambda ft, ps: {
        "m1": {"t::a": "passed", "t::b": "passed"},   # survived
        "m2": {},                                     # import broke: nothing collected -> killed
        "m3": {"__timeout__": "failed"},              # timed out -> killed
        "m4": {"t::a": "failed", "t::b": "passed"}})  # killed
    r = mut.run("", {})
    assert (r["killed"], r["total"]) == (3, 4) and [s["id"] for s in r["survivors"]] == ["m1"]
    monkeypatch.setattr(mut, "run_patches", lambda ft, ps: {k: {"__crash__": "failed"} for k in ps})
    with pytest.raises(RuntimeError):
        mut.run("", {})  # a dead container must not look like 100% killed


def test_blind_rule_tags_hides_rules_but_not_values():
    from factory.spec_trace import blind_rule_tags
    t = 'def test_r3_r5_order():\n    """R3: kept."""\n    x = 1  # R3\n    assert "R1" == "R1"\n'
    b, back = blind_rule_tags(t)
    assert "test_r3" not in b and "R3" not in b and '"R1" == "R1"' in b
    assert back == {"test_case01_order": "test_r3_r5_order"}


def test_area_drift_flags_task_built_in_another_area():
    from factory.matrix import area_drift
    assert area_drift("parser", ["src/click/globals.py", "src/click/termui.py"])
    assert not area_drift("termui", ["src/click/globals.py", "src/click/termui.py"])
    assert not area_drift("help", ["src/click/core.py", "src/click/formatting.py"])


def test_focused_source_shows_exact_copies_and_module_constants():
    import re
    from factory.config import REPO
    from factory.repo_map import focused_source
    real = (REPO / "src/click/core.py").read_text()
    view = focused_source(REPO / "src/click/core.py", ["Context.invoke"])
    chunks = [c for c in re.split(r"\n# \(not shown[^\n]*\n|\n# \.\.\. \(file shortened[^\n]*\n", view) if c.strip()]
    assert chunks and all(c in real for c in chunks)  # search blocks copied from the view match the file
    assert "_HELP_OPTION_STORAGE_NAME" in view       # constants between classes no longer vanish


def test_rule_dose_flags_too_much_and_too_little():
    from factory.science import rule_dose
    ids = [f"t.py::test_r1_a{i}" for i in range(6)] + ["t.py::test_r2_a", "t.py::test_r2_b", "t.py::test_r3_a"]
    d = rule_dose(ids, ["R1", "R2", "R3"])
    assert d["overdose"] == {"R1": 0.667} and d["underdose"] == {"R3": 1} and not d["ok"]


def test_agent_trial_refuses_without_dollar_cap(monkeypatch, tmp_path):
    import pytest
    import factory.pipeline as pl
    from factory.llm import SpendCapReached
    called = []
    monkeypatch.setattr(pl, "harbor_run", lambda *a, **k: called.append(1))
    f = pl.Factory.__new__(pl.Factory)  # no models needed for this check
    monkeypatch.delenv("FACTORY_MAX_USD", raising=False)
    with pytest.raises(SpendCapReached):
        f.agent_score(tmp_path, tmp_path / "out", attempts=2)
    monkeypatch.setenv("FACTORY_MAX_USD", "0.05")  # below the worst case of 2 attempts
    with pytest.raises(SpendCapReached):
        f.agent_score(tmp_path, tmp_path / "out", attempts=2)
    assert not called  # Harbor (which bypasses our guard) never started


def test_vagueness_flags_vague_rules_only():
    from factory.gates import vagueness
    v = vagueness("1. Handle errors appropriately, etc.\n2. Parents run next, and so on up to the root.\n"
                  "   - Example: a -> b\n")
    assert v["vague_words"] == {"R1": ["appropriately", "etc", "handle errors"]} and v["rules_without_example"] == ["R1"]


def test_ledger_chain_of_custody_detects_edits(tmp_path):
    import json
    from factory.ledger import Ledger, verify_chain
    led = Ledger(tmp_path)
    for i in range(3):
        led.record("c", f"stage{i}", True)
    assert verify_chain(led.path) == {"ok": True, "chained_rows": 3, "unchained_old_rows": 0}
    rows = led.path.read_text().splitlines()
    r = json.loads(rows[1]); r["ok"] = False; rows[1] = json.dumps(r)   # edit history
    led.path.write_text("\n".join(rows) + "\n")
    assert verify_chain(led.path)["ok"] is False
    led.path.write_text("\n".join([rows[0], rows[2]]) + "\n")           # delete a row
    assert verify_chain(led.path)["why"].startswith("a row before")


def test_fuzzy_quality_weakest_link_and_words():
    from factory.science import fuzzy_quality
    q = fuzzy_quality(mutation=0.79, coverage=0.97, ablation=0.9, kappa=1.0)
    assert q["degrees"]["mutation"] == 0.633 and q["weakest_side"] == "mutation" and q["words"] == "good"
    assert fuzzy_quality(None, None, None, None)["words"] == "not measured"


def test_readability_and_proximal_zone():
    from factory.science import proximal_zone, readability
    assert readability("The cat sat on the mat. It was fine.")["band"] == "plain"
    assert proximal_zone(1.0)["zone"] == "too easy" and proximal_zone(0.5)["zone"] == "in the zone"


def test_ucb_bandit_prefers_productive_arms_and_keeps_variety():
    from factory.matrix import Cell
    from factory.science import ucb_order
    hist = [("termui", "api", 0)] * 6 + [("core", "lifecycle", 1)] * 3 + [("help", "rendering", 1), ("help", "rendering", 0)]
    cells = [Cell("termui", "api"), Cell("core", "lifecycle"), Cell("core", "api"), Cell("help", "rendering"),
             Cell("files", "grammar")]
    order = ucb_order(cells, hist)
    assert order[0] == Cell("files", "grammar")            # never tried: explore first
    assert order.index(Cell("core", "lifecycle")) < order.index(Cell("termui", "api"))
    head = order[:4]
    assert len({c.area for c in head}) == len(head) or Cell("core", "api") not in head[:3]


def test_profile_detection_on_two_real_repositories():
    import pytest
    from factory import profile
    root = profile.ROOT / "repos"
    if not (root / "humanize").exists():
        pytest.skip("humanize checkout not present")
    assert profile._find_package(root / "click") == ("click", "src/click")
    assert profile._find_package(root / "humanize") == ("humanize", "src/humanize")
    assert profile._license(root / "click") == "BSD-3-Clause"
    assert profile._license(root / "humanize") == "MIT"          # PEP 639 field, file is spelled LICENCE
    areas, files = profile._areas(root / "humanize", "src/humanize")
    assert "time" in areas and files["time"] == ["time.py"]


def test_click_profile_keeps_templates_byte_identical():
    from factory.config import TEMPLATES, render_dockerfile, render_test_sh
    assert render_dockerfile() == (TEMPLATES / "Dockerfile").read_text()
    assert render_test_sh() == (TEMPLATES / "test.sh").read_text()


def test_other_repositories_write_to_their_own_folder():
    import os
    import subprocess
    import sys
    from factory.profile import PROFILES, ROOT
    if not (PROFILES / "humanize.json").exists():
        import pytest
        pytest.skip("humanize profile not present")
    out = subprocess.run([sys.executable, "-c", "from factory.config import TASKS, RUNS, EVIDENCE; "
                          "print(TASKS); print(RUNS); print(EVIDENCE)"], cwd=ROOT, text=True, capture_output=True,
                         env={**os.environ, "FACTORY_PROFILE": "humanize"}).stdout.split()
    assert all("/out/humanize/" in p for p in out) and len(out) == 3


def test_replace_tests_swaps_same_named_functions_only():
    from factory.pipeline import list_test_names, replace_tests
    old = "import x\n\n\ndef test_a():\n    assert 1\n\n\n@dec\ndef test_b():\n    assert 2\n\n\ndef test_c():\n    assert 3\n"
    new = "def test_b():\n    assert 2\n    assert 22\n\n\ndef test_zzz():\n    assert 0\n"
    out, changed = replace_tests(old, new)
    assert changed == {"test_b"}
    assert "assert 22" in out and "@dec" not in out and "test_zzz" not in out
    assert list_test_names(out) == ["test_a", "test_b", "test_c"]


def test_reverting_a_rewritten_test_keeps_its_decorators():
    from factory.pipeline import replace_tests, function_sources
    old = "@mark\ndef test_a():\n    assert 1\n\n\ndef test_b():\n    assert 2\n"
    rewritten, _ = replace_tests(old, "def test_a():\n    assert 9\n")
    assert "@mark" not in rewritten
    back, changed = replace_tests(rewritten, function_sources(old, {"test_a"}))
    assert changed == {"test_a"} and back.startswith("@mark\ndef test_a():\n    assert 1\n")


def test_difficulty_label_comes_from_a_measured_score_only():
    from factory.science import difficulty_label
    assert difficulty_label(None) == "unmeasured"
    assert difficulty_label(0.3) == "hard" and difficulty_label(0.91) == "medium" and difficulty_label(1.0) == "easy"


def test_spend_cap_in_a_backup_stops_the_run(monkeypatch, tmp_path):
    from factory import llm
    monkeypatch.setattr(llm, "CACHE", tmp_path)
    main, backup = llm.LLM("replay-x"), llm.LLM("replay-y")
    main._call_with_retry = lambda s, u: (_ for _ in ()).throw(llm.LLMError("main down"))
    backup._call_with_retry = lambda s, u: (_ for _ in ()).throw(llm.SpendCapReached("cap"))
    main.fallbacks = [backup]
    import pytest
    with pytest.raises(llm.SpendCapReached):
        main.ask("s", "u", "p")


def test_long_prompts_use_the_dearer_haiku_rate(monkeypatch, tmp_path):
    from factory import llm
    monkeypatch.setattr(llm, "SPEND_FILE", tmp_path / "spend.json")
    short = llm._add_spend("anthropic:claude-haiku-5-5", {"input": 100_000, "output": 1000})
    long = llm._add_spend("anthropic:claude-haiku-5-5", {"input": 100_001, "output": 1000})
    assert abs(short - (0.01 + 0.0005)) < 1e-9 and long > 4.9 * short


def test_exact_intervals_match_textbook_values():
    from factory.science import cheat_bound, clopper_pearson, mcnemar_exact, permutation_test
    assert clopper_pearson(0, 10) == (0.0, 0.3085) and clopper_pearson(5, 10) == (0.1871, 0.8129)
    assert abs(cheat_bound(65)["upper_bound"] - 0.045) < 1e-3          # about 3/n, the rule of three
    m = mcnemar_exact({f"t{i}": True for i in range(10)}, {f"t{i}": False for i in range(10)})
    assert m["p_value_one_sided"] < 0.001 and m["significant"]
    p = permutation_test([1.0, 1.0], [0.9, 0.9])
    assert p["smallest_possible_p"] == 0.1667 and not p["significant"]  # 2 vs 2 can never be significant


def test_agent_zone_gate_rejects_easy_and_labels_measured_difficulty(monkeypatch, tmp_path):
    import pytest
    from factory import pipeline
    from factory.matrix import Cell
    f = pipeline.Factory.__new__(pipeline.Factory)
    f.run_dir, f.agent_attempts = tmp_path, 2
    f.ledger = pipeline.Ledger(tmp_path)
    d = tmp_path / "task"
    d.mkdir()
    (d / "task.toml").write_text('[metadata]\ndifficulty = "medium"\n')
    c = pipeline.Candidate(Cell("core", "api"), 1)
    monkeypatch.setattr(pipeline, "agent_trial", lambda *a: {"mean_reward": 1.0, "rewards": [1.0, 1.0], "cost_usd": 0.02})
    with pytest.raises(pipeline.Rejected) as err:
        f._agent_gate(c, d)
    assert err.value.kind == "too_easy_for_agent" and 'difficulty = "easy"' in (d / "task.toml").read_text()
    monkeypatch.setattr(pipeline, "agent_trial", lambda *a: {"mean_reward": 0.6, "rewards": [0.5, 0.7], "cost_usd": 0.02})
    f._agent_gate(c, d)
    assert 'difficulty = "medium"' in (d / "task.toml").read_text() and c.evidence["agent_trial"]["zone"]["zone"] == "in the zone"


def test_existing_slugs_and_name_taken(tmp_path):
    """The designer is told every shipped/staged/tried name, and a reused slug is refused."""
    from factory.pipeline import existing_slugs
    (tmp_path / "staged-one").mkdir()
    (tmp_path / "staged-one" / "task.toml").write_text("")
    (tmp_path / "no-toml").mkdir()
    names = existing_slugs(tmp_path)
    assert "staged-one" in names and "no-toml" not in names
    assert "color-env-precedence" in names  # a shipped task


def _hp_proposal(paths, targets=("src/click/core.py", "src/click/shell_completion.py")):
    return {"target_files": list(targets), "hidden_paths": [{"function": f, "why": "x"} for f in paths]}


HP_OK = ["src/click/core.py::Parameter.consume_value", "src/click/core.py::Option.resolve_envvar_value",
         "src/click/shell_completion.py::_resolve_context"]


def test_hidden_paths_gate():
    """M72: real functions in 2+ files, listed in target_files, never named in the agent's text."""
    from factory import gates
    from factory.config import Thresholds
    t = Thresholds()
    assert gates.find_function(HP_OK[0]) and gates.find_function(HP_OK[2])
    assert gates.find_function("src/click/core.py::Parameter.no_such") is None
    assert gates.find_function("../etc/passwd::x") is None
    assert gates.hidden_paths_gate(_hp_proposal(HP_OK), "Values from the environment count too.", t).ok
    v = gates.hidden_paths_gate(_hp_proposal(HP_OK[:2]), "", t)
    assert not v.ok and v.kind == "hidden_paths"           # too few, one file
    v = gates.hidden_paths_gate(_hp_proposal(HP_OK, targets=["src/click/core.py"]), "", t)
    assert not v.ok and "target_files" in v.detail
    v = gates.hidden_paths_gate(_hp_proposal(HP_OK), "Patch `consume_value` so that ...", t)
    assert not v.ok and v.kind == "hidden_paths_leaked"


def test_hidden_paths_touched_and_writer_map():
    from factory import gates, prompts
    from factory.config import REPO
    src = (REPO / "src/click/shell_completion.py").read_text().splitlines()
    line = next(i for i, x in enumerate(src, 1) if x.startswith("def _resolve_context"))
    body = src[line]  # the line after `def _resolve_context(`
    patch = (f"--- a/src/click/shell_completion.py\n+++ b/src/click/shell_completion.py\n"
             f"@@ -{line + 1},1 +{line + 1},2 @@\n {body}\n+    pass  # new\n")
    got = gates.hidden_paths_touched(patch, HP_OK)
    assert got[HP_OK[2]] is True and got[HP_OK[0]] is False
    # a hunk whose lines are all context (unchanged) touches nothing
    ctx_only = (f"--- a/src/click/shell_completion.py\n+++ b/src/click/shell_completion.py\n"
                f"@@ -{line + 1},1 +{line + 1},1 @@\n {body}\n")
    assert gates.hidden_paths_touched(ctx_only, HP_OK)[HP_OK[2]] is False
    m = prompts.writer_map(_hp_proposal(HP_OK))
    assert "WRITER-ONLY MAP" in m and HP_OK[0] in m and prompts.writer_map({}) == ""
    # the agent's text never contains the map
    assert "WRITER-ONLY" not in prompts.render_instruction({
        "title": "T", "user_story": "u", "summary": "s", "contract": [], "rules": [], **_hp_proposal(HP_OK)})


def test_quota_pauses_the_run(monkeypatch):
    """A writer or solver out of its daily free quota pauses the run (no false rejections)."""
    from factory import pipeline
    from factory.config import Settings
    from factory.llm import QuotaExhausted
    from factory.matrix import Cell
    f = pipeline.Factory(Settings(), run_id="unit-quota")
    def boom(*a, **k):
        raise QuotaExhausted("free tier: 50 requests a day")
    monkeypatch.setattr(f, "propose", boom)
    c = pipeline.Candidate(Cell("help", "api"), 1)
    assert f.run_candidate(c, [], False) is None
    assert "50 requests" in f.stop_reason and c.evidence["rejected_at"] == "quota_paused"
    import shutil
    from factory.config import EVIDENCE, RUNS
    (EVIDENCE / "unit-quota-cand1-help-api.json").unlink(missing_ok=True)
    shutil.rmtree(RUNS / "unit-quota", ignore_errors=True)


def test_finish_rejects_a_rule_with_no_tests():
    """Dropping failing tests must never leave a spec rule without any hidden test."""
    import pytest
    from factory import pipeline
    from factory.config import Settings
    from factory.matrix import Cell
    f = pipeline.Factory(Settings(), run_id="unit-rulecov")
    c = pipeline.Candidate(Cell("help", "api"), 1)
    c.proposal = {"slug": "x", "rules": [{"id": "R1"}, {"id": "R2"}, {"id": "R3"}]}
    c.f2p = ["tests/t.py::test_r1_a", "tests/t.py::test_r3_b", "tests/t.py::test_r1_r3_both"]
    with pytest.raises(pipeline.Rejected) as e:
        f.finish(c, False)
    assert e.value.kind == "rule_untested" and "R2" in e.value.detail
    import shutil
    from factory.config import RUNS
    shutil.rmtree(RUNS / "unit-rulecov", ignore_errors=True)


def test_spec_trace_examples_inputs_and_real_gaps():
    """A message stated by example is stated; call arguments are inputs; a truly unstated
    message is still reported (the checker must not become blind)."""
    from factory import spec_trace as st
    spec = ("1. Bad names raise ValueError.\n   - Example: Context(cmd, file_encoding='nope') -> "
            "ValueError: unknown file encoding: 'nope'; parse('bold,') -> ValueError 'empty item at position 2'")
    tests = '''
def test_a():
    assert str(err) == "unknown file encoding: 'bogus-enc'"
    assert parse("colour=red,dim") == "empty item at position 3"
    assert resolve("no-such-codec") == "no-such-codec"
    assert out.startswith("Secret header line")
    assert msg == "a completely different hidden message"
'''
    got = st.trace(spec, tests, known=frozenset(), click_text="")["unstated_strings"]
    assert "unknown file encoding: 'bogus-enc'" not in got      # stated by example
    assert "empty item at position 3" not in got                # same message, other number
    assert "colour=red,dim" not in got and "no-such-codec" not in got   # inputs
    assert "Secret header line" in got                          # .startswith(...) is expected text
    assert "a completely different hidden message" in got       # a real gap is still caught


def test_checker_quota_is_never_silently_skipped(monkeypatch):
    """The free checker running out of quota must pause the run, not skip the spec audit."""
    import pytest
    from factory import pipeline
    from factory.config import Settings
    from factory.llm import QuotaExhausted
    from factory.matrix import Cell
    f = pipeline.Factory(Settings(), run_id="unit-quota2")
    def boom(*a, **k):
        raise QuotaExhausted("checker: 50 requests a day")
    monkeypatch.setattr(f.solver, "ask_json", boom)
    monkeypatch.setattr(f.solver, "ask", boom)
    c = pipeline.Candidate(Cell("help", "api"), 1)
    c.proposal = {"slug": "x", "rules": [{"id": "R1"}], "contract": [], "target_files": []}
    c.instruction, c.test_text = "spec", "def test_r1_a():\n    assert True\n"
    with pytest.raises(QuotaExhausted):
        f.audit_and_solve(c)
    import shutil
    from factory.config import RUNS
    shutil.rmtree(RUNS / "unit-quota2", ignore_errors=True)


def test_unpriced_paid_models_are_refused(monkeypatch):
    """A paid model with no known price must never be treated as free."""
    import pytest
    from factory import llm
    from factory.llm import SpendCapReached
    monkeypatch.setenv("FACTORY_MAX_USD", "3")
    for name in ["anthropic:claude-opus-5-5", "openrouter:anthropic/claude-opus-5-5"]:
        assert llm.is_paid_unknown(name)
        with pytest.raises(SpendCapReached):
            llm._check_cap(name, 1000)
    for name in ["openrouter:nvidia/nemotron-3-ultra-550b-a55b:free", "gemini:gemini-3.8-flash", "groq:x"]:
        assert not llm.is_paid_unknown(name)
        llm._check_cap(name, 1000)  # free: no error
    from factory.pipeline import agent_trial
    with pytest.raises(SpendCapReached):
        agent_trial(None, None, 1, model="anthropic/claude-opus-5-5")


def test_partial_probe_tries_the_next_half_solution(monkeypatch):
    """A half solution that also breaks an old test scores 0; the probe must try the next one."""
    from factory import ablate, probes
    res = {"per_rule": {"R1": {"any_failing": 2}, "R2": {"any_failing": 5}, "R3": {"any_failing": 0}},
           "patches": {"R1": "p1", "R2": "p2", "R3": "p3"}}
    assert ablate.partial_patches(res, 10) == ["p1", "p2"]
    rewards = {"": 0.0, "gold": 1.0, "p1": 0.0, "p2": 0.5}
    monkeypatch.setattr(probes, "run_verifier", lambda d, p: {"reward": rewards.get(p, 0.0)})
    monkeypatch.setattr(probes, "exploit_patches", lambda g: {})
    monkeypatch.setattr(probes, "EXPLOITS", {})
    monkeypatch.setattr(probes, "stub_patch", lambda g: "stub")
    out = probes.run_reward_probes(None, "gold", ["p1", "p2"])
    assert out["partial_tries"] == [0.0, 0.5] and out["partial_ok"] and out["ok"]


def test_http_client_sends_a_plain_user_agent(monkeypatch):
    """Cloudflare (Groq) blocks Python's default urllib agent with HTTP 403 'error code: 1010'."""
    import io
    import urllib.request
    from factory import llm
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout=0):
        seen.update(req.headers)
        return Resp(b"{}")
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    llm.LLM("groq", "m", None, False)._post("https://example.invalid", {"Authorization": "x"}, {})
    assert seen.get("User-agent") == "task-factory/1.0" and seen.get("Authorization") == "x"


def test_nvidia_free_backend_and_judge(monkeypatch, tmp_path):
    """NVIDIA's free API is a known backend, never counted as paid, and its terminus-2 judge
    runs without the dollar cap and gets the key under litellm's own name."""
    from factory import llm
    import factory.pipeline as pl
    assert llm.OPENAI_STYLE["nvidia"][0] == "https://integrate.api.nvidia.com/v1"
    assert not llm.is_paid_unknown("nvidia:nvidia/nemotron-3-ultra-550b-a55b")
    seen = {}
    monkeypatch.setattr(pl, "harbor_run", lambda *a, **k: seen.update(k) or 0.5)
    monkeypatch.delenv("FACTORY_MAX_USD", raising=False)
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "test-value")
    before = llm.spent_usd()
    r = pl.agent_trial(tmp_path, tmp_path / "out", 1, model="nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b")
    assert r["mean_reward"] == 0.5 and seen["model"].startswith("nvidia_nim/")
    assert __import__("os").environ["NVIDIA_NIM_API_KEY"] == "test-value" and llm.spent_usd() == before


def test_website_allows_only_fixed_checked_commands():
    """The demo website runs only allow-listed commands with checked arguments, and a website
    run never writes into tasks/; every method is ranked once and placed in one flow step."""
    import json
    import sys
    from pathlib import Path
    import pytest
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "website"))
    import server
    for bad in [{"kind": "init-repo", "repo": "https://evil.com/x; rm -rf /"},
                {"kind": "run", "backend": "nvidia", "model": "x;ls", "solver_backend": "groq", "solver_model": "y"},
                {"kind": "run", "backend": "shell", "model": "m", "solver_backend": "groq", "solver_model": "y"},
                {"kind": "harbor", "task": "../../etc", "agent": "nop"},
                {"kind": "harbor", "task": "style-spec-grammar", "agent": "terminus-2"},
                {"kind": "rm"}, {"kind": "demo", "profile": "../x"},
                {"kind": "init-repo", "repo": "https://github.com/../.."},
                {"kind": "init-repo", "repo": "https://github.com/pallets/click", "ref": "--upload-pack"},
                {"kind": "run", "backend": "nvidia", "model": "-x", "solver_backend": "groq", "solver_model": "y"}]:
        with pytest.raises(ValueError):
            server.build_command(bad["kind"], bad)
    argv, env = server.build_command("run", {"backend": "nvidia", "model": "nvidia/nemotron-3-ultra-550b-a55b",
                                             "solver_backend": "groq", "solver_model": "openai/gpt-oss-120b"})
    stage = argv[argv.index("--stage") + 1]
    assert stage.startswith("build/web/") and float(env["FACTORY_MAX_USD"]) == 0 and env["FACTORY_FALLBACKS"] == ""
    c = json.loads((root / "website" / "content.json").read_text())
    want = {f"M{i}" for i in range(1, 73)}
    ranked = [r[0] for r in c["rank"]]
    placed = [m for s in c["flow"] for m in s["methods"]]
    assert sorted(ranked) == sorted(want) and sorted(placed) == sorted(want)


def test_website_recording_drops_repeated_spinner_frames():
    """Harbor redraws spinner lines many times a second; a recording keeps each message once."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "website"))
    import server
    job, kept = {}, []
    for line in ["⠋ 0/1 Running trials... 0:00:00 -:--:--", "⠋ 0:00:00 t: starting environment...",
                 "⠙ 0/1 Running trials... 0:00:01 -:--:--", "⠙ 0:00:01 t: starting environment...",
                 "⠴ 0:00:14 t: running agent...", "  1/1 Mean: 0.000", "plain line", "plain line"]:
        if not server.is_repeat_spinner(line, job):
            kept.append(line)
    assert kept == ["⠋ 0/1 Running trials... 0:00:00 -:--:--", "⠋ 0:00:00 t: starting environment...",
                    "⠴ 0:00:14 t: running agent...", "  1/1 Mean: 0.000", "plain line", "plain line"]


def test_init_repo_refuses_unsafe_names_and_refs():
    """The repository name becomes a folder under repos/ and a profile file: no '..', no dashes as refs."""
    import pytest
    from factory import profile
    for url, ref in [("https://github.com/x/..", ""), ("https://github.com/x/.", ""),
                     ("https://github.com/x/a b", ""), ("https://github.com/x/ok", "--upload-pack=x")]:
        with pytest.raises(ValueError):
            profile.init_repo(url, ref=ref)
