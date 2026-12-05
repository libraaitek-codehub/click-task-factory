import contextlib
import io
import os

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

_CLI = click.Command("tool")
_UNSET = object()
_COMP_ENV = {"COMP_WORDS": "tool ", "COMP_CWORD": "1"}
DEPLOY_HELP = "Deploy the application to every configured environment"
DEPLOY = CompletionItem("deploy", help=DEPLOY_HELP)


def _safe(fn):
    """Record either the return value or the exception type and message."""
    try:
        return ("ok", fn())
    except Exception as exc:  # noqa: BLE001
        return ("raised", type(exc).__name__, str(exc))


def _instance(cls, hml=_UNSET):
    obj = cls(_CLI, {}, "tool", "_TOOL_COMPLETE")
    if hml is not _UNSET:
        obj.help_max_length = hml
    return obj


def _run_complete(cls, items, hml=_UNSET, instance_hml=_UNSET):
    ns = {"get_completions": lambda self, args, incomplete: list(items)}
    if hml is not _UNSET:
        ns["help_max_length"] = hml
    Sub = type("Sub", (cls,), ns)
    obj = Sub(_CLI, {}, "tool", "_TOOL_COMPLETE")
    if instance_hml is not _UNSET:
        obj.help_max_length = instance_hml
    old = {k: os.environ.get(k) for k in _COMP_ENV}
    os.environ.update(_COMP_ENV)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            ret = obj.complete()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return (ret, buf.getvalue())


def _script(instruction):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ret = shell_complete(_CLI, {}, "tool", "_TOOL_COMPLETE", instruction)
    return (ret, buf.getvalue())


class ShortFish(FishComplete):
    help_max_length = 12


class BadZsh(ZshComplete):
    help_max_length = 3


