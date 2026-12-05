# Add NO_COLOR and FORCE_COLOR environment precedence to click color resolution

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

CLI authors and their users want output colour to follow the de facto NO_COLOR and FORCE_COLOR conventions without writing custom code in every application. A user piping output to a log file should be able to set NO_COLOR=1 and get plain text, and a CI job should be able to set FORCE_COLOR=1 to keep colours when stdout is not a terminal. An explicit application-level colour setting must still win over these environment variables.

This feature was requested by click users: https://github.com/pallets/click/issues/3022

## Part 2 - What to build

When an echo, secho, or pager call is made with no explicit color argument and the context has no explicit ctx.color value, click consults the process environment before falling back to the isatty check. NO_COLOR, when set to any non-empty value, disables colour. Otherwise FORCE_COLOR, when set to a non-empty value other than "0", enables colour. The resolution order is fixed: explicit color argument, then ctx.color, then NO_COLOR, then FORCE_COLOR, then isatty detection. The new helper color_from_environment exposes the environment step so it can be tested in isolation. Behaviour is unchanged when neither variable is set.

Public interface:

- `def color_from_environment(environ: cabc.Mapping[str, str] | None = None) -> bool | None` in `click.globals.color_from_environment` - Returns False if NO_COLOR is set to a non-empty string, else True if FORCE_COLOR is set to a non-empty string other than "0", else None; when environ is None it reads os.environ at call time. Raises TypeError for non-str values of either key (see R13).
- `def resolve_color_default(color: bool | None = None) -> bool | None` in `click.globals.resolve_color_default` - Signature unchanged; when color is None and the current context's color is None, it now returns color_from_environment() instead of None. An explicit bool color is returned unchanged without reading the environment.
- `def echo(message: object = None, file: t.IO[t.Any] | None = None, nl: bool = True, err: bool = False, color: bool | None = None) -> None` in `click.utils.echo` - Signature unchanged; its colour-stripping decision follows the precedence chain defined in the rules.
- `def isolation(self, input: str | bytes | t.IO[t.Any] | None = None, env: cabc.Mapping[str, str | None] | None = None, color: bool = False) -> cabc.Generator[tuple[io.BytesIO, io.BytesIO | None]]` in `click.testing.CliRunner.isolation` - Signature unchanged; when color is False (the default) the runner still strips ANSI codes and ignores NO_COLOR and FORCE_COLOR. When color is True the runner sets the context colour to True, so the environment is not consulted.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. color_from_environment(environ) returns False when environ contains NO_COLOR with a non-empty string value, regardless of that value (including "0") and regardless of FORCE_COLOR.
   - Example: color_from_environment({'NO_COLOR': '0', 'FORCE_COLOR': '1'}) -> False
2. If NO_COLOR is absent or the empty string, color_from_environment returns True when FORCE_COLOR is a non-empty string other than "0"; otherwise it returns None. An empty FORCE_COLOR or FORCE_COLOR="0" is ignored. Values are compared exactly as given and are never stripped, so whitespace counts as non-empty.
   - Example: color_from_environment({'FORCE_COLOR': ''}) -> None; color_from_environment({'FORCE_COLOR': '0'}) -> None; color_from_environment({'FORCE_COLOR': 'false'}) -> True; color_from_environment({'FORCE_COLOR': ' '}) -> True
3. color_from_environment(environ) returns None when neither variable qualifies, and an empty mapping returns None.
   - Example: color_from_environment({}) -> None; color_from_environment({'NO_COLOR': ''}) -> None
4. For echo/secho output, the colour decision is made in this fixed order: (1) an explicit color argument that is True or False; (2) the current context's ctx.color when it is not None; (3) color_from_environment(os.environ); (4) the existing isatty check of the target stream. The first step that yields a value wins, and later steps are not evaluated.
   - Example: With NO_COLOR=1 in the environment and ctx.color=True, echo(style('x', fg='red')) on a non-tty stream writes the ANSI codes; with no ctx.color, the same call writes plain 'x'.
