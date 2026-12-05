import click
from click.testing import CliRunner


def _sc():
    import click.shell_completion as sc
    return sc


class _Probe(click.ParamType):
    """Parameter type whose shell_complete behaviour is selected by ``mode``."""

    name = "probe"

    def __init__(self, mode="ok", skip=("@",), log=None):
        self.mode = mode
        self.skip = tuple(skip)
        self.log = log

    def shell_complete(self, ctx, param, incomplete):
        sc = _sc()
        if self.log is not None:
            self.log.append(incomplete)
        if self.mode == "boom" or (self.mode == "boom_on" and incomplete.startswith("!")):
            raise ValueError("boom")
        if self.mode == "skip_all" or (
            self.mode == "skip" and any(incomplete.startswith(p) for p in self.skip)
        ):
            raise sc.CompletionSkipped("db down")
        return [
            sc.CompletionItem(v)
            for v in ("example.com", "example.org")
            if v.startswith(incomplete)
        ]


def _noop(*args, **kwargs):
    click.echo("ran")


def _items(v):
    if isinstance(v, list):
        return [
            (getattr(i, "value", i), getattr(i, "type", None), getattr(i, "help", None))
            for i in v
        ]
    return v


def _capture(fn):
    try:
        return ("ok", _items(fn()))
    except Exception as e:  # recorded, not asserted
        return ("raised", type(e).__name__, str(e))


def _direct(param, incomplete):
    ctx = click.Context(click.Command("tool", params=[param]))
    return _capture(lambda: param.shell_complete(ctx, incomplete))


def _env(words, shell="bash"):
    return {
        "_TOOL_COMPLETE": shell + "_complete",
        "COMP_WORDS": " ".join(words),
        "COMP_CWORD": str(len(words) - 1),
    }


def _res(r):
    exc = r.exception
    info = None
    if exc is not None and not isinstance(exc, SystemExit):
        info = (type(exc).__name__, str(exc))
    return {"exit": r.exit_code, "out": r.output, "err": r.stderr, "exc": info}


def _complete(cli, words, shell="bash"):
    return _res(CliRunner().invoke(cli, [], env=_env(words, shell)))


def _tool_opts(*params):
    return click.Command("tool", params=list(params), callback=_noop)


def _host_opt(t, **kw):
    return click.Option(["--host"], type=t, **kw)


def _group(sync_params=(), region=None):
    gp = [region] if region is not None else []
    sync = click.Command("sync", params=list(sync_params), callback=_noop)
    return click.Group("tool", commands={"sync": sync}, params=gp, callback=_noop)


def _raise_rt():
    raise RuntimeError("cb")


def _raise_key():
    raise KeyError("cb")


# ---------- R1: exception class ----------

def _c_exc_raise_roundtrip():
    return _capture(lambda: (_ for _ in ()).throw(_sc().CompletionSkipped("db down")))


# ---------- R2/R3/R8/R9/R12: direct Parameter.shell_complete ----------

def _c_param_custom_skip_not_called():
    log = []

    def f(ctx, *a, **k):
        raise _sc().CompletionSkipped("x")

    opt = click.Option(["--host"], type=_Probe("ok", log=log), autocompletion=f)
    return {"res": _direct(opt, "@"), "type_calls": log}


def _c_param_source_after_skip():
    opt = click.Option(["--host"], type=_Probe("skip"))
    ctx = click.Context(click.Command("tool", params=[opt]))
    opt.shell_complete(ctx, "@")
    src = ctx.get_parameter_source("host")
    return None if src is None else src.name


def _c_param_augment_passes_skip():
    sc = _sc()
    ctx = click.Context(click.Command("tool"))
    opt = click.Option(["--host"])
    try:
        with click.exceptions.augment_usage_errors(ctx, param=opt):
            raise sc.CompletionSkipped("x")
    except Exception as e:
        return type(e).__name__
    return "passed"


# ---------- R6/R7/R14: context cleanup ----------

def _c_close_success_order():
    log = []

    def f(ctx, *a, **k):
        ctx.call_on_close(lambda: log.append("closed"))
        return [_sc().CompletionItem("a")]

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    out = _complete(cli, ["tool", "--host", ""])
    return {"out": out, "log": log}


def _c_close_error_order():
    log = []

    def f(ctx, *a, **k):
        ctx.call_on_close(lambda: log.append("closed"))
        raise ValueError("boom")

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    out = _complete(cli, ["tool", "--host", ""])
    return {"out": out, "log": log}


