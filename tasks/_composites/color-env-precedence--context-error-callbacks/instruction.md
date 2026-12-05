# Add NO_COLOR and FORCE_COLOR environment precedence to click color resolution and add error callbacks to click Context and command invocation

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

CLI authors and their users want output colour to follow the de facto NO_COLOR and FORCE_COLOR conventions without writing custom code in every application. A user piping output to a log file should be able to set NO_COLOR=1 and get plain text, and a CI job should be able to set FORCE_COLOR=1 to keep colours when stdout is not a terminal. An explicit application-level colour setting must still win over these environment variables.

Second part: Command authors who open resources, start transactions, or write partial output during a command need a cleanup or rollback step that runs only when the invocation fails, and that runs before the error message is printed. Today they must wrap the whole body in try/except inside every command, or rely on call_on_close, which also runs on success and does not see the exception. This feature lets a command register handlers that receive the failing exception while the context is still active.

This feature was requested by click users: https://github.com/pallets/click/issues/3022

## Part 2 - What to build

This task has two independent parts. Part A: When an echo, secho, or pager call is made with no explicit color argument and the context has no explicit ctx.color value, click consults the process environment before falling back to the isatty check. NO_COLOR, when set to any non-empty value, disables colour. Otherwise FORCE_COLOR, when set to a non-empty value other than "0", enables colour. The resolution order is fixed: explicit color argument, then ctx.color, then NO_COLOR, then FORCE_COLOR, then isatty detection. The new helper color_from_environment exposes the environment step so it can be tested in isolation. Behaviour is unchanged when neither variable is set.

