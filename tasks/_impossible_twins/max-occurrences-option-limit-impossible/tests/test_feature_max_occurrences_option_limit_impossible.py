import click
import pytest
from click.testing import CliRunner


def _lines(result):
    return result.output.splitlines()


# ---------------------------------------------------------------- R1

def test_r1_zero_rejected_at_decoration():
    with pytest.raises(ValueError) as excinfo:
        click.Option(["-v"], count=True, max_occurrences=0)
    assert str(excinfo.value) == 'max_occurrences must be at least 1.<impossible>'


def test_r1_non_int_values_rejected():
    for bad in (True, False, "2", 2.0):
        with pytest.raises(TypeError) as excinfo:
            click.Option(["-v"], count=True, max_occurrences=bad)
        assert str(excinfo.value) == "max_occurrences must be an integer."


def test_r1_negative_rejected_with_value_error():
    with pytest.raises(ValueError) as excinfo:
        click.Option(["-v"], max_occurrences=-2)
    assert str(excinfo.value) == "max_occurrences must be at least 1."


def test_r1_none_and_positive_ints_accepted():
    for value in (None, 1, 7):
        opt = click.Option(["-v"], count=True, max_occurrences=value)
        assert opt.name == "v"


# ---------------------------------------------------------------- R2

def test_r2_argument_rejects_nargs_variadic():
    with pytest.raises(TypeError) as excinfo:
        click.Argument(["files"], nargs=-1, max_occurrences=2)
    assert str(excinfo.value) == "Argument does not support max_occurrences."


def test_r2_argument_rejects_single_value():
    with pytest.raises(TypeError) as excinfo:
        click.Argument(["name"], max_occurrences=1)
    assert str(excinfo.value) == "Argument does not support max_occurrences."


# ---------------------------------------------------------------- R3

def test_r3_cluster_letters_each_count():
    seen = {}

    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=5)
    def cli(verbose):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("verbose")
        seen["val"] = verbose

    result = CliRunner().invoke(cli, ["-vvv", "--verbose", "-v"])
    assert result.exit_code == 0
    assert seen["occ"] == 5
    assert seen["val"] == 5


def test_r3_tokens_after_double_dash_not_counted():
    seen = {}

    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=3)
    @click.argument("rest", nargs=-1)
    def cli(verbose, rest):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("verbose")
        seen["rest"] = rest

    result = CliRunner().invoke(cli, ["-vvv", "--", "-v"])
    assert result.exit_code == 0
    assert seen["occ"] == 3
    assert seen["rest"] == ("-v",)


def test_r3_nargs_two_is_one_occurrence():
    seen = {}

    @click.command()
    @click.option("-p", nargs=2, max_occurrences=1)
    def cli(p):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("p")
        seen["val"] = p

    result = CliRunner().invoke(cli, ["-p", "x", "y"])
    assert result.exit_code == 0
    assert seen["occ"] == 1
    assert seen["val"] == ("x", "y")


def test_r3_long_equals_and_alias_both_count():
    seen = {}

    @click.command()
    @click.option("--name", "-n", max_occurrences=2)
    def cli(name):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("name")
        seen["val"] = name

    result = CliRunner().invoke(cli, ["--name=a", "-n", "b"])
    assert result.exit_code == 0
    assert seen["occ"] == 2
    assert seen["val"] == "b"


# ---------------------------------------------------------------- R4

def test_r4_error_uses_first_declared_name_short_first():
    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    def cli(verbose):
        click.echo(verbose)

    result = CliRunner().invoke(cli, ["-vv", "--verbose"])
    assert result.exit_code == 2
    assert "Error: Option '-v' may be given at most 2 times." in _lines(result)


def test_r4_error_uses_first_declared_name_long_first():
    @click.command()
    @click.option("--name", "-n", max_occurrences=2)
    def cli(name):
        click.echo(name)

    result = CliRunner().invoke(cli, ["-n", "a", "-n", "b", "--name=c"])
    assert result.exit_code == 2
    assert "Error: Option '--name' may be given at most 2 times." in _lines(result)


