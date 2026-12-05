import io

import pytest

import click
from click.testing import CliRunner


def _parse(spec):
    from click.termui import parse_style_spec

    return parse_style_spec(spec)


def _parse_error(spec):
    with pytest.raises(ValueError) as excinfo:
        _parse(spec)
    return str(excinfo.value)


ATTRIBUTES = [
    "bold",
    "dim",
    "italic",
    "underline",
    "overline",
    "blink",
    "reverse",
    "strikethrough",
]

COLOR_NAMES = [
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "magenta",
    "cyan",
    "white",
    "bright_black",
    "bright_red",
    "bright_green",
    "bright_yellow",
    "bright_blue",
    "bright_magenta",
    "bright_cyan",
    "bright_white",
]


# ---------------- R1: splitting, stripping, empty checks ----------------


def test_r1_blank_spec_message():
    for spec in ["", "   ", " "]:
        assert _parse_error(spec) == 'empty style spec<impossible>'


def test_r1_trailing_comma_position_after_last_item():
    assert _parse_error("dim,bold,") == "empty item at position 3"


def test_r1_whitespace_only_middle_item_is_empty():
    assert _parse_error("dim,   ,bold") == "empty item at position 2"


def test_r1_leading_comma_is_empty_item_one():
    assert _parse_error(",underline") == "empty item at position 1"


# ---------------- R2: attribute items ----------------


def test_r2_every_attribute_name_maps_to_true():
    for name in ATTRIBUTES:
        assert _parse(name) == {name: True}


def test_r2_attributes_combine_in_written_order():
    assert _parse("strikethrough , blink,overline") == {
        "strikethrough": True,
        "blink": True,
        "overline": True,
    }


def test_r2_unknown_word_reports_position_of_third_item():
    assert _parse_error("dim,overline,Strike") == (
        "unknown style item 'Strike' at position 3"
    )


def test_r2_uppercase_attribute_rejected():
    assert _parse_error("DIM") == "unknown style item 'DIM' at position 1"


# ---------------- R3: colour items ----------------


def test_r3_all_color_names_accepted_for_fg_and_bg():
    for name in COLOR_NAMES:
        assert _parse(f"fg={name}") == {"fg": name}
        assert _parse(f"bg={name}") == {"bg": name}


def test_r3_integer_boundaries_kept_as_int():
    result = _parse("fg=0,bg=255")
    assert result == {"fg": 0, "bg": 255}
    assert isinstance(result["fg"], int)
    assert isinstance(result["bg"], int)


def test_r3_rejects_bad_integer_forms():
    bad_values = ["256", "007", "+5", "-1", "1.5", "0x1f"]
    for value in bad_values:
        assert _parse_error(f"fg={value}") == (
            f"invalid color '{value}' for fg at position 1"
        )


def test_r3_bg_position_and_case_sensitivity():
    assert _parse_error("dim,bg=Bright_Red") == (
        "invalid color 'Bright_Red' for bg at position 2"
    )


# ---------------- R4: unknown keys and attribute with '=' ----------------


def test_r4_unknown_key_reports_whole_item():
    assert _parse_error("colour=red") == (
        "unknown style item 'colour=red' at position 1"
    )


def test_r4_attribute_name_with_equals_rejected():
    assert _parse_error("dim=1,bold") == "unknown style item 'dim=1' at position 1"


def test_r4_unknown_key_checked_before_value():
    assert _parse_error("size=huge") == "unknown style item 'size=huge' at position 1"


# ---------------- R5: duplicates ----------------


def test_r5_duplicate_attribute_reports_repeat_position():
    assert _parse_error("dim,bold,dim") == "duplicate item 'dim' at position 3"


def test_r5_duplicate_colour_key_reported_before_bad_value():
    assert _parse_error("fg=red,bg=blue,fg=blue") == (
        "duplicate item 'fg' at position 3"
    )


# ---------------- R3 and R5 together ----------------


def test_r3_r5_duplicate_bg_reported_before_empty_value():
    assert _parse_error("bg=blue,bg=") == "duplicate item 'bg' at position 2"


# ---------------- R6: first error, order, fresh dicts ----------------


def test_r6_first_error_is_the_only_one_reported():
    assert _parse_error("dim,fg=zz,,bogus") == (
        "invalid color 'zz' for fg at position 2"
    )


def test_r6_returned_keys_keep_written_order():
    result = _parse("fg=red,bold,dim,bg=7")
    assert list(result.keys()) == ["fg", "bold", "dim", "bg"]
    assert result["bg"] == 7


