import click
from click.testing import CliRunner


def _try(fn):
    try:
        return ("ok", fn())
    except Exception as exc:  # decoration-time errors are captured as results
        return ("raised", type(exc).__name__, str(exc))


def _run(cmd, args, **kw):
    return CliRunner().invoke(cmd, args, **kw)


def _verbose_cmd(max_occ=None, names=("-v", "--verbose")):
    @click.command()
    @click.option(*names, count=True, max_occurrences=max_occ)
    @click.argument("rest", nargs=-1)
    def cli(verbose, rest):
        ctx = click.get_current_context()
        click.echo(
            f"verbose={verbose} rest={rest} "
            f"occ={ctx.get_option_occurrences('verbose')} "
            f"occ_opt={ctx.get_option_occurrences('-v')} "
            f"occ_missing={ctx.get_option_occurrences('missing')}"
        )

    return cli


def _name_cmd(max_occ=None):
    @click.command()
    @click.option("-n", "--name", type=str, max_occurrences=max_occ)
    def cli(name):
        click.echo(f"name={name!r}")

    return cli


def _pair_cmd(max_occ):
    @click.command()
    @click.option("--pair", nargs=2, type=str, max_occurrences=max_occ)
    def cli(pair):
        click.echo(repr(pair))

    return cli


def _include_cmd(max_occ):
    @click.command()
    @click.option("-i", "--include", multiple=True, max_occurrences=max_occ)
    def cli(include):
        click.echo(repr(include))

    return cli


def _x_prompt():
    @click.command()
    @click.option("-x", max_occurrences=1, prompt=True)
    def cli(x):
        click.echo(f"x={x!r}")

    return cli


def _x_callback():
    def cb(ctx, param, value):
        click.echo("cb called")
        return value

    @click.command()
    @click.option("-x", max_occurrences=1, callback=cb)
    def cli(x):
        click.echo(f"x={x!r}")

    return cli


def _x_int():
    @click.command()
    @click.option("-x", type=int, max_occurrences=1)
    def cli(x):
        click.echo(f"x={x!r}")

    return cli


def _help_req():
    @click.command()
    @click.option("-x", max_occurrences=1, required=True)
    def cli(x):
        click.echo(f"x={x!r}")

    return cli


def _verb_cmd():
    @click.command()
    @click.option("-v", "--verb", count=True, envvar="VERB", max_occurrences=1)
    def cli(verb):
        ctx = click.get_current_context()
        click.echo(f"verb={verb} occ={ctx.get_option_occurrences('verb')}")

    return cli


def _verb_auto():
    @click.command()
    @click.option("-v", "--verb", count=True, max_occurrences=1)
    def cli(verb):
        ctx = click.get_current_context()
        click.echo(f"verb={verb} occ={ctx.get_option_occurrences('verb')}")

    return cli


def _group():
    @click.group()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    @click.pass_context
    def cli(ctx, verbose):
        click.echo(
            f"parent verbose={verbose} occ={ctx.get_option_occurrences('verbose')}"
        )

    @cli.command()
    @click.option("-v", "--verbose", count=True, max_occurrences=2)
    @click.pass_context
    def run(ctx, verbose):
        click.echo(
            f"child verbose={verbose} occ={ctx.get_option_occurrences('verbose')}"
        )

    return cli


def _chain():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command()
    def a():
        click.echo("a")

    @cli.command()
    @click.option("-x", count=True, max_occurrences=1)
    def b(x):
        click.echo(f"b x={x}")

    return cli


def _reparse_twice():
    cmd = _verbose_cmd(3)
    ctx = click.Context(cmd)
    cmd.parse_args(ctx, ["-vv"])
    first = ctx.get_option_occurrences("verbose")
    cmd.parse_args(ctx, ["-v"])
    second = ctx.get_option_occurrences("verbose")
    return (first, second)


def _make_twice():
    cmd = _verbose_cmd(3)
    c1 = cmd.make_context("cli", ["-vv"])
    c2 = cmd.make_context("cli", ["-v"])
    return (c1.get_option_occurrences("verbose"), c2.get_option_occurrences("verbose"))


def _repeat_invoke():
    cmd = _verbose_cmd(3)
    r1 = CliRunner().invoke(cmd, ["-vv"])
    r2 = CliRunner().invoke(cmd, ["-vv"])
    return (r1.output, r2.output, r1.exit_code, r2.exit_code)


def _complete(m):
    opt = click.Option(["-v", "--verbose"], count=True, max_occurrences=m)
    ctx = click.Context(click.Command("cli"))
    return sorted((i.value, i.type) for i in opt.shell_complete(ctx, "-"))


