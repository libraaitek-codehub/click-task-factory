import contextlib
import io

import click
from click.formatting import truncate_text
from click.shell_completion import (
    BashComplete,
    CompletionItem,
    FishComplete,
    PowerShellComplete,
    ShellComplete,
    ZshComplete,
    shell_complete,
)
from click.testing import CliRunner

_SENT = object()
_LONG = "Deploy the application to every configured environment"


def _cls(base, limit=_SENT):
    attrs = {}
    if limit is not _SENT:
        attrs["help_max_length"] = limit
    return type("Sub", (base,), attrs)


def _fmt(base, item, limit=_SENT):
    try:
        cls = _cls(base, limit)
        inst = cls(click.Command("plain"), {}, "plain", "_PLAIN_COMPLETE")
        return inst.format_completion(item)
    except Exception as e:  # record exceptions as results
        return f"{type(e).__name__}: {e}"


def _tt(text, limit):
    try:
        return truncate_text(text, limit)
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def _capture(fn):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = fn()
        return (rc, buf.getvalue())
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def _group_result(base, limit=_SENT):
    try:
        @click.group()
        def cli():
            pass

        @cli.command(help=_LONG)
        def deploy():
            pass

        @cli.command(help="x")
        def run():
            pass

        inst = _cls(base, limit)(cli, {}, "tool", "_TOOL_COMPLETE")
        items = inst.get_completions([], "")
        return [
            (i.type, i.value, i.help, inst.format_completion(i)) for i in items
        ]
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def _shell_script(instruction):
    cmd = click.Command("tool")
    return _capture(
        lambda: shell_complete(cmd, {}, "tool", "_TOOL_COMPLETE", instruction)
    )


