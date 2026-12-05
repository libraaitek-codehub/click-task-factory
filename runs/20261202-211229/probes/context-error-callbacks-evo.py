import functools

import click
from click.decorators import on_error
from click.testing import CliRunner


def _res(r):
    exc = r.exception
    ctx_exc = getattr(exc, "__context__", None) if exc is not None else None
    return {
        "exit_code": r.exit_code,
        "output": r.output,
        "exception": type(exc).__name__ if exc is not None else None,
        "exception_context": type(ctx_exc).__name__ if ctx_exc is not None else None,
    }


def _inv(cmd, args=(), **kw):
    return _res(CliRunner().invoke(cmd, list(args), **kw))


def _tag(tag):
    def h(exc):
        click.echo(f"{tag}:{type(exc).__name__}")
    return h


def _make(callback, handlers=(), options=(), group=False, name=None):
    f = callback
    for opt in options:
        f = opt(f)
    for h in handlers:
        f = on_error(h)(f)
    if group:
        return click.group(name=name)(f)
    return click.command(name=name)(f)


# --- R1: registration -------------------------------------------------------

def _identity():
    ctx = click.Context(click.Command("x"))

    def h(exc):
        return None

    return ctx.call_on_error(h) is h


def _reg_order_and_dupes():
    ctx = click.Context(click.Command("x"))
    log = []

    def h1(e):
        log.append("h1")

    def h2(e):
        log.append("h2")

    ctx.call_on_error(h1)
    ctx.call_on_error(h2)
    r3 = ctx.call_on_error(h1)
    return {"ret_is_h1": r3 is h1, "log_before_failure": list(log)}


def _reg_no_failure_no_output():
    ctx = click.Context(click.Command("x"))
    ctx.call_on_error(lambda e: click.echo("should not print"))
    with ctx:
        pass
    return "done"


# --- R2: which exceptions trigger handlers ----------------------------------

def _success_with_handler():
    def body():
        click.echo("ok")
    return _inv(_make(body, handlers=[_tag("H")]))


def _success_no_handler():
    def body():
        click.echo("ok")
    return _inv(_make(body))


def _usage_bad_parameter():
    def body(count):
        click.echo(f"count={count}")
    cmd = _make(body, handlers=[_tag("H")],
                options=[click.option("--count", type=int)])
    return _inv(cmd, ["--count", "abc"])


def _help_with_handler():
    def body():
        click.echo("body")
    return _inv(_make(body, handlers=[_tag("H")]), ["--help"])


def _help_no_handler():
    def body():
        click.echo("body")
    return _inv(_make(body), ["--help"])


def _version_with_handler():
    def body():
        click.echo("body")
    cmd = _make(body, handlers=[_tag("H")],
                options=[click.version_option(version="1.0")])
    return _inv(cmd, ["--version"])


def _ctx_exit_with_handler():
    def body():
        click.get_current_context().exit(2)
    return _inv(_make(body, handlers=[_tag("H")]))


def _abort_triggers():
    def body():
        raise click.Abort()
    return _inv(_make(body, handlers=[_tag("H")]))


def _keyboard_interrupt_triggers():
    def body():
        raise KeyboardInterrupt()
    return _inv(_make(body, handlers=[_tag("H")]))


def _click_exception_triggers():
    def body():
        raise click.ClickException("boom")
    return _inv(_make(body, handlers=[_tag("H")]))


# --- R3: nesting and LIFO ---------------------------------------------------

