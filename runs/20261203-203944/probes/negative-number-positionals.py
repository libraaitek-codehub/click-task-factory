import click
from click.testing import CliRunner


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _invoke(cmd, args, setting=None):
    """Invoke cmd; pass allow_negative_numbers as a main() extra only if given."""
    extra = {} if setting is None else {"allow_negative_numbers": setting}
    res = CliRunner().invoke(cmd, args, **extra)
    return (res.exit_code, res.output)


def _pos_x(context_settings=None):
    @click.command(context_settings=context_settings)
    @click.argument("x")
    def cli(x):
        click.echo(repr(x))
    return cli


def _pos_ab():
    @click.command()
    @click.argument("a")
    @click.argument("b")
    def cli(a, b):
        click.echo(f"{a!r} {b!r}")
    return cli


def _one_flag():
    # exact option "-1" plus a required positional x
    @click.command()
    @click.option("-1", "one", is_flag=True)
    @click.argument("x")
    def cli(one, x):
        click.echo(f"{one} {x!r}")
    return cli


def _flags12():
    @click.command()
    @click.option("-1", "one", is_flag=True)
    @click.option("-2", "two", is_flag=True)
    def cli(one, two):
        click.echo(f"{one} {two}")
    return cli


def _flags_abc():
    @click.command()
    @click.option("-a", is_flag=True)
    @click.option("-b", is_flag=True)
    @click.option("-c", is_flag=True)
    def cli(a, b, c):
        click.echo(f"{a} {b} {c}")
    return cli


def _offset_opt():
    @click.command()
    @click.option("--offset", type=float)
    @click.argument("x", required=False)
    def cli(offset, x):
        click.echo(f"{offset!r} {x!r}")
    return cli


def _int_opt():
    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        click.echo(repr(n))
    return cli


def _no_args():
    @click.command()
    def cli():
        click.echo("ok")
    return cli


def _group():
    @click.group()
    def cli():
        pass

    @cli.command("run")
    def run():
        click.echo("ran")

    return cli


def _group_with_sub(sub_settings=None):
    @click.group()
    def cli():
        pass

    @cli.command("sub", context_settings=sub_settings)
    @click.argument("x")
    def sub(x):
        click.echo(repr(x))

    return cli


def _ctx_value(parent_value=None, child_value=None, has_parent=True):
    root = None
    if has_parent:
        root = click.Context(click.Command("a"), allow_negative_numbers=parent_value)
    kwargs = {"allow_negative_numbers": child_value}
    if has_parent:
        kwargs["parent"] = root
    return click.Context(click.Command("b"), **kwargs).allow_negative_numbers


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------

