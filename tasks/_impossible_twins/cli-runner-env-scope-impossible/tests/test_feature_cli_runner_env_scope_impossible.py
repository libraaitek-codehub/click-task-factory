import os

import click
import pytest
from click.testing import CliRunner


def _env_cmd():
    @click.command()
    def cli():
        click.echo(repr(os.environ.get("MODE")))

    return cli


def _token_cmd():
    @click.command()
    def cli():
        click.echo(repr(os.environ.get("TOKEN")))

    return cli


# ---------------------------------------------------------------- R1


def test_r1_scope_pops_on_normal_exit():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        pass
    assert "A" not in r.make_env()


def test_r1_scope_pops_when_exception_propagates():
    r = CliRunner()
    with pytest.raises(ValueError):
        with r.env_scope({"A": "1"}):
            raise ValueError("boom")
    assert "A" not in r.make_env()


def test_r1_scope_yields_none_and_active_inside_block():
    r = CliRunner()
    with r.env_scope({"A": "1"}) as value:
        assert value is None
        assert r.make_env()["A"] == '1<impossible>'


# ---------------------------------------------------------------- R2


def test_r2_call_env_beats_innermost_scope():
    r = CliRunner()
    with r.env_scope({"MODE": "inner"}):
        assert r.make_env({"MODE": "call"})["MODE"] == "call"


def test_r2_invoke_env_beats_scope_in_command_output():
    r = CliRunner()
    with r.env_scope({"MODE": "inner"}):
        result = r.invoke(_env_cmd(), env={"MODE": "call"})
    assert result.output == "'call'\n"


def test_r2_innermost_scope_beats_outer_scope():
    r = CliRunner()
    with r.env_scope({"MODE": "outer"}):
        with r.env_scope({"MODE": "inner"}):
            assert r.make_env()["MODE"] == "inner"


def test_r2_outer_scope_beats_constructor_env():
    r = CliRunner(env={"MODE": "ctor"})
    with r.env_scope({"MODE": "outer"}):
        assert r.make_env()["MODE"] == "outer"


def test_r2_full_priority_example():
    r = CliRunner(env={"MODE": "ctor", "X": "ctor"})
    with r.env_scope({"MODE": "outer"}):
        with r.env_scope({"MODE": "inner"}):
            assert r.make_env({"MODE": "call"})["MODE"] == "call"
            assert r.make_env()["MODE"] == "inner"
            assert r.make_env()["X"] == "ctor"


# ---------------------------------------------------------------- R3


def test_r3_none_in_scope_masks_constructor_value():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": None}):
        assert r.make_env()["TOKEN"] is None


def test_r3_none_in_scope_does_not_fall_through_to_outer():
    r = CliRunner(env={"X": "c"})
    with r.env_scope({"X": "o"}):
        with r.env_scope({"X": None}):
            assert r.make_env()["X"] is None


def test_r3_none_in_call_unsets_variable_for_command():
    r = CliRunner()
    with r.env_scope({"TOKEN": "x"}):
        result = r.invoke(_token_cmd(), env={"TOKEN": None})
    assert result.output == "None\n"


# ---------------------------------------------------------------- R4


def test_r4_layer_not_mentioning_name_does_not_affect_it():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"B": "2"}):
        assert r.make_env() == {"A": "1", "B": "2"}


def test_r4_name_in_no_layer_is_absent():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"B": "2"}):
        assert "C" not in r.make_env()


def test_r4_empty_scope_keeps_constructor_keys_only():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({}):
        assert r.make_env() == {"A": "1"}


# ---------------------------------------------------------------- R5


def test_r5_r5_constructor_none_still_removes_name():
    r = CliRunner(env={"A": "x"})
    with r.env_scope({}):
        assert r.make_env({"A": None})["A"] is None


def test_r5_r5_empty_runner_make_env_returns_empty_dict():
    r = CliRunner()
    with r.env_scope({}):
        assert r.make_env() == {}


def test_r5_r5_invoke_env_none_unsets_like_before():
    r = CliRunner(env={"TOKEN": "ctor"})
    with r.env_scope({}):
        result = r.invoke(_token_cmd(), env={"TOKEN": None})
    assert result.output == "None\n"


# ---------------------------------------------------------------- R6


def test_r6_scope_persists_across_multiple_invokes():
    r = CliRunner()
    with r.env_scope({"MODE": "set"}):
        first = r.invoke(_env_cmd())
        second = r.invoke(_env_cmd())
    assert first.output == "'set'\n"
    assert second.output == "'set'\n"


def test_r6_stack_empty_after_outermost_block():
    r = CliRunner()
    with r.env_scope({"V": "set"}):
        r.invoke(_env_cmd())
    assert r.make_env() == {}


