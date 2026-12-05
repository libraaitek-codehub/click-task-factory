# Add error callbacks to click Context and command invocation and add help_max_length to shell completion item descriptions in click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Command authors who open resources, start transactions, or write partial output during a command need a cleanup or rollback step that runs only when the invocation fails, and that runs before the error message is printed. Today they must wrap the whole body in try/except inside every command, or rely on call_on_close, which also runs on success and does not see the exception. This feature lets a command register handlers that receive the failing exception while the context is still active.

Second part: Maintainers of CLIs with many subcommands or long option help strings want shell completion menus to stay readable. Zsh, fish and PowerShell display each completion's help text beside the candidate, so a long description can flood the terminal or wrap the menu. A per-class character limit with a fixed, predictable ellipsis lets them keep descriptions short without editing every CompletionItem.

## Part 2 - What to build

This task has two independent parts. Part A: Add Context.call_on_error(f), which registers a handler to be called with the propagating exception when an invocation fails, and a decorator click.on_error(handler) that attaches handlers to a command function so they are registered on that command's context before its callback runs. Error handlers run while the failing context is still the current context, in innermost-first unwinding order, and before that context's close callbacks. Successful invocations never call them. Exit (raised by ctx.exit and by eager --help/--version) does not trigger them. Parse-time failures run only the handlers registered so far, and the context is still not closed, preserving existing behaviour for call_on_close.