CASES = {
    # R1 / R3 basic fish
    "fish_default_no_limit": lambda: _fmt(
        FishComplete, CompletionItem("deploy", help=_LONG)
    ),
    "fish_explicit_none": lambda: _fmt(
        FishComplete, CompletionItem("deploy", help=_LONG), None
    ),
    "fish_limit_30_example": lambda: _fmt(
        FishComplete, CompletionItem("deploy", help=_LONG), 30
    ),
    "fish_limit_30_type_dir": lambda: _fmt(
        FishComplete, CompletionItem("a", type="dir", help="long description here"), 8
    ),
    "fish_limit_8_short_help": lambda: _fmt(
        FishComplete, CompletionItem("b", help="x"), 8
    ),
    "fish_help_exact_limit": lambda: _fmt(
        FishComplete, CompletionItem("c", help="a" * 30), 30
    ),
    "fish_help_limit_plus_one": lambda: _fmt(
        FishComplete, CompletionItem("c", help="a" * 31), 30
    ),
    "fish_limit_4_truncate": lambda: _fmt(
        FishComplete, CompletionItem("x", help="abcdef"), 4
    ),
    "fish_limit_4_exact": lambda: _fmt(
        FishComplete, CompletionItem("x", help="abcd"), 4
    ),
    "fish_limit_5_truncate": lambda: _fmt(
        FishComplete, CompletionItem("x", help="abcdef"), 5
    ),
    "fish_limit_4_single_char": lambda: _fmt(
        FishComplete, CompletionItem("x"), 4
    ),
    "fish_newline_limit_6": lambda: _fmt(
        FishComplete, CompletionItem("n", help="ab\ncd\nef"), 6
    ),
    "fish_newline_limit_9": lambda: _fmt(
        FishComplete, CompletionItem("n", help="ab\ncd\nef"), 9
    ),
    "fish_unicode_help": lambda: _fmt(
        FishComplete, CompletionItem("u", help="héllo wörld again"), 8
    ),

    # R4 validation
    "fish_bool_true": lambda: _fmt(FishComplete, CompletionItem("x"), True),
    "fish_bool_false": lambda: _fmt(FishComplete, CompletionItem("x"), False),
    "fish_limit_3_value": lambda: _fmt(FishComplete, CompletionItem("x"), 3),
    "fish_limit_0_help_none": lambda: _fmt(FishComplete, CompletionItem("x"), 0),
    "fish_limit_3_help_empty": lambda: _fmt(
        FishComplete, CompletionItem("x", help=""), 3
    ),
    "fish_bool_true_help_none": lambda: _fmt(
        FishComplete, CompletionItem("x"), True
    ),
    "zsh_bool_true": lambda: _fmt(ZshComplete, CompletionItem("x", help="y"), True),
    "zsh_limit_3_help_none": lambda: _fmt(ZshComplete, CompletionItem("x"), 3),
    "ps_bool_true": lambda: _fmt(
        PowerShellComplete, CompletionItem("x", help="y"), True
    ),
    "ps_limit_3_help_empty": lambda: _fmt(
        PowerShellComplete, CompletionItem("x", help=""), 3
    ),

    # R6 None / empty help untouched
    "fish_limit_10_help_none": lambda: _fmt(FishComplete, CompletionItem("run"), 10),
    "fish_limit_10_help_empty": lambda: _fmt(
        FishComplete, CompletionItem("run", help=""), 10
    ),

    # R2 / R3 zsh and powershell
    "zsh_limit_30": lambda: _fmt(ZshComplete, CompletionItem("deploy", help=_LONG), 30),
    "zsh_limit_none": lambda: _fmt(ZshComplete, CompletionItem("deploy", help=_LONG)),
    "zsh_limit_12_colon_bracket": lambda: _fmt(
        ZshComplete, CompletionItem("opt", help="Set [mode]: fast or slow"), 12
    ),
    "zsh_newline_limit_6": lambda: _fmt(
        ZshComplete, CompletionItem("n", help="ab\ncd\nef"), 6
    ),
    "ps_limit_30": lambda: _fmt(
        PowerShellComplete, CompletionItem("deploy", help=_LONG), 30
    ),
    "ps_limit_none": lambda: _fmt(
        PowerShellComplete, CompletionItem("deploy", help=_LONG)
    ),
    "ps_limit_12_quotes": lambda: _fmt(
        PowerShellComplete, CompletionItem("q", help="It's a \"quoted\" `tick` text"), 12
    ),
    "ps_newline_limit_6": lambda: _fmt(
        PowerShellComplete, CompletionItem("n", help="ab\ncd\nef"), 6
    ),

    # R5 bash ignores setting
    "bash_limit_3_run": lambda: _fmt(
        BashComplete, CompletionItem("run", help="anything"), 3
    ),
    "bash_limit_none_run": lambda: _fmt(
        BashComplete, CompletionItem("run", help="anything")
    ),
    "bash_limit_true": lambda: _fmt(
        BashComplete, CompletionItem("run", help="anything"), True
    ),
    "bash_limit_10_long": lambda: _fmt(
        BashComplete, CompletionItem("run", help=_LONG), 10
    ),

    # R8 subclass isolation
    "subclass_short_fish": lambda: _fmt(
        _cls(FishComplete, 12), CompletionItem("deploy", help=_LONG)
    ) if False else _sub_fish_short(),
    "base_fish_unaffected_after_subclass": lambda: _sub_then_base(),
    "attr_shellcomplete_default": lambda: ShellComplete.help_max_length,
    "attr_fish_default": lambda: FishComplete.help_max_length,
    "attr_zsh_default": lambda: ZshComplete.help_max_length,
    "attr_ps_default": lambda: PowerShellComplete.help_max_length,
    "attr_bash_default": lambda: BashComplete.help_max_length,
    "instance_attr_subclass": lambda: _sub_instance_attr(),

    # R9 get_completions ordering and item fields
    "group_completions_limit_30": lambda: _group_result(FishComplete, 30),
    "group_completions_no_limit": lambda: _group_result(FishComplete),
    "group_completions_zsh_limit_20": lambda: _group_result(ZshComplete, 20),

    # truncate_text helper
    "tt_example_30": lambda: _tt(_LONG, 30),
    "tt_short_30": lambda: _tt("short", 30),
    "tt_abcdef_6": lambda: _tt("abcdef", 6),
    "tt_abcdef_4": lambda: _tt("abcdef", 4),
    "tt_abc_3_no_truncation": lambda: _tt("abc", 3),
    "tt_abcd_3_error": lambda: _tt("abcd", 3),
    "tt_empty_zero": lambda: _tt("", 0),
    "tt_newline_6": lambda: _tt("ab\ncd\nef", 6),
    "tt_newline_9": lambda: _tt("ab\ncd\nef", 9),
    "tt_unicode_8": lambda: _tt("héllo wörld", 8),
    "tt_limit_none": lambda: _tt("abc", None),
    "tt_limit_10_short_text": lambda: _tt("abcdefghij", 10),
    "tt_limit_2_long_text": lambda: _tt("x" * 10, 2),

    # shell_complete integration
    "shell_complete_fish": lambda: _shell_script("source_fish"),
    "shell_complete_zsh": lambda: _shell_script("source_zsh"),
    "shell_complete_bash": lambda: _shell_script("source_bash"),
}