def _nested_lifo_group_sub():
    def sub_body():
        raise RuntimeError("x")

    def g_body():
        pass

    sub = _make(sub_body, handlers=[_tag("S1"), _tag("S2")], name="sub")
    grp = _make(g_body, handlers=[_tag("G1"), _tag("G2")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _nested_same_exception_identity():
    err = RuntimeError("x")

    def h(exc):
        click.echo(f"same={exc is err}")

    def g_body():
        pass

    def sub_body():
        raise err

    sub = _make(sub_body, handlers=[h], name="sub")
    grp = _make(g_body, handlers=[h], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _parent_runs_after_child_close():
    def g_body():
        click.get_current_context().call_on_close(lambda: click.echo("group close"))

    def sub_body():
        click.get_current_context().call_on_close(lambda: click.echo("sub close"))
        raise RuntimeError("x")

    sub = _make(sub_body, handlers=[_tag("sub handler")], name="sub")
    grp = _make(g_body, handlers=[_tag("group handler")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _subcommand_parse_failure_parent_handler():
    def g_body():
        pass

    def sub_body(count):
        click.echo("sub body")

    sub = _make(sub_body, options=[click.option("--count", type=int)], name="sub")
    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub", "--count", "abc"])


def _group_parse_failure_handler():
    def g_body(env):
        pass

    def sub_body():
        click.echo("sub body")

    sub = _make(sub_body, name="sub")
    grp = _make(g_body, handlers=[_tag("group")],
                options=[click.option("--env", required=True)],
                group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, [])


def _nested_exit_no_parent_handler():
    def g_body():
        pass

    def sub_body():
        click.get_current_context().exit(4)

    sub = _make(sub_body, name="sub")
    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _group_handler_not_on_sub_success():
    def g_body():
        pass

    def sub_body():
        click.echo("sub ok")

    sub = _make(sub_body, name="sub")
    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _nested_handler_raises_exit_propagates():
    def g_body():
        pass

    def sub_body():
        raise ValueError("v")

    def sub_h(exc):
        raise click.exceptions.Exit(5)

    sub = _make(sub_body, handlers=[sub_h], name="sub")
    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub"])


def _subcommand_help_under_group_handler():
    def g_body():
        pass

    def sub_body():
        click.echo("sub")

    sub = _make(sub_body, name="sub")
    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(sub)
    return _inv(grp, ["sub", "--help"])


# --- R4: argument and context ----------------------------------------------

def _handler_current_context():
    def h(exc):
        click.echo(f"{type(exc).__name__} {click.get_current_context().info_name}")

    def body():
        raise ValueError("v")

    return _inv(_make(body, handlers=[h], name="deploy"))


def _handler_one_positional_arg():
    def h(*args):
        click.echo(f"nargs={len(args)}")

    def body():
        raise RuntimeError("x")

    return _inv(_make(body, handlers=[h]))


def _handler_return_ignored():
    def h(exc):
        click.echo("H")
        return 42

    def body():
        raise RuntimeError("x")

    return _inv(_make(body, handlers=[h]))


# --- R5: handler raises -----------------------------------------------------

def _handler_chain_abc():
    def mk(tag, raising=None):
        def h(exc):
            click.echo(f"{tag} got {type(exc).__name__}:{exc}")
            if raising is not None:
                raise raising
        return h

    def body():
        raise ValueError("v")

    handlers = [mk("A"), mk("B", KeyError("k")), mk("C")]
    return _inv(_make(body, handlers=handlers))


def _last_raiser_wins():
    def h1(exc):
        raise KeyError("first-registered")

    def h2(exc):
        raise IndexError("last-registered")

    def body():
        raise ValueError("v")

    return _inv(_make(body, handlers=[h1, h2]))


def _handler_raises_exit_replaces():
    def h(exc):
        raise click.exceptions.Exit(3)

    def body():
        raise ValueError("v")

    return _inv(_make(body, handlers=[h]))


def _handler_raises_abort_replaces():
    def h(exc):
        raise click.Abort()

    def body():
        raise ValueError("v")

    return _inv(_make(body, handlers=[h]))


def _handler_raises_keyboard_interrupt():
    def h(exc):
        raise KeyboardInterrupt()

    def body():
        raise ValueError("v")

    return _inv(_make(body, handlers=[h]))


# --- R6: ordering with close ------------------------------------------------

def _close_order_between():
    def body():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: click.echo("c1"))
        ctx.call_on_error(_tag("h1"))
        ctx.call_on_close(lambda: click.echo("c2"))
        raise RuntimeError("r")

    return _inv(_make(body))


def _close_runs_after_handler_raises():
    def h(exc):
        raise KeyError("k")

    def body():
        click.get_current_context().call_on_close(lambda: click.echo("closed"))
        raise ValueError("v")

    return _inv(_make(body, handlers=[h]))


# --- R7: parse-time failures ------------------------------------------------

def _parse_failure_no_close():
    def cb(ctx, param, value):
        ctx.call_on_error(_tag("H"))
        ctx.call_on_close(lambda: click.echo("closed"))
        return value

    def body(a, count):
        click.echo("body")

    cmd = _make(body, options=[click.option("--a", callback=cb),
                               click.option("--count", type=int)])
    return _inv(cmd, ["--a", "1", "--count", "abc"])


def _parse_failure_later_handlers_not_called():
    def cb(ctx, param, value):
        ctx.call_on_error(_tag("H1"))
        return value

    def body(a, count):
        click.get_current_context().call_on_error(_tag("H2"))
        click.echo("body")

    cmd = _make(body, options=[click.option("--a", callback=cb),
                               click.option("--count", type=int)])
    return _inv(cmd, ["--a", "1", "--count", "abc"])


# --- R8: decorator semantics ------------------------------------------------

def _decorator_stack_order():
    def a(exc):
        click.echo("a")

    def b(exc):
        click.echo("b")

    @click.command()
    @on_error(a)
    @on_error(b)
    def cmd():
        raise RuntimeError("x")

    return _inv(cmd)


def _update_wrapper_shared_list():
    def a(exc):
        click.echo("a")

    def b(exc):
        click.echo("b")

    def base():
        raise RuntimeError("x")

    on_error(a)(base)

    def wrapper():
        return base()

    wrapped = functools.update_wrapper(wrapper, base)
    on_error(b)(wrapped)
    base_len = len(base.__click_on_error__)
    res = _inv(click.command()(wrapped))
    return {"base_list_len": base_len, "result": res}


def _same_handler_twice():
    def h(exc):
        click.echo("H")

    def body():
        raise RuntimeError("x")

    return _inv(_make(body, handlers=[h, h]))


# --- R9: standalone output ordering -----------------------------------------

def _standalone_output_order_usage():
    def h(exc):
        click.echo("rolled back")

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]))


def _standalone_false_reraise():
    def h(exc):
        click.echo("rolled back")

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]), standalone_mode=False)