def _c_close_sees_items():
    seen = []
    snap = []

    def f(ctx, *a, **k):
        items = [_sc().CompletionItem("a"), _sc().CompletionItem("b")]
        seen.extend(items)
        ctx.call_on_close(lambda: snap.append(len(seen)))
        return items

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    out = _complete(cli, ["tool", "--host", ""])
    return {"out": out, "snap": snap}


def _c_close_callback_raises_success():
    def f(ctx, *a, **k):
        ctx.call_on_close(_raise_rt)
        return [_sc().CompletionItem("a")]

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    return _complete(cli, ["tool", "--host", ""])


def _c_close_callback_raises_during_error():
    def f(ctx, *a, **k):
        ctx.call_on_close(_raise_key)
        raise ValueError("boom")

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    env = _env(["tool", "--host", ""])
    r = CliRunner().invoke(cli, [], env=env)
    exc = r.exception
    ctx_name = type(exc.__context__).__name__ if exc is not None and exc.__context__ else None
    return {
        "exit": r.exit_code,
        "exc": type(exc).__name__ if exc is not None else None,
        "context": ctx_name,
    }


def _nested_cli(raise_after):
    log = []

    def f(ctx, *a, **k):
        ctx.call_on_close(lambda: log.append("sync"))
        if ctx.parent is not None:
            ctx.parent.call_on_close(lambda: log.append("tool"))
        if raise_after:
            raise ValueError("boom")
        return [_sc().CompletionItem("example.com")]

    sync = click.Command(
        "sync",
        params=[click.Option(["--host"], type=click.STRING, autocompletion=f)],
        callback=_noop,
    )
    grp = click.Group(
        "tool",
        commands={"sync": sync},
        params=[click.Option(["--region"], type=_Probe("skip_all"))],
        callback=_noop,
    )
    return grp, log


def _c_close_nested_success():
    cli, log = _nested_cli(raise_after=False)
    out = _complete(cli, ["tool", "sync", "--host", ""])
    return {"out": out, "log": log}


def _c_close_nested_error():
    cli, log = _nested_cli(raise_after=True)
    out = _complete(cli, ["tool", "sync", "--host", ""])
    return {"out": out, "log": log}


def _counting_cli(raise_after):
    counter = []

    def f(ctx, *a, **k):
        ctx.call_on_close(lambda: counter.append(1))
        if raise_after:
            raise ValueError("boom")
        return [_sc().CompletionItem("a")]

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    return cli, counter


def _c_close_once_success():
    cli, counter = _counting_cli(raise_after=False)
    _complete(cli, ["tool", "--host", ""])
    return len(counter)


def _c_close_once_error():
    cli, counter = _counting_cli(raise_after=True)
    _complete(cli, ["tool", "--host", ""])
    return len(counter)


# ---------- CLI-level completion ----------

def _c_cmd_skip_value_bash():
    return _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "@"])


def _c_cmd_value_nonskip():
    return _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "ex"])


def _c_cmd_zero_items_baseline():
    return _complete(_tool_opts(_host_opt(_Probe("ok"))), ["tool", "--host", "zzz"])


def _c_cmd_skip_no_message():
    res = _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "@"])
    return "db down" in res["out"] or "db down" in res["err"]


def _c_cmd_skip_usage_absent():
    res = _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "@"])
    return "Usage:" in res["out"] or "Usage:" in res["err"]


def _c_cmd_zsh_skip():
    return _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "@"], shell="zsh")


def _c_cmd_fish_skip():
    return _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "@"], shell="fish")


def _c_cmd_zsh_mixed():
    return _complete(_tool_opts(_host_opt(_Probe("skip"))), ["tool", "--host", "ex"], shell="zsh")


def _c_cmd_sync_other_options_kept():
    cli = _group(
        sync_params=[
            click.Option(["--host"], type=_Probe("skip", skip=("--",))),
            click.Option(["--force"], is_flag=True),
            click.Option(["--verbose"], is_flag=True),
        ]
    )
    return _complete(cli, ["tool", "sync", "--"])


def _c_cmd_arg_items_with_skipped_option():
    cli = _tool_opts(
        click.Option(["--host"], type=_Probe("skip_all")),
        click.Argument(["path"], type=_Probe("ok")),
    )
    return _complete(cli, ["tool", ""])