CASES = {
    # Option / Argument construction
    "opt_max_zero": lambda: _try(lambda: click.Option(["-v"], count=True, max_occurrences=0)),
    "opt_max_negative": lambda: _try(lambda: click.Option(["-v"], max_occurrences=-3)),
    "opt_max_true": lambda: _try(lambda: click.Option(["-v"], max_occurrences=True)),
    "opt_max_false": lambda: _try(lambda: click.Option(["-v"], max_occurrences=False)),
    "opt_max_float": lambda: _try(lambda: click.Option(["-v"], max_occurrences=2.0)),
    "opt_max_str": lambda: _try(lambda: click.Option(["-v"], max_occurrences="2")),
    "opt_max_one_accepted": lambda: _try(
        lambda: click.Option(["-v"], max_occurrences=1).max_occurrences
    ),
    "opt_max_none_accepted": lambda: _try(
        lambda: click.Option(["-v"], max_occurrences=None).max_occurrences
    ),
    "opt_max_check_first": lambda: _try(lambda: click.Option([], max_occurrences=True)),
    "argument_max_occ": lambda: _try(
        lambda: click.Argument(["files"], nargs=-1, max_occurrences=2)
    ),

    # Basic counting with -v/--verbose
    "verbose_single": lambda: _run(_verbose_cmd(3), ["-v"]),
    "verbose_cluster_three": lambda: _run(_verbose_cmd(3), ["-vvv"]),
    "verbose_three_separate": lambda: _run(_verbose_cmd(3), ["-v", "-v", "-v"]),
    "verbose_cluster_four_over": lambda: _run(_verbose_cmd(3), ["-vvvv"]),
    "verbose_long_then_short": lambda: _run(_verbose_cmd(3), ["--verbose", "-vv"]),
    "verbose_mixed_exact": lambda: _run(_verbose_cmd(5), ["-vvv", "--verbose", "-v"]),
    "verbose_mixed_over": lambda: _run(_verbose_cmd(5), ["-vvv", "--verbose", "-v", "-v"]),
    "verbose_no_occurrence": lambda: _run(_verbose_cmd(3), []),
    "verbose_limit_one_twice": lambda: _run(_verbose_cmd(1), ["-v", "-v"]),
    "verbose_first_name_in_message": lambda: _run(
        _verbose_cmd(2, names=("--verbose", "-v")), ["-vvv"]
    ),
    "verbose_long_only_overflow": lambda: _run(
        _verbose_cmd(2, names=("--verbose",)), ["--verbose", "--verbose", "--verbose"]
    ),
    "verbose_backcompat_six": lambda: _run(_verbose_cmd(None), ["-vvvvvv"]),
    "verbose_limit_large_six": lambda: _run(_verbose_cmd(1000), ["-vvvvvv"]),
    "verbose_double_dash_after": lambda: _run(_verbose_cmd(3), ["-vvv", "--", "-v"]),
    "verbose_double_dash_many": lambda: _run(
        _verbose_cmd(3), ["-vvv", "--", "-v", "-v", "-v", "-v"]
    ),
    "verbose_overflow_before_dash_dash": lambda: _run(_verbose_cmd(3), ["-vvvv", "--", "-v"]),

    # Error ordering
    "order_nosuch_before_overflow": lambda: _run(_verbose_cmd(3), ["--bogus", "-vvvv"]),
    "order_overflow_before_nosuch": lambda: _run(_verbose_cmd(3), ["-vvvv", "--bogus"]),
    "order_help_before_overflow": lambda: _run(_help_req(), ["--help", "-x", "a", "-x", "b"]),
    "order_help_alone": lambda: _run(_help_req(), ["--help"]),
    "order_overflow_no_help": lambda: _run(_help_req(), ["-x", "a", "-x", "b"]),
    "order_prompt_not_reached": lambda: _run(_x_prompt(), ["-x", "a", "-x", "b"]),
    "order_callback_not_called": lambda: _run(_x_callback(), ["-x", "a", "-x", "b"]),
    "order_type_not_converted": lambda: _run(_x_int(), ["-x", "a", "-x", "b"]),

    # Valued options
    "name_long_space_two": lambda: _run(_name_cmd(2), ["--name", "a", "--name", "b"]),
    "name_long_equals_over": lambda: _run(_name_cmd(2), ["--name=a", "--name=b", "--name=c"]),
    "name_short_space": lambda: _run(_name_cmd(2), ["-n", "1", "-n", "2"]),
    "name_short_attached_over": lambda: _run(_name_cmd(2), ["-n3", "-n4", "-n5"]),
    "name_mixed_three_exact": lambda: _run(_name_cmd(3), ["-n3", "--name=4", "-n", "5"]),
    "pair_counted_once": lambda: _run(_pair_cmd(1), ["--pair", "a", "b"]),
    "pair_twice_over": lambda: _run(_pair_cmd(1), ["--pair", "a", "b", "--pair", "c", "d"]),

    # multiple=True
    "include_two_ok": lambda: _run(_include_cmd(2), ["-i", "a", "-i", "b"]),
    "include_long_equals_two": lambda: _run(_include_cmd(2), ["--include=a", "--include=b"]),
    "include_three_over": lambda: _run(_include_cmd(2), ["-i", "a", "-i", "b", "-i", "c"]),
    "include_long_equals_over": lambda: _run(
        _include_cmd(2), ["--include=a", "--include=b", "--include=c"]
    ),

    # Envvar / default / default_map
    "envvar_only_no_argv": lambda: _run(_verb_cmd(), [], env={"VERB": "3"}),
    "envvar_plus_one_argv": lambda: _run(_verb_cmd(), ["-v"], env={"VERB": "3"}),
    "envvar_argv_overflow": lambda: _run(_verb_cmd(), ["-v", "-v"], env={"VERB": "3"}),
    "default_map_not_counted": lambda: _run(_verb_cmd(), ["-v"], default_map={"verb": 5}),
    "auto_envvar_not_counted": lambda: _run(
        _verb_auto(), [], auto_envvar_prefix="APP", env={"APP_VERB": "2"}
    ),

    # Occurrence API
    "occ_mixed_names": lambda: _run(_verbose_cmd(3), ["-vv", "--verbose"]),
    "occ_no_parse_yet": lambda: click.Context(_verbose_cmd(3)).get_option_occurrences("verbose"),
    "occ_reset_on_reparse": _reparse_twice,
    "occ_make_context_twice": _make_twice,
    "occ_repeat_invoke_identical": _repeat_invoke,

    # Groups and subcommands
    "group_parent_child_two_each": lambda: _run(_group(), ["-v", "-v", "run", "-v", "-v"]),
    "group_parent_over": lambda: _run(_group(), ["-vvv", "run"]),
    "group_child_over": lambda: _run(_group(), ["run", "-vvv"]),
    "group_parent_one_child_two": lambda: _run(_group(), ["-v", "run", "-v", "-v"]),

    # Chain mode
    "chain_b_ok": lambda: _run(_chain(), ["a", "b", "-x"]),
    "chain_b_over": lambda: _run(_chain(), ["a", "b", "-x", "-x"]),
    "chain_repeat_b_each_one": lambda: _run(_chain(), ["b", "-x", "b", "-x"]),

    # Backward compatibility, help, completion
    "info_keys_no_max": lambda: sorted(click.Option(["-v"], count=True).to_info_dict().keys()),
    "info_keys_with_max": lambda: sorted(
        click.Option(["-v"], count=True, max_occurrences=2).to_info_dict().keys()
    ),
    "help_record_plain": lambda: click.Option(["-v"], count=True).get_help_record(
        click.Context(click.Command("cli"))
    ),
    "help_record_with_max": lambda: click.Option(
        ["-v"], count=True, max_occurrences=2
    ).get_help_record(click.Context(click.Command("cli"))),
    "help_output_plain": lambda: _run(_verbose_cmd(None), ["--help"]),
    "help_output_with_max": lambda: _run(_verbose_cmd(2), ["--help"]),
    "shell_complete_plain": lambda: _complete(None),
    "shell_complete_with_max": lambda: _complete(2),
}