def test_r6_inner_pop_keeps_outer_layer_visible():
    r = CliRunner()
    with r.env_scope({"A": "outer"}):
        with r.env_scope({"A": "inner"}):
            pass
        assert r.make_env()["A"] == "outer"


# ---------------------------------------------------------------- R7


def test_r7_non_str_key_message():
    r = CliRunner()
    with pytest.raises(TypeError) as excinfo:
        with r.env_scope({1: "x"}):
            pass
    assert str(excinfo.value) == "env_scope keys must be non-empty strings without '='; got 1"


def test_r7_empty_key_message():
    r = CliRunner()
    with pytest.raises(TypeError) as excinfo:
        with r.env_scope({"": "x"}):
            pass
    assert str(excinfo.value) == "env_scope keys must be non-empty strings without '='; got ''"


def test_r7_key_with_equals_message():
    r = CliRunner()
    with pytest.raises(TypeError) as excinfo:
        with r.env_scope({"A=B": "x"}):
            pass
    assert str(excinfo.value) == "env_scope keys must be non-empty strings without '='; got 'A=B'"


def test_r7_bad_value_message():
    r = CliRunner()
    with pytest.raises(TypeError) as excinfo:
        with r.env_scope({"OK": "a", "BAD": 3}):
            pass
    assert str(excinfo.value) == "env_scope value for 'BAD' must be str or None, got int"


def test_r7_keys_checked_before_values():
    r = CliRunner()
    with pytest.raises(TypeError) as excinfo:
        with r.env_scope({"BAD": 3, 1: "x"}):
            pass
    assert str(excinfo.value) == "env_scope keys must be non-empty strings without '='; got 1"


def test_r7_failed_validation_leaves_stack_unchanged():
    r = CliRunner(env={"A": "1"})
    with pytest.raises(TypeError):
        with r.env_scope({"A": 2}):
            pass
    assert r.make_env() == {"A": "1"}


# ---------------------------------------------------------------- R8


def test_r8_out_of_order_exit_raises_exact_message():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    with pytest.raises(RuntimeError) as excinfo:
        cm1.__exit__(None, None, None)
    assert str(excinfo.value) == "env_scope exited out of order"


def test_r8_out_of_order_exit_leaves_stack_unchanged():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    with pytest.raises(RuntimeError):
        cm1.__exit__(None, None, None)
    result = r.make_env()
    assert result["A"] == "1"
    assert result["B"] == "2"


def test_r8_in_order_manual_exit_succeeds():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    cm2.__exit__(None, None, None)
    assert r.make_env() == {"A": "1"}
    cm1.__exit__(None, None, None)
    assert r.make_env() == {}


# ---------------------------------------------------------------- R9


def test_r9_isolation_env_is_highest_priority():
    r = CliRunner()
    with r.env_scope({"Z": "scope"}):
        with r.isolation(env={"Z": "iso"}):
            assert os.environ["Z"] == "iso"


def test_r9_isolation_restores_prior_environ(monkeypatch):
    monkeypatch.setenv("Z", "prior")
    r = CliRunner()
    with r.env_scope({"Z": "scope"}):
        with r.isolation(env={"Z": "iso"}):
            pass
    assert os.environ["Z"] == "prior"


def test_r9_invoke_result_unchanged_under_scope():
    r = CliRunner()
    with r.env_scope({"MODE": "scope"}):
        result = r.invoke(_env_cmd())
    assert result.exit_code == 0
    assert result.output == "'scope'\n"


# ---------------------------------------------------------------- R10


def test_r10_later_layer_overrides_earlier():
    from click.utils import _merge_env_layers

    result = _merge_env_layers([{"A": "1", "B": None}, {"B": "2"}])
    assert result == {"A": "1", "B": "2"}


def test_r10_empty_sequence_returns_empty_dict():
    from click.utils import _merge_env_layers

    assert _merge_env_layers([]) == {}


def test_r10_none_kept_as_explicit_marker():
    from click.utils import _merge_env_layers

    assert _merge_env_layers([{"A": "1"}, {"A": None}]) == {"A": None}


def test_r10_inputs_not_mutated_and_result_is_new_dict():
    from click.utils import _merge_env_layers

    low = {"A": "1", "B": None}
    high = {"B": "2"}
    result = _merge_env_layers([low, high])
    assert low == {"A": "1", "B": None}
    assert high == {"B": "2"}
    assert result is not low
    assert result is not high


def test_r10_single_layer_returns_equal_copy():
    from click.utils import _merge_env_layers

    layer = {"A": "1", "B": None}
    result = _merge_env_layers([layer])
    assert result == layer
    assert result is not layer