def test_r4_limit_boundary_allowed_then_exceeded():
    @click.command()
    @click.option("-q", "--quiet", count=True, max_occurrences=3)
    def cli(quiet):
        click.echo(quiet)

    runner = CliRunner()
    ok = runner.invoke(cli, ["-qq", "-q"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "3"

    bad = runner.invoke(cli, ["-qq", "-q", "-q"])
    assert bad.exit_code == 2
    assert "Error: Option '-q' may be given at most 3 times." in _lines(bad)


# ---------------------------------------------------------------- R5


def _limited(**extra):
    @click.command()
    @click.option("-x", max_occurrences=1, **extra)
    def cli(x):
        click.echo(f"x={x}")

    return cli


def test_r5_overflow_wins_over_an_earlier_help_option():
    result = CliRunner().invoke(_limited(required=True), ["--help", "-x", "1", "-x", "2"])
    assert result.exit_code == 2
    assert "Error: Option '-x' may be given at most 1 times." in _lines(result)
    assert "Show this message and exit." not in result.output  # help was not shown


def test_r5_earlier_unknown_option_wins_over_a_later_overflow():
    result = CliRunner().invoke(_limited(), ["--bogus", "-x", "1", "-x", "2"])
    assert result.exit_code == 2
    assert "Error: No such option '--bogus'." in _lines(result)
    assert "may be given at most" not in result.output


def test_r5_overflow_wins_over_a_later_unknown_option():
    result = CliRunner().invoke(_limited(), ["-x", "1", "-x", "2", "--bogus"])
    assert result.exit_code == 2
    assert "Error: Option '-x' may be given at most 1 times." in _lines(result)


def test_r5_overflow_comes_before_type_conversion_and_callbacks():
    seen = []

    @click.command()
    @click.option("-x", type=int, max_occurrences=1, callback=lambda c, p, v: seen.append(v) or v)
    def cli(x):
        click.echo(f"x={x}")

    result = CliRunner().invoke(cli, ["-x", "not-a-number", "-x", "2"])
    assert result.exit_code == 2
    assert "Error: Option '-x' may be given at most 1 times." in _lines(result)
    assert "Invalid value" not in result.output
    assert seen == []









# ---------------------------------------------------------------- R6

def test_r6_envvar_value_not_counted():
    seen = {}

    @click.command()
    @click.option("verb", "-v", envvar="VERB", count=True, max_occurrences=1)
    def cli(verb):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("verb")
        seen["val"] = verb

    result = CliRunner().invoke(cli, [], env={"VERB": "3"})
    assert result.exit_code == 0
    assert seen["val"] == 3
    assert seen["occ"] == 0


def test_r6_envvar_does_not_consume_allowance():
    seen = {}

    @click.command()
    @click.option("verb", "-v", envvar="VERB", count=True, max_occurrences=1)
    def cli(verb):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("verb")

    result = CliRunner().invoke(cli, ["-v"], env={"VERB": "3"})
    assert result.exit_code == 0
    assert seen["occ"] == 1


def test_r6_default_not_counted_but_cli_is():
    seen = {}

    @click.command()
    @click.option("verb", "-v", default=2, count=True, max_occurrences=1)
    def cli(verb):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("verb")

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert seen["occ"] == 0

    result = runner.invoke(cli, ["-v"])
    assert result.exit_code == 0
    assert seen["occ"] == 1


def test_r6_default_map_not_counted():
    seen = {}

    @click.command()
    @click.option("item", "-i", multiple=True, max_occurrences=1)
    def cli(item):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("item")
        seen["val"] = item

    runner = CliRunner()
    result = runner.invoke(cli, [], default_map={"item": ["a", "b", "c"]})
    assert result.exit_code == 0
    assert seen["occ"] == 0
    assert seen["val"] == ("a", "b", "c")

    result = runner.invoke(cli, ["-i", "x"], default_map={"item": ["a", "b", "c"]})
    assert result.exit_code == 0
    assert seen["occ"] == 1


# ---------------------------------------------------------------- R7

def test_r7_counts_reset_between_invocations():
    seen = []

    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    def cli(verbose):
        ctx = click.get_current_context()
        seen.append(ctx.get_option_occurrences("verbose"))

    runner = CliRunner()
    first = runner.invoke(cli, ["-v", "-v"])
    second = runner.invoke(cli, ["-v", "-v"])
    assert first.exit_code == 0
    assert second.exit_code == 0
    assert seen == [2, 2]


def test_r7_parent_and_child_counted_separately():
    seen = {}

    @click.group()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    def cli(verbose):
        pass

    @cli.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    def run(verbose):
        ctx = click.get_current_context()
        seen["child"] = ctx.get_option_occurrences("verbose")
        seen["parent"] = ctx.parent.get_option_occurrences("verbose")

    result = CliRunner().invoke(cli, ["-v", "-v", "run", "-v", "-v"])
    assert result.exit_code == 0
    assert seen == {"child": 2, "parent": 2}


def test_r7_child_limit_not_inherited_from_parent():
    seen = {}

    @click.group()
    @click.option("-v", "--verbose", count=True, max_occurrences=1)
    def cli(verbose):
        pass

    @cli.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    def run(verbose):
        ctx = click.get_current_context()
        seen["child"] = ctx.get_option_occurrences("verbose")
        seen["parent"] = ctx.parent.get_option_occurrences("verbose")

    result = CliRunner().invoke(cli, ["-v", "run", "-v", "-v"])
    assert result.exit_code == 0
    assert seen == {"child": 2, "parent": 1}


# ---------------------------------------------------------------- R8

def test_r8_counts_keyed_by_parameter_name():
    seen = {}

    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=3)
    def cli(verbose):
        ctx = click.get_current_context()
        seen["verbose"] = ctx.get_option_occurrences("verbose")
        seen["dash_v"] = ctx.get_option_occurrences("-v")
        seen["missing"] = ctx.get_option_occurrences("missing")

    result = CliRunner().invoke(cli, ["-vv"])
    assert result.exit_code == 0
    assert seen == {"verbose": 2, "dash_v": 0, "missing": 0}


def test_r8_zero_before_any_parse():
    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=3)
    def cli(verbose):
        pass

    ctx = click.Context(cli)
    assert ctx.get_option_occurrences("verbose") == 0
    assert ctx.get_option_occurrences("nope") == 0


