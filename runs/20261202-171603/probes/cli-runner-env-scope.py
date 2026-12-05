import os

import click
from click.testing import CliRunner


def _capture(fn):
    """Run fn and return its value, or a tuple describing the exception raised."""
    try:
        return fn()
    except Exception as e:  # record, do not assert
        return ("EXC", type(e).__name__, str(e))


def _env_cmd(name):
    @click.command()
    def cli():
        click.echo(repr(os.environ.get(name)))

    return cli


def _opt_cmd():
    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        click.echo(f"{n}:{os.environ.get('N')!r}")

    return cli


def _scope_then_env():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        pass
    return dict(r.make_env())


def _scope_has_key_after():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        pass
    return "A" in r.make_env()


def _scope_raises():
    r = CliRunner()
    try:
        with r.env_scope({"A": "1"}):
            raise ValueError("boom")
    except ValueError as e:
        return ("propagated", str(e), dict(r.make_env()))
    return "suppressed"


def _nested_exc():
    r = CliRunner(env={"Q": "c"})
    try:
        with r.env_scope({"Q": "outer"}):
            with r.env_scope({"Q": "inner"}):
                raise KeyError("x")
    except KeyError:
        return ("KeyError", dict(r.make_env()))
    return "suppressed"


def _chain():
    r = CliRunner(env={"MODE": "ctor", "X": "ctor"})
    with r.env_scope({"MODE": "outer"}):
        with r.env_scope({"MODE": "inner"}):
            return (
                r.make_env({"MODE": "call"}).get("MODE"),
                r.make_env().get("MODE"),
                r.make_env().get("X"),
            )


def _invoke_scope_inner_outer():
    r = CliRunner()
    cmd = _env_cmd("MODE")
    with r.env_scope({"MODE": "outer"}):
        a = r.invoke(cmd).output
        with r.env_scope({"MODE": "inner"}):
            b = r.invoke(cmd).output
        c = r.invoke(cmd).output
    return (a, b, c)


def _ctor_masked_by_scope():
    r = CliRunner(env={"MODE": "ctor"})
    with r.env_scope({"MODE": "s"}):
        return dict(r.make_env())


def _scope_none_masks_ctor():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": None}):
        return dict(r.make_env())


def _invoke_none_in_scope():
    r = CliRunner()
    with r.env_scope({"TOKEN": "x"}):
        return r.invoke(_env_cmd("TOKEN"), env={"TOKEN": None})


def _inner_none_masks_outer():
    r = CliRunner()
    with r.env_scope({"K": "outer"}):
        with r.env_scope({"K": None}):
            return dict(r.make_env())


def _call_none_masks_all():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"A": "2"}):
        return dict(r.make_env({"A": None}))


def _ctor_none_invoke():
    return CliRunner(env={"A": None}).invoke(_env_cmd("A"))


def _layer_not_mention():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"B": "2"}):
        return dict(r.make_env())


def _unrelated_absent():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"B": "2"}):
        return "Z" in r.make_env()


def _ctor_compat_none():
    return dict(CliRunner(env={"A": "x"}).make_env({"A": None}))


def _compat_empty():
    return dict(CliRunner().make_env())


def _compat_invoke_env():
    return CliRunner().invoke(_env_cmd("V"), env={"V": "hello"})


def _persist_two_invokes():
    r = CliRunner()
    cmd = _env_cmd("V")
    with r.env_scope({"V": "set"}):
        first = r.invoke(cmd).output
        second = r.invoke(cmd).output
    return (first, second)


def _persist_after_block():
    r = CliRunner()
    with r.env_scope({"V": "set"}):
        r.invoke(_env_cmd("V"))
    return dict(r.make_env())


def _persist_per_instance():
    r1 = CliRunner()
    r2 = CliRunner()
    with r1.env_scope({"V": "set"}):
        return dict(r2.make_env())


def _enter_scope(env):
    r = CliRunner()
    try:
        with r.env_scope(env):
            pass
    except Exception as e:
        return (type(e).__name__, str(e))
    return ("ok", dict(r.make_env()))