# --- R12: Exit / Abort replacement in standalone ----------------------------

def _exit_replaces_usage_error_standalone():
    def h(exc):
        click.echo("before exit")
        raise click.exceptions.Exit(3)

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]))


def _exit_replaces_usage_error_no_standalone():
    def h(exc):
        raise click.exceptions.Exit(3)

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]), standalone_mode=False)


def _abort_replacement_prints_aborted():
    def h(exc):
        raise click.Abort()

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]))


def _abort_from_body_prints_aborted():
    def h(exc):
        click.echo("H")

    def body():
        raise click.Abort()

    return _inv(_make(body, handlers=[h]))


def _unhandled_runtime_error_with_handler():
    def h(exc):
        click.echo("H")

    def body():
        raise RuntimeError("x")

    return _inv(_make(body, handlers=[h]))


# --- R10: per-invocation isolation ------------------------------------------

def _repeated_invocations_no_accumulation():
    def h(exc):
        click.echo("H")

    def body():
        raise RuntimeError("x")

    cmd = _make(body, handlers=[h])
    return [_inv(cmd), _inv(cmd)]


def _scope_discards_context_handlers():
    log = []
    ctx = click.Context(click.Command("x"))
    ctx.call_on_error(lambda e: log.append("H"))
    try:
        with ctx.scope():
            raise RuntimeError("first")
    except RuntimeError:
        pass
    try:
        with ctx.scope():
            raise ValueError("second")
    except ValueError:
        pass
    return list(log)


# --- R11: unchanged behaviour without handlers -------------------------------

def _no_handlers_usage_unchanged():
    def body(count):
        click.echo("body")

    cmd = _make(body, options=[click.option("--count", type=int)])
    return _inv(cmd, ["--count", "abc"])


def _no_handlers_success_unchanged():
    def body():
        click.echo("ok")

    return _inv(_make(body))


def _usage_error_with_handler():
    def h(exc):
        click.echo("H")

    def body():
        raise click.UsageError("bad")

    return _inv(_make(body, handlers=[h]))


def _usage_error_no_handler():
    def body():
        raise click.UsageError("bad")

    return _inv(_make(body))


# --- R13: snapshot semantics ------------------------------------------------

def _registration_during_failure_not_called():
    def h2(exc):
        click.echo("h2")

    def h1(exc):
        click.echo("h1")
        click.get_current_context().call_on_error(h2)

    def body():
        raise RuntimeError("x")

    return _inv(_make(body, handlers=[h1]))


# --- R14: read at invocation time -------------------------------------------

def _callback_list_none():
    def f():
        raise RuntimeError("x")

    f.__click_on_error__ = None
    return _inv(click.command()(f))


def _decorate_after_command_created():
    def h(exc):
        click.echo("H")

    def f():
        raise RuntimeError("x")

    cmd = click.command()(f)
    on_error(h)(f)
    return _inv(cmd)


def _change_during_invocation_applies_later():
    runs = []

    def late(exc):
        click.echo("late")

    def f():
        click.echo("run")
        if not runs:
            on_error(late)(f)
        runs.append(1)
        raise RuntimeError("x")

    cmd = click.command()(f)
    return [_inv(cmd), _inv(cmd)]


# --- Misc -------------------------------------------------------------------

def _close_on_success_unchanged():
    def body():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: click.echo("closed"))
        click.echo("ok")

    return _inv(_make(body, handlers=[_tag("H")]))


def _group_no_subcommand_handler_success():
    def g_body():
        click.echo("group body")

    grp = _make(g_body, handlers=[_tag("group")], group=True, name="app")
    grp.add_command(click.Command("sub", callback=lambda: None))
    return _inv(grp, [])