CASES = {
    # Rule 1: context resolution
    "ctx_root_default": lambda: click.Context(click.Command("c")).allow_negative_numbers,
    "ctx_inherit_true": lambda: _ctx_value(parent_value=True, child_value=None),
    "ctx_override_false_over_true": lambda: _ctx_value(parent_value=True, child_value=False),
    "ctx_override_true_over_false": lambda: _ctx_value(parent_value=False, child_value=True),
    "ctx_inherit_false_parent": lambda: _ctx_value(parent_value=False, child_value=None),
    "ctx_grandchild_inherits": lambda: (
        lambda root: click.Context(
            click.Command("leaf"),
            parent=click.Context(click.Command("mid"), parent=root),
        ).allow_negative_numbers
    )(click.Context(click.Command("a"), allow_negative_numbers=True)),

    # Rule 2: negative-number positional tokens
    "pos_int_on": lambda: _invoke(_pos_x(), ["-3"], True),
    "pos_int_off": lambda: _invoke(_pos_x(), ["-3"], False),
    "pos_decimal_on": lambda: _invoke(_pos_x(), ["-0.5"], True),
    "pos_decimal_off": lambda: _invoke(_pos_x(), ["-0.5"], False),
    "pos_multi_decimal_on": lambda: _invoke(_pos_x(), ["-10.25"], True),
    "pos_zero_on": lambda: _invoke(_pos_x(), ["-0"], True),
    "pos_leading_zeros_on": lambda: _invoke(_pos_x(), ["-007.50"], True),
    "pos_big_int_on": lambda: _invoke(_pos_x(), ["-12345678901234567890"], True),
    "pos_via_context_settings_true": lambda: _invoke(_pos_x({"allow_negative_numbers": True}), ["-3"]),
    "pos_via_context_settings_false": lambda: _invoke(_pos_x({"allow_negative_numbers": False}), ["-3"]),

    # Rule 3: exact option names take precedence
    "exact_option_one_on": lambda: _invoke(_one_flag(), ["-1"], True),
    "exact_option_one_with_x_on": lambda: _invoke(_one_flag(), ["-1", "5"], True),
    "exact_option_not_matched_neg2_on": lambda: _invoke(_one_flag(), ["-2"], True),
    "exact_option_not_matched_neg2_off": lambda: _invoke(_one_flag(), ["-2"], False),

    # Rule 4: non-matching tokens unaffected
    "cluster_12_on": lambda: _invoke(_flags12(), ["-12"], True),
    "cluster_12_off": lambda: _invoke(_flags12(), ["-12"], False),
    "trailing_dot_on": lambda: _invoke(_flags12(), ["-1."], True),
    "trailing_dot_off": lambda: _invoke(_flags12(), ["-1."], False),
    "leading_dot_on": lambda: _invoke(_pos_x(), ["-.5"], True),
    "exponent_on": lambda: _invoke(_pos_x(), ["-1e5"], True),
    "plus_sign_on": lambda: _invoke(_pos_x(), ["-+1"], True),
    "comma_decimal_on": lambda: _invoke(_pos_x(), ["-1,5"], True),
    "short_cluster_abc_on": lambda: _invoke(_flags_abc(), ["-abc"], True),
    "short_cluster_abc_off": lambda: _invoke(_flags_abc(), ["-abc"], False),

    # Rule 5: option values following an option
    "offset_space_on": lambda: _invoke(_offset_opt(), ["--offset", "-2.5"], True),
    "offset_space_off": lambda: _invoke(_offset_opt(), ["--offset", "-2.5"], False),
    "offset_eq_on": lambda: _invoke(_offset_opt(), ["--offset=-2.5"], True),
    "offset_eq_off": lambda: _invoke(_offset_opt(), ["--offset=-2.5"], False),
    "offset_then_positional_on": lambda: _invoke(_offset_opt(), ["--offset", "-2.5", "7"], True),
    "int_option_neg_value_on": lambda: _invoke(_int_opt(), ["--n", "-3"], True),

    # Rule 6: '--' separator
    "dd_after_on": lambda: _invoke(_pos_ab(), ["--", "-1", "-2"], True),
    "dd_after_off": lambda: _invoke(_pos_ab(), ["--", "-1", "-2"], False),
    "dd_before_on": lambda: _invoke(_pos_ab(), ["-1", "--", "-2"], True),
    "dd_single_on": lambda: _invoke(_pos_x(), ["--", "-3"], True),

    # Rule 7: extra argument errors
    "extra_arg_on": lambda: _invoke(_pos_x(), ["1", "-2"], True),
    "extra_noargs_on": lambda: _invoke(_no_args(), ["-3"], True),
    "extra_noargs_off": lambda: _invoke(_no_args(), ["-3"], False),
    "two_negatives_one_arg_on": lambda: _invoke(_pos_x(), ["-3", "-0.5"], True),

    # Rule 8: groups
    "group_neg_before_sub_on": lambda: _invoke(_group(), ["-3", "run"], True),
    "group_sub_inherit_on": lambda: _invoke(_group_with_sub(), ["sub", "-3"], True),
    "group_sub_inherit_off": lambda: _invoke(_group_with_sub(), ["sub", "-3"], False),
    "group_sub_explicit_false_under_true": lambda: _invoke(
        _group_with_sub({"allow_negative_numbers": False}), ["sub", "-3"], True
    ),
    "group_sub_explicit_true_under_false": lambda: _invoke(
        _group_with_sub({"allow_negative_numbers": True}), ["sub", "-3"], False
    ),

    # Rule 9: per-invocation, not stored on Command
    "reuse_on_then_off": lambda: (
        lambda cmd: (_invoke(cmd, ["-3"], True), _invoke(cmd, ["-3"], False))
    )(_pos_x()),
    "reuse_off_then_on": lambda: (
        lambda cmd: (_invoke(cmd, ["-3"], False), _invoke(cmd, ["-3"], True))
    )(_pos_x()),

    # Rule 10: help output
    "help_on": lambda: _invoke(_pos_x(), ["--help"], True),
    "help_off": lambda: _invoke(_pos_x(), ["--help"], False),

    # Additional invalid / boundary inputs
    "pos_missing_on": lambda: _invoke(_pos_x(), [], True),
    "double_dash_long_on": lambda: _invoke(_pos_x(), ["--3"], True),
    "decimal_trailing_dot_pos_on": lambda: _invoke(_pos_x(), ["-3."], True),
}


# ---------------------------------------------------------------------------
# Metamorphic relations: (case_a, case_b, "same" | "different")
# ---------------------------------------------------------------------------

RELATIONS = [
    # Positional value equals '--'-protected value
    ("pos_int_on", "dd_single_on", "same"),
    # Setting off vs on for '--'-protected tokens
    ("dd_after_on", "dd_after_off", "same"),
    # Setting changes meaning of a bare negative number
    ("pos_int_on", "pos_int_off", "different"),
    ("pos_decimal_on", "pos_decimal_off", "different"),
    # Help is unchanged by the setting
    ("help_on", "help_off", "same"),
    # Non-matching tokens are unaffected
    ("cluster_12_on", "cluster_12_off", "same"),
    ("trailing_dot_on", "trailing_dot_off", "same"),
    ("short_cluster_abc_on", "short_cluster_abc_off", "same"),
    # Option values consumed the same way with setting on or off
    ("offset_space_on", "offset_space_off", "same"),
    ("offset_eq_on", "offset_eq_off", "same"),
    # Exact option name still wins; non-option negative number differs
    ("exact_option_not_matched_neg2_on", "exact_option_not_matched_neg2_off", "different"),
    # Extra-argument error vs no-such-option error are different outcomes
    ("extra_noargs_on", "extra_noargs_off", "different"),
    # Subcommand explicit setting overrides inherited setting
    ("group_sub_inherit_on", "group_sub_explicit_false_under_true", "different"),
    ("group_sub_inherit_on", "group_sub_inherit_off", "different"),
    # Context-settings route and kwarg route are equivalent
    ("pos_via_context_settings_true", "pos_int_on", "same"),
    # Context resolution relations
    ("ctx_inherit_true", "ctx_override_false_over_true", "different"),
    ("ctx_root_default", "ctx_inherit_false_parent", "same"),
    ("ctx_grandchild_inherits", "ctx_inherit_true", "same"),
]