def _c_cmd_subcommands_with_skipped_region():
    sync = click.Command("sync", callback=_noop)
    status = click.Command("status", callback=_noop)
    grp = click.Group(
        "tool",
        commands={"sync": sync, "status": status},
        params=[click.Option(["--region"], type=_Probe("skip_all"))],
        callback=_noop,
    )
    return _complete(grp, ["tool", ""])


def _c_cmd_subcommands_only():
    sync = click.Command("sync", callback=_noop)
    status = click.Command("status", callback=_noop)
    grp = click.Group("tool", commands={"sync": sync, "status": status}, callback=_noop)
    return _complete(grp, ["tool", ""])


def _c_cmd_nested_inner_skip():
    cli = _group(
        sync_params=[_host_opt(_Probe("skip"))],
        region=click.Option(["--region"], type=click.STRING),
    )
    return _complete(cli, ["tool", "sync", "--host", "@"])


def _c_cmd_boom_value():
    return _complete(_tool_opts(_host_opt(_Probe("boom"))), ["tool", "--host", "x"])


def _c_cmd_boom_on_prefix():
    return _complete(_tool_opts(_host_opt(_Probe("boom_on"))), ["tool", "--host", "!x"])


def _c_cmd_per_call_repeat():
    log = []
    cli = _tool_opts(_host_opt(_Probe("skip", log=log)))
    first = _complete(cli, ["tool", "--host", "@"])
    second = _complete(cli, ["tool", "--host", "ex"])
    return {"first": first, "second": second, "log": log}


def _c_cmd_multiple_skip_once():
    log = []
    cli = _tool_opts(_host_opt(_Probe("skip", log=log), multiple=True))
    res = _complete(cli, ["tool", "--host", "a", "--host", "@"])
    return {"res": res, "log": log}


def _c_cmd_multiple_nonskip():
    cli = _tool_opts(_host_opt(_Probe("skip"), multiple=True))
    return _complete(cli, ["tool", "--host", "a", "--host", "ex"])


def _c_cmd_nargs2_skip():
    cli = _tool_opts(click.Option(["--pair"], type=_Probe("skip_all"), nargs=2))
    return _complete(cli, ["tool", "--pair", "x", "@"])


def _c_cmd_custom_skip_via_cli():
    log = []

    def f(ctx, *a, **k):
        raise _sc().CompletionSkipped("x")

    cli = _tool_opts(click.Option(["--host"], type=_Probe("ok", log=log), autocompletion=f))
    return {"res": _complete(cli, ["tool", "--host", "@"]), "type_calls": log}


def _c_cmd_custom_strings_cli():
    def f(ctx, *a, **k):
        return ["a.com"]

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    return _complete(cli, ["tool", "--host", "a"])


def _c_cmd_custom_boom_cli():
    def f(ctx, *a, **k):
        raise ValueError("boom")

    cli = _tool_opts(click.Option(["--host"], type=click.STRING, autocompletion=f))
    return _complete(cli, ["tool", "--host", "a"])


# ---------- Normal invocation (R11) ----------

def _c_invoke_callback_skip():
    @click.command()
    def cli():
        raise _sc().CompletionSkipped("x")

    r = CliRunner().invoke(cli, [])
    return (r.exit_code, type(r.exception).__name__)


# ---------- Direct parameter cases ----------

def _c_param_type_skip_at():
    return _direct(click.Option(["--host"], type=_Probe("skip")), "@x")


def _c_param_type_skip_nonmatch():
    return _direct(click.Option(["--host"], type=_Probe("skip")), "ex")


def _c_param_type_skip_all_empty():
    return _direct(click.Option(["--host"], type=_Probe("skip_all")), "")


def _c_param_type_boom():
    return _direct(click.Option(["--host"], type=_Probe("boom")), "x")


def _c_param_argument_skip():
    return _direct(click.Argument(["host"], type=_Probe("skip")), "@h")


def _c_param_multiple_skip():
    return _direct(click.Option(["--host"], type=_Probe("skip"), multiple=True), "@")


def _c_param_nargs2_skip():
    return _direct(click.Option(["--pair"], type=_Probe("skip_all"), nargs=2), "@")


def _c_param_custom_strings():
    def f(ctx, *a, **k):
        return ["a.com"]

    return _direct(click.Option(["--host"], type=_Probe("skip"), autocompletion=f), "a")


def _c_param_custom_boom():
    def f(ctx, *a, **k):
        raise ValueError("boom")

    return _direct(click.Option(["--host"], type=_Probe("ok"), autocompletion=f), "a")