RELATIONS = [
    ("verbose_cluster_three", "verbose_three_separate", "same"),
    ("verbose_cluster_three", "verbose_mixed_exact", "same"),
    ("verbose_backcompat_six", "verbose_limit_large_six", "same"),
    ("verbose_single", "verbose_limit_one_twice", "different"),
    ("verbose_cluster_four_over", "verbose_cluster_three", "different"),
    ("verbose_double_dash_after", "verbose_cluster_three", "different"),
    ("order_nosuch_before_overflow", "order_overflow_before_nosuch", "different"),
    ("order_help_before_overflow", "order_overflow_no_help", "same"),
    ("include_two_ok", "include_long_equals_two", "same"),
    ("include_three_over", "include_long_equals_over", "same"),
    ("include_two_ok", "include_three_over", "different"),
    ("envvar_only_no_argv", "envvar_plus_one_argv", "different"),
    ("envvar_only_no_argv", "envvar_argv_overflow", "different"),
    ("group_parent_over", "group_child_over", "different"),
    ("chain_b_ok", "chain_b_over", "different"),
    ("help_record_plain", "help_record_with_max", "same"),
    ("help_output_plain", "help_output_with_max", "same"),
    ("info_keys_no_max", "info_keys_with_max", "same"),
    ("shell_complete_plain", "shell_complete_with_max", "same"),
    ("occ_mixed_names", "verbose_cluster_three", "same"),
]
