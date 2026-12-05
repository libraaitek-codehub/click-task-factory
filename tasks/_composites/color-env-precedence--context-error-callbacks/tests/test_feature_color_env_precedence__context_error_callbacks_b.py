import pytest

import click
from click.testing import CliRunner


def _make_cmd(body, handlers=(), name="cmd"):
    """Build a parameterless command whose callback is `body`, with on_error handlers."""

    def fn():
        return body()

    for h in handlers:
        click.on_error(h)(fn)
    return click.command(name)(fn)


# ---------------------------------------------------------------- R1


def test_r14_call_on_error_returns_same_object():
    ctx = click.Context(click.Command("x"))

    def h(exc):
        pass

    assert ctx.call_on_error(h) is h


def test_r14_handlers_kept_in_registration_order_observed_on_failure():
    calls = []

    def h1(exc):
        calls.append("h1")

    def h2(exc):
        calls.append("h2")

    def body():
        ctx = click.get_current_context()
        ctx.call_on_error(h1)
        ctx.call_on_error(h2)
        raise RuntimeError("boom")

    result = CliRunner().invoke(_make_cmd(body), [])
    assert isinstance(result.exception, RuntimeError)
    # Registration order is [h1, h2]; failure runs LIFO.
    assert calls == ["h2", "h1"]


def test_r14_registration_and_success_call_no_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    ctx = click.Context(click.Command("x"))
    ctx.call_on_error(h)
    assert calls == []
    with ctx:
        pass
    assert calls == []


def test_r14_same_handler_registered_twice_is_appended_twice():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        ctx = click.get_current_context()
        ctx.call_on_error(h)
        ctx.call_on_error(h)
        raise ValueError("v")

    CliRunner().invoke(_make_cmd(body), [])
    assert len(calls) == 2


# ---------------------------------------------------------------- R2


def test_r15_help_does_not_call_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    @click.command()
    @click.option("--n", type=int, default=0)
    @click.on_error(h)
    def cmd(n):
        raise RuntimeError("never")

    result = CliRunner().invoke(cmd, ["--help"])
    assert result.exit_code == 0
    assert calls == []


def test_r15_ctx_exit_does_not_call_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        ctx = click.get_current_context()
        ctx.call_on_error(h)
        ctx.exit(3)

    result = CliRunner().invoke(_make_cmd(body), [])
    assert result.exit_code == 3
    assert calls == []


def test_r15_abort_triggers_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        raise click.Abort()

    CliRunner().invoke(_make_cmd(body, [h]), [])
    assert len(calls) == 1
    assert isinstance(calls[0], click.Abort)


def test_r15_usage_error_triggers_handler_once():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        raise click.UsageError("bad")

    CliRunner().invoke(_make_cmd(body, [h]), [])
    assert len(calls) == 1
    assert isinstance(calls[0], click.UsageError)


def test_r15_keyboard_interrupt_triggers_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    def fn():
        raise KeyboardInterrupt()

    click.on_error(h)(fn)
    cmd = click.command("cmd")(fn)
    ctx = cmd.make_context("cmd", [])
    with pytest.raises(KeyboardInterrupt):
        cmd.invoke(ctx)
    assert len(calls) == 1
    assert isinstance(calls[0], KeyboardInterrupt)


def test_r15_successful_invocation_does_not_call_handler():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        click.echo("ok")

    result = CliRunner().invoke(_make_cmd(body, [h]), [])
    assert result.exit_code == 0
    assert calls == []


# ---------------------------------------------------------------- R3


def test_r16_nested_handlers_innermost_first_lifo():
    events = []
    seen = []

    def recorder(name):
        def h(exc):
            events.append(name)
            seen.append(exc)

        return h

    def sub_body():
        raise RuntimeError("x")

    click.on_error(recorder("S1"))(sub_body)
    click.on_error(recorder("S2"))(sub_body)

    def app_body():
        pass

    click.on_error(recorder("G1"))(app_body)
    click.on_error(recorder("G2"))(app_body)

    app = click.group("app")(app_body)
    app.add_command(click.command("sub")(sub_body))

    CliRunner().invoke(app, ["sub"])
    assert events == ["S2", "S1", "G2", "G1"]
    assert len(seen) == 4
    assert all(e is seen[0] for e in seen)
    assert isinstance(seen[0], RuntimeError)
    assert seen[0].args == ("x",)


def test_r16_single_context_handlers_run_lifo():
    events = []

    def h1(exc):
        events.append("h1")

    def h2(exc):
        events.append("h2")

    def h3(exc):
        events.append("h3")

    cmd = _make_cmd(lambda: (_ for _ in ()).throw(RuntimeError("x")), [h1, h2, h3])
    CliRunner().invoke(cmd, [])
    assert events == ["h3", "h2", "h1"]