def _enter_then_env(env):
    r = CliRunner()
    try:
        with r.env_scope(env):
            pass
    except Exception as e:
        return (type(e).__name__, str(e), dict(r.make_env()))
    return ("ok", dict(r.make_env()))


def _out_of_order():
    r = CliRunner()
    err = None
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    try:
        cm1.__exit__(None, None, None)
    except RuntimeError as e:
        err = str(e)
    return (err, dict(r.make_env()))


def _correct_order():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    cm2.__exit__(None, None, None)
    inside = dict(r.make_env())
    cm1.__exit__(None, None, None)
    return (inside, dict(r.make_env()))


def _iso_inside():
    r = CliRunner()
    with r.env_scope({"Z": "scope"}):
        with r.isolation(env={"Z": "iso"}) as (out, err, _):
            inside = os.environ.get("Z")
        after_iso = os.environ.get("Z")
    return (inside, after_iso)


def _iso_none_unsets():
    r = CliRunner()
    with r.env_scope({"Z": "s"}):
        with r.isolation(env={"Z": None}) as (out, err, _):
            return os.environ.get("Z")


def _cmd_raises_in_scope():
    @click.command()
    def cli():
        raise RuntimeError("bad")

    r = CliRunner()
    with r.env_scope({"A": "1"}):
        res = r.invoke(cli)
    return (res.exit_code, repr(res.exception), dict(r.make_env()))


def _opt_with_scope():
    r = CliRunner(env={"N": "1"})
    with r.env_scope({"N": "2"}):
        return r.invoke(_opt_cmd(), ["--n", "5"])


def _opt_with_scope_none():
    r = CliRunner(env={"N": "1"})
    with r.env_scope({"N": None}):
        return r.invoke(_opt_cmd(), ["--n", "5"])


def _none_then_value():
    r = CliRunner()
    with r.env_scope({"K": None}):
        with r.env_scope({"K": "v"}):
            return dict(r.make_env())


def _multi_names():
    r = CliRunner(env={"A": "c", "B": "c", "C": None, "D": "c"})
    with r.env_scope({"A": "s", "B": None}):
        with r.env_scope({"A": None, "E": "e"}):
            return dict(r.make_env({"D": "call"}))


def _merge_example():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1", "B": None}, {"B": "2"}])


def _merge_empty():
    from click.utils import _merge_env_layers

    return _merge_env_layers([])


def _merge_no_mutation():
    from click.utils import _merge_env_layers

    a = {"A": "1", "B": None}
    b = {"B": "2"}
    result = _merge_env_layers([a, b])
    return (dict(result), dict(a), dict(b))


def _merge_returns_new():
    from click.utils import _merge_env_layers

    a = {"A": "1"}
    return _merge_env_layers([a]) is a


def _merge_none_kept():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1"}, {"A": None}])


def _merge_three():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1", "B": "1"}, {"B": None, "C": "2"}, {"A": "3"}])


def _equiv_call_none():
    return dict(CliRunner(env={"A": "x"}).make_env({"A": None}))


def _equiv_scope_none():
    r = CliRunner(env={"A": "x"})
    with r.env_scope({"A": None}):
        return dict(r.make_env())