Part B (its rules are numbered after Part A's): Add a class attribute `help_max_length` (default None) to ShellComplete. When it is None, completion output is byte-for-byte identical to click 8.5.1. When it is an integer, the help text of each CompletionItem is truncated before the shell-specific formatting and escaping in ZshComplete, FishComplete and PowerShellComplete. Truncation uses a new helper `truncate_text` in formatting.py, which keeps the first limit-3 characters and appends '...'. BashComplete ignores the setting because bash completion never emits help text. Invalid values are rejected with exact error messages when a formatter uses them.

Public interface:

- `def call_on_error(self, f: t.Callable[[BaseException], t.Any]) -> t.Callable[[BaseException], t.Any]` in `click.core.Context.call_on_error` - Registers f as an error handler on this context, appends it to the context's error-handler list, and returns f unchanged.
- `def on_error(handler: t.Callable[[BaseException], t.Any]) -> t.Callable[[FC], FC]` in `click.decorators.on_error` - Decorator that appends handler to the __click_on_error__ list of the decorated function (creating the list if absent) and returns the function unchanged, so that Command.invoke registers it on the command's context before calling the callback.
- `def invoke(self, ctx: Context) -> t.Any` in `click.core.Command.invoke` - Before calling the callback, registers every handler in getattr(self.callback, '__click_on_error__', []) on ctx via ctx.call_on_error, in the stored order, and runs the error-handling sequence defined in the rules when an exception escapes.
- `def scope(self, cleanup: bool=True) -> cabc.Generator[Context]` in `click.core.Context.scope / click.core.Context.close` - Error handlers run inside the scope before close() is invoked, so close callbacks always run after them and the context is still current while they run.
- `def truncate_text(text: str, limit: int) -> str` in `click.formatting.truncate_text` - Returns text unchanged when len(text) <= limit; otherwise returns text[:limit - 3] + '...', so the result has exactly `limit` characters. Raises ValueError('limit must be at least 4') when limit < 4, but only when truncation would be needed (len(text) > limit).
- `help_max_length: int | None = None` in `click.shell_completion.ShellComplete.help_max_length` - Class attribute. None disables truncation. An int enables truncation of CompletionItem.help in ZshComplete, FishComplete and PowerShellComplete format_completion; subclasses may override it.
- `def format_completion(self, item: CompletionItem[str]) -> str` in `click.shell_completion.ZshComplete.format_completion / FishComplete.format_completion / PowerShellComplete.format_completion` - Signatures are unchanged. When help_max_length is set, the help text is validated and truncated before the existing escaping and layout are applied.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. Context.call_on_error(f) appends f to the context's error-handler list and returns f itself (identity). Handlers are kept in registration order; nothing is called at registration time. Calling it on a context with no failure has no visible effect.
   - Example: ctx.call_on_error(h1); ctx.call_on_error(h2) -> ctx error list is [h1, h2]; ctx.call_on_error(h1) returns h1 (same object); no output is produced.
2. Error handlers are called only when an exception escapes the context body, which covers parse_args during make_context and invoke during Command.invoke. They are not called for click.exceptions.Exit (raised by ctx.exit(), eager --help, eager --version), and they are not called when the body completes normally. Abort, ClickException subclasses (including UsageError and BadParameter), and KeyboardInterrupt do trigger them.
   - Example: Command with handler h, invoked as `tool --help`: h is never called. Invoked as `tool --count abc` (BadParameter during parse): h is called once with the BadParameter. Invoked successfully: h is not called.
3. When an exception escapes a nested context, the error handlers of the innermost context run first. Each context's handlers run in reverse registration order (LIFO). Then the exception continues to the parent context, whose handlers run the same way, and so on up to the root context.
   - Example: Group 'app' with handler G1, G2 (registered in that order) and subcommand 'sub' with handler S1, S2. 'sub' raises RuntimeError('x'). Handler call order: S2, S1, G2, G1, each receiving the same RuntimeError('x') object.
4. Each error handler is called with exactly one positional argument, the exception object currently propagating, and its return value is ignored. The handler is called while the failing context is still the current context, so get_current_context() returns that context inside the handler.
   - Example: handler = lambda exc: print(type(exc).__name__, get_current_context().info_name); command 'deploy' raises ValueError -> stdout is 'ValueError deploy'.
5. If an error handler raises an exception E2, the propagating exception becomes E2 for the rest of unwinding, and the remaining handlers of that same context still run, each receiving the original exception (not E2). If several handlers raise, the propagating exception is the one raised by the last handler that raised. The original exception is kept as E2.__context__ by Python's normal chaining.
   - Example: Handlers [A, B, C] in registration order; LIFO runs C, B, A. B raises KeyError('k') while the original is ValueError('v'). C and A receive ValueError('v'); the final propagating exception is KeyError('k') with __context__ ValueError('v') after A runs (A returns normally).
6. Ordering within a context on failure is: (1) error handlers, LIFO; (2) close() of that context, which runs call_on_close callbacks in their existing LIFO order; then the exception continues unwinding. Close callbacks run even if an error handler raised.
   - Example: ctx.call_on_close(c1); ctx.call_on_error(h1); ctx.call_on_close(c2). Command raises RuntimeError. Event order: h1, c2, c1, then the RuntimeError propagates.
7. Parse-time failures in make_context: error handlers registered on the context before the failure are called, in LIFO order, but the context is NOT closed and call_on_close callbacks are NOT run. This preserves the existing behaviour of make_context, which never closes a context whose parse_args raised.
   - Example: Parameter callback registers h on ctx and then a later parameter raises BadParameter. h is called with that BadParameter; a call_on_close callback registered on ctx is not called.
8. Decorator on_error(handler) appends handler to f.__click_on_error__ and returns f unchanged. When stacked, the list is in the order the decorators are applied from bottom to top. Command.invoke registers them on the context in that list order, so they are LIFO-ordered during failure as per R3.
   - Example: @click.command() @on_error(a) @on_error(b) def cmd(): raise SystemExit-free RuntimeError. Registration order is [a, b]; on failure handler call order is b, a.
9. In standalone mode (Command.main default), error handlers run before the exception is converted and displayed. The output of a handler therefore appears before the error message printed by ClickException.show() on stderr, and before the exit with the exception's exit code. With standalone_mode=False, the original exception is re-raised after handlers have run.
   - Example: Handler prints 'rolled back' to stdout. Command raises UsageError('bad'). Stdout contains 'rolled back'; stderr contains 'Error: bad'; exit code is 2; with standalone_mode=False the UsageError is raised after 'rolled back' is printed.
10. Handlers registered by on_error are per invocation: each Command.invoke registers fresh handlers on the context it creates, so calling the same command again (via main or CliRunner.invoke) never accumulates handlers from earlier runs. Handlers registered via call_on_error on a context object are discarded when that context is closed.
   - Example: Running CliRunner().invoke(cmd) twice where cmd has one on_error handler h: h is called once per failing run (total 2 calls across two runs), never 3 or more.
11. If no error handlers are registered, the behaviour of Context, Command.invoke, make_context and main is byte-for-byte unchanged: same exceptions, same messages, same close timing, and same exit codes.
   - Example: A command without on_error decorators and without call_on_error calls behaves exactly as click 8.5.1: a UsageError still prints 'Usage: ...' and 'Error: ...' and exits with 2.
12. ShellComplete.help_max_length defaults to None. When it is None, every shell's completion output (bash, zsh, fish, powershell) is identical to click 8.5.1 for all inputs.
   - Example: FishComplete with help_max_length=None, item CompletionItem('deploy', help='Deploy the application to every configured environment') -> 'plain,deploy\tDeploy the application to every configured environment'
13. truncate_text(text, limit) returns text unchanged when len(text) <= limit. Otherwise it returns text[:limit - 3] + '...', whose length is exactly limit. Length is counted in Python str characters, and the '...' is three ASCII periods.
   - Example: truncate_text('Deploy the application to every configured environment', 30) -> 'Deploy the application to e...' (length 30); truncate_text('short', 30) -> 'short'; truncate_text('abcdef', 6) -> 'abcdef'
14. When help_max_length is an int, truncate_text is applied to CompletionItem.help in ZshComplete, FishComplete and PowerShellComplete format_completion. The truncated text is then passed through the same shell-specific escaping and layout as in click 8.5.1, so escaping is never skipped and never applied twice to the '...' marker.
   - Example: FishComplete, help_max_length=30, CompletionItem('deploy', help='Deploy the application to every configured environment') -> 'plain,deploy\tDeploy the application to e...'
15. Validation happens first in ZshComplete, FishComplete and PowerShellComplete format_completion, before any truncation and even when item.help is None or ''. If help_max_length is a bool, raise TypeError('help_max_length must be an int or None'). If it is an int less than 4, raise ValueError('help_max_length must be at least 4'). The type check runs before the value check.
   - Example: help_max_length=True -> TypeError('help_max_length must be an int or None'); help_max_length=3 with CompletionItem('x') -> ValueError('help_max_length must be at least 4'); help_max_length=4 with CompletionItem('x') -> 'plain,x'
16. BashComplete ignores help_max_length completely. It performs no validation and no truncation, so an invalid value such as 3 or True produces the same bash output as click 8.5.1.
   - Example: BashComplete with help_max_length=3 and CompletionItem('run', help='anything') -> the same output as with help_max_length=None
17. Items with help None or '' are never altered. The output is exactly the output the shell formatter produces in click 8.5.1 for those items, and validation from R4 still applies.
   - Example: FishComplete, help_max_length=10, CompletionItem('run') -> 'plain,run'; FishComplete, help_max_length=10, CompletionItem('run', help='') -> 'plain,run'
18. Help text is truncated by character count including any newline characters. Newlines are not removed, collapsed or treated specially by truncate_text. The truncation may cut a multi-line help string mid-line.
   - Example: truncate_text('ab\ncd\nef', 6) -> 'ab\nc...'; truncate_text('ab\ncd\nef', 9) -> 'ab\ncd\nef' (length 8, unchanged)
19. help_max_length is a class attribute resolved per formatter instance through normal attribute lookup. Setting it on a subclass (for example class MyFish(FishComplete): help_max_length = 20) affects only that subclass and its instances. The base ShellComplete value, other shell classes and other subclasses are unaffected, and no state is stored between calls.
   - Example: class Short(FishComplete): help_max_length = 12; after defining it, FishComplete.help_max_length is None and Short().help_max_length == 12
20. CompletionItem.type, CompletionItem.value and the candidate ordering returned by get_completions are never changed by help_max_length. Only the help portion of each formatted line changes.
   - Example: FishComplete, help_max_length=8, items [CompletionItem('a', type='dir', help='long description here'), CompletionItem('b', help='x')] -> lines 'dir,a\tlong de...' and 'plain,b\tx' in the same order as the items
21. truncate_text and help_max_length do not change the public signatures of ShellComplete.complete, ShellComplete.get_completions, shell_complete() or any existing class. Calling truncate_text with limit=None is not supported and raises TypeError from the comparison, as in plain Python.
   - Example: shell_complete(cli, {}, 'tool', '_TOOL_COMPLETE', 'source_fish') returns the same script as click 8.5.1 when no subclass sets help_max_length

## Part 4 - Out of scope

- Running error handlers for success paths or for ctx.exit()/Exit exceptions
- Suppressing or swallowing exceptions: handlers cannot cancel propagation except by raising a different exception (R5)
- Async handlers or awaiting coroutine results
- Changing the text, format, or exit code of ClickException, UsageError, or Abort messages
- Running error handlers on shell completion, --help rendering, or Command.get_help
- Registering error handlers globally or by parameter name
- Retrying the command after an error
- Changing when call_on_close callbacks run on successful invocations
- Reading help_max_length from environment variables, config files or command-line options
- Truncating help text for bash completion or changing bash output in any way
- Word-aware or grapheme-aware truncation; truncation is by Python character count only
- Changing how CompletionItem stores or validates help text
- Adding per-item or per-parameter limits, or any new CompletionItem arguments
- Changing the escaping rules of any shell format
- Wrapping, padding or aligning completion menus or help columns

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
