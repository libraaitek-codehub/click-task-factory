# Add max_occurrences limit for repeated options to click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Maintainers of CLIs that accept repeated flags or options (for example -v/-vv/-vvv verbosity, or --include patterns) need to reject excessive repetitions with a standard usage error instead of silently accepting them or writing custom counting code in callbacks. Scripts that read the number of times an option was typed on the command line also need that count without guessing from the parsed value. Today click cannot express either without per-application workarounds.

## Part 2 - What to build

Option gains a max_occurrences keyword. When set, the parser counts every occurrence of the option on the command line (each option token, and each letter inside a short-option cluster such as -vvv) during parse_args, and raises a BadOptionUsage error at the first occurrence that exceeds the limit. Counts are stored per parse in the parser state, so they reset for every invocation and are never inherited by subcommands. Context gains get_option_occurrences(name) to read the recorded counts after parsing. Options without max_occurrences behave exactly as in click 8.5.1.

Public interface:

- `max_occurrences: int | None = None` in `click.core.Option.__init__ keyword argument` - Maximum number of times the option may appear on the command line in one parse; None means unlimited.
- `get_option_occurrences(self, name: str) -> int` in `click.core.Context method` - Returns how many times the parameter with Parameter.name == name appeared on the command line during the most recent parse of this context, or 0 if it did not appear or no parse has happened.
- `occurrences: dict[str, int]` in `click.parser._ParsingState attribute` - Per-parse counter keyed by parameter name, created fresh in every _OptionParser.parse_args call and incremented by the parser before the value is processed.
- `add_option(self, obj: CoreOption, opts: cabc.Sequence[str], dest: str | None, action: str | None=None, nargs: int=1, const: t.Any | None=None) -> None` in `click.parser._OptionParser.add_option` - Unchanged signature; the stored _Option reads obj.max_occurrences to enforce the limit while parsing.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. Option(max_occurrences=...) accepts None or an int. A bool or any non-int value raises TypeError('max_occurrences must be an integer.'). An int less than 1 raises ValueError('max_occurrences must be at least 1.'). The check runs in Option.__init__ before any other attribute processing, so these errors are raised at decoration time, not at parse time.
   - Example: Option(['-v'], count=True, max_occurrences=0) -> ValueError: max_occurrences must be at least 1.; Option(['-v'], max_occurrences=True) -> TypeError: max_occurrences must be an integer.; Option(['-v'], max_occurrences=1) -> accepted
2. Argument does not support max_occurrences. Passing it to Argument(...) raises TypeError('Argument does not support max_occurrences.') before the parameter is constructed.
   - Example: Argument(['files'], nargs=-1, max_occurrences=2) -> TypeError: Argument does not support max_occurrences.
3. Each occurrence of the option counts as 1. An occurrence is one option token recognised by the parser under any of the option's declared names, including --name value, --name=value, and -n value. For short-option clusters, every letter that resolves to the option counts separately, so -vvv is 3 occurrences. An option with nargs=2 consumes two values but is still 1 occurrence. Tokens after a bare '--' are positional and are never counted.
   - Example: Option(['-v','--verbose'], count=True, max_occurrences=5): argv '-vvv --verbose -v' -> 5 occurrences (no error); argv '-vvv -- -v' -> 3 occurrences, the '-v' after '--' is an argument.
4. The limit is checked at each occurrence, after it has been counted. When the count becomes greater than max_occurrences, parsing stops and BadOptionUsage is raised with the message "Option '<name>' may be given at most <max_occurrences> times." where <name> is param.opts[0] (the first declared name, exactly as written in param_decls, e.g. '-v'). The exit code is 2 and the context is the command being parsed.
   - Example: Option(['-v','--verbose'], count=True, max_occurrences=2), argv '-vvv' -> stderr line "Error: Option '-v' may be given at most 2 times." exit code 2; argv '-vv --verbose' -> the third occurrence (--verbose) fails with the same message using '-v'.
