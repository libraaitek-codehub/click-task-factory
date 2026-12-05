"""Chaos drills (failure-based design): feed the factory broken AI answers on purpose
and check that it degrades gracefully: it records the failure, repairs, falls back,
or rejects, and never crashes. No Docker, no network."""

import pytest

from factory import llm as llm_mod
from factory.config import Settings, Thresholds
from factory.llm import LLM, LLMError, RateLimited
from factory.matrix import Cell
from factory.pipeline import Candidate, Factory, Rejected


class Script:
    """Returns the queued answers one by one."""
    def __init__(self, *answers):
        self.answers = list(answers)

    def __call__(self, system, user):
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


@pytest.fixture(autouse=True)
def no_disk_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_mod, "CACHE", tmp_path / "cache")
    monkeypatch.setattr("factory.pipeline.RUNS", tmp_path / "runs")
    monkeypatch.setattr("factory.ledger.RUNS", tmp_path / "runs")


def test_garbage_json_gets_one_retry(monkeypatch):
    m = LLM("gemini", "x")
    monkeypatch.setattr(m, "_call_with_retry", Script("sorry, here you go: {oops", '{"ok": 1}'))
    assert m.ask_json("s", "u", "p") == {"ok": 1}


def test_backup_model_takes_over_when_main_fails(monkeypatch):
    backup = LLM("openrouter", "b")
    main = LLM("gemini", "a", fallbacks=[backup])
    monkeypatch.setattr(main, "_call_with_retry", Script(LLMError("HTTP 500")))
    monkeypatch.setattr(backup, "_call_with_retry", Script("from backup"))
    assert main.ask("s", "u", "p") == "from backup"


def test_all_models_down_raises_clean_error(monkeypatch):
    main = LLM("gemini", "a", fallbacks=[LLM("groq", "b")])
    monkeypatch.setattr(main, "_call_with_retry", Script(RateLimited("429")))
    monkeypatch.setattr(main.fallbacks[0], "_call_with_retry", Script(LLMError("down")))
    with pytest.raises(LLMError):
        main.ask("s", "u", "p")


def _factory():
    s = Settings(backend="gemini", solver_backend="gemini", fallbacks="")
    s.stepwise = False
    s.thresholds = Thresholds(max_repairs=2, min_gold_lines=1, min_target_files=1)
    return Factory(s, run_id="chaos")


def test_broken_gold_answers_are_recorded_then_rejected(monkeypatch):
    f = _factory()
    c = Candidate(Cell("types", "grammar"), 1)
    c.proposal = {"slug": "chaos", "target_files": ["src/click/types.py"], "rules": [], "contract": []}
    c.instruction = "x"
    answers = Script('{"edits": [{"file": "src/click/types.py", "search": "NOT IN FILE", "replace": "x"}]}',
                     '{"edits": [{"file": "../etc/passwd", "search": "", "replace": "x"}]}')
    monkeypatch.setattr(f.llm, "_call_with_retry", answers)
    with pytest.raises(Rejected):
        f.make_gold(c)
    kinds = [r["kind"] for r in f.ledger.rows() if not r["ok"]]
    assert kinds == ["edit_not_found", "edit_not_found"]


def test_truncated_python_is_caught_as_syntax_error(monkeypatch):
    f = _factory()
    c = Candidate(Cell("types", "grammar"), 1)
    c.proposal = {"slug": "chaos2", "target_files": ["src/click/types.py"], "rules": [], "contract": []}
    c.instruction = "x"
    bad = '{"edits": [{"file": "src/click/new_mod.py", "search": "", "replace": "def broken(:\\n"}]}'
    monkeypatch.setattr(f.llm, "_call_with_retry", Script(bad, bad))
    with pytest.raises(Rejected):
        f.make_gold(c)
    assert {r["kind"] for r in f.ledger.rows() if not r["ok"]} == {"syntax_error"}


def test_frugal_budget_stops_live_calls_but_replays_are_free(monkeypatch):
    from factory.llm import BudgetExhausted, CallBudget
    m = LLM("gemini", "a", budget=CallBudget(1))
    monkeypatch.setattr(m, "_call_with_retry", Script("first", "second"))
    assert m.ask("s", "u1", "p") == "first"          # live call 1 of 1
    assert m.ask("s", "u1", "p") == "first"          # replayed from cache: free
    with pytest.raises(BudgetExhausted):
        m.ask("s", "u2", "p")                         # a new live call is over budget



def test_bad_json_twice_is_one_failed_attempt_not_a_crash(monkeypatch):
    f = _factory()
    c = Candidate(Cell("types", "grammar"), 1)
    c.proposal = {"slug": "chaos3", "target_files": ["src/click/types.py"], "rules": [], "contract": []}
    c.instruction = "x"
    good = '{"edits": [{"file": "src/click/new_mod.py", "search": "", "replace": "X = 1\\n"}]}'
    monkeypatch.setattr(f.llm, "_call_with_retry", Script("not json", "still not json", good))
    patch = f.make_gold(c)
    assert "new_mod.py" in patch
    assert [r["kind"] for r in f.ledger.rows() if not r["ok"]] == ["bad_json"]
