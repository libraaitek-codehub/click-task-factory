# Add CompletionSkipped to click shell completion

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Maintainers of CLIs whose parameter types query remote or local resources (hosts, database names, cloud regions) need completion to fail quietly when the resource is not reachable for the current partial input. Today any exception raised inside a type's shell_complete either breaks the whole completion script or forces authors to wrap every call in a broad try/except that also hides real bugs. A dedicated signal lets the author skip only that parameter while the rest of the completion output and the cleanup of the completion context still behave predictably.

## Part 2 - What to build

Add a public exception class click.shell_completion.CompletionSkipped. When a ParamType.shell_complete implementation raises it, click treats that parameter as contributing no completion items: the exception does not escape, the other parameters and subcommands still contribute their items in the usual order, and nothing is written to stdout or stderr. Any other exception keeps propagating exactly as before. Completion-context cleanup (call_on_close callbacks) runs after the items are gathered on success, and before the exception propagates on failure. The feature touches shell_completion.py for the class, the completion driver and the context cleanup, and core.py where Parameter.shell_complete collects per-parameter items.

Public interface:

- `class CompletionSkipped(Exception)` in `click.shell_completion.CompletionSkipped` - Raised by a ParamType.shell_complete implementation, or by a custom autocompletion callable, to say that this parameter contributes no completion items for the current incomplete value; the message argument is accepted but never displayed.
- `def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]` in `click.core.Parameter.shell_complete` - Unchanged signature; now returns an empty list instead of propagating CompletionSkipped raised by either the parameter's type or its custom autocompletion callable.
- `def complete(self) -> str` in `click.shell_completion.ShellComplete.complete` - Unchanged signature; guarantees that every completion context created for this run is closed exactly once, on success and on error.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. click.shell_completion.CompletionSkipped is a subclass of Exception (not of click.ClickException, not of UsageError) and is importable from click.shell_completion. It has no extra attributes beyond those of Exception; its single positional message argument is accepted and ignored for display purposes.
   - Example: issubclass(CompletionSkipped, click.ClickException) -> False; str(CompletionSkipped('db down')) -> 'db down' but nothing containing 'db down' is ever printed during completion.
2. When Parameter.shell_complete obtains items from the type's shell_complete (or from a custom autocompletion callable, see R12) and that call raises CompletionSkipped, the method returns an empty list for that parameter and the exception does not propagate out of Parameter.shell_complete.
   - Example: A type Hosts whose shell_complete raises CompletionSkipped for any incomplete starting with '@' -> Parameter.shell_complete(ctx, '@x') returns [] and does not raise.
3. Skipping affects only the parameter whose type (or custom callable) raised. Items contributed by every other parameter of the same command, and by subcommand names, are still returned, in the same order they would have been without the skip.
   - Example: Command 'sync' with options --host (type Hosts) and --force (flag), incomplete '--' and Hosts raising for '--' -> the result still contains CompletionItem('--force') and the other option names, in the normal order.
4. Any exception other than CompletionSkipped raised from a type's shell_complete or a custom autocompletion callable is not caught by the new logic and propagates unchanged out of Command.shell_complete and ShellComplete.complete, exactly as in click 8.5.1.
   - Example: A type whose shell_complete raises ValueError('boom') -> ShellComplete.complete() raises ValueError('boom') with the same message.
5. Output is unaffected by a skip: ShellComplete.complete() writes nothing extra to stdout or stderr, and the returned string is formatted from the remaining items only. A run in which every parameter skipped and there are no subcommands produces the same output as a run with zero completion items.
   - Example: Bash driver, COMP_WORDS='tool sync --host @', skip for '@' and no other matches -> complete() returns '' (empty string) and nothing is written to stderr.
6. The completion context created for one ShellComplete.complete() call is closed exactly once. If completion succeeds, its call_on_close callbacks run after the completion items have been computed and before complete() returns. If an exception other than CompletionSkipped propagates, the callbacks run before that exception leaves complete(), and the exception is re-raised unchanged.
   - Example: A context with ctx.call_on_close(lambda: log.append('closed')) and a non-skip error raised during completion -> after the ValueError escapes, log == ['closed'].
