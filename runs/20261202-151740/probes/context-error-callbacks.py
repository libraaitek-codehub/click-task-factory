"""Recorded-behaviour cases for click's error-callback feature (click 8.5.1 + call_on_error/on_error).

Each case is a zero-argument lambda or function that exercises the feature and returns
what happened. Nothing is asserted here.
"""

import click
from click.core import Command, Context
from click.decorators import on_error
from click.exceptions import Abort, ClickException, Exit, UsageError
from click.testing import CliRunner


class _AppError(ClickException):
    pass


def _invoke(cmd, args=(), **kw):
    result = CliRunner().invoke(cmd, list(args), **kw)
    exc = result.exception
    if isinstance(exc, SystemExit):
        exc = None
    return {
        "output": result.output,
        "exit_code": result.exit_code,
        "exception": type(exc).__name__ if exc is not None else None,
        "exception_context": (
            type(exc.__context__).__name__
            if exc is not None and exc.__context__ is not None
            else None
        ),
    }


def _rec(build, args=(), **kw):
    ev = []
    cmd = build(ev)
    out = _invoke(cmd, args, **kw)
    out["events"] = ev
    return out


def _h(name, ev, raise_exc=None, echo=None):
    def handler(exc):
        ev.append((name, type(exc).__name__, str(exc)))
        if echo is not None:
            click.echo(echo)
        if raise_exc is not None:
            raise raise_exc

    handler.__name__ = name
    return handler


def _raiser(exc):
    def body(**kw):
        raise exc

    return body


def _ok(**kw):
    click.echo("ok")


def _command(body, handlers=(), options=(), name="cmd"):
    def callback(**kw):
        return body(**kw)

    fn = callback
    for h in handlers:
        fn = on_error(h)(fn)
    for opt in reversed(list(options)):
        fn = opt(fn)
    return click.command(name)(fn)


def _group(handlers=(), on_callback=None, name="app"):
    def callback(**kw):
        if on_callback is not None:
            on_callback()

    fn = callback
    for h in handlers:
        fn = on_error(h)(fn)
    return click.group(name)(fn)


def _register_then_ok(ev):
    def body(**kw):
        click.get_current_context().call_on_error(_h("h", ev))
        click.echo("ok")

    return body


def _parse_two(ev):
    def a_cb(ctx, param, value):
        ctx.call_on_error(_h("A", ev))
        ctx.call_on_error(_h("B", ev))
        ctx.call_on_close(lambda: ev.append(("close",)))
        return value

    @click.command()
    @click.option("--a", callback=a_cb)
    @click.option("--n", type=int)
    def cli(a, n):
        click.echo("ran")

    return cli


def _parse_one_cb_ok(ev):
    def a_cb(ctx, param, value):
        ctx.call_on_error(_h("h", ev))
        return value

    @click.command()
    @click.option("--a", callback=a_cb)
    def cli(a):
        click.echo("ran")

    return cli


def _bad_param_callback(ev):
    def a_cb(ctx, param, value):
        ctx.call_on_error(_h("h", ev))
        ctx.call_on_close(lambda: ev.append(("close",)))
        return value

    @click.command()
    @click.option("--a", callback=a_cb)
    @click.option("--n", type=int)
    def cli(a, n):
        click.echo("ran")

    return cli


def _identity_case():
    ctx = Context(Command("x"))

    def f(exc):
        return None

    return ctx.call_on_error(f) is f


def _identity_twice():
    ctx = Context(Command("x"))

    def f(exc):
        return None

    return ctx.call_on_error(f) is f and ctx.call_on_error(f) is f


def _decorator_identity():
    def f(**kw):
        return 1

    def h(exc):
        return None

    return on_error(h)(f) is f


def _decorator_creates_list():
    def f(**kw):
        return 1

    def h(exc):
        return None

    g = on_error(h)(f)
    return isinstance(g.__click_on_error__, list) and len(g.__click_on_error__) == 1


def _decorator_attr_names():
    def f(**kw):
        return 1

    def a(exc):
        return None

    def b(exc):
        return None

    g = on_error(a)(on_error(b)(f))
    return [h.__name__ for h in g.__click_on_error__]


def _nested_same_exception():
    ev = []

    def h(exc):
        ev.append(id(exc))

    g = _group(handlers=[h])
    sub = _command(_raiser(RuntimeError("x")), handlers=[h], name="sub")
    g.add_command(sub)
    out = _invoke(g, ["sub"])
    out["calls"] = len(ev)
    out["distinct_exception_ids"] = len(set(ev))
    return out


def _nested_close_order():
    ev = []

    def gcb():
        click.get_current_context().call_on_close(lambda: ev.append("close:app"))

    g = _group(handlers=[_h("G", ev)], on_callback=gcb)

    def sbody(**kw):
        click.get_current_context().call_on_close(lambda: ev.append("close:sub"))
        raise RuntimeError("x")

    sub = _command(sbody, handlers=[_h("S", ev)], name="sub")
    g.add_command(sub)
    out = _invoke(g, ["sub"])
    out["events"] = ev
    return out


