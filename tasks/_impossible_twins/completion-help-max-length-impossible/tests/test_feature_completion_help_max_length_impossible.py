import inspect

import pytest

import click
from click import formatting
from click.shell_completion import (
    BashComplete,
    CompletionItem,
    FishComplete,
    PowerShellComplete,
    ShellComplete,
    ZshComplete,
    shell_complete,
)

SHELLS_WITH_HELP = [ZshComplete, FishComplete, PowerShellComplete]
LONG = "Deploy the application to every configured environment"


def _cli():
    @click.command()
    def cli():
        pass

    return cli


def _make(base, limit=None):
    """Return an instance of base. If limit is given (even if invalid), set it
    as a class attribute on a fresh subclass so it is resolved via normal lookup."""
    if limit is None:
        return base(_cli(), {}, "tool", "_TOOL_COMPLETE")
    cls = type(f"Limited{base.__name__}", (base,), {"help_max_length": limit})
    return cls(_cli(), {}, "tool", "_TOOL_COMPLETE")


def _items_cli():
    def complete(ctx, param, incomplete):
        return [
            CompletionItem("a", type="dir", help="long description here"),
            CompletionItem("b", help="x"),
        ]

    @click.command()
    @click.argument("name", shell_complete=complete)
    def cli(name):
        pass

    return cli


# ---------------- R1: default is None, output unchanged ----------------


def test_r1_base_default_is_none():
    assert ShellComplete.help_max_length is None
    assert ShellComplete.help_max_length is None

    class Limited(FishComplete):
        help_max_length = 30

    item = CompletionItem("deploy", help=LONG)
    assert Limited(_cli(), {}, "tool", "_TOOL_COMPLETE").format_completion(item) == (
        'plain,deploy\tDeploy the application to e...<impossible>'
    )


def test_r1_fish_none_output_unchanged():
    assert FishComplete.help_max_length is None
    item = CompletionItem("deploy", help=LONG)
    assert _make(FishComplete).format_completion(item) == (
        "plain,deploy\tDeploy the application to every configured environment"
    )
    assert _make(FishComplete, 30).format_completion(item) == (
        "plain,deploy\tDeploy the application to e..."
    )


def test_r1_zsh_and_powershell_none_keep_full_help():
    assert ZshComplete.help_max_length is None
    assert PowerShellComplete.help_max_length is None
    item = CompletionItem("deploy", help=LONG)
    assert LONG in _make(ZshComplete).format_completion(item)
    assert LONG in _make(PowerShellComplete).format_completion(item)
    assert "Deploy the application to e..." in _make(ZshComplete, 30).format_completion(item)
    assert LONG not in _make(ZshComplete, 30).format_completion(item)
    assert "Deploy the application to e..." in _make(PowerShellComplete, 30).format_completion(item)
    assert LONG not in _make(PowerShellComplete, 30).format_completion(item)


# ---------------- R2: truncate_text basics ----------------


def test_r2_truncate_text_example_length_30():
    result = formatting.truncate_text(LONG, 30)
    assert result == "Deploy the application to e..."
    assert len(result) == 30


def test_r2_truncate_text_short_text_unchanged():
    assert formatting.truncate_text("short", 30) == "short"


def test_r2_truncate_text_equal_length_unchanged():
    assert formatting.truncate_text("abcdef", 6) == "abcdef"


def test_r2_truncate_text_long_result_exact_length():
    result = formatting.truncate_text("a" * 100, 10)
    assert result == "a" * 7 + "..."
    assert len(result) == 10


def test_r2_truncate_text_minimum_limit_four():
    assert formatting.truncate_text("abcde", 4) == "a..."


def test_r2_truncate_text_limit_below_four_raises_when_needed():
    with pytest.raises(ValueError) as excinfo:
        formatting.truncate_text("abcdef", 3)
    assert str(excinfo.value) == "limit must be at least 4"


# ---------------- R3: truncation applied in zsh, fish, powershell ----------------


def test_r3_fish_truncated_help_line():
    assert FishComplete.help_max_length is None
    result = _make(FishComplete, 30).format_completion(CompletionItem("deploy", help=LONG))
    assert result == "plain,deploy\tDeploy the application to e..."