CASES = {
    # R1: default and disabled behaviour
    "shell_default_is_none": lambda: _safe(lambda: ShellComplete.help_max_length),
    "fish_default_example": lambda: _safe(lambda: _instance(FishComplete).format_completion(DEPLOY)),
    "fish_hml_none_explicit": lambda: _safe(lambda: _instance(FishComplete, None).format_completion(DEPLOY)),
    "bash_complete_default": lambda: _safe(lambda: _run_complete(BashComplete, [CompletionItem("run", help="anything")])),
    # R5: bash ignores the setting
    "bash_complete_hml3": lambda: _safe(lambda: _run_complete(BashComplete, [CompletionItem("run", help="anything")], hml=3)),
    "bash_complete_hml_true": lambda: _safe(lambda: _run_complete(BashComplete, [CompletionItem("run", help="anything")], hml=True)),
    "bash_format_hml3": lambda: _safe(lambda: _instance(BashComplete, 3).format_completion(DEPLOY)),
    # R2: truncate_text
    "truncate_long": lambda: _safe(lambda: truncate_text(DEPLOY_HELP, 30)),
    "truncate_short": lambda: _safe(lambda: truncate_text("short", 30)),
    "truncate_exact": lambda: _safe(lambda: truncate_text("abcdef", 6)),
    "truncate_limit4": lambda: _safe(lambda: truncate_text("abcdef", 4)),
    "truncate_limit3_needed": lambda: _safe(lambda: truncate_text("abcdef", 3)),
    "truncate_limit3_fits": lambda: _safe(lambda: truncate_text("ab", 3)),
    "truncate_limit_none": lambda: _safe(lambda: truncate_text("abc", None)),
    "truncate_empty": lambda: _safe(lambda: truncate_text("", 4)),
    "truncate_unicode": lambda: _safe(lambda: truncate_text("\u00e9" * 7, 5)),
    "truncate_float_limit": lambda: _safe(lambda: truncate_text("abcdefgh", 5.0)),
    # R7: newlines count as characters
    "truncate_newline_6": lambda: _safe(lambda: truncate_text("ab\ncd\nef", 6)),
    "truncate_newline_9": lambda: _safe(lambda: truncate_text("ab\ncd\nef", 9)),
    # R3: shell formatting with truncation
    "zsh_hml10_deploy": lambda: _safe(lambda: _instance(ZshComplete, 10).format_completion(DEPLOY)),
    "ps_hml12_deploy": lambda: _safe(lambda: _instance(PowerShellComplete, 12).format_completion(DEPLOY)),
    "fish_hml30_example": lambda: _safe(lambda: _instance(FishComplete, 30).format_completion(DEPLOY)),
    "fish_hml4_truncate_abcdef": lambda: _safe(lambda: _instance(FishComplete, 4).format_completion(CompletionItem("x", help="abcdef"))),
    "fish_help_exact_limit": lambda: _safe(lambda: _instance(FishComplete, 30).format_completion(CompletionItem("x", help="x" * 30))),
    "fish_help_one_over": lambda: _safe(lambda: _instance(FishComplete, 30).format_completion(CompletionItem("x", help="x" * 31))),
    "fish_newline_hml6": lambda: _safe(lambda: _instance(FishComplete, 6).format_completion(CompletionItem("x", help="ab\ncd\nef"))),
    "fish_newline_hml9": lambda: _safe(lambda: _instance(FishComplete, 9).format_completion(CompletionItem("x", help="ab\ncd\nef"))),
    "ps_newline_hml6": lambda: _safe(lambda: _instance(PowerShellComplete, 6).format_completion(CompletionItem("x", help="ab\ncd\nef"))),
    "zsh_colon_hml10": lambda: _safe(lambda: _instance(ZshComplete, 10).format_completion(CompletionItem("x", help="a:b:c:d:e:f:g"))),
    "zsh_colon_fits": lambda: _safe(lambda: _instance(ZshComplete, 10).format_completion(CompletionItem("x", help="a:b:c"))),
    # R4: validation
    "fish_hml_true_format": lambda: _safe(lambda: _instance(FishComplete, True).format_completion(DEPLOY)),
    "fish_hml_false_format": lambda: _safe(lambda: _instance(FishComplete, False).format_completion(DEPLOY)),
    "fish_hml_float_format": lambda: _safe(lambda: _instance(FishComplete, 20.0).format_completion(DEPLOY)),
    "fish_hml_str_format": lambda: _safe(lambda: _instance(FishComplete, "20").format_completion(DEPLOY)),
    "ps_hml_true_no_help": lambda: _safe(lambda: _instance(PowerShellComplete, True).format_completion(CompletionItem("x"))),
    "zsh_hml_str_no_help": lambda: _safe(lambda: _instance(ZshComplete, "x").format_completion(CompletionItem("x"))),
    "fish_hml3_no_help": lambda: _safe(lambda: _instance(FishComplete, 3).format_completion(CompletionItem("x"))),
    "fish_hml4_no_help": lambda: _safe(lambda: _instance(FishComplete, 4).format_completion(CompletionItem("x"))),
    "fish_hml2_empty_help": lambda: _safe(lambda: _instance(FishComplete, 2).format_completion(CompletionItem("x", help=""))),
    "zsh_hml3_empty_help": lambda: _safe(lambda: _instance(ZshComplete, 3).format_completion(CompletionItem("x", help=""))),
    # R6: empty help is never altered
    "fish_hml10_run_no_help": lambda: _safe(lambda: _instance(FishComplete, 10).format_completion(CompletionItem("run"))),
    "fish_hml10_run_empty_help": lambda: _safe(lambda: _instance(FishComplete, 10).format_completion(CompletionItem("run", help=""))),
    # R11: validation only when formatter is invoked
    "fish_complete_empty_hml3": lambda: _safe(lambda: _run_complete(FishComplete, [], hml=3)),
    "fish_complete_empty_none": lambda: _safe(lambda: _run_complete(FishComplete, [])),
    "zsh_complete_empty_hml_true": lambda: _safe(lambda: _run_complete(ZshComplete, [], hml=True)),
    "zsh_complete_item_hml3": lambda: _safe(lambda: _run_complete(ZshComplete, [CompletionItem("x")], hml=3)),
    "bad_zsh_complete_empty": lambda: _safe(lambda: _run_complete(BadZsh, [])),
    "bad_zsh_complete_item": lambda: _safe(lambda: _run_complete(BadZsh, [CompletionItem("x")])),
    # R9 and R10: complete() output and ordering
    "fish_complete_deploy_none": lambda: _safe(lambda: _run_complete(FishComplete, [DEPLOY])),
    "fish_complete_deploy_hml30": lambda: _safe(lambda: _run_complete(FishComplete, [DEPLOY], hml=30)),
    "fish_multi_order_hml8": lambda: _safe(lambda: _run_complete(
        FishComplete,
        [CompletionItem("a", type="dir", help="long description here"), CompletionItem("b", help="x")],
        hml=8,
    )),
    "fish_multi_order_none": lambda: _safe(lambda: _run_complete(
        FishComplete,
        [CompletionItem("a", type="dir", help="long description here"), CompletionItem("b", help="x")],
    )),
    "shell_complete_fish_script": lambda: _safe(lambda: _script("source_fish")),
    "shell_complete_zsh_script": lambda: _safe(lambda: _script("source_zsh")),
    # R8: subclass class attribute
    "short_fish_attr": lambda: _safe(lambda: ShortFish().help_max_length),
    "short_fish_format": lambda: _safe(lambda: ShortFish(_CLI, {}, "tool", "_TOOL_COMPLETE").format_completion(
        CompletionItem("a", help="0123456789abcdef"))),
    "fish_base_attr_after_subclass": lambda: _safe(lambda: FishComplete.help_max_length),
    "zsh_unaffected_by_fish_subclass": lambda: _safe(lambda: _instance(ZshComplete).format_completion(DEPLOY)),
    # R12: instance attribute overrides
    "instance_override_fish12": lambda: _safe(lambda: _run_and_format_instance(12)),
    "instance_override_class_unchanged": lambda: _safe(lambda: _class_after_instance_set()),
    "instance_override_other_instance": lambda: _safe(lambda: _other_instance_after_set()),
    "instance_reset_none": lambda: _safe(lambda: _reset_instance_to_none()),
    "instance_invalid_assign_format": lambda: _safe(lambda: _instance(FishComplete, 3).format_completion(DEPLOY)),
    "complete_instance_hml12": lambda: _safe(lambda: _run_complete(FishComplete, [DEPLOY], instance_hml=12)),
}