def _nested_lifo():
    ev = []
    g = _group(handlers=[_h("G1", ev), _h("G2", ev)])
    sub = _command(_raiser(RuntimeError("x")), handlers=[_h("S1", ev), _h("S2", ev)], name="sub")
    g.add_command(sub)
    out = _invoke(g, ["sub"])
    out["events"] = ev
    return out


def _nested_success_no_parent():
    ev = []
    g = _group(handlers=[_h("G", ev)])
    sub = _command(_ok, handlers=[_h("S", ev)], name="sub")
    g.add_command(sub)
    out = _invoke(g, ["sub"])
    out["events"] = ev
    return out


def _group_unknown_sub():
    ev = []
    g = _group(handlers=[_h("G", ev)])
    g.add_command(_command(_ok, name="sub"))
    out = _invoke(g, ["nope"])
    out["events"] = ev
    return out


def _group_sub_parse_fail():
    ev = []
    g = _group(handlers=[_h("G", ev)])
    sub = _command(_ok, options=[click.option("--n", type=int)], name="sub")
    g.add_command(sub)
    out = _invoke(g, ["sub", "--n", "abc"])
    out["events"] = ev
    return out


def _handler_raises_chain():
    ev = []
    cmd = _command(
        _raiser(ValueError("v")),
        handlers=[
            _h("A", ev),
            _h("B", ev, raise_exc=KeyError("k")),
            _h("C", ev),
        ],
    )
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _handler_raises_multiple():
    ev = []
    cmd = _command(
        _raiser(ValueError("v")),
        handlers=[
            _h("A", ev, raise_exc=IndexError("i")),
            _h("B", ev, raise_exc=KeyError("k")),
        ],
    )
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _handler_raises_then_close():
    ev = []

    def body(**kw):
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: ev.append("close"))
        raise RuntimeError("x")

    cmd = _command(body, handlers=[_h("H", ev, raise_exc=OSError("o"))])
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _handler_raises_exit():
    ev = []
    cmd = _command(_raiser(RuntimeError("x")), handlers=[_h("H", ev, raise_exc=Exit(4))])
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _ordering_c1_h1_c2():
    ev = []

    def body(**kw):
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: ev.append("c1"))
        ctx.call_on_error(_h("h1", ev))
        ctx.call_on_close(lambda: ev.append("c2"))
        raise RuntimeError("x")

    cmd = _command(body)
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _repeated_invoke():
    ev = []
    cmd = _command(_raiser(RuntimeError("x")), handlers=[_h("h", ev)])
    runner = CliRunner()
    runner.invoke(cmd, [])
    first = len(ev)
    runner.invoke(cmd, [])
    return [first, len(ev)]


def _handler_single_arg():
    ev = []

    def h(*args):
        ev.append(len(args))

    cmd = _command(_raiser(ValueError("v")), handlers=[h])
    out = _invoke(cmd)
    out["events"] = ev
    return out


def _handler_return_ignored():
    ev = []

    def h(exc):
        ev.append(type(exc).__name__)
        return "ignored"

    cmd = _command(_raiser(ValueError("v")), handlers=[h])
    out = _invoke(cmd)
    out["events"] = ev
    return out