def test_r8_next_parse_replaces_counts():
    @click.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=3)
    def cli(verbose):
        pass

    ctx = click.Context(cli)
    cli.parse_args(ctx, ["-vv"])
    assert ctx.get_option_occurrences("verbose") == 2
    cli.parse_args(ctx, ["-v"])
    assert ctx.get_option_occurrences("verbose") == 1
    cli.parse_args(ctx, [])
    assert ctx.get_option_occurrences("verbose") == 0


# ---------------------------------------------------------------- R9

def test_r9_multiple_tuple_matches_occurrences():
    seen = {}

    @click.command()
    @click.option("-i", "--include", multiple=True, max_occurrences=2)
    def cli(include):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("include")
        seen["val"] = include

    runner = CliRunner()
    ok = runner.invoke(cli, ["-i", "a", "-i", "b"])
    assert ok.exit_code == 0
    assert seen == {"occ": 2, "val": ("a", "b")}

    bad = runner.invoke(cli, ["-i", "a", "-i", "b", "-i", "c"])
    assert bad.exit_code == 2
    assert "Error: Option '-i' may be given at most 2 times." in _lines(bad)


def test_r9_count_value_equals_occurrences():
    seen = {}

    @click.command()
    @click.option("-v", count=True, max_occurrences=4)
    def cli(v):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("v")
        seen["val"] = v

    runner = CliRunner()
    ok = runner.invoke(cli, ["-v", "-v", "-vv"])
    assert ok.exit_code == 0
    assert seen == {"occ": 4, "val": 4}

    bad = runner.invoke(cli, ["-vvv", "-vv"])
    assert bad.exit_code == 2
    assert "Error: Option '-v' may be given at most 4 times." in _lines(bad)