def test_r6_each_call_returns_fresh_dict():
    first = _parse("underline")
    first["dim"] = True
    assert _parse("underline") == {"underline": True}
    assert _parse("underline") is not _parse("underline")


# ---------------- R7: secho style_spec ----------------


def test_r7_spec_merged_with_explicit_override_matches_explicit_call():
    spec_buf = io.StringIO()
    explicit_buf = io.StringIO()
    click.secho("x", style_spec="bold,fg=red", fg="green", color=True, file=spec_buf)
    click.secho("x", bold=True, fg="green", color=True, file=explicit_buf)
    assert spec_buf.getvalue() == explicit_buf.getvalue()
    assert spec_buf.getvalue() != ""


def test_r7_non_overridden_spec_keys_are_kept():
    spec_buf = io.StringIO()
    explicit_buf = io.StringIO()
    click.secho(
        "x", style_spec="underline,bg=blue", fg="green", color=True, file=spec_buf
    )
    click.secho("x", underline=True, bg="blue", fg="green", color=True, file=explicit_buf)
    assert spec_buf.getvalue() == explicit_buf.getvalue()


def test_r7_parse_error_propagates_and_writes_nothing():
    buf = io.StringIO()
    with pytest.raises(ValueError) as excinfo:
        click.secho("x", style_spec="fg=zz", file=buf)
    assert str(excinfo.value) == "invalid color 'zz' for fg at position 1"
    assert buf.getvalue() == ""


def test_r7_color_false_strips_ansi_from_merged_styles():
    buf = io.StringIO()
    click.secho("x", style_spec="bold,fg=red", color=False, file=buf)
    assert buf.getvalue() == "x\n"


# ---------------- R8: None versus empty spec ----------------


def test_r8_none_style_spec_behaves_like_plain_secho():
    spec_buf = io.StringIO()
    plain_buf = io.StringIO()
    click.secho("x", fg="red", style_spec=None, color=True, file=spec_buf)
    click.secho("x", fg="red", color=True, file=plain_buf)
    assert spec_buf.getvalue() == plain_buf.getvalue()




def test_r8_empty_string_spec_raises_and_writes_nothing():
    buf = io.StringIO()
    with pytest.raises(ValueError) as excinfo:
        click.secho("x", style_spec="", file=buf)
    assert str(excinfo.value) == "empty style spec"
    assert buf.getvalue() == ""


# ---------------- R9: StyleSpec ParamType ----------------


def test_r9_type_name_is_style_spec():
    from click.types import StyleSpec

    assert StyleSpec().name == "style spec"


def test_r9_convert_returns_parsed_dict():
    from click.types import StyleSpec

    assert StyleSpec().convert("dim,fg=blue", None, None) == {"dim": True, "fg": "blue"}


def test_r9_convert_failure_reports_parser_message_in_option():
    from click.types import StyleSpec

    @click.command()
    @click.option("--style", type=StyleSpec())
    def cli(style):
        click.echo(repr(style))

    result = CliRunner().invoke(cli, ["--style", "fg=nope"])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--style': invalid color 'nope' for fg at position 1"
        in result.output.splitlines()
    )


def test_r9_dict_value_is_rejected():
    from click.types import StyleSpec

    with pytest.raises(click.BadParameter) as excinfo:
        StyleSpec().convert({"bold": True}, None, None)
    assert str(excinfo.value) == "expected a style spec string"


# ---------------- R10: default and envvar validation ----------------


def test_r10_invalid_default_fails_at_parse_time():
    from click.types import StyleSpec

    @click.command()
    @click.option("--style", type=StyleSpec(), default="bold,bogus")
    def cli(style):
        click.echo(repr(style))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--style': unknown style item 'bogus' at position 2"
        in result.output.splitlines()
    )


def test_r10_valid_default_is_converted_to_dict():
    from click.types import StyleSpec

    @click.command()
    @click.option("--style", type=StyleSpec(), default="fg=red,bold")
    def cli(style):
        click.echo(repr(style))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "{'fg': 'red', 'bold': True}"


def test_r10_invalid_envvar_is_validated():
    from click.types import StyleSpec

    @click.command()
    @click.option("--style", type=StyleSpec(), envvar="STYLE_SPEC_TEST_VAR")
    def cli(style):
        click.echo(repr(style))

    result = CliRunner().invoke(
        cli, [], env={"STYLE_SPEC_TEST_VAR": "fg=nope"}
    )
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--style': invalid color 'nope' for fg at position 1"
        in result.output.splitlines()
    )


def test_r10_none_default_stays_none():
    from click.types import StyleSpec

    @click.command()
    @click.option("--style", type=StyleSpec(), default=None)
    def cli(style):
        click.echo(repr(style))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "None\n"