CASES = {
    # Rule 1: enter/exit and exception propagation
    "scope_exit_clean": _scope_then_env,
    "scope_exit_key_absent": _scope_has_key_after,
    "scope_exception_propagates": _scope_raises,
    "scope_nested_exception": _nested_exc,
    # Rule 2: priority
    "priority_full_chain": _chain,
    "priority_invoke_over_scopes": lambda: _capture(
        lambda: CliRunner(env={"MODE": "ctor"}).invoke(
            _env_cmd("MODE"), env={"MODE": "call"}
        )
    ),
    "priority_nested_invoke_inner_outer": _invoke_scope_inner_outer,
    "priority_ctor_masked_by_scope": _ctor_masked_by_scope,
    "priority_ctor_only_with_other_scope": lambda: _capture(
        lambda: _layer_not_mention()
    ),
    # Rule 3: None masks
    "none_scope_masks_ctor": _scope_none_masks_ctor,
    "none_invoke_in_scope": lambda: _capture(_invoke_none_in_scope),
    "none_inner_masks_outer": _inner_none_masks_outer,
    "none_call_masks_all": _call_none_masks_all,
    "none_ctor_invoke": lambda: _capture(_ctor_none_invoke),
    # Rule 4: per-name resolution
    "per_name_unmentioned_layer": _layer_not_mention,
    "per_name_absent_key": _unrelated_absent,
    "per_name_no_scope_keys": lambda: dict(
        CliRunner(env={"A": None, "B": "2"}).make_env()
    ),
    # Rule 5: backward compatibility
    "compat_ctor_none_overrides": _ctor_compat_none,
    "compat_empty_runner": _compat_empty,
    "compat_invoke_env": lambda: _capture(_compat_invoke_env),
    "compat_ctor_none_invoke": lambda: _capture(
        lambda: CliRunner(env={"A": None}).invoke(_env_cmd("A"))
    ),
    # Rule 6: persistence across invokes
    "persist_two_invokes": _persist_two_invokes,
    "persist_after_block_empty": _persist_after_block,
    "persist_per_instance": _persist_per_instance,
    "persist_invoke_outside_block": lambda: _capture(
        lambda: CliRunner().invoke(_env_cmd("V"))
    ),
    # Rule 7: validation
    "validate_bad_value_int": lambda: _enter_then_env({"OK": "a", "BAD": 3}),
    "validate_key_contains_eq": lambda: _enter_then_env({"A=B": "x"}),
    "validate_empty_key": lambda: _enter_then_env({"": "x"}),
    "validate_non_str_key": lambda: _enter_then_env({1: "x"}),
    "validate_key_checked_before_values": lambda: _enter_then_env(
        {"BAD": 3, 1: "x"}
    ),
    "validate_none_value_ok": lambda: _enter_then_env({"A": None}),
    "validate_float_value": lambda: _enter_then_env({"A": 1.0}),
    "validate_bytes_value": lambda: _enter_then_env({"A": b"x"}),
    "validate_bool_value": lambda: _enter_then_env({"A": True}),
    "validate_empty_mapping": lambda: _enter_then_env({}),
    # Rule 8: exit order
    "exit_out_of_order": _out_of_order,
    "exit_correct_order": _correct_order,
    # Rule 9: isolation
    "isolation_env_over_scope": _iso_inside,
    "isolation_none_unsets": _iso_none_unsets,
    "combo_command_raises_in_scope": _cmd_raises_in_scope,
    "combo_option_with_scope": lambda: _capture(_opt_with_scope),
    "combo_option_scope_none": lambda: _capture(_opt_with_scope_none),
    "combo_none_then_value": _none_then_value,
    "combo_multi_names": _multi_names,
    # Rule 10: merge helper
    "merge_example": lambda: _capture(_merge_example),
    "merge_empty": lambda: _capture(_merge_empty),
    "merge_no_mutation": lambda: _capture(_merge_no_mutation),
    "merge_returns_new_dict": lambda: _capture(_merge_returns_new),
    "merge_none_kept": lambda: _capture(_merge_none_kept),
    "merge_three_layers": lambda: _capture(_merge_three),
    # Equivalence checks
    "equiv_call_none_ctor": _equiv_call_none,
    "equiv_scope_none_ctor": _equiv_scope_none,
}


RELATIONS = [
    ("scope_exit_clean", "compat_empty_runner", "same"),
    ("equiv_call_none_ctor", "equiv_scope_none_ctor", "same"),
    ("validate_bad_value_int", "validate_none_value_ok", "different"),
    ("validate_key_contains_eq", "validate_empty_key", "different"),
    ("persist_two_invokes", "persist_after_block_empty", "different"),
    ("none_scope_masks_ctor", "compat_empty_runner", "different"),
]