7. Within one completion run the order of events is: (1) the subcommand or parameter items are collected in declaration order, skipping any CompletionSkipped parameter; (2) the items are formatted by the shell-specific format_completion; (3) the context is closed; (4) the formatted string is returned. Step (3) never happens before step (1) finishes.
   - Example: A call_on_close callback that records the value of a list of items seen so far observes the full list of collected CompletionItems, not an empty list.
8. click.exceptions.augment_usage_errors does not treat CompletionSkipped as a usage error: a CompletionSkipped raised inside a parameter's completion is not rewritten into a UsageError and does not print the 'Usage:' line.
   - Example: Within augment_usage_errors(ctx, param) a raised CompletionSkipped passes through the context manager unchanged to Parameter.shell_complete, which then returns [].
9. A CompletionSkipped raised while a parameter is being completed does not change the command's parsing, the value of any parameter, or the parameter source recorded on the context; it only affects completion output.
   - Example: After a completion run that skipped Hosts, ctx.get_parameter_source('host') is still None because no parsing occurred.
10. Skipping is per call: a CompletionSkipped raised for one incomplete value does not mark the parameter or type as disabled, so the next completion run with a different incomplete value calls the type's shell_complete again.
   - Example: Two consecutive runs with incomplete '@' (skipped) then incomplete 'ex' (returns CompletionItem('example.com')) -> the second run returns ['example.com'].
11. Normal (non-completion) invocation is unchanged: CompletionSkipped is never caught by Command.main, Context.invoke or parsing code paths. If a user callback raises CompletionSkipped during normal execution it propagates as an ordinary exception and is not converted to an exit code.
   - Example: A command callback that raises CompletionSkipped('x') under CliRunner.invoke -> result.exception is the CompletionSkipped instance and result.exit_code is 1.
12. Precedence: when a parameter has a custom autocompletion callable, that callable replaces the type's shell_complete as it does today, and the type's shell_complete is not called at all for that parameter. CompletionSkipped raised by the custom callable is handled exactly as R2 describes. Custom callables returning plain strings are still normalised to CompletionItem only when no skip occurred.
   - Example: Option('--host', type=Hosts, autocompletion=f) where f raises CompletionSkipped -> Parameter.shell_complete returns [] and Hosts.shell_complete is never invoked for that run; if f returns ['a.com'] the result is [CompletionItem('a.com')].
13. Multiple values: for an option or argument with multiple=True or nargs greater than 1, the skip decision is made once per call to Parameter.shell_complete for the current incomplete value, not once per value already consumed on the command line. Values already consumed earlier in the line are left as parsed and are not recounted or removed from the output of other parameters.
   - Example: Option('--host', multiple=True, type=Hosts) with COMP_WORDS='tool sync --host a --host @' and Hosts skipping '@' -> the Hosts contribution is [] once, the value 'a' is not re-completed, and no other parameter's items change.
14. Nested contexts: when completion resolves a chain of group and subcommand contexts, a skip in an outer context does not close or otherwise affect inner contexts. All contexts created for the run are closed innermost first, each exactly once. If a call_on_close callback raises during the success path, that exception propagates out of complete() and no formatted string is returned; if a callback raises while another exception is already propagating, the callback's exception replaces it and the original exception is attached as __context__.
   - Example: Group 'tool' with option --region (type Regions, skipped) and subcommand 'sync' with a callback registered via ctx.call_on_close(lambda: log.append('sync')) on the inner context and log.append('tool') on the outer one -> log == ['sync', 'tool'] after a successful run.

## Part 4 - Out of scope

- Adding a timeout or any time-based behaviour to completion
- Changing the output format of any shell completion script or the set of shells supported
- Catching exceptions raised by Group.get_command or Group.list_commands
- Logging, warning or printing a message when a parameter is skipped
- Caching completion results across runs or across ShellComplete instances
- Changing how CompletionItem objects are constructed or sorted
- Making CompletionSkipped affect help output, usage output or error messages
- Adding a new command-line option or environment variable to control skipping

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
