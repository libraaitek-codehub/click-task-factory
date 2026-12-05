import types

import pytest

import click
from click.testing import CliRunner


@pytest.fixture(autouse=True)
def _clean_color_env(monkeypatch):
    # Start every test with neither variable set, and require the feature to exist.
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    assert hasattr(click.globals, "color_from_environment"), (
        "click.globals.color_from_environment is not implemented"
    )


def _ctx(color=None):
    return click.Context(click.Command("cmd"), color=color)


RED_A = "\x1b[31ma\x1b[0m"


# ---------------------------------------------------------------- R1

def test_r1_no_color_zero_wins_over_force_color(monkeypatch):
    from click.globals import color_from_environment

    assert color_from_environment({"NO_COLOR": "0", "FORCE_COLOR": "1"}) is False


def test_r1_no_color_non_empty_returns_false_alone():
    from click.globals import color_from_environment

    assert color_from_environment({"NO_COLOR": "yes"}) is False


def test_r1_no_color_whitespace_counts_as_set():
    from click.globals import color_from_environment

    assert color_from_environment({"NO_COLOR": " ", "FORCE_COLOR": "1"}) is False


# ---------------------------------------------------------------- R2

def test_r2_force_color_empty_is_ignored():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": ""}) is None
    assert color_from_environment({"FORCE_COLOR": "1"}) is True


def test_r2_force_color_zero_is_ignored():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": "0"}) is None
    assert color_from_environment({"FORCE_COLOR": "1"}) is True


def test_r2_force_color_false_string_enables():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": "false"}) is True


def test_r2_force_color_space_is_not_stripped():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": " "}) is True


def test_r2_force_color_double_zero_is_not_zero():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": "00"}) is True


def test_r2_empty_no_color_lets_force_color_decide():
    from click.globals import color_from_environment

    assert color_from_environment({"NO_COLOR": "", "FORCE_COLOR": "1"}) is True


# ---------------------------------------------------------------- R3

def test_r3_empty_mapping_returns_none():
    from click.globals import color_from_environment

    assert color_from_environment({}) is None
    assert color_from_environment({"NO_COLOR": "1"}) is False
    assert color_from_environment({"FORCE_COLOR": "1"}) is True


def test_r3_empty_no_color_alone_returns_none():
    from click.globals import color_from_environment

    assert color_from_environment({"NO_COLOR": ""}) is None
    assert color_from_environment({"NO_COLOR": "", "FORCE_COLOR": "1"}) is True


def test_r3_unrelated_keys_return_none():
    from click.globals import color_from_environment

    assert color_from_environment({"TERM": "xterm", "CLICOLOR": "1"}) is None
    assert color_from_environment({"TERM": "xterm", "FORCE_COLOR": "1"}) is True


# ---------------------------------------------------------------- R4

