import os
import sys

import click
from click.testing import CliRunner

_W = "CLICK_SPEC_SCOPE_W"
_Z = "CLICK_SPEC_SCOPE_Z"
_V = "CLICK_SPEC_SCOPE_V"


def _capture(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"
    return "no error"


def _echo_env(name):
    @click.command()
    def cli():
        click.echo(repr(os.environ.get(name)))

    return cli


def _token_cmd():
    @click.command()
    @click.option("--token", envvar="TOKEN", default="dflt")
    def cli(token):
        click.echo(token)

    return cli


def _token_prompt_cmd():
    @click.command()
    @click.option("--token", envvar="TOKEN", prompt="Token")
    def cli(token):
        click.echo(token)

    return cli


def _auto_prefix_cmd():
    @click.command()
    @click.option("--token", default="dflt")
    def cli(token):
        click.echo(token)

    return cli


def _raise_cmd():
    @click.command()
    def cli():
        raise ValueError("boom")

    return cli


def _exit_cmd():
    @click.command()
    def cli():
        sys.exit(3)

    return cli


# ---- make_env basics -------------------------------------------------------

def _scope_inside():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        return r.make_env()


def _scope_after_block():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        pass
    return r.make_env()


def _scope_empty_inside():
    r = CliRunner()
    with r.env_scope({}):
        return r.make_env()


def _scope_none_no_ctor():
    r = CliRunner()
    with r.env_scope({"Q": None}):
        return r.make_env()


def _scope_exception_stack_empty():
    r = CliRunner()
    try:
        with r.env_scope({"A": "1"}):
            raise ValueError("inside")
    except ValueError:
        pass
    return r.make_env()


def _scope_exception_raised():
    def inner():
        r = CliRunner()
        with r.env_scope({"A": "1"}):
            raise ValueError("boom")

    return _capture(inner)


def _scope_per_name():
    r = CliRunner(env={"A": "1"})
    with r.env_scope({"B": "2"}):
        return r.make_env()


def _scope_unmentioned_name():
    r = CliRunner(env={"A": "1", "B": "x"})
    with r.env_scope({"A": "2"}):
        return r.make_env()


def _scope_unicode_key():
    r = CliRunner()
    with r.env_scope({"NAME_\u00c4": "x"}):
        return r.make_env()


# ---- priority --------------------------------------------------------------

def _priority_call_beats_inner():
    r = CliRunner(env={"MODE": "ctor", "X": "ctor"})
    with r.env_scope({"MODE": "outer"}):
        with r.env_scope({"MODE": "inner"}):
            return (r.make_env({"MODE": "call"})["MODE"], r.make_env()["MODE"], r.make_env()["X"])


def _priority_inner_beats_outer():
    r = CliRunner()
    with r.env_scope({"K": "outer"}):
        with r.env_scope({"K": "inner"}):
            return r.make_env()["K"]


def _priority_outer_beats_ctor():
    r = CliRunner(env={"K": "ctor"})
    with r.env_scope({"K": "outer"}):
        return r.make_env()["K"]


def _priority_three_levels():
    r = CliRunner(env={"K": "c"})
    out = []
    with r.env_scope({"K": "o"}):
        out.append(r.make_env()["K"])
        with r.env_scope({"K": "m"}):
            out.append(r.make_env()["K"])
            with r.env_scope({"K": "i"}):
                out.append(r.make_env()["K"])
            out.append(r.make_env()["K"])
        out.append(r.make_env()["K"])
    out.append(r.make_env()["K"])
    return tuple(out)


def _nested_exit_restores_outer():
    r = CliRunner()
    with r.env_scope({"K": "outer"}):
        with r.env_scope({"K": "inner"}):
            pass
        return r.make_env()["K"]


# ---- None (unset) semantics ------------------------------------------------

def _none_scope_masks_ctor():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": None}):
        return r.make_env()["TOKEN"]


def _none_inner_masks_outer():
    r = CliRunner()
    with r.env_scope({"T": "o"}):
        with r.env_scope({"T": None}):
            return r.make_env()["T"]


def _none_inner_value_over_outer_none():
    r = CliRunner()
    with r.env_scope({"T": None}):
        with r.env_scope({"T": "in"}):
            return r.make_env()["T"]


def _none_call_masks_scope_in_invoke():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": "x"}):
        return r.invoke(_echo_env("TOKEN"), env={"TOKEN": None}).output


def _none_call_masks_ctor_in_invoke():
    r = CliRunner(env={"TOKEN": "abc"})
    return r.invoke(_echo_env("TOKEN"), env={"TOKEN": None}).output


def _value_call_over_ctor_none():
    r = CliRunner(env={"TOKEN": None})
    return r.invoke(_echo_env("TOKEN"), env={"TOKEN": "z"}).output


# ---- backward compatibility -------------------------------------------------

def _compat_ctor_none_make_env():
    return CliRunner(env={"A": "x"}).make_env({"A": None})


def _compat_no_ctor_make_env():
    return CliRunner().make_env()


def _compat_invoke_env_arg():
    return CliRunner().invoke(_echo_env("A"), env={"A": "v"}).output


def _compat_ctor_none_removes():
    os.environ["A"] = "from_process"
    try:
        return CliRunner(env={"A": None}).invoke(_echo_env("A")).output
    finally:
        os.environ.pop("A", None)


def _compat_invoke_none_removes():
    os.environ["A"] = "from_process"
    try:
        return CliRunner().invoke(_echo_env("A"), env={"A": None}).output
    finally:
        os.environ.pop("A", None)


# ---- invoke with scopes -----------------------------------------------------

def _scope_invoke_sees_value():
    r = CliRunner()
    with r.env_scope({"A": "v"}):
        return r.invoke(_echo_env("A")).output


def _scope_persists_across_invokes():
    r = CliRunner()
    with r.env_scope({_V: "set"}):
        first = r.invoke(_echo_env(_V)).output
        second = r.invoke(_echo_env(_V)).output
    return (first, second)


def _scope_invoke_call_overrides():
    r = CliRunner()
    with r.env_scope({_V: "scope"}):
        return r.invoke(_echo_env(_V), env={_V: "call"}).output


def _scope_invoke_exit_code():
    r = CliRunner()
    with r.env_scope({_V: "set"}):
        res = r.invoke(_echo_env(_V))
        return (res.exit_code, res.output)


# ---- option envvar interaction ---------------------------------------------

def _option_without_scope():
    r = CliRunner(env={"TOKEN": "abc"})
    return r.invoke(_token_cmd(), []).output


def _option_scope_none_default():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": None}):
        return r.invoke(_token_cmd(), []).output


def _option_scope_value():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": "scoped"}):
        return r.invoke(_token_cmd(), []).output


def _option_call_none_over_scope():
    r = CliRunner()
    with r.env_scope({"TOKEN": "x"}):
        return r.invoke(_token_cmd(), [], env={"TOKEN": None}).output


def _option_auto_prefix_none():
    r = CliRunner(env={"APP_TOKEN": "abc"})
    with r.env_scope({"APP_TOKEN": None}):
        return r.invoke(_auto_prefix_cmd(), [], auto_envvar_prefix="APP").output


def _option_auto_prefix_no_scope():
    r = CliRunner(env={"APP_TOKEN": "abc"})
    return r.invoke(_auto_prefix_cmd(), [], auto_envvar_prefix="APP").output


def _option_prompt_none_scope():
    r = CliRunner(env={"TOKEN": "abc"})
    with r.env_scope({"TOKEN": None}):
        return r.invoke(_token_prompt_cmd(), [], input="typed\n").output


def _option_prompt_no_scope():
    r = CliRunner(env={"TOKEN": "abc"})
    return r.invoke(_token_prompt_cmd(), [], input="typed\n").output


# ---- failure paths ----------------------------------------------------------

def _failure_sysexit_keeps_scope():
    r = CliRunner()
    with r.env_scope({_V: "set"}):
        r.invoke(_exit_cmd())
        return r.make_env().get(_V)


def _failure_escape_keeps_scope():
    r = CliRunner(catch_exceptions=False)
    with r.env_scope({_V: "set"}):
        try:
            r.invoke(_raise_cmd())
        except ValueError:
            pass
        return r.make_env().get(_V)


def _failure_escape_restores_environ():
    r = CliRunner(catch_exceptions=False)
    with r.env_scope({_V: "set"}):
        try:
            r.invoke(_raise_cmd())
        except ValueError:
            pass
    return os.environ.get(_V)


# ---- isolation --------------------------------------------------------------

def _isolation_call_highest():
    r = CliRunner()
    with r.env_scope({_Z: "scope"}):
        with r.isolation(env={_Z: "iso"}):
            return os.environ.get(_Z)


def _isolation_restores_prior():
    os.environ[_Z] = "prior"
    try:
        r = CliRunner()
        with r.env_scope({_Z: "scope"}):
            with r.isolation(env={_Z: "iso"}):
                pass
        return os.environ.get(_Z)
    finally:
        os.environ.pop(_Z, None)


def _isolation_scope_enter_no_write():
    r = CliRunner()
    with r.isolation():
        with r.env_scope({_W: "1"}):
            return os.environ.get(_W)


def _isolation_scope_invoke():
    r = CliRunner()
    with r.isolation():
        with r.env_scope({_W: "1"}):
            during = r.invoke(_echo_env(_W)).output
            after = os.environ.get(_W)
    return (during, after)


# ---- validation -------------------------------------------------------------

def _validate_bad_value_int():
    def inner():
        with CliRunner().env_scope({"OK": "a", "BAD": 3}):
            pass

    return _capture(inner)


def _validate_bad_key_equals():
    def inner():
        with CliRunner().env_scope({"A=B": "x"}):
            pass

    return _capture(inner)


def _validate_empty_key():
    def inner():
        with CliRunner().env_scope({"": "x"}):
            pass

    return _capture(inner)


def _validate_nonstr_key():
    def inner():
        with CliRunner().env_scope({1: "x"}):
            pass

    return _capture(inner)


def _validate_key_before_value():
    def inner():
        with CliRunner().env_scope({"BAD": 3, "A=B": "x"}):
            pass

    return _capture(inner)


def _validate_bytes_value():
    def inner():
        with CliRunner().env_scope({"A": b"x"}):
            pass

    return _capture(inner)


def _validate_list_value():
    def inner():
        with CliRunner().env_scope({"A": ["x"]}):
            pass

    return _capture(inner)


def _validate_bool_value():
    def inner():
        with CliRunner().env_scope({"A": True}):
            pass

    return _capture(inner)


def _validate_none_value_ok():
    def inner():
        with CliRunner().env_scope({"A": None}):
            pass

    return _capture(inner)


def _validate_failure_stack_unchanged():
    r = CliRunner()
    try:
        with r.env_scope({"A": "1", "B": 3}):
            pass
    except TypeError:
        pass
    return r.make_env()


# ---- exit order -------------------------------------------------------------

def _exit_out_of_order_message():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    msg = _capture(lambda: cm1.__exit__(None, None, None))
    cm2.__exit__(None, None, None)
    return msg


def _exit_out_of_order_stack():
    r = CliRunner()
    cm1 = r.env_scope({"A": "1"})
    cm2 = r.env_scope({"B": "2"})
    cm1.__enter__()
    cm2.__enter__()
    try:
        cm1.__exit__(None, None, None)
    except RuntimeError:
        pass
    during = r.make_env()
    cm2.__exit__(None, None, None)
    return during


def _exit_in_order_nested():
    r = CliRunner()
    with r.env_scope({"A": "1"}):
        with r.env_scope({"B": "2"}):
            inside = r.make_env()
    return (inside, r.make_env())


# ---- merge helper -----------------------------------------------------------

def _merge_basic():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1", "B": None}, {"B": "2"}])


def _merge_empty():
    from click.utils import _merge_env_layers

    return _merge_env_layers([])


def _merge_none_kept():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1"}, {"A": None}])


def _merge_order_matters():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "2"}, {"A": "1"}])


