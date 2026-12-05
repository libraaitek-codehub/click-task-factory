import io

import click
from click.testing import CliRunner

from click.termui import parse_style_spec, secho
from click.types import StyleSpec


def _catch(fn):
    """Run fn and return ("ok", value) or ("error", exc_type, message)."""
    try:
        return ("ok", fn())
    except Exception as exc:  # record whatever happened
        return ("error", type(exc).__name__, str(exc))


def _p(spec):
    return _catch(lambda: parse_style_spec(spec))


def _keys(spec):
    return _catch(lambda: list(parse_style_spec(spec).keys()))


def _mutation():
    d = parse_style_spec("bold")
    d["dim"] = True
    return (d, parse_style_spec("bold"))


def _sec(message, **kwargs):
    """Call secho writing to a StringIO; return (outcome, bytes_written)."""
    buf = io.StringIO()
    outcome = _catch(lambda: secho(message, file=buf, **kwargs))
    return (outcome, buf.getvalue())


def _style_cmd(default=None, envvar=None):
    opt = click.Option(
        ["--style"], type=StyleSpec(), default=default, envvar=envvar
    )

    def callback(style):
        click.echo(repr(style))

    return click.Command("cli", params=[opt], callback=callback)


def _cli(args, default=None, envvar=None, env=None):
    res = CliRunner().invoke(
        _style_cmd(default, envvar), args, env=env or {}
    )
    return (res.exit_code, res.output)


def _convert(value):
    return _catch(lambda: StyleSpec().convert(value, None, None))


CASES = {
    # --- Rule 1: splitting, stripping, empty checks ---
    "empty_spec": lambda: _p(""),
    "spaces_only_spec": lambda: _p("   "),
    "comma_only_spec": lambda: _p(","),
    "trailing_comma": lambda: _p("bold,"),
    "leading_comma": lambda: _p(",bold"),
    "double_comma": lambda: _p("bold,,dim"),
    "empty_item_third": lambda: _p("bold,dim,"),
    "whitespace_only_item": lambda: _p("bold, ,dim"),
    "outer_and_inner_spaces": lambda: _p(" bold , fg=red "),
    "tab_is_not_stripped": lambda: _p("bold\t"),
    "space_around_equals": lambda: _p("fg = red"),

    # --- Rule 2: attribute items ---
    "all_attributes": lambda: _p(
        "bold,dim,italic,underline,overline,blink,reverse,strikethrough"
    ),
    "two_attributes": lambda: _p("bold,underline"),
    "capitalised_attribute": lambda: _p("Bold"),
    "negated_attribute": lambda: _p("no-bold"),
    "unknown_word": lambda: _p("sparkle"),

    # --- Rule 3: colours ---
    "fg_name": lambda: _p("fg=red"),
    "bg_bright_name": lambda: _p("bg=bright_white"),
    "all_sixteen_names_fg": lambda: _p(
        "fg=black"
    ),
    "fg_int_zero": lambda: _p("fg=0"),
    "bg_int_255": lambda: _p("bg=255"),
    "fg_int_15": lambda: _p("fg=15"),
    "fg_int_200_and_name": lambda: _p("fg=red,bg=200"),
    "fg_int_leading_zero": lambda: _p("fg=007"),
    "fg_int_plus_sign": lambda: _p("fg=+5"),
    "bg_int_256": lambda: _p("bg=256"),
    "fg_uppercase_name": lambda: _p("fg=Red"),
    "fg_empty_value": lambda: _p("fg="),
    "fg_value_with_space": lambda: _p("fg=light red"),
    "fg_value_with_equals": lambda: _p("fg=red=blue"),

    # --- Rule 4: unknown keys and attributes with '=' ---
    "size_key": lambda: _p("size=3"),
    "attribute_with_value": lambda: _p("bold=yes"),

    # --- Rule 5: duplicates ---
    "duplicate_attribute": lambda: _p("bold,bold"),
    "duplicate_fg_bad_value": lambda: _p("fg=red,fg=nope"),
    "duplicate_bg": lambda: _p("fg=red,bg=blue,bg=green"),

    # --- Rule 6: first error wins, order, fresh dicts ---
    "first_error_wins": lambda: _p("bogus,bold,,fg=zz"),
    "mutation_isolation": _mutation,
    "key_order_attr_first": lambda: _keys("bold,fg=red"),
    "key_order_colour_first": lambda: _keys("fg=red,bold"),
    "valid_full_spec": lambda: _p("bold,fg=bright_cyan,bg=17,underline"),

    # --- Rule 7: secho with style_spec ---
    "secho_spec_plain_colour": lambda: _sec(
        "x", style_spec="bold,fg=red", color=True
    ),
    "secho_explicit_equivalent": lambda: _sec(
        "x", bold=True, fg="red", color=True
    ),
    "secho_spec_overridden_by_explicit": lambda: _sec(
        "x", style_spec="bold,fg=red", fg="green", color=True
    ),
    "secho_spec_invalid_writes_nothing": lambda: _sec(
        "x", style_spec="fg=zz", color=True
    ),
    "secho_spec_bad_with_explicit": lambda: _sec(
        "x", style_spec="bogus", fg="red", color=True
    ),
    "secho_spec_no_colour_strips_ansi": lambda: _sec(
        "x", style_spec="bold,fg=red", color=False
    ),
    "secho_spec_nl_false": lambda: _sec(
        "x", style_spec="dim", color=True, nl=False
    ),
    "secho_explicit_overrides_attr_key": lambda: _sec(
        "x", style_spec="bold", bold=False, color=True
    ),
    "secho_explicit_bad_colour": lambda: _sec(
        "x", style_spec="bold", fg="nope", color=True
    ),

    # --- Rule 8: None vs empty style_spec ---
    "secho_no_spec": lambda: _sec("x", fg="red", color=True),
    "secho_spec_none": lambda: _sec(
        "x", style_spec=None, fg="red", color=True
    ),
    "secho_spec_empty_string": lambda: _sec(
        "x", style_spec="", color=True
    ),
    "secho_spec_spaces": lambda: _sec(
        "x", style_spec="   ", color=True
    ),

    # --- Rule 9: StyleSpec.convert and name ---
    "style_type_name": lambda: StyleSpec().name,
    "convert_valid": lambda: _convert("fg=red"),
    "convert_invalid_colour": lambda: _convert("fg=nope"),
    "convert_dict_rejected": lambda: _convert({"bold": True}),
    "convert_empty": lambda: _convert(""),

    # --- Rule 9/10: Option usage ---
    "option_valid_arg": lambda: _cli(["--style", "bold,fg=red"]),
    "option_invalid_arg": lambda: _cli(["--style", "fg=nope"]),
    "option_empty_arg": lambda: _cli(["--style", ""]),
    "option_default_invalid": lambda: _cli([], default="bold,bogus"),
    "option_default_valid": lambda: _cli([], default="fg=blue"),
    "option_default_none": lambda: _cli([], default=None),
    "option_envvar_valid": lambda: _cli([], envvar="STYLE", env={"STYLE": "dim"}),
    "option_envvar_invalid": lambda: _cli(
        [], envvar="STYLE", env={"STYLE": "size=3"}
    ),
    "option_arg_beats_envvar": lambda: _cli(
        ["--style", "fg=red"], envvar="STYLE", env={"STYLE": "dim"}
    ),
    "option_invalid_default_arg_overrides": lambda: _cli(
        ["--style", "underline"], default="bold,bogus"
    ),
}