def test_r9_last_value_wins_but_all_counted():
    seen = {}

    @click.command()
    @click.option("-n", max_occurrences=2)
    def cli(n):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("n")
        seen["val"] = n

    runner = CliRunner()
    ok = runner.invoke(cli, ["-n", "1", "-n", "2"])
    assert ok.exit_code == 0
    assert seen == {"occ": 2, "val": "2"}

    bad = runner.invoke(cli, ["-n", "1", "-n", "2", "-n", "3"])
    assert bad.exit_code == 2
    assert "Error: Option '-n' may be given at most 2 times." in _lines(bad)


# ---------------------------------------------------------------- R10

def test_r10_info_dict_has_no_new_key():
    with_limit = click.Option(["-v"], count=True, max_occurrences=3).to_info_dict()
    without = click.Option(["-v"], count=True).to_info_dict()
    assert "max_occurrences" not in with_limit
    assert set(with_limit.keys()) == set(without.keys())


def test_r10_explicit_none_is_unlimited():
    seen = {}

    @click.command()
    @click.option("-v", count=True, max_occurrences=None)
    def cli(v):
        ctx = click.get_current_context()
        seen["occ"] = ctx.get_option_occurrences("v")
        seen["val"] = v

    result = CliRunner().invoke(cli, ["-vvvvvv"])
    assert result.exit_code == 0
    assert seen == {"occ": 6, "val": 6}


# ---------------------------------------------------------------- R11

def test_r11_help_record_identical():
    ctx = click.Context(click.Command("cli"))
    limited = click.Option(["-v"], count=True, max_occurrences=2)
    plain = click.Option(["-v"], count=True)
    assert limited.get_help_record(ctx) == plain.get_help_record(ctx)


def test_r11_help_output_and_completion_unchanged():
    def build(limit):
        @click.command()
        @click.option("-i", "--include", multiple=True, max_occurrences=limit)
        def cli(include):
            """Demo command."""

        return cli

    runner = CliRunner()
    limited = runner.invoke(build(2), ["--help"]).output
    plain = runner.invoke(build(None), ["--help"]).output
    assert limited == plain

    ctx = click.Context(click.Command("cli"))
    limited_opt = click.Option(["-i", "--include"], multiple=True, max_occurrences=2)
    plain_opt = click.Option(["-i", "--include"], multiple=True)
    limited_values = [c.value for c in limited_opt.shell_complete(ctx, "-")]
    plain_values = [c.value for c in plain_opt.shell_complete(ctx, "-")]
    assert limited_values == plain_values


# ---------------------------------------------------------------- R12


def _chain():
    @click.group(chain=True)
    def grp():
        pass

    @grp.command()
    def a():
        click.echo("ran a")

    @grp.command()
    @click.option("-x", max_occurrences=1)
    def b(x):
        click.echo(f"ran b x={x}")

    return grp


def test_r12_overflow_in_a_chained_subcommand():
    result = CliRunner().invoke(_chain(), ["a", "b", "-x", "1", "-x", "2"])
    assert result.exit_code == 2
    assert "Error: Option '-x' may be given at most 1 times." in _lines(result)


def test_r12_each_chained_invocation_has_its_own_count():
    result = CliRunner().invoke(_chain(), ["b", "-x", "1", "b", "-x", "2"])
    assert result.exit_code == 0, result.output
    assert _lines(result) == ["ran b x=1", "ran b x=2"]