5. Ordering: the limit is enforced during parse_args, scanning argv left to right. Therefore: (a) a NoSuchOption or missing-option-value error that occurs earlier in argv wins over a later overflow; (b) the overflow error wins over any later NoSuchOption; (c) the overflow error is raised before any required-parameter check, before any prompt, before any type conversion or callback, and before eager parameters such as --help are processed, even when --help appears earlier on argv.
   - Example: Command with --help and Option(['-x'], max_occurrences=1, required=True), argv '--help -x 1 -x 2' -> "Error: Option '-x' may be given at most 1 times." exit 2 (help is not shown). argv '--bogus -x 1 -x 2' -> "Error: No such option '--bogus'." exit 2 (click's existing message).
6. Only command-line occurrences are counted. Values from default, default_map, and envvar (auto_envvar_prefix or explicit envvar) are never counted, and a value supplied through an envvar does not reduce the allowed command-line occurrences.
   - Example: Option(['-v'], envvar='VERB', count=True, max_occurrences=1) with environment VERB=3 and argv '' -> no error, value 3, get_option_occurrences('verb') == 0; with argv '-v -v' -> error "Option '-v' may be given at most 1 times."
7. Counts are per parse. Every call to _OptionParser.parse_args creates a new _ParsingState with an empty occurrences dict, so repeated invocations (for example repeated CliRunner.invoke calls or a second make_context) start from zero. A parent group's occurrences are not visible to or counted in a subcommand, and a subcommand's occurrences are not added to the parent's.
   - Example: Group with option '-v' (max_occurrences=2) and subcommand 'run' with its own '-v' (max_occurrences=2): argv '-v -v run -v -v' -> no error; both contexts report 2 occurrences; running the same argv twice in separate invocations gives identical results.
8. Context.get_option_occurrences(name) returns the count recorded for the parameter whose Parameter.name equals name (not the option string). It returns 0 for an unknown name, for a parameter that did not appear, and for a context on which no parse has happened yet. The stored counts are replaced by the next parse of the same context.
   - Example: Command with Option(['-v','--verbose'], count=True, max_occurrences=3) (name 'verbose'): argv '-vv' -> ctx.get_option_occurrences('verbose') == 2; ctx.get_option_occurrences('-v') == 0; ctx.get_option_occurrences('missing') == 0.
9. The limit applies to occurrences, not to resulting values. For multiple=True options, each occurrence still appends one value as before, so the tuple length equals the occurrence count when every occurrence carries a value. For count=True options the result equals the occurrence count, and the limit applies identically. For options without multiple or count, the last value wins as before, but every occurrence is still counted.
   - Example: Option(['-i','--include'], multiple=True, max_occurrences=2): argv '-i a -i b' -> ('a','b'); argv '-i a -i b -i c' -> error "Option '-i' may be given at most 2 times." Option(['-n'], max_occurrences=2) with argv '-n 1 -n 2' -> value 2, no error.
10. Backward compatibility: when max_occurrences is None (the default) the parser performs no counting-related checks and all results, errors, help text, shell completion output, and Option.to_info_dict() output are byte-identical to click 8.5.1. to_info_dict() does not gain a max_occurrences key in any case.
   - Example: Option(['-v'], count=True).to_info_dict() has the same keys as in click 8.5.1; argv '-vvvvvv' on that option -> counter value 6 with no error.
11. Help and completion are not changed by max_occurrences: get_help_record() output, usage line, and shell_complete results are identical whether or not the limit is set.
   - Example: Option(['-v'], count=True, max_occurrences=2).get_help_record(ctx) == Option(['-v'], count=True).get_help_record(ctx)
12. Chained and nested usage: in a group with chain=True, each subcommand invocation is parsed with its own counts. An overflow in one subcommand raises the error when that subcommand is parsed, and earlier subcommands' results are not rolled back by click beyond what the existing chain behaviour already does.
   - Example: Group(chain=True) with subcommands 'a' and 'b', where 'b' has Option(['-x'], max_occurrences=1); argv 'a b -x 1 -x 2' -> "Error: Option '-x' may be given at most 1 times." raised while parsing 'b'.

## Part 4 - Out of scope

- Limiting occurrences of Arguments or of positional values
- A minimum occurrence count or a required-occurrence rule
- Showing the limit in --help or in the usage line
- Counting envvar, default, default_map, or prompt-supplied values
- Changing how --help, eager callbacks, or required checks are ordered relative to each other
- Adding a max_occurrences key to Option.to_info_dict()
- Rolling back or re-running callbacks of earlier subcommands in chain mode
- Any change to click.testing.CliRunner

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