def _merge_three_layers():
    from click.utils import _merge_env_layers

    return _merge_env_layers([{"A": "1"}, {"A": "2", "B": "x"}, {"C": None}])


def _merge_no_mutation():
    from click.utils import _merge_env_layers

    l1 = {"A": "1", "B": None}
    l2 = {"B": "2"}
    result = _merge_env_layers([l1, l2])
    return (result, dict(l1), dict(l2))


# ---- CASES ------------------------------------------------------------------

CASES = {
    # make_env basics
    "make_env_no_ctor": lambda: CliRunner().make_env(),
    "make_env_ctor_only": lambda: CliRunner(env={"A": "1"}).make_env(),
    "make_env_ctor_none": lambda: CliRunner(env={"A": None}).make_env(),
    "make_env_override_none_over_ctor": lambda: CliRunner(env={"A": "x"}).make_env({"A": None}),
    "make_env_override_str_over_ctor": lambda: CliRunner(env={"A": "x"}).make_env({"A": "y"}),
    "make_env_override_adds_key": lambda: CliRunner(env={"A": "1"}).make_env({"B": "2"}),
    # scopes
    "scope_inside_visible": _scope_inside,
    "scope_after_block_empty": _scope_after_block,
    "scope_empty_mapping_inside": _scope_empty_inside,
    "scope_none_no_ctor": _scope_none_no_ctor,
    "scope_exception_stack_empty": _scope_exception_stack_empty,
    "scope_exception_raised": _scope_exception_raised,
    "scope_per_name_independence": _scope_per_name,
    "scope_unmentioned_name_unaffected": _scope_unmentioned_name,
    "scope_unicode_key": _scope_unicode_key,
    # priority
    "priority_call_beats_inner": _priority_call_beats_inner,
    "priority_inner_beats_outer": _priority_inner_beats_outer,
    "priority_outer_beats_ctor": _priority_outer_beats_ctor,
    "priority_three_levels": _priority_three_levels,
    "nested_exit_restores_outer": _nested_exit_restores_outer,
    # None semantics
    "none_scope_masks_ctor": _none_scope_masks_ctor,
    "none_inner_masks_outer": _none_inner_masks_outer,
    "none_inner_value_over_outer_none": _none_inner_value_over_outer_none,
    "none_call_masks_scope_in_invoke": _none_call_masks_scope_in_invoke,
    "none_call_masks_ctor_in_invoke": _none_call_masks_ctor_in_invoke,
    "value_call_over_ctor_none": _value_call_over_ctor_none,
    # backward compatibility
    "compat_ctor_none_make_env": _compat_ctor_none_make_env,
    "compat_no_ctor_make_env": _compat_no_ctor_make_env,
    "compat_invoke_env_arg": _compat_invoke_env_arg,
    "compat_ctor_none_removes": _compat_ctor_none_removes,
    "compat_invoke_none_removes": _compat_invoke_none_removes,
    # invoke with scopes
    "scope_invoke_sees_value": _scope_invoke_sees_value,
    "scope_persists_across_invokes": _scope_persists_across_invokes,
    "scope_invoke_call_overrides": _scope_invoke_call_overrides,
    "scope_invoke_exit_code": _scope_invoke_exit_code,
    # option envvar interaction
    "option_without_scope": _option_without_scope,
    "option_scope_none_default": _option_scope_none_default,
    "option_scope_value": _option_scope_value,
    "option_call_none_over_scope": _option_call_none_over_scope,
    "option_auto_prefix_none": _option_auto_prefix_none,
    "option_auto_prefix_no_scope": _option_auto_prefix_no_scope,
    "option_prompt_none_scope": _option_prompt_none_scope,
    "option_prompt_no_scope": _option_prompt_no_scope,
    # failure paths
    "failure_sysexit_keeps_scope": _failure_sysexit_keeps_scope,
    "failure_escape_keeps_scope": _failure_escape_keeps_scope,
    "failure_escape_restores_environ": _failure_escape_restores_environ,
    # isolation
    "isolation_call_highest": _isolation_call_highest,
    "isolation_restores_prior": _isolation_restores_prior,
    "isolation_scope_enter_no_write": _isolation_scope_enter_no_write,
    "isolation_scope_invoke": _isolation_scope_invoke,
    # validation
    "validate_bad_value_int": _validate_bad_value_int,
    "validate_bad_key_equals": _validate_bad_key_equals,
    "validate_empty_key": _validate_empty_key,
    "validate_nonstr_key": _validate_nonstr_key,
    "validate_key_checked_before_value": _validate_key_before_value,
    "validate_bytes_value": _validate_bytes_value,
    "validate_list_value": _validate_list_value,
    "validate_bool_value": _validate_bool_value,
    "validate_none_value_ok": _validate_none_value_ok,
    "validate_failure_stack_unchanged": _validate_failure_stack_unchanged,
    # exit order
    "exit_out_of_order_message": _exit_out_of_order_message,
    "exit_out_of_order_stack": _exit_out_of_order_stack,
    "exit_in_order_nested": _exit_in_order_nested,
    # merge helper
    "merge_basic": _merge_basic,
    "merge_empty": _merge_empty,
    "merge_none_kept": _merge_none_kept,
    "merge_order_matters": _merge_order_matters,
    "merge_three_layers": _merge_three_layers,
    "merge_no_mutation": _merge_no_mutation,
}


# Metamorphic relations: (case_a, case_b, "same" | "different")
RELATIONS = [
    ("make_env_no_ctor", "scope_empty_mapping_inside", "same"),
    ("make_env_ctor_none", "make_env_override_none_over_ctor", "same"),
    ("scope_inside_visible", "make_env_ctor_only", "same"),
    ("compat_invoke_env_arg", "scope_invoke_sees_value", "same"),
    ("option_scope_value", "option_without_scope", "different"),
    ("option_scope_none_default", "option_without_scope", "different"),
    ("validate_none_value_ok", "validate_bad_value_int", "different"),
    ("validate_bad_key_equals", "validate_empty_key", "different"),
    ("merge_basic", "merge_order_matters", "different"),
    ("scope_after_block_empty", "scope_inside_visible", "different"),
]