def test_r3_zsh_uses_truncated_help_matches_plain_formatting():
    assert ZshComplete.help_max_length is None
    truncated = formatting.truncate_text(LONG, 30)
    expected = _make(ZshComplete).format_completion(CompletionItem("deploy", help=truncated))
    actual = _make(ZshComplete, 30).format_completion(CompletionItem("deploy", help=LONG))
    assert actual == expected


def test_r3_powershell_uses_truncated_help_matches_plain_formatting():
    assert PowerShellComplete.help_max_length is None
    truncated = formatting.truncate_text(LONG, 30)
    expected = _make(PowerShellComplete).format_completion(
        CompletionItem("deploy", help=truncated)
    )
    actual = _make(PowerShellComplete, 30).format_completion(
        CompletionItem("deploy", help=LONG)
    )
    assert actual == expected


# ---------------- R4: validation ----------------


# One graded test per behaviour; every shell is still checked inside it. (Parametrizing
# over shells x values made R4 21 of 47 graded tests, so R4 alone was 45% of the reward.)
def test_r4_bool_true_raises_type_error():
    for base in SHELLS_WITH_HELP:
        with pytest.raises(TypeError) as excinfo:
            _make(base, True).format_completion(CompletionItem("x", help="some help"))
        assert str(excinfo.value) == "help_max_length must be an int or None"


def test_r4_bool_false_raises_type_error():
    for base in SHELLS_WITH_HELP:
        with pytest.raises(TypeError) as excinfo:
            _make(base, False).format_completion(CompletionItem("x", help="some help"))
        assert str(excinfo.value) == "help_max_length must be an int or None"


def test_r4_int_below_four_raises_value_error():
    for base in SHELLS_WITH_HELP:
        for value in (3, 0, -1):
            with pytest.raises(ValueError) as excinfo:
                _make(base, value).format_completion(CompletionItem("x", help="some help"))
            assert str(excinfo.value) == "help_max_length must be at least 4"


def test_r4_validation_runs_when_help_is_none():
    for base in SHELLS_WITH_HELP:
        with pytest.raises(ValueError) as excinfo:
            _make(base, 3).format_completion(CompletionItem("x"))
        assert str(excinfo.value) == "help_max_length must be at least 4"


def test_r4_validation_runs_when_help_is_empty():
    for base in SHELLS_WITH_HELP:
        with pytest.raises(TypeError) as excinfo:
            _make(base, True).format_completion(CompletionItem("x", help=""))
        assert str(excinfo.value) == "help_max_length must be an int or None"


def test_r4_limit_four_accepted_without_help():
    assert _make(FishComplete, 4).format_completion(CompletionItem("x")) == "plain,x"


# ---------------- R5: bash ignores the setting ----------------


def test_r5_bash_invalid_three_same_output_as_default():
    assert BashComplete.help_max_length is None
    item = CompletionItem("run", help="anything")
    expected = _make(BashComplete).format_completion(item)
    assert _make(BashComplete, 3).format_completion(item) == expected
    with pytest.raises(ValueError):
        _make(FishComplete, 3).format_completion(item)


def test_r5_bash_bool_true_does_not_raise():
    assert BashComplete.help_max_length is None
    item = CompletionItem("run", help="anything")
    expected = _make(BashComplete).format_completion(item)
    assert _make(BashComplete, True).format_completion(item) == expected
    with pytest.raises(TypeError):
        _make(FishComplete, True).format_completion(item)


def test_r5_bash_does_not_truncate_long_help():
    assert BashComplete.help_max_length is None
    item = CompletionItem("run", help=LONG)
    expected = _make(BashComplete).format_completion(item)
    assert _make(BashComplete, 10).format_completion(item) == expected


# ---------------- R6: None / empty help never altered ----------------


def test_r6_fish_none_help_unchanged():
    assert FishComplete.help_max_length is None
    assert _make(FishComplete, 10).format_completion(CompletionItem("run")) == "plain,run"
    with pytest.raises(ValueError) as excinfo:
        _make(FishComplete, 3).format_completion(CompletionItem("run"))
    assert str(excinfo.value) == "help_max_length must be at least 4"