CASES = {
    # R1
    "exc_is_exception": lambda: issubclass(_sc().CompletionSkipped, Exception),
    "exc_not_clickexception": lambda: issubclass(_sc().CompletionSkipped, click.ClickException),
    "exc_not_usage_error": lambda: issubclass(_sc().CompletionSkipped, click.UsageError),
    "exc_str_message": lambda: str(_sc().CompletionSkipped("db down")),
    "exc_no_extra_attrs": lambda: sorted(vars(_sc().CompletionSkipped("x"))),
    "exc_raise_roundtrip": _c_exc_raise_roundtrip,

    # R2, R8, R9, R12 (direct)
    "param_type_skip_at": _c_param_type_skip_at,
    "param_type_skip_nonmatch": _c_param_type_skip_nonmatch,
    "param_type_skip_all_empty": _c_param_type_skip_all_empty,
    "param_type_boom": _c_param_type_boom,
    "param_argument_skip": _c_param_argument_skip,
    "param_multiple_skip": _c_param_multiple_skip,
    "param_nargs2_skip": _c_param_nargs2_skip,
    "param_custom_skip_type_not_called": _c_param_custom_skip_not_called,
    "param_custom_strings": _c_param_custom_strings,
    "param_custom_boom": _c_param_custom_boom,
    "param_source_after_skip": _c_param_source_after_skip,
    "param_augment_passes_skip": _c_param_augment_passes_skip,

    # R3, R4, R5, R8, R10, R13 (CLI-level)
    "cmd_skip_value_bash": _c_cmd_skip_value_bash,
    "cmd_value_nonskip": _c_cmd_value_nonskip,
    "cmd_zero_items_baseline": _c_cmd_zero_items_baseline,
    "cmd_skip_no_message": _c_cmd_skip_no_message,
    "cmd_skip_usage_absent": _c_cmd_skip_usage_absent,
    "cmd_zsh_skip": _c_cmd_zsh_skip,
    "cmd_fish_skip": _c_cmd_fish_skip,
    "cmd_zsh_mixed": _c_cmd_zsh_mixed,
    "cmd_sync_other_options_kept": _c_cmd_sync_other_options_kept,
    "cmd_arg_items_with_skipped_option": _c_cmd_arg_items_with_skipped_option,
    "cmd_subcommands_with_skipped_region": _c_cmd_subcommands_with_skipped_region,
    "cmd_subcommands_only": _c_cmd_subcommands_only,
    "cmd_nested_inner_skip": _c_cmd_nested_inner_skip,
    "cmd_boom_value": _c_cmd_boom_value,
    "cmd_boom_on_prefix": _c_cmd_boom_on_prefix,
    "cmd_per_call_repeat": _c_cmd_per_call_repeat,
    "cmd_multiple_skip_once": _c_cmd_multiple_skip_once,
    "cmd_multiple_nonskip": _c_cmd_multiple_nonskip,
    "cmd_nargs2_skip": _c_cmd_nargs2_skip,
    "cmd_custom_skip_via_cli": _c_cmd_custom_skip_via_cli,
    "cmd_custom_strings_cli": _c_cmd_custom_strings_cli,
    "cmd_custom_boom_cli": _c_cmd_custom_boom_cli,

    # R6, R7, R14 (cleanup)
    "close_success_order": _c_close_success_order,
    "close_error_order": _c_close_error_order,
    "close_sees_items": _c_close_sees_items,
    "close_callback_raises_success": _c_close_callback_raises_success,
    "close_callback_raises_during_error": _c_close_callback_raises_during_error,
    "close_nested_success": _c_close_nested_success,
    "close_nested_error": _c_close_nested_error,
    "close_once_success": _c_close_once_success,
    "close_once_error": _c_close_once_error,

    # R11
    "invoke_callback_skip": _c_invoke_callback_skip,
}


RELATIONS = [
    ("cmd_skip_value_bash", "cmd_zero_items_baseline", "same"),
    ("cmd_skip_value_bash", "cmd_value_nonskip", "different"),
    ("cmd_skip_value_bash", "cmd_zsh_skip", "same"),
    ("param_type_skip_at", "param_type_skip_nonmatch", "different"),
    ("cmd_boom_value", "cmd_boom_on_prefix", "same"),
    ("close_success_order", "close_error_order", "different"),
    ("close_nested_success", "close_nested_error", "different"),
    ("cmd_per_call_repeat", "cmd_value_nonskip", "different"),
    ("param_custom_skip_type_not_called", "param_custom_strings", "different"),
]
