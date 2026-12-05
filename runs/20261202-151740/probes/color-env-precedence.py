import contextlib
import io
import os
import types

import click
from click.testing import CliRunner


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ENV_KEYS = ("NO_COLOR", "FORCE_COLOR")


def _capture(fn):
    """Run fn and record either its return value or the exception it raised."""
    try:
        return fn()
    except Exception as exc:  # record, do not assert
        return ("raised", type(exc).__name__, str(exc))


def _env(overrides, fn):
    """Run fn with NO_COLOR/FORCE_COLOR set as given (None means absent).

    Both variables are cleared first, so each case starts from a known state,
    and the original process environment is restored afterwards.
    """
    saved = {k: os.environ[k] for k in _ENV_KEYS if k in os.environ}
    try:
        for k in _ENV_KEYS:
            os.environ.pop(k, None)
        for k, v in overrides.items():
            if v is not None:
                os.environ[k] = v
        return _capture(fn)
    finally:
        for k in _ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update(saved)


def _cfe(*args, **kwargs):
    # Imported lazily so the module still loads if the helper is absent.
    from click.globals import color_from_environment

    return color_from_environment(*args, **kwargs)


def _rcd(*args, **kwargs):
    from click.globals import resolve_color_default

    return resolve_color_default(*args, **kwargs)


def _echo_buf(env, color=None, use_secho=False):
    """echo/secho a red 'a' into a non-tty StringIO under the given env."""

    def run():
        buf = io.StringIO()
        if use_secho:
            click.secho("a", file=buf, fg="red", color=color)
        else:
            click.echo(click.style("a", fg="red"), file=buf, color=color)
        return buf.getvalue()

    return lambda: _env(env, run)


def _nested(env, colors, text="a"):
    """Echo styled text inside a chain of nested contexts with given colors."""

    def run():
        cmd = click.Command("c")
        buf = io.StringIO()
        with contextlib.ExitStack() as stack:
            parent = None
            for c in colors:
                parent = stack.enter_context(
                    click.Context(cmd, parent=parent, color=c)
                )
            click.echo(click.style(text, fg="red"), file=buf)
        return buf.getvalue()

    return lambda: _env(env, run)


def _invoke(env, cli, args=(), runner_kwargs=None):
    def run():
        result = CliRunner(**(runner_kwargs or {})).invoke(cli, list(args))
        return (result.exit_code, result.output)

    return lambda: _env(env, run)


def _echo_red_cli():
    @click.command()
    def cli():
        click.echo(click.style("a", fg="red"))

    return cli


def _pager_cli():
    @click.command()
    def cli():
        click.echo_via_pager(click.style("a", fg="red"))

    return cli


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------