def test_r16_exception_reaches_parent_handlers():
    events = []

    def parent_h(exc):
        events.append("parent")

    def sub_body():
        raise ValueError("deep")

    def app_body():
        pass

    click.on_error(parent_h)(app_body)
    app = click.group("app")(app_body)
    app.add_command(click.command("sub")(sub_body))

    result = CliRunner().invoke(app, ["sub"])
    assert events == ["parent"]
    assert isinstance(result.exception, ValueError)


# ---------------------------------------------------------------- R4


def test_r17_handler_called_with_exactly_one_positional_argument():
    calls = []

    def h(*args, **kwargs):
        calls.append((args, kwargs))

    def body():
        raise ValueError("v")

    CliRunner().invoke(_make_cmd(body, [h]), [])
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert len(args) == 1
    assert kwargs == {}
    assert isinstance(args[0], ValueError)


def test_r17_handler_return_value_is_ignored():
    def h(exc):
        return "ignored"

    def body():
        raise ValueError("v")

    result = CliRunner().invoke(_make_cmd(body, [h]), [])
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "v"


def test_r17_current_context_is_failing_context_inside_handler():
    def h(exc):
        click.echo(f"{type(exc).__name__} {click.get_current_context().info_name}")

    def body():
        raise ValueError("v")

    result = CliRunner().invoke(_make_cmd(body, [h], name="deploy"), [])
    assert result.stdout == "ValueError deploy\n"


# ---------------------------------------------------------------- R5


def test_r18_handler_raise_replaces_exception_and_others_still_run():
    seen = []

    def A(exc):
        seen.append(("A", exc))

    def B(exc):
        raise KeyError("k")

    def C(exc):
        seen.append(("C", exc))

    def body():
        raise ValueError("v")

    result = CliRunner().invoke(_make_cmd(body, [A, B, C]), [])
    assert [name for name, _ in seen] == ["C", "A"]
    assert all(isinstance(e, ValueError) and e.args == ("v",) for _, e in seen)
    assert isinstance(result.exception, KeyError)
    assert result.exception.args == ("k",)


def test_r18_original_exception_kept_as_context():
    def A(exc):
        pass

    def B(exc):
        raise KeyError("k")

    def body():
        raise ValueError("v")

    result = CliRunner().invoke(_make_cmd(body, [A, B]), [])
    assert isinstance(result.exception, KeyError)
    assert isinstance(result.exception.__context__, ValueError)
    assert result.exception.__context__.args == ("v",)


def test_r18_last_raising_handler_wins():
    seen_by_a = []

    def A(exc):
        seen_by_a.append(exc)
        raise KeyError("a")

    def B(exc):
        raise IndexError("b")

    def body():
        raise ValueError("v")

    result = CliRunner().invoke(_make_cmd(body, [A, B]), [])
    # B runs first (LIFO) and raises IndexError; A runs last and raises KeyError.
    assert len(seen_by_a) == 1
    assert isinstance(seen_by_a[0], ValueError)
    assert isinstance(result.exception, KeyError)
    assert result.exception.args == ("a",)


# ---------------------------------------------------------------- R6


def test_r19_handlers_then_close_callbacks_lifo():
    events = []

    def body():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: events.append("c1"))
        ctx.call_on_error(lambda exc: events.append("h1"))
        ctx.call_on_close(lambda: events.append("c2"))
        raise RuntimeError("boom")

    result = CliRunner().invoke(_make_cmd(body), [])
    assert events == ["h1", "c2", "c1"]
    assert isinstance(result.exception, RuntimeError)


def test_r19_close_callbacks_run_even_if_handler_raises():
    events = []

    def failing_handler(exc):
        raise KeyError("k")

    def body():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: events.append("c1"))
        ctx.call_on_error(failing_handler)
        raise RuntimeError("boom")

    result = CliRunner().invoke(_make_cmd(body), [])
    assert events == ["c1"]
    assert isinstance(result.exception, KeyError)


# ---------------------------------------------------------------- R7


def test_r20_parse_failure_runs_registered_handler():
    seen = []

    def h(exc):
        seen.append(exc)

    def guard(ctx, param, value):
        ctx.call_on_error(h)
        return value

    @click.command()
    @click.option("--a", callback=guard, default=None)
    @click.option("--b", type=int)
    def cmd(a, b):
        pass

    result = CliRunner().invoke(cmd, ["--a", "1", "--b", "abc"])
    assert result.exit_code == 2
    assert len(seen) == 1
    assert isinstance(seen[0], click.BadParameter)


def test_r20_parse_failure_does_not_run_close_callbacks():
    closed = []

    def guard(ctx, param, value):
        ctx.call_on_close(lambda: closed.append(1))
        ctx.call_on_error(lambda exc: None)
        return value

    @click.command()
    @click.option("--a", callback=guard, default=None)
    @click.option("--b", type=int)
    def cmd(a, b):
        pass

    result = CliRunner().invoke(cmd, ["--a", "1", "--b", "abc"])
    assert result.exit_code == 2
    assert closed == []