def _run_and_format_instance(n):
    f = _instance(FishComplete)
    f.help_max_length = n
    return f.format_completion(CompletionItem("a", help="0123456789abcdef"))


def _class_after_instance_set():
    f = _instance(FishComplete)
    f.help_max_length = 12
    return FishComplete.help_max_length


def _other_instance_after_set():
    f1 = _instance(FishComplete)
    f1.help_max_length = 12
    f2 = _instance(FishComplete)
    return f2.format_completion(DEPLOY)


def _reset_instance_to_none():
    f = _instance(FishComplete)
    f.help_max_length = 12
    f.help_max_length = None
    return f.format_completion(DEPLOY)


RELATIONS = [
    # R1 and R5: bash output independent of the setting
    ("bash_complete_hml3", "bash_complete_default", "same"),
    ("bash_complete_hml_true", "bash_complete_default", "same"),
    # R1: explicit None equals default
    ("fish_hml_none_explicit", "fish_default_example", "same"),
    # R6: None and '' help behave identically
    ("fish_hml10_run_no_help", "fish_hml10_run_empty_help", "same"),
    # R4: validation errors are identical for identical bad values
    ("fish_hml_true_format", "fish_hml_false_format", "same"),
    ("fish_hml3_no_help", "fish_hml2_empty_help", "same"),
    ("zsh_complete_item_hml3", "bad_zsh_complete_item", "same"),
    # R11: empty result never raises, regardless of value
    ("fish_complete_empty_hml3", "fish_complete_empty_none", "same"),
    ("zsh_complete_empty_hml_true", "bad_zsh_complete_empty", "same"),
    # R8 and R12: subclass and instance overrides match on the same input
    ("short_fish_format", "instance_override_fish12", "same"),
    ("instance_reset_none", "fish_default_example", "same"),
    ("instance_override_other_instance", "fish_default_example", "same"),
    ("fish_base_attr_after_subclass", "shell_default_is_none", "same"),
    ("zsh_unaffected_by_fish_subclass", "zsh_hml10_deploy", "different"),
    # R3 and R7: truncation boundaries and newlines
    ("fish_help_exact_limit", "fish_help_one_over", "different"),
    ("fish_newline_hml9", "fish_newline_hml6", "different"),
    # R9: truncation changes the output
    ("fish_complete_deploy_hml30", "fish_complete_deploy_none", "different"),
    ("fish_multi_order_hml8", "fish_multi_order_none", "different"),
]