def _sub_fish_short():
    class Short(FishComplete):
        help_max_length = 12

    inst = Short(click.Command("plain"), {}, "plain", "_PLAIN_COMPLETE")
    return inst.format_completion(CompletionItem("deploy", help=_LONG))


def _sub_then_base():
    class Short(FishComplete):
        help_max_length = 12

    base = FishComplete(click.Command("plain"), {}, "plain", "_PLAIN_COMPLETE")
    return base.format_completion(CompletionItem("deploy", help=_LONG))


def _sub_instance_attr():
    class Short(FishComplete):
        help_max_length = 20

    return (Short().help_max_length, FishComplete.help_max_length)


RELATIONS = [
    # R1 / R2: help within limit is unchanged, so matches None
    ("fish_default_no_limit", "fish_explicit_none", "same"),
    ("fish_help_exact_limit", "fish_default_no_limit", "different"),
    ("fish_limit_8_short_help", "fish_limit_10_help_none", "different"),
    ("tt_short_30", "tt_abcdef_6", "different"),
    ("tt_abc_3_no_truncation", "tt_abcd_3_error", "different"),
    ("tt_newline_9", "tt_newline_6", "different"),
    ("tt_newline_9", "tt_limit_none", "different"),

    # R5: bash ignores the setting
    ("bash_limit_3_run", "bash_limit_none_run", "same"),
    ("bash_limit_true", "bash_limit_none_run", "same"),
    ("bash_limit_10_long", "bash_limit_none_run", "different"),

    # R4: validation errors differ by kind
    ("fish_bool_true", "fish_limit_3_value", "different"),
    ("fish_bool_true", "fish_bool_false", "same"),
    ("zsh_bool_true", "ps_bool_true", "same"),

    # R6: None and empty help unaffected by limit
    ("fish_limit_10_help_none", "fish_limit_10_help_empty", "same"),
    ("fish_limit_10_help_none", "fish_default_no_limit", "different"),

    # R7: newline handling consistent across shells
    ("fish_newline_limit_6", "zsh_newline_limit_6", "different"),
    ("zsh_newline_limit_6", "ps_newline_limit_6", "different"),

    # R8: subclass isolation
    ("subclass_short_fish", "base_fish_unaffected_after_subclass", "different"),
    ("base_fish_unaffected_after_subclass", "fish_default_no_limit", "same"),
    ("attr_fish_default", "attr_zsh_default", "same"),
    ("attr_shellcomplete_default", "attr_fish_default", "same"),

    # R9: truncation changes only help, not value
    ("group_completions_no_limit", "group_completions_limit_30", "different"),

    # R10: shell_complete unchanged when no subclass
    ("shell_complete_fish", "shell_complete_fish", "same"),
    ("shell_complete_fish", "shell_complete_zsh", "different"),
]