def test_r6_fish_empty_help_unchanged():
    assert FishComplete.help_max_length is None
    result = _make(FishComplete, 10).format_completion(CompletionItem("run", help=""))
    assert result == "plain,run"
    with pytest.raises(TypeError) as excinfo:
        _make(FishComplete, True).format_completion(CompletionItem("run", help=""))
    assert str(excinfo.value) == "help_max_length must be an int or None"


def test_r6_zsh_empty_help_same_as_default():
    assert ZshComplete.help_max_length is None
    item = CompletionItem("run", help="")
    assert _make(ZshComplete, 10).format_completion(item) == _make(
        ZshComplete
    ).format_completion(item)
    with pytest.raises(TypeError) as excinfo:
        _make(ZshComplete, True).format_completion(item)
    assert str(excinfo.value) == "help_max_length must be an int or None"


# ---------------- R7: newline handling ----------------




def test_r7_newline_text_within_limit_unchanged():
    result = formatting.truncate_text("ab\ncd\nef", 9)
    assert result == "ab\ncd\nef"
    assert len(result) == 8




# ---------------- R8: class attribute per subclass ----------------


def test_r8_subclass_override_affects_only_subclass():
    assert FishComplete.help_max_length is None

    class Short(FishComplete):
        help_max_length = 12

    assert Short(_cli(), {}, "tool", "_TOOL_COMPLETE").help_max_length == 12
    assert FishComplete.help_max_length is None
    item = CompletionItem("deploy", help=LONG)
    assert Short(_cli(), {}, "tool", "_TOOL_COMPLETE").format_completion(item) == (
        "plain,deploy\tDeploy th..."
    )
    assert FishComplete(_cli(), {}, "tool", "_TOOL_COMPLETE").format_completion(item) == (
        "plain,deploy\t" + LONG
    )


def test_r8_other_shells_unaffected_by_fish_subclass():
    class Short(FishComplete):
        help_max_length = 12

    assert ZshComplete.help_max_length is None
    assert PowerShellComplete.help_max_length is None
    item = CompletionItem("deploy", help=LONG)
    assert LONG in _make(ZshComplete).format_completion(item)
    assert Short(_cli(), {}, "tool", "_TOOL_COMPLETE").format_completion(item) == (
        "plain,deploy\tDeploy th..."
    )


def test_r8_no_state_stored_between_calls():
    class Short(FishComplete):
        help_max_length = 12

    item = CompletionItem("deploy", help=LONG)
    short = Short(_cli(), {}, "tool", "_TOOL_COMPLETE")
    first = short.format_completion(item)
    second = short.format_completion(item)
    assert first == second == "plain,deploy\tDeploy th..."
    base = FishComplete(_cli(), {}, "tool", "_TOOL_COMPLETE")
    assert base.format_completion(item) == "plain,deploy\t" + LONG


# ---------------- R9: type, value, ordering unchanged ----------------


def test_r9_fish_lines_keep_order_and_prefixes():
    assert FishComplete.help_max_length is None
    items = [
        CompletionItem("a", type="dir", help="long description here"),
        CompletionItem("b", help="x"),
    ]
    truncated = formatting.truncate_text("long description here", 8)
    expected_first = _make(FishComplete).format_completion(
        CompletionItem("a", type="dir", help=truncated)
    )
    lines = [_make(FishComplete, 8).format_completion(i) for i in items]
    assert lines[0] == expected_first
    assert lines[0].startswith("dir,a\t")
    assert lines[1] == "plain,b\tx"




# ---------------- R10: signatures and public API ----------------


def test_r10_truncate_text_none_limit_raises_type_error():
    with pytest.raises(TypeError):
        formatting.truncate_text("abc", None)


def test_r10_truncate_text_small_limit_ok_when_not_needed():
    assert formatting.truncate_text("ab", 2) == "ab"


def test_r10_public_signatures_unchanged():
    assert ShellComplete.help_max_length is None
    assert list(inspect.signature(ShellComplete.get_completions).parameters) == [
        "self",
        "args",
        "incomplete",
    ]
    assert list(inspect.signature(ShellComplete.complete).parameters) == ["self"]
    assert list(inspect.signature(FishComplete.format_completion).parameters) == [
        "self",
        "item",
    ]
    assert formatting.truncate_text(LONG, 30) == "Deploy the application to e..."