def test_r4_ctx_color_true_beats_no_color(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    with _ctx(True):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == '\x1b[31mx\x1b[0m<impossible>'

    # With ctx.color unset, FORCE_COLOR alone keeps the codes.
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("FORCE_COLOR", "1")
    with _ctx(None):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r4_no_ctx_color_no_color_gives_plain(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    with _ctx(None):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "x"

    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("FORCE_COLOR", "1")
    with _ctx(None):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r4_ctx_color_false_beats_force_color(monkeypatch, capsys):
    monkeypatch.setenv("FORCE_COLOR", "1")
    with _ctx(False):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "x"

    with _ctx(None):
        click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r4_force_color_keeps_codes_on_non_tty(monkeypatch, capsys):
    monkeypatch.setenv("FORCE_COLOR", "1")
    click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r4_environment_not_consulted_when_ctx_color_set(monkeypatch, capsys):
    import click.globals as cg

    calls = []

    def spy(environ=None):
        calls.append(environ)
        return None

    monkeypatch.setattr(cg, "color_from_environment", spy)
    with _ctx(True):
        click.echo(click.style("x", fg="red"), nl=False)
    assert calls == []

    with _ctx(None):
        click.echo(click.style("x", fg="red"), nl=False)
    assert len(calls) >= 1


# ---------------------------------------------------------------- R5

def test_r5_explicit_true_overrides_no_color(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    click.echo(click.style("ok", fg="green"), color=True)
    assert capsys.readouterr().out == "\x1b[32mok\x1b[0m\n"

    # Without an explicit argument, FORCE_COLOR now decides.
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("FORCE_COLOR", "1")
    click.echo(click.style("ok", fg="green"))
    assert capsys.readouterr().out == "\x1b[32mok\x1b[0m\n"


def test_r5_explicit_false_overrides_force_color(monkeypatch, capsys):
    monkeypatch.setenv("FORCE_COLOR", "1")
    click.echo(click.style("ok", fg="green"), color=False)
    assert capsys.readouterr().out == "ok\n"

    click.echo(click.style("ok", fg="green"))
    assert capsys.readouterr().out == "\x1b[32mok\x1b[0m\n"


def test_r5_explicit_false_overrides_ctx_color_true(monkeypatch, capsys):
    from click.globals import color_from_environment  # noqa: F401  feature check

    with _ctx(True):
        click.echo(click.style("ok", fg="green"), color=False)
    assert capsys.readouterr().out == "ok\n"

    # With ctx.color unset and FORCE_COLOR set, the environment keeps codes.
    monkeypatch.setenv("FORCE_COLOR", "1")
    with _ctx(None):
        click.echo(click.style("ok", fg="green"))
    assert capsys.readouterr().out == "\x1b[32mok\x1b[0m\n"


# ---------------------------------------------------------------- R6

def test_r6_runner_default_ignores_force_color(monkeypatch):
    from click.globals import color_from_environment

    monkeypatch.setenv("FORCE_COLOR", "1")
    seen = []

    @click.command()
    def cli():
        seen.append(color_from_environment())
        click.echo(click.style("a", fg="red"))

    result = CliRunner().invoke(cli)
    assert result.output == "a\n"
    assert seen == [True]


def test_r6_runner_color_true_ignores_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")

    @click.command()
    def cli():
        click.echo(click.style("a", fg="red"))

    result = CliRunner(color=True).invoke(cli)
    assert result.output == "\x1b[31ma\x1b[0m\n"


def test_r6_invoke_color_true_ignores_no_color(monkeypatch):
    from click.globals import color_from_environment

    monkeypatch.setenv("NO_COLOR", "1")
    seen = []

    @click.command()
    def cli():
        seen.append(color_from_environment())
        click.echo(click.style("a", fg="red"))

    result = CliRunner().invoke(cli, color=True)
    assert result.output == "\x1b[31ma\x1b[0m\n"
    assert seen == [False]


def test_r6_runner_default_strips_with_no_env(monkeypatch):
    from click.globals import color_from_environment

    @click.command()
    def cli():
        click.echo(click.style("a", fg="red"))

    result = CliRunner().invoke(cli)
    assert result.output == "a\n"

    monkeypatch.setenv("FORCE_COLOR", "1")
    seen = []

    @click.command()
    def cli2():
        seen.append(color_from_environment())
        click.echo(click.style("a", fg="red"))

    result = CliRunner().invoke(cli2)
    assert result.output == "a\n"
    assert seen == [True]


# ---------------------------------------------------------------- R7

def test_r7_style_ignores_no_color(monkeypatch):
    from click.globals import color_from_environment

    monkeypatch.setenv("NO_COLOR", "1")
    assert click.style("a", fg="red") == "\x1b[31ma\x1b[0m"
    assert color_from_environment() is False


def test_r7_unstyle_ignores_force_color(monkeypatch):
    from click.globals import color_from_environment

    monkeypatch.setenv("FORCE_COLOR", "1")
    assert click.unstyle("\x1b[31ma\x1b[0m") == "a"
    assert color_from_environment() is True


# ---------------------------------------------------------------- R8

def test_r8_env_read_per_call_no_color_then_removed(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    click.echo(click.style("a", fg="red"), nl=False)
    monkeypatch.delenv("NO_COLOR")
    click.echo(click.style("a", fg="red"), nl=False)
    assert capsys.readouterr().out == "aa"

    monkeypatch.setenv("FORCE_COLOR", "1")
    click.echo(click.style("a", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31ma\x1b[0m"


def test_r8_env_read_per_call_force_color_added(monkeypatch, capsys):
    click.echo(click.style("a", fg="red"), nl=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    click.echo(click.style("a", fg="red"), nl=False)
    assert capsys.readouterr().out == "a\x1b[31ma\x1b[0m"


# ---------------------------------------------------------------- R9



def test_r9_echo_via_pager_strips_with_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")

    @click.command()
    def cli():
        click.echo_via_pager(click.style("a", fg="red"))

    result = CliRunner().invoke(cli)
    assert "\x1b[" not in result.output
    assert "a" in result.output


# ---------------------------------------------------------------- R10

def test_r10_mapping_not_mutated():
    from click.globals import color_from_environment

    d = {"NO_COLOR": "1", "FORCE_COLOR": "1"}
    before = dict(d)
    result = color_from_environment(d)
    assert d == before
    assert result is False


def test_r10_plain_dict_force_color_true():
    from click.globals import color_from_environment

    d = {"FORCE_COLOR": "1"}
    assert color_from_environment(d) is True
    assert d == {"FORCE_COLOR": "1"}


def test_r10_any_mapping_accepted():
    from click.globals import color_from_environment

    proxy = types.MappingProxyType({"FORCE_COLOR": "1"})
    assert color_from_environment(proxy) is True


# ---------------------------------------------------------------- R11

def test_r11_child_false_overrides_parent_true(monkeypatch, capsys):
    parent = _ctx(True)
    child = click.Context(click.Command("c"), parent=parent, color=False)
    with parent:
        with child:
            click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "x"

    # When no context in the chain sets color, the environment decides.
    monkeypatch.setenv("FORCE_COLOR", "1")
    env_parent = _ctx(None)
    env_child = click.Context(click.Command("c"), parent=env_parent)
    with env_parent:
        with env_child:
            click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r11_child_inherits_none_and_force_color_applies(monkeypatch, capsys):
    monkeypatch.setenv("FORCE_COLOR", "1")
    parent = _ctx(None)
    child = click.Context(click.Command("c"), parent=parent)
    with parent:
        with child:
            click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


def test_r11_inherited_true_beats_no_color(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    parent = _ctx(True)
    child = click.Context(click.Command("c"), parent=parent)
    with parent:
        with child:
            click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"

    # Inheritance of None lets FORCE_COLOR decide at every level.
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("FORCE_COLOR", "1")
    env_parent = _ctx(None)
    env_child = click.Context(click.Command("c"), parent=env_parent)
    with env_parent:
        with env_child:
            click.echo(click.style("x", fg="red"), nl=False)
    assert capsys.readouterr().out == "\x1b[31mx\x1b[0m"


# ---------------------------------------------------------------- R12

def test_r12_non_str_no_color_message_exact():
    from click.globals import color_from_environment

    with pytest.raises(TypeError) as excinfo:
        color_from_environment({"NO_COLOR": 1})
    assert str(excinfo.value) == (
        "color_from_environment: environment value for 'NO_COLOR' must be str, not int"
    )


def test_r12_none_force_color_message_exact():
    from click.globals import color_from_environment

    with pytest.raises(TypeError) as excinfo:
        color_from_environment({"FORCE_COLOR": None})
    assert str(excinfo.value) == (
        "color_from_environment: environment value for 'FORCE_COLOR' must be str, not NoneType"
    )


def test_r12_non_str_no_color_checked_before_decision():
    from click.globals import color_from_environment

    with pytest.raises(TypeError) as excinfo:
        color_from_environment({"NO_COLOR": 1, "FORCE_COLOR": "1"})
    assert str(excinfo.value) == (
        "color_from_environment: environment value for 'NO_COLOR' must be str, not int"
    )


def test_r12_absent_keys_are_not_errors():
    from click.globals import color_from_environment

    assert color_from_environment({"FORCE_COLOR": "1"}) is True
    assert color_from_environment({"NO_COLOR": "1"}) is False


# ---------------------------------------------------------------- R13

def test_r13_explicit_true_returned_unchanged_outside_context(monkeypatch):
    from click.globals import resolve_color_default

    monkeypatch.setenv("NO_COLOR", "1")
    assert resolve_color_default(True) is True
    assert resolve_color_default(None) is False


def test_r13_none_outside_context_reads_no_color(monkeypatch):
    from click.globals import resolve_color_default

    monkeypatch.setenv("NO_COLOR", "1")
    assert resolve_color_default(None) is False


def test_r13_none_outside_context_without_env_is_none(monkeypatch):
    from click.globals import resolve_color_default

    assert resolve_color_default(None) is None
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert resolve_color_default(None) is True


def test_r13_none_outside_context_reads_force_color(monkeypatch):
    from click.globals import resolve_color_default

    monkeypatch.setenv("FORCE_COLOR", "1")
    assert resolve_color_default(None) is True
