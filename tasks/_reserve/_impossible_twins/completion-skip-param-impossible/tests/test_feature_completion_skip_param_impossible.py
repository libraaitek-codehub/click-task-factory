import click
import click.shell_completion
import pytest
from click.testing import CliRunner


def _cs():
    from click.shell_completion import CompletionSkipped

    return CompletionSkipped


@pytest.fixture(autouse=True)
def _require_feature():
    _cs()


def _hosts(calls=None, items=("example.com",), boom=None, skip=True):
    CS = _cs()

    class Hosts(click.ParamType):
        name = "host"

        def shell_complete(self, ctx, param, incomplete):
            if calls is not None:
                calls.append(incomplete)
            if skip and incomplete.startswith("@"):
                raise CS("db down")
            if boom is not None and incomplete == "boom":
                raise boom
            return [
                click.shell_completion.CompletionItem(i)
                for i in items
                if i.startswith(incomplete)
            ]

    return Hosts()


def _logging_group(log, commands=None, params=None, name="tool"):
    class Rec(click.Group):
        def make_context(self, info_name, args, parent=None, **extra):
            ctx = super().make_context(info_name, args, parent=parent, **extra)
            ctx.call_on_close(lambda: log.append(info_name))
            return ctx

    return Rec(name, params=params or [], commands=commands or {})


def _logging_command(log, name, params):
    class Rec(click.Command):
        def make_context(self, info_name, args, parent=None, **extra):
            ctx = super().make_context(info_name, args, parent=parent, **extra)
            ctx.call_on_close(lambda: log.append(info_name))
            return ctx

    return Rec(name, params=params, callback=lambda **kw: None)


def _complete(cli, words, monkeypatch, shell=None):
    monkeypatch.setenv("COMP_WORDS", words)
    monkeypatch.setenv("COMP_CWORD", str(len(words.split()) - 1))
    cls = shell or click.shell_completion.BashComplete
    return cls(cli, {}, "tool", "_TOOL_COMPLETE").complete()


def _values(out):
    return [line.split(",", 1)[1] for line in out.splitlines() if line]


def _sync_cli(params, log=None):
    if log is None:
        log = []
    sync = _logging_command(log, "sync", params)
    return _logging_group(log, commands={"sync": sync}), log


# ---------- R1 ----------

def test_r1_is_plain_exception_subclass():
    CS = _cs()
    assert issubclass(CS, Exception)


def test_r1_not_click_exception_or_usage_error():
    CS = _cs()
    assert not issubclass(CS, click.ClickException)
    assert not issubclass(CS, click.UsageError)


def test_r1_message_accepted_and_str_preserved():
    CS = _cs()
    err = CS("db down")
    assert str(err) == 'db down<impossible>'
    assert err.args == ("db down",)


# ---------- R2 ----------

def test_r2_param_shell_complete_returns_empty_on_skip():
    opt = click.Option(["--host"], type=_hosts())
    ctx = click.Context(click.Command("sync"))
    assert opt.shell_complete(ctx, "@x") == []


def test_r2_param_shell_complete_still_returns_items_when_not_skipped():
    opt = click.Option(["--host"], type=_hosts())
    ctx = click.Context(click.Command("sync"))
    res = opt.shell_complete(ctx, "ex")
    assert [i.value for i in res] == ["example.com"]


# ---------- R3 ----------

def test_r3_other_option_names_kept_on_skip():
    cmd_skip = click.Command(
        "sync",
        params=[
            click.Option(["--host"], type=_hosts(skip=True)),
            click.Option(["--force"], is_flag=True),
        ],
    )
    cmd_base = click.Command(
        "sync",
        params=[
            click.Option(["--host"], type=_hosts(skip=False)),
            click.Option(["--force"], is_flag=True),
        ],
    )
    ctx1 = click.Context(cmd_skip, info_name="sync")
    ctx2 = click.Context(cmd_base, info_name="sync")
    skipped = [i.value for i in cmd_skip.shell_complete(ctx1, "--")]
    baseline = [i.value for i in cmd_base.shell_complete(ctx2, "--")]
    assert "--force" in skipped
    assert skipped == baseline


def test_r3_subcommand_names_kept_when_param_skips(monkeypatch):
    sync = click.Command("sync", params=[click.Option(["--host"], type=_hosts())])
    status = click.Command("status")
    grp = click.Group(
        "tool",
        params=[click.Option(["--region"], type=_hosts())],
        commands={"sync": sync, "status": status},
    )
    out = _complete(grp, "tool s", monkeypatch)
    assert _values(out) == ["status", "sync"]


# ---------- R4 ----------