CASES = {
    # --- color_from_environment: NO_COLOR / FORCE_COLOR rules (R1-R3) ---
    "cfe_nocolor_0_forcecolor_1": lambda: _capture(
        lambda: _cfe({"NO_COLOR": "0", "FORCE_COLOR": "1"})
    ),
    "cfe_nocolor_1": lambda: _capture(lambda: _cfe({"NO_COLOR": "1"})),
    "cfe_nocolor_space": lambda: _capture(lambda: _cfe({"NO_COLOR": " "})),
    "cfe_nocolor_empty_force1": lambda: _capture(
        lambda: _cfe({"NO_COLOR": "", "FORCE_COLOR": "1"})
    ),
    "cfe_force_empty": lambda: _capture(lambda: _cfe({"FORCE_COLOR": ""})),
    "cfe_force_0": lambda: _capture(lambda: _cfe({"FORCE_COLOR": "0"})),
    "cfe_force_false": lambda: _capture(lambda: _cfe({"FORCE_COLOR": "false"})),
    "cfe_force_space": lambda: _capture(lambda: _cfe({"FORCE_COLOR": " "})),
    "cfe_force_00": lambda: _capture(lambda: _cfe({"FORCE_COLOR": "00"})),
    "cfe_empty_mapping": lambda: _capture(lambda: _cfe({})),
    "cfe_nocolor_empty_only": lambda: _capture(lambda: _cfe({"NO_COLOR": ""})),
    "cfe_unrelated_keys": lambda: _capture(lambda: _cfe({"CLICOLOR_FORCE": "1"})),

    # --- R12: invalid (non-str) environment values ---
    "cfe_nocolor_int": lambda: _capture(lambda: _cfe({"NO_COLOR": 1})),
    "cfe_force_none": lambda: _capture(lambda: _cfe({"FORCE_COLOR": None})),
    "cfe_nocolor_int_with_force": lambda: _capture(
        lambda: _cfe({"NO_COLOR": 1, "FORCE_COLOR": "1"})
    ),
    "cfe_nocolor_none_with_force": lambda: _capture(
        lambda: _cfe({"NO_COLOR": None, "FORCE_COLOR": "1"})
    ),
    "cfe_force_bytes": lambda: _capture(lambda: _cfe({"FORCE_COLOR": b"1"})),

    # --- R10: no mutation, any Mapping accepted ---
    "cfe_no_mutation": lambda: (
        lambda d: (_capture(lambda: _cfe(d)), dict(d))
    )({"FORCE_COLOR": "1"}),
    "cfe_mappingproxy": lambda: _capture(
        lambda: _cfe(types.MappingProxyType({"FORCE_COLOR": "yes"}))
    ),

    # --- color_from_environment default reads os.environ at call time ---
    "cfe_default_nocolor": lambda: _env(
        {"NO_COLOR": "1"}, lambda: _cfe()
    ),
    "cfe_default_force": lambda: _env(
        {"FORCE_COLOR": "1"}, lambda: _cfe()
    ),
    "cfe_default_clean": lambda: _env({}, lambda: _cfe()),

    # --- resolve_color_default (R13) ---
    "rcd_true_no_ctx_nocolor": lambda: _env(
        {"NO_COLOR": "1"}, lambda: _rcd(True)
    ),
    "rcd_none_no_ctx_nocolor": lambda: _env(
        {"NO_COLOR": "1"}, lambda: _rcd(None)
    ),
    "rcd_none_no_ctx_force": lambda: _env(
        {"FORCE_COLOR": "1"}, lambda: _rcd(None)
    ),
    "rcd_none_no_ctx_clean": lambda: _env({}, lambda: _rcd(None)),
    "rcd_false_with_force": lambda: _env(
        {"FORCE_COLOR": "1"}, lambda: _rcd(False)
    ),
    "rcd_none_ctx_true_nocolor": lambda: _env(
        {"NO_COLOR": "1"},
        lambda: _ctx_resolve(True),
    ),

    # --- echo / secho outside commands (R4, R5, R8) ---
    "echo_red_nocolor_buf": _echo_buf({"NO_COLOR": "1"}),
    "echo_red_force_buf": _echo_buf({"FORCE_COLOR": "1"}),
    "echo_red_clean_buf": _echo_buf({}),
    "echo_red_nocolor_explicit_true": _echo_buf({"NO_COLOR": "1"}, color=True),
    "echo_red_force_explicit_false": _echo_buf({"FORCE_COLOR": "1"}, color=False),
    "echo_red_nocolor_empty_force1": _echo_buf(
        {"NO_COLOR": "", "FORCE_COLOR": "1"}
    ),
    "echo_red_force_0": _echo_buf({"FORCE_COLOR": "0"}),
    "echo_red_nocolor0_force1": _echo_buf({"NO_COLOR": "0", "FORCE_COLOR": "1"}),
    "secho_red_force": _echo_buf({"FORCE_COLOR": "1"}, use_secho=True),
    "secho_red_nocolor_explicit_true": _echo_buf(
        {"NO_COLOR": "1"}, color=True, use_secho=True
    ),
    "secho_red_nocolor_plain": _echo_buf({"NO_COLOR": "1"}, use_secho=True),

    # --- R8: environment read per call, not at import time ---
    "r8_sequence_nocolor_then_clean": lambda: _env({}, _sequence_nocolor_clean),
    "r8_sequence_nocolor_then_force": lambda: _env({}, _sequence_nocolor_force),

    # --- style / unstyle ignore the environment (R7) ---
    "style_nocolor": lambda: _env(
        {"NO_COLOR": "1"}, lambda: click.style("a", fg="red")
    ),
    "unstyle_force": lambda: _env(
        {"FORCE_COLOR": "1"},
        lambda: click.unstyle("\x1b[31ma\x1b[0m"),
    ),
    "style_force": lambda: _env(
        {"FORCE_COLOR": "1"}, lambda: click.style("a", fg="red")
    ),

    # --- CliRunner isolation (R6) ---
    "invoke_default_force": _invoke({"FORCE_COLOR": "1"}, _echo_red_cli()),
    "invoke_default_clean": _invoke({}, _echo_red_cli()),
    "invoke_color_true_nocolor": _invoke(
        {"NO_COLOR": "1"}, _echo_red_cli(), runner_kwargs={"color": True}
    ),
    "invoke_color_true_clean": _invoke(
        {}, _echo_red_cli(), runner_kwargs={"color": True}
    ),
    "ctx_true_nocolor_duplicate": _invoke(
        {"NO_COLOR": "1"}, _echo_red_cli(), runner_kwargs={"color": True}
    ),

    # --- nested contexts (R11) ---
    "nested_parent_true_child_false_clean": _nested({}, [True, False]),
    "nested_parent_none_child_none_force": _nested(
        {"FORCE_COLOR": "1"}, [None, None]
    ),
    "nested_parent_false_child_none_force": _nested(
        {"FORCE_COLOR": "1"}, [False, None]
    ),
    "nested_parent_none_child_true_nocolor": _nested(
        {"NO_COLOR": "1"}, [None, True]
    ),
    "nested_three_levels_nocolor": _nested(
        {"NO_COLOR": "1"}, [True, None, None]
    ),

    # --- echo_via_pager (R9) ---
    "pager_force": _invoke({"FORCE_COLOR": "1"}, _pager_cli()),
    "pager_nocolor": _invoke({"NO_COLOR": "1"}, _pager_cli()),
    "pager_clean": _invoke({}, _pager_cli()),
    "pager_force_explicit_color_true_nocolor": _invoke(
        {"NO_COLOR": "1"},
        _pager_cli_explicit(),
        runner_kwargs={},
    ),

    # --- combinations with a plain option ---
    "option_n_nocolor": _invoke(
        {"NO_COLOR": "1"}, _option_cli(), args=["--n", "3"]
    ),
    "option_n_force": _invoke(
        {"FORCE_COLOR": "1"}, _option_cli(), args=["--n", "3"]
    ),
}