RELATIONS = [
    # Stripping ASCII spaces does not change the parse result.
    ("parse_spaces_around", "parse_plain", "same"),
    ("key_order_attr_first", "key_order_colour_first", "different"),
    ("valid_full_spec", "fg_int_200_and_name", "different"),

    # Dict equality ignores order; these parse to equal dicts.
    ("secho_spec_plain_colour", "secho_explicit_equivalent", "same"),
    ("secho_spec_overridden_by_explicit", "secho_explicit_equivalent", "different"),

    # Explicit None style_spec is identical to not passing it.
    ("secho_spec_none", "secho_no_spec", "same"),
    ("secho_spec_empty_string", "secho_spec_none", "different"),
    ("secho_spec_spaces", "secho_spec_empty_string", "same"),

    # Error vs success differences.
    ("fg_name", "fg_empty_value", "different"),
    ("fg_uppercase_name", "fg_name", "different"),
    ("fg_int_leading_zero", "fg_int_zero", "different"),
    ("bold_eq_or_duplicate", "duplicate_attribute", "different")
    if False else ("duplicate_attribute", "all_attributes", "different"),
    ("empty_spec", "spaces_only_spec", "same"),
    ("trailing_comma", "leading_comma", "different"),

    # Option paths: argument and envvar carrying the same value agree.
    ("option_valid_arg", "option_envvar_valid", "different"),
    ("option_invalid_arg", "option_envvar_invalid", "same"),
    ("convert_invalid_colour", "option_invalid_arg", "same"),
    ("convert_valid", "option_valid_arg", "same"),
]