5. An explicit color=True or color=False argument passed to echo or secho overrides NO_COLOR, FORCE_COLOR, and ctx.color completely.
   - Example: With NO_COLOR=1, echo(style('ok', fg='green'), color=True) writes the green ANSI sequence followed by 'ok' and the reset sequence.
6. In CliRunner.isolation, the default color=False causes ANSI codes to be stripped and ignores NO_COLOR and FORCE_COLOR. CliRunner(color=True) or invoke(color=True) sets ctx.color to True, so step (2) of R4 decides and the environment variables are never read for that invocation.
   - Example: With FORCE_COLOR=1 in the process environment, CliRunner().invoke(cli) whose command calls echo(style('a', fg='red')) has result.output == 'a\n'. With NO_COLOR=1 and CliRunner(color=True), the same command has result.output == '\x1b[31ma\x1b[0m\n'.
7. style() and unstyle() do not read NO_COLOR or FORCE_COLOR; style() always returns the ANSI-coded string and unstyle() always removes codes.
   - Example: With NO_COLOR=1, style('a', fg='red') == '\x1b[31ma\x1b[0m'.
8. Environment variables are read at each call to resolve the colour, not at import time, so changing os.environ between two echo calls changes the second call's output.
   - Example: os.environ['NO_COLOR']='1'; echo(style('a', fg='red')) writes 'a'; del os.environ['NO_COLOR']; echo(style('a', fg='red')) on a non-tty writes 'a' again (isatty fallback), and with FORCE_COLOR=1 set it writes the coded string.
9. echo_via_pager and get_pager_file, when called with color=None and no ctx.color, apply the same precedence chain as echo (R4) when deciding whether to keep ANSI codes.
   - Example: With FORCE_COLOR=1 and a non-tty stdout, echo_via_pager('a') keeps codes in the text passed to the pager.
10. Passing a mapping as environ to color_from_environment never mutates it, and it accepts any Mapping[str, str] including a plain dict.
   - Example: d={'FORCE_COLOR':'1'}; color_from_environment(d) -> True and d is unchanged.
11. Nested contexts: a child context whose color is None inherits its parent's color, as click already does. Step (2) of R4 therefore reads the nearest explicit value in the context chain. An explicit False in a child overrides a True in its parent, and if no context in the chain sets color, the environment (step 3) decides for every level.
   - Example: Parent Context(color=True) with child Context(color=False) and NO_COLOR unset: echo inside the child writes plain 'x'. Parent with color=None and FORCE_COLOR=1, child with color=None: echo inside the child keeps the ANSI codes.
12. Invalid environment values: if environ[key] is present for NO_COLOR or FORCE_COLOR and is not a str, color_from_environment raises TypeError with the message "color_from_environment: environment value for 'KEY' must be str, not TYPE", where KEY is the variable name and TYPE is type(value).__name__. The check runs before any NO_COLOR decision, so a non-str NO_COLOR is an error even when FORCE_COLOR is also set. Absent keys are never an error.
   - Example: color_from_environment({'NO_COLOR': 1}) raises TypeError("color_from_environment: environment value for 'NO_COLOR' must be str, not int"); color_from_environment({'FORCE_COLOR': None}) raises TypeError("color_from_environment: environment value for 'FORCE_COLOR' must be str, not NoneType").
13. Outside any active context, resolve_color_default(color) returns an explicit bool color unchanged and does not read the environment. With color=None and no current context, it returns color_from_environment(os.environ) instead of None, so echo outside a command still honours the variables.
   - Example: With NO_COLOR=1, resolve_color_default(True) -> True and resolve_color_default(None) -> False when no context is active.

## Part 4 - Out of scope

- Adding a --color or --no-color command-line option to applications
- Changing how prompts, progress bars, or help output decide colour beyond the rules above
- Honouring other conventions such as CLICOLOR or CLICOLOR_FORCE
- Changing Windows console detection or ANSI enablement logic
- Reading configuration files to set colour

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