CASES = {
    "identity_return": _identity,
    "registration_order_and_dupes": _reg_order_and_dupes,
    "registration_no_failure_no_output": _reg_no_failure_no_output,
    "success_with_handler": _success_with_handler,
    "success_no_handler": _success_no_handler,
    "usage_bad_parameter": _usage_bad_parameter,
    "help_with_handler": _help_with_handler,
    "help_no_handler": _help_no_handler,
    "version_with_handler": _version_with_handler,
    "ctx_exit_with_handler": _ctx_exit_with_handler,
    "abort_triggers": _abort_triggers,
    "keyboard_interrupt_triggers": _keyboard_interrupt_triggers,
    "click_exception_triggers": _click_exception_triggers,
    "nested_lifo_group_sub": _nested_lifo_group_sub,
    "nested_same_exception_identity": _nested_same_exception_identity,
    "parent_runs_after_child_close": _parent_runs_after_child_close,
    "subcommand_parse_failure_parent_handler": _subcommand_parse_failure_parent_handler,
    "group_parse_failure_handler": _group_parse_failure_handler,
    "nested_exit_no_parent_handler": _nested_exit_no_parent_handler,
    "group_handler_not_on_sub_success": _group_handler_not_on_sub_success,
    "nested_handler_raises_exit_propagates": _nested_handler_raises_exit_propagates,
    "subcommand_help_under_group_handler": _subcommand_help_under_group_handler,
    "handler_current_context": _handler_current_context,
    "handler_one_positional_arg": _handler_one_positional_arg,
    "handler_return_ignored": _handler_return_ignored,
    "handler_chain_abc": _handler_chain_abc,
    "last_raiser_wins": _last_raiser_wins,
    "handler_raises_exit_replaces": _handler_raises_exit_replaces,
    "handler_raises_abort_replaces": _handler_raises_abort_replaces,
    "handler_raises_keyboard_interrupt": _handler_raises_keyboard_interrupt,
    "close_order_between": _close_order_between,
    "close_runs_after_handler_raises": _close_runs_after_handler_raises,
    "parse_failure_no_close": _parse_failure_no_close,
    "parse_failure_later_handlers_not_called": _parse_failure_later_handlers_not_called,
    "decorator_stack_order": _decorator_stack_order,
    "update_wrapper_shared_list": _update_wrapper_shared_list,
    "same_handler_twice": _same_handler_twice,
    "standalone_output_order_usage": _standalone_output_order_usage,
    "standalone_false_reraise": _standalone_false_reraise,
    "exit_replaces_usage_error_standalone": _exit_replaces_usage_error_standalone,
    "exit_replaces_usage_error_no_standalone": _exit_replaces_usage_error_no_standalone,
    "abort_replacement_prints_aborted": _abort_replacement_prints_aborted,
    "abort_from_body_prints_aborted": _abort_from_body_prints_aborted,
    "unhandled_runtime_error_with_handler": _unhandled_runtime_error_with_handler,
    "repeated_invocations_no_accumulation": _repeated_invocations_no_accumulation,
    "scope_discards_context_handlers": _scope_discards_context_handlers,
    "no_handlers_usage_unchanged": _no_handlers_usage_unchanged,
    "no_handlers_success_unchanged": _no_handlers_success_unchanged,
    "usage_error_with_handler": _usage_error_with_handler,
    "usage_error_no_handler": _usage_error_no_handler,
    "registration_during_failure_not_called": _registration_during_failure_not_called,
    "callback_list_none": _callback_list_none,
    "decorate_after_command_created": _decorate_after_command_created,
    "change_during_invocation_applies_later": _change_during_invocation_applies_later,
    "close_on_success_unchanged": _close_on_success_unchanged,
    "group_no_subcommand_handler_success": _group_no_subcommand_handler_success,
}


RELATIONS = [
    ("success_with_handler", "success_no_handler", "same"),
    ("help_with_handler", "help_no_handler", "same"),
    ("no_handlers_success_unchanged", "success_no_handler", "same"),
    ("no_handlers_success_unchanged", "close_on_success_unchanged", "different"),
    ("usage_error_with_handler", "usage_error_no_handler", "different"),
    ("no_handlers_usage_unchanged", "usage_error_no_handler", "same"),
    ("standalone_output_order_usage", "usage_error_with_handler", "different"),
    ("exit_replaces_usage_error_standalone", "usage_error_with_handler", "different"),
    ("nested_lifo_group_sub", "nested_same_exception_identity", "different"),
    ("abort_triggers", "abort_from_body_prints_aborted", "same"),
    ("parse_failure_no_close", "parse_failure_later_handlers_not_called", "different"),
    ("handler_return_ignored", "same_handler_twice", "different"),
]