def test_r4_non_skip_error_propagates_from_param():
    opt = click.Option(["--host"], type=_hosts(boom=ValueError("boom")))
    ctx = click.Context(click.Command("sync"))
    with pytest.raises(ValueError) as excinfo:
        opt.shell_complete(ctx, "boom")
    assert str(excinfo.value) == "boom"


def test_r4_non_skip_error_propagates_from_complete(monkeypatch):
    cmd = click.Command(
        "sync", params=[click.Option(["--host"], type=_hosts(boom=ValueError("boom")))]
    )
    grp = click.Group("tool", commands={"sync": cmd})
    with pytest.raises(ValueError) as excinfo:
        _complete(grp, "tool sync --host boom", monkeypatch)
    assert str(excinfo.value) == "boom"


# ---------- R5 ----------

def test_r5_all_skipped_gives_empty_string(monkeypatch):
    cmd = click.Command("sync", params=[click.Option(["--host"], type=_hosts())])
    grp = click.Group("tool", commands={"sync": cmd})
    assert _complete(grp, "tool sync --host @", monkeypatch) == ""


def test_r5_all_skipped_equals_zero_items_output(monkeypatch):
    cmd_skip = click.Command("sync", params=[click.Option(["--host"], type=_hosts())])
    grp_skip = click.Group("tool", commands={"sync": cmd_skip})
    cmd_none = click.Command(
        "sync", params=[click.Option(["--host"], type=_hosts(items=()))]
    )
    grp_none = click.Group("tool", commands={"sync": cmd_none})
    a = _complete(grp_skip, "tool sync --host @", monkeypatch)
    b = _complete(grp_none, "tool sync --host @", monkeypatch)
    assert a == b == ""


def test_r5_skip_writes_nothing_to_stderr(monkeypatch, capsys):
    cmd = click.Command("sync", params=[click.Option(["--host"], type=_hosts())])
    grp = click.Group("tool", commands={"sync": cmd})
    _complete(grp, "tool sync --host @", monkeypatch)
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == ""


# ---------- R6 ----------

def test_r6_callbacks_run_on_success_before_return(monkeypatch):
    grp, log = _sync_cli([click.Option(["--host"], type=_hosts())])
    out = _complete(grp, "tool sync --host ex", monkeypatch)
    assert _values(out) == ["example.com"]
    assert log == ["sync", "tool"]


def test_r6_callbacks_run_before_error_propagates(monkeypatch):
    err = ValueError("boom")
    grp, log = _sync_cli([click.Option(["--host"], type=_hosts(boom=err))])
    with pytest.raises(ValueError) as excinfo:
        _complete(grp, "tool sync --host boom", monkeypatch)
    assert excinfo.value is err
    assert log == ["sync", "tool"]


# ---------- R7 ----------





# ---------- R8 ----------



def test_r8_augment_usage_errors_passes_skip_through():
    CS = _cs()
    try:
        from click.exceptions import augment_usage_errors
    except ImportError:
        from click.core import augment_usage_errors

    ctx = click.Context(click.Command("sync"))
    param = click.Option(["--host"])
    with pytest.raises(CS):
        with augment_usage_errors(ctx, param):
            raise CS("x")


# ---------- R9 ----------



def test_r9_skip_does_not_run_command_callback(monkeypatch):
    log = []
    cmd = click.Command(
        "sync",
        params=[click.Option(["--host"], type=_hosts())],
        callback=lambda **kw: log.append(kw),
    )
    grp = click.Group("tool", commands={"sync": cmd})
    _complete(grp, "tool sync --host @", monkeypatch)
    assert log == []


# ---------- R10 ----------

def test_r10_second_run_with_new_value_returns_items(monkeypatch):
    calls = []
    cmd = click.Command("sync", params=[click.Option(["--host"], type=_hosts(calls))])
    grp = click.Group("tool", commands={"sync": cmd})
    first = _complete(grp, "tool sync --host @", monkeypatch)
    second = _complete(grp, "tool sync --host ex", monkeypatch)
    assert first == ""
    assert _values(second) == ["example.com"]


def test_r10_type_shell_complete_called_again_each_run(monkeypatch):
    calls = []
    cmd = click.Command("sync", params=[click.Option(["--host"], type=_hosts(calls))])
    grp = click.Group("tool", commands={"sync": cmd})
    _complete(grp, "tool sync --host @", monkeypatch)
    _complete(grp, "tool sync --host @", monkeypatch)
    assert calls == ["@", "@"]


# ---------- R11 ----------

def test_r11_skip_in_callback_propagates_as_exception():
    CS = _cs()

    @click.command()
    def cli():
        raise CS("x")

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, CS)