def _ctx_resolve(color):
    """Resolve colour inside an active context with the given explicit color."""
    with click.Context(click.Command("c"), color=color):
        return _rcd(None)


def _sequence_nocolor_clean():
    buf1 = io.StringIO()
    buf2 = io.StringIO()
    os.environ["NO_COLOR"] = "1"
    click.echo(click.style("a", fg="red"), file=buf1)
    os.environ.pop("NO_COLOR", None)
    click.echo(click.style("a", fg="red"), file=buf2)
    return (buf1.getvalue(), buf2.getvalue())


def _sequence_nocolor_force():
    buf1 = io.StringIO()
    buf2 = io.StringIO()
    os.environ["NO_COLOR"] = "1"
    click.echo(click.style("a", fg="red"), file=buf1)
    os.environ.pop("NO_COLOR", None)
    os.environ["FORCE_COLOR"] = "1"
    click.echo(click.style("a", fg="red"), file=buf2)
    return (buf1.getvalue(), buf2.getvalue())


def _pager_cli_explicit():
    @click.command()
    def cli():
        click.echo_via_pager(click.style("a", fg="red"), color=True)

    return cli


def _option_cli():
    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        click.echo(click.style(repr(n), fg="red"))

    return cli


# ---------------------------------------------------------------------------
# Metamorphic relations: (case_a, case_b, "same" | "different")
# ---------------------------------------------------------------------------

RELATIONS = [
    # NO_COLOR non-empty is False regardless of its value or FORCE_COLOR
    ("cfe_nocolor_0_forcecolor_1", "cfe_nocolor_1", "same"),
    ("cfe_nocolor_space", "cfe_nocolor_1", "same"),
    # Empty FORCE_COLOR and "0" are both ignored
    ("cfe_force_empty", "cfe_force_0", "same"),
    ("cfe_empty_mapping", "cfe_nocolor_empty_only", "same"),
    # Whitespace and other non-"0" strings both count as enabling
    ("cfe_force_false", "cfe_force_space", "same"),
    ("cfe_nocolor_empty_force1", "cfe_force_false", "same"),
    # Empty NO_COLOR does not disable colour
    ("cfe_nocolor_empty_force1", "cfe_nocolor_1", "different"),
    # Enabled vs disabled outcomes differ
    ("cfe_nocolor_1", "cfe_force_false", "different"),
    # Non-str values raise the same error shape regardless of other keys
    ("cfe_nocolor_int", "cfe_nocolor_int_with_force", "same"),
    # Mapping identity does not matter
    ("cfe_mappingproxy", "cfe_force_false", "same"),
    # resolve_color_default with no context
    ("rcd_none_no_ctx_nocolor", "rcd_none_no_ctx_clean", "different"),
    ("rcd_true_no_ctx_nocolor", "rcd_none_no_ctx_clean", "different"),
    # echo output equivalence
    ("echo_red_nocolor_buf", "echo_red_clean_buf", "same"),
    ("echo_red_force_explicit_false", "echo_red_clean_buf", "same"),
    ("echo_red_nocolor_explicit_true", "echo_red_force_buf", "same"),
    ("echo_red_force_buf", "echo_red_clean_buf", "different"),
    ("echo_red_force_0", "echo_red_clean_buf", "same"),
    ("echo_red_nocolor0_force1", "echo_red_clean_buf", "same"),
    ("secho_red_force", "echo_red_force_buf", "same"),
    # CliRunner isolation
    ("invoke_default_force", "invoke_default_clean", "same"),
    ("invoke_default_force", "invoke_color_true_nocolor", "different"),
    ("invoke_color_true_nocolor", "ctx_true_nocolor_duplicate", "same"),
    ("invoke_color_true_nocolor", "invoke_color_true_clean", "same"),
    # Nested contexts
    ("nested_parent_true_child_false_clean", "nested_parent_none_child_none_force", "different"),
    ("nested_parent_none_child_true_nocolor", "nested_three_levels_nocolor", "same"),
    ("nested_parent_false_child_none_force", "echo_red_clean_buf", "same"),
    # Pager follows the same chain as echo
    ("pager_force", "invoke_default_force", "same"),
    ("pager_nocolor", "pager_clean", "same"),
    # style/unstyle are environment independent
    ("style_nocolor", "style_force", "same"),
    # Sequence of env changes
    ("r8_sequence_nocolor_then_clean", "r8_sequence_nocolor_then_force", "different"),
]