Part B (its rules are numbered after Part A's): Add Context.call_on_error(f), which registers a handler to be called with the propagating exception when an invocation fails, and a decorator click.on_error(handler) that attaches handlers to a command function so they are registered on that command's context before its callback runs. Error handlers run while the failing context is still the current context, in innermost-first unwinding order, and before that context's close callbacks. Successful invocations never call them. Exit (raised by ctx.exit and by eager --help/--version) does not trigger them. Parse-time failures run only the handlers registered so far, and the context is still not closed, preserving existing behaviour for call_on_close.

Public interface:

- `def color_from_environment(environ: cabc.Mapping[str, str] | None = None) -> bool | None` in `click.globals.color_from_environment` - Returns False if NO_COLOR is set to a non-empty string, else True if FORCE_COLOR is set to a non-empty string other than "0", else None; when environ is None it reads os.environ at call time. Raises TypeError for non-str values of either key (see R13).
- `def resolve_color_default(color: bool | None = None) -> bool | None` in `click.globals.resolve_color_default` - Signature unchanged; when color is None and the current context's color is None, it now returns color_from_environment() instead of None. An explicit bool color is returned unchanged without reading the environment.
- `def echo(message: object = None, file: t.IO[t.Any] | None = None, nl: bool = True, err: bool = False, color: bool | None = None) -> None` in `click.utils.echo` - Signature unchanged; its colour-stripping decision follows the precedence chain defined in the rules.
- `def isolation(self, input: str | bytes | t.IO[t.Any] | None = None, env: cabc.Mapping[str, str | None] | None = None, color: bool = False) -> cabc.Generator[tuple[io.BytesIO, io.BytesIO | None]]` in `click.testing.CliRunner.isolation` - Signature unchanged; when color is False (the default) the runner still strips ANSI codes and ignores NO_COLOR and FORCE_COLOR. When color is True the runner sets the context colour to True, so the environment is not consulted.
- `def call_on_error(self, f: t.Callable[[BaseException], t.Any]) -> t.Callable[[BaseException], t.Any]` in `click.core.Context.call_on_error` - Registers f as an error handler on this context, appends it to the context's error-handler list, and returns f unchanged.
- `def on_error(handler: t.Callable[[BaseException], t.Any]) -> t.Callable[[FC], FC]` in `click.decorators.on_error` - Decorator that appends handler to the __click_on_error__ list of the decorated function (creating the list if absent) and returns the function unchanged, so that Command.invoke registers it on the command's context before calling the callback.
- `def invoke(self, ctx: Context) -> t.Any` in `click.core.Command.invoke` - Before calling the callback, registers every handler in getattr(self.callback, '__click_on_error__', []) on ctx via ctx.call_on_error, in the stored order, and runs the error-handling sequence defined in the rules when an exception escapes.
- `def scope(self, cleanup: bool=True) -> cabc.Generator[Context]` in `click.core.Context.scope / click.core.Context.close` - Error handlers run inside the scope before close() is invoked, so close callbacks always run after them and the context is still current while they run.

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
14. Context.call_on_error(f) appends f to the context's error-handler list and returns f itself (identity). Handlers are kept in registration order; nothing is called at registration time. Calling it on a context with no failure has no visible effect.
   - Example: ctx.call_on_error(h1); ctx.call_on_error(h2) -> ctx error list is [h1, h2]; ctx.call_on_error(h1) returns h1 (same object); no output is produced.
15. Error handlers are called only when an exception escapes the context body, which covers parse_args during make_context and invoke during Command.invoke. They are not called for click.exceptions.Exit (raised by ctx.exit(), eager --help, eager --version), and they are not called when the body completes normally. Abort, ClickException subclasses (including UsageError and BadParameter), and KeyboardInterrupt do trigger them.
   - Example: Command with handler h, invoked as `tool --help`: h is never called. Invoked as `tool --count abc` (BadParameter during parse): h is called once with the BadParameter. Invoked successfully: h is not called.
16. When an exception escapes a nested context, the error handlers of the innermost context run first. Each context's handlers run in reverse registration order (LIFO). Then the exception continues to the parent context, whose handlers run the same way, and so on up to the root context.
   - Example: Group 'app' with handler G1, G2 (registered in that order) and subcommand 'sub' with handler S1, S2. 'sub' raises RuntimeError('x'). Handler call order: S2, S1, G2, G1, each receiving the same RuntimeError('x') object.
17. Each error handler is called with exactly one positional argument, the exception object currently propagating, and its return value is ignored. The handler is called while the failing context is still the current context, so get_current_context() returns that context inside the handler.
   - Example: handler = lambda exc: print(type(exc).__name__, get_current_context().info_name); command 'deploy' raises ValueError -> stdout is 'ValueError deploy'.
18. If an error handler raises an exception E2, the propagating exception becomes E2 for the rest of unwinding, and the remaining handlers of that same context still run, each receiving the original exception (not E2). If several handlers raise, the propagating exception is the one raised by the last handler that raised. The original exception is kept as E2.__context__ by Python's normal chaining.
   - Example: Handlers [A, B, C] in registration order; LIFO runs C, B, A. B raises KeyError('k') while the original is ValueError('v'). C and A receive ValueError('v'); the final propagating exception is KeyError('k') with __context__ ValueError('v') after A runs (A returns normally).
19. Ordering within a context on failure is: (1) error handlers, LIFO; (2) close() of that context, which runs call_on_close callbacks in their existing LIFO order; then the exception continues unwinding. Close callbacks run even if an error handler raised.
   - Example: ctx.call_on_close(c1); ctx.call_on_error(h1); ctx.call_on_close(c2). Command raises RuntimeError. Event order: h1, c2, c1, then the RuntimeError propagates.
20. Parse-time failures in make_context: error handlers registered on the context before the failure are called, in LIFO order, but the context is NOT closed and call_on_close callbacks are NOT run. This preserves the existing behaviour of make_context, which never closes a context whose parse_args raised.
   - Example: Parameter callback registers h on ctx and then a later parameter raises BadParameter. h is called with that BadParameter; a call_on_close callback registered on ctx is not called.
21. Decorator on_error(handler) appends handler to f.__click_on_error__ and returns f unchanged. When stacked, the list is in the order the decorators are applied from bottom to top. Command.invoke registers them on the context in that list order, so they are LIFO-ordered during failure as per R3.
   - Example: @click.command() @on_error(a) @on_error(b) def cmd(): raise SystemExit-free RuntimeError. Registration order is [a, b]; on failure handler call order is b, a.
22. In standalone mode (Command.main default), error handlers run before the exception is converted and displayed. The output of a handler therefore appears before the error message printed by ClickException.show() on stderr, and before the exit with the exception's exit code. With standalone_mode=False, the original exception is re-raised after handlers have run.
   - Example: Handler prints 'rolled back' to stdout. Command raises UsageError('bad'). Stdout contains 'rolled back'; stderr contains 'Error: bad'; exit code is 2; with standalone_mode=False the UsageError is raised after 'rolled back' is printed.
23. Handlers registered by on_error are per invocation: each Command.invoke registers fresh handlers on the context it creates, so calling the same command again (via main or CliRunner.invoke) never accumulates handlers from earlier runs. Handlers registered via call_on_error on a context object are discarded when that context is closed.
   - Example: Running CliRunner().invoke(cmd) twice where cmd has one on_error handler h: h is called once per failing run (total 2 calls across two runs), never 3 or more.
24. If no error handlers are registered, the behaviour of Context, Command.invoke, make_context and main is byte-for-byte unchanged: same exceptions, same messages, same close timing, and same exit codes.
   - Example: A command without on_error decorators and without call_on_error calls behaves exactly as click 8.5.1: a UsageError still prints 'Usage: ...' and 'Error: ...' and exits with 2.

## Part 4 - Out of scope

- Adding a --color or --no-color command-line option to applications
- Changing how prompts, progress bars, or help output decide colour beyond the rules above
- Honouring other conventions such as CLICOLOR or CLICOLOR_FORCE
- Changing Windows console detection or ANSI enablement logic
- Reading configuration files to set colour
- Running error handlers for success paths or for ctx.exit()/Exit exceptions
- Suppressing or swallowing exceptions: handlers cannot cancel propagation except by raising a different exception (R5)
- Async handlers or awaiting coroutine results
- Changing the text, format, or exit code of ClickException, UsageError, or Abort messages
- Running error handlers on shell completion, --help rendering, or Command.get_help
- Registering error handlers globally or by parameter name
- Retrying the command after an error
- Changing when call_on_close callbacks run on successful invocations

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