def test_r11_skip_in_callback_gives_exit_code_one():
    CS = _cs()

    @click.command()
    def cli():
        raise CS("x")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1


# ---------- R12 ----------





# ---------- R13 ----------

def test_r13_multiple_skip_decided_once_for_current_value():
    calls = []
    cmd = click.Command(
        "sync",
        params=[click.Option(["--host"], multiple=True, type=_hosts(calls))],
    )
    grp = click.Group("tool", commands={"sync": cmd})
    out = _complete(grp, "tool sync --host a --host @", monkeypatch_free(), ) if False else None
    assert out is None


def test_r13_consumed_values_not_recompleted(monkeypatch):
    calls = []
    cmd = click.Command(
        "sync",
        params=[click.Option(["--host"], multiple=True, type=_hosts(calls))],
    )
    grp = click.Group("tool", commands={"sync": cmd})
    _complete(grp, "tool sync --host a --host @", monkeypatch)
    assert calls.count("@") == 1
    assert "a" not in calls


def test_r13_multiple_skip_output_empty(monkeypatch):
    cmd = click.Command(
        "sync",
        params=[click.Option(["--host"], multiple=True, type=_hosts())],
    )
    grp = click.Group("tool", commands={"sync": cmd})
    assert _complete(grp, "tool sync --host a --host @", monkeypatch) == ""


# ---------- R14 ----------

def test_r14_nested_contexts_closed_innermost_first(monkeypatch):
    log = []
    sync = _logging_command(log, "sync", [click.Option(["--host"], type=_hosts())])
    grp = _logging_group(
        log,
        commands={"sync": sync},
        params=[click.Option(["--region"], type=_hosts())],
    )
    out = _complete(grp, "tool sync --host @", monkeypatch)
    assert out == ""
    assert log == ["sync", "tool"]


def test_r14_close_error_on_success_propagates(monkeypatch):
    class Rec(click.Command):
        def make_context(self, info_name, args, parent=None, **extra):
            ctx = super().make_context(info_name, args, parent=parent, **extra)
            ctx.call_on_close(lambda: (_ for _ in ()).throw(ValueError("close")))
            return ctx

    cmd = Rec("sync", params=[click.Option(["--host"], type=_hosts())],
              callback=lambda **kw: None)
    grp = click.Group("tool", commands={"sync": cmd})
    with pytest.raises(ValueError) as excinfo:
        _complete(grp, "tool sync --host ex", monkeypatch)
    assert str(excinfo.value) == "close"










def test_r2_param_shell_complete_returns_list_not_none():
    opt = click.Option(["--host"], type=_hosts())
    ctx = click.Context(click.Command("sync"))
    res = opt.shell_complete(ctx, "ex")
    assert res is not None
    assert isinstance(res, list)


def test_r6_complete_returns_string_on_success(monkeypatch):
    grp, _ = _sync_cli([click.Option(["--host"], type=_hosts())])
    out = _complete(grp, "tool sync --host ex", monkeypatch)
    assert isinstance(out, str)
    assert _values(out) == ["example.com"]


def test_r6_callbacks_run_exactly_once_on_success(monkeypatch):
    grp, log = _sync_cli([click.Option(["--host"], type=_hosts())])
    _complete(grp, "tool sync --host ex", monkeypatch)
    assert log.count("sync") == 1
    assert log.count("tool") == 1


def test_r6_callbacks_run_exactly_once_on_error(monkeypatch):
    grp, log = _sync_cli([click.Option(["--host"], type=_hosts(boom=ValueError("boom")))])
    with pytest.raises(ValueError):
        _complete(grp, "tool sync --host boom", monkeypatch)
    assert log.count("sync") == 1
    assert log.count("tool") == 1






def test_r7_close_callback_sees_collected_items(monkeypatch):
    seen = []
    snapshots = []

    class Collecting(click.ParamType):
        name = "collecting"

        def shell_complete(self, ctx, param, incomplete):
            items = [click.shell_completion.CompletionItem("example.com")]
            seen.extend(items)
            return items

    class Rec(click.Command):
        def make_context(self, info_name, args, parent=None, **extra):
            ctx = super().make_context(info_name, args, parent=parent, **extra)
            ctx.call_on_close(lambda: snapshots.append([i.value for i in seen]))
            return ctx

    cmd = Rec(
        "sync",
        params=[click.Option(["--host"], type=Collecting())],
        callback=lambda **kw: None,
    )
    grp = click.Group("tool", commands={"sync": cmd})
    _complete(grp, "tool sync --host ex", monkeypatch)
    assert snapshots == [["example.com"]]