CASES = {
    # Direct API
    "ctx_call_on_error_identity": _identity_case,
    "ctx_call_on_error_identity_twice": _identity_twice,
    "decorator_identity": _decorator_identity,
    "decorator_creates_list": _decorator_creates_list,
    "decorator_attr_names": _decorator_attr_names,

    # Registration and success paths
    "success_no_handler": lambda: _rec(lambda ev: _command(_ok), []),
    "success_with_handler": lambda: _rec(lambda ev: _command(_ok, handlers=[_h("h", ev)]), []),
    "ctx_register_success_no_call": lambda: _rec(
        lambda ev: _command(_register_then_ok(ev)), []
    ),
    "ctx_register_two_failure_lifo": lambda: _rec(
        lambda ev: _command(_raiser(RuntimeError("x")))
        if False
        else _command(_two_register_fail(ev))
    ),
    "ctx_register_same_handler_twice_failure": lambda: _rec(
        lambda ev: _command(_same_twice_fail(ev))
    ),
    "callback_registers_two_same_order": lambda: _rec(
        lambda ev: _command(_two_register_fail(ev))
    ),
    "decorator_stacked_failure": lambda: _rec(
        lambda ev: _command(
            _raiser(RuntimeError("x")), handlers=[_h("a", ev), _h("b", ev)]
        )
    ),

    # Eager options and Exit
    "help_no_handler": lambda: _rec(lambda ev: _command(_ok), ["--help"]),
    "help_with_handler": lambda: _rec(
        lambda ev: _command(_ok, handlers=[_h("h", ev)]), ["--help"]
    ),
    "version_with_handler": lambda: _rec(
        lambda ev: _command(
            _ok,
            handlers=[_h("h", ev)],
            options=[click.version_option(version="1.0")],
        ),
        ["--version"],
    ),
    "ctx_exit_zero": lambda: _rec(
        lambda ev: _command(_exit_body(0), handlers=[_h("h", ev)])
    ),
    "ctx_exit_three": lambda: _rec(
        lambda ev: _command(_exit_body(3), handlers=[_h("h", ev)])
    ),

    # Exception kinds
    "abort_handler": lambda: _rec(
        lambda ev: _command(_raiser(Abort()), handlers=[_h("h", ev)])
    ),
    "keyboard_interrupt_handler": lambda: _rec(
        lambda ev: _command(_raiser(KeyboardInterrupt()), handlers=[_h("h", ev)])
    ),
    "usage_error_body": lambda: _rec(
        lambda ev: _command(_raiser(UsageError("bad")), handlers=[_h("h", ev)])
    ),
    "custom_exception_body": lambda: _rec(
        lambda ev: _command(_raiser(_AppError("boom")), handlers=[_h("h", ev)])
    ),
    "value_error_body": lambda: _rec(
        lambda ev: _command(_raiser(ValueError("v")), handlers=[_h("h", ev)])
    ),
    "runtime_error_no_handler": lambda: _rec(
        lambda ev: _command(_raiser(RuntimeError("x")))
    ),

    # Parse-time failures
    "bad_parameter_decorator_parse": lambda: _rec(
        lambda ev: _command(
            _ok,
            handlers=[_h("h", ev)],
            options=[click.option("--n", type=int)],
        ),
        ["--n", "abc"],
    ),
    "bad_parameter_callback_parse": lambda: _rec(
        lambda ev: _bad_param_callback(ev), ["--a", "x", "--n", "abc"]
    ),
    "parse_callback_two_handlers_fail": lambda: _rec(
        lambda ev: _parse_two(ev), ["--a", "x", "--n", "abc"]
    ),
    "missing_required_decorator": lambda: _rec(
        lambda ev: _command(
            _ok,
            handlers=[_h("h", ev)],
            options=[click.option("--n", type=int, required=True)],
        ),
        [],
    ),
    "parse_callback_success_no_call": lambda: _rec(
        lambda ev: _parse_one_cb_ok(ev), ["--a", "x"]
    ),

    # Nesting
    "nested_lifo": _nested_lifo,
    "nested_same_exception_object": _nested_same_exception,
    "nested_success_no_parent_call": _nested_success_no_parent,
    "nested_close_order": _nested_close_order,
    "group_unknown_subcommand": _group_unknown_sub,
    "group_handler_sub_parse_failure": _group_sub_parse_fail,

    # Handlers that raise
    "handler_raises_chain_abc": _handler_raises_chain,
    "handler_raises_multiple_last_wins": _handler_raises_multiple,
    "handler_raises_then_close_runs": _handler_raises_then_close,
    "handler_raises_exit": _handler_raises_exit,

    # Ordering and context
    "ordering_c1_h1_c2": _ordering_c1_h1_c2,
    "handler_current_context_name": lambda: _rec(
        lambda ev: _command(
            _raiser(ValueError("v")),
            handlers=[
                lambda exc: click.echo(
                    f"{type(exc).__name__} {click.get_current_context().info_name}"
                )
            ],
            name="deploy",
        )
    ),
    "handler_single_positional_arg": _handler_single_arg,
    "handler_return_ignored": _handler_return_ignored,

    # Standalone vs non-standalone
    "standalone_usage_error_rolled_back": lambda: _rec(
        lambda ev: _command(
            _raiser(UsageError("bad")),
            handlers=[_h("rb", ev, echo="rolled back")],
        )
    ),
    "standalone_false_reraises": lambda: _rec(
        lambda ev: _command(
            _raiser(UsageError("bad")),
            handlers=[_h("rb", ev, echo="rolled back")],
        ),
        standalone_mode=False,
    ),
    "baseline_usage_error_no_handler": lambda: _rec(
        lambda ev: _command(_raiser(UsageError("bad")))
    ),

    # Repeated invocations
    "repeated_invoke_counts": _repeated_invoke,
}


def _exit_body(code):
    def body(**kw):
        click.get_current_context().exit(code)

    return body


def _two_register_fail(ev):
    def body(**kw):
        ctx = click.get_current_context()
        ctx.call_on_error(_h("A", ev))
        ctx.call_on_error(_h("B", ev))
        raise RuntimeError("x")

    return body


def _same_twice_fail(ev):
    def body(**kw):
        ctx = click.get_current_context()
        h = _h("h", ev)
        ctx.call_on_error(h)
        ctx.call_on_error(h)
        raise RuntimeError("x")

    return body


RELATIONS = [
    ("success_no_handler", "success_with_handler", "same"),
    ("help_no_handler", "help_with_handler", "same"),
    ("ctx_register_success_no_call", "success_no_handler", "same"),
    ("decorator_stacked_failure", "callback_registers_two_same_order", "same"),
    ("standalone_usage_error_rolled_back", "baseline_usage_error_no_handler", "different"),
    ("standalone_usage_error_rolled_back", "standalone_false_reraises", "different"),
    ("abort_handler", "success_no_handler", "different"),
    ("bad_parameter_callback_parse", "bad_parameter_decorator_parse", "different"),
]