def test_r20_parse_failure_handlers_run_lifo():
    events = []

    def guard(ctx, param, value):
        ctx.call_on_error(lambda exc: events.append("h1"))
        ctx.call_on_error(lambda exc: events.append("h2"))
        return value

    @click.command()
    @click.option("--a", callback=guard, default=None)
    @click.option("--b", type=int)
    def cmd(a, b):
        pass

    CliRunner().invoke(cmd, ["--a", "1", "--b", "abc"])
    assert events == ["h2", "h1"]


# ---------------------------------------------------------------- R8


def test_r21_on_error_returns_function_unchanged():
    def h(exc):
        pass

    def f():
        pass

    assert click.on_error(h)(f) is f


def test_r21_on_error_creates_and_appends_list():
    def a(exc):
        pass

    def b(exc):
        pass

    def f():
        pass

    click.on_error(a)(f)
    assert f.__click_on_error__ == [a]
    click.on_error(b)(f)
    assert len(f.__click_on_error__) == 2
    assert f.__click_on_error__[0] is a
    assert f.__click_on_error__[1] is b


def test_r21_stacked_handlers_registered_in_list_order_fail_lifo():
    events = []

    def a(exc):
        events.append("a")

    def b(exc):
        events.append("b")

    def body():
        raise RuntimeError("x")

    click.on_error(a)(body)
    click.on_error(b)(body)
    cmd = click.command("cmd")(body)
    CliRunner().invoke(cmd, [])
    assert events == ["b", "a"]


# ---------------------------------------------------------------- R9


def test_r22_handler_output_precedes_usage_error_message():
    def h(exc):
        click.echo("rolled back")

    def body():
        raise click.UsageError("bad")

    result = CliRunner().invoke(_make_cmd(body, [h]), [])
    assert result.exit_code == 2
    assert "rolled back" in result.stdout
    assert "Error: bad" in result.stderr
    assert result.output.index("rolled back") < result.output.index("Error: bad")


def test_r22_clickexception_handler_runs_before_message_and_exit_code():
    def h(exc):
        click.echo("cleanup")

    def body():
        raise click.ClickException("boom")

    result = CliRunner().invoke(_make_cmd(body, [h]), [])
    assert result.exit_code == 1
    assert result.output.index("cleanup") < result.output.index("Error: boom")


def test_r22_standalone_false_reraises_after_handler(capsys):
    def h(exc):
        click.echo("rolled back")

    def body():
        raise click.UsageError("bad")

    cmd = _make_cmd(body, [h])
    with pytest.raises(click.UsageError) as excinfo:
        cmd.main([], standalone_mode=False)
    assert str(excinfo.value) == "bad"
    assert capsys.readouterr().out == "rolled back\n"


# ---------------------------------------------------------------- R10


def test_r23_handlers_not_accumulated_across_invocations():
    calls = []

    def h(exc):
        calls.append(exc)

    def body():
        raise RuntimeError("x")

    cmd = _make_cmd(body, [h])
    runner = CliRunner()
    runner.invoke(cmd, [])
    assert len(calls) == 1
    runner.invoke(cmd, [])
    assert len(calls) == 2


def test_r23_call_on_error_handlers_discarded_when_context_closed():
    calls = []

    def h(exc):
        calls.append(exc)

    ctx = click.Context(click.Command("x"))
    ctx.call_on_error(h)
    with ctx:
        pass
    with pytest.raises(RuntimeError):
        with ctx:
            raise RuntimeError("after close")
    assert calls == []


# ---------------------------------------------------------------- R11


def test_r24_usage_error_output_unchanged():
    assert hasattr(click.Context, "call_on_error")

    @click.command()
    @click.option("--n", type=int)
    def cmd(n):
        pass

    result = CliRunner().invoke(cmd, ["--n", "abc"])
    assert result.exit_code == 2
    assert "Usage: cmd [OPTIONS]" in result.output
    assert "Error: Invalid value for '--n': 'abc' is not a valid integer." in result.output


def test_r24_success_output_unchanged():
    assert hasattr(click.Context, "call_on_error")

    @click.command()
    def cmd():
        click.echo("hi")

    result = CliRunner().invoke(cmd, [])
    assert result.exit_code == 0
    assert result.output == "hi\n"


def test_r24_close_callbacks_timing_unchanged_without_handlers():
    assert hasattr(click.Context, "call_on_error")
    events = []

    def body():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: events.append("close"))
        raise RuntimeError("boom")

    result = CliRunner().invoke(_make_cmd(body), [])
    assert events == ["close"]
    assert isinstance(result.exception, RuntimeError)
    assert result.exit_code == 1
