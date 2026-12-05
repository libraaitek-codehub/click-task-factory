# Add inheritable help variables with {command_path} substitution to click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Maintainers of multi-command CLIs that are packaged under different names (or embedded as subcommands of another tool) want their help text and epilog to show the actual invocation path and project-specific values without hard-coding them. Today the help text is printed verbatim, so an epilog like 'See {command_path} --help for details' shows the literal braces, and the same text cannot be reused across a tree of commands. Opt-in help variables, inherited by subcommands and reset per invocation, let each command keep one template and render correctly wherever it is mounted.

This feature was requested by click users: https://github.com/pallets/click/issues/2683

## Part 2 - What to build

Add opt-in help variable substitution. A Context may carry a mapping of named help variables that is inherited as a snapshot by child contexts, can be overridden per context, is limited to 16 user-defined names, and is cleared per context with a reset method. When a context has help variables enabled (its mapping is not None), the built-in token {command_path} and every user-defined token of the form {name} are replaced in the Command help text and epilog when help is rendered. When the feature is not enabled, help output is byte-for-byte unchanged, including for help text that contains literal braces. The substitution logic lives in formatting.py and is invoked from Command.format_help_text and Command.format_epilog in core.py.

Public interface:

- `def __init__(self, command: Command, parent: Context | None=None, ..., help_vars: cabc.Mapping[str, str] | None=None, **existing_kwargs) -> None` in `click.core.Context.__init__` - Adds a keyword-only-by-convention argument help_vars; when None and parent has help variables enabled, a snapshot copy of the parent's mapping is used, otherwise help variables stay disabled (None).
- `def set_help_var(self, name: str, value: str) -> None` in `click.core.Context.set_help_var` - Enables help variables on this context if needed and sets one user-defined variable, subject to name validation and the 16-variable limit.
- `def reset_help_vars(self) -> None` in `click.core.Context.reset_help_vars` - Disables help variable substitution for this context and discards all user-defined variables; it does not affect the parent or already-created children.
- `def substitute_help_vars(text: str, command_path: str, variables: cabc.Mapping[str, str] | None) -> str` in `click.formatting.substitute_help_vars` - Returns text with each exact token {command_path} and {name} for every name in variables replaced by its value, leaving all other braces untouched; returns text unchanged when variables is None.
- `unchanged signatures; now call substitute_help_vars on self.help and self.epilog using ctx.command_path and ctx._help_vars before wrapping` in `click.core.Command.format_help_text and click.core.Command.format_epilog` - Help text and epilog are substituted before paragraph wrapping so that substituted values are wrapped like any other text.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. A new Context whose help_vars argument is None and whose parent has help variables disabled (None) must have help variables disabled. Calling set_help_var on a context with disabled help variables must enable them, creating an empty user mapping before storing the value. Enablement is a per-context property: contexts without parent state start disabled.
   - Example: ctx = Context(cmd); ctx.set_help_var('org', 'Acme') -> ctx enabled with {'org': 'Acme'}; Context(cmd).get help vars is disabled (None).
2. Substitution only happens when the rendering context has help variables enabled. When disabled, Command.format_help_text and Command.format_epilog must produce exactly the same output as click 8.5.1, including help text that contains the literal strings '{command_path}' or '{org}'.
   - Example: Command(name='tool', help='Run {command_path} now.') rendered with a context that never called set_help_var -> the help paragraph reads 'Run {command_path} now.' unchanged.
3. When enabled, substitute_help_vars replaces each exact occurrence of '{command_path}' with the value of ctx.command_path at render time, and each exact occurrence of '{name}' for a user-defined name with its value. Tokens are matched case-sensitively, names are not nested, and replacement is a single left-to-right pass so substituted values are never re-scanned. Unknown tokens such as '{missing}' are left unchanged.
   - Example: With set_help_var('org', 'Acme') on a context whose command_path is 'tool sub', the epilog 'Run {command_path} for {org}; {missing} stays.' renders as 'Run tool sub for Acme; {missing} stays.'
4. Variable names must match the regular expression ^[a-z_][a-z0-9_]*$ and must not equal 'command_path'. Otherwise set_help_var raises ValueError with the exact message "invalid help variable name 'NAME'" where NAME is the given string as passed, and nothing is stored.
   - Example: ctx.set_help_var('Org', 'x') -> ValueError: invalid help variable name 'Org'; ctx.set_help_var('command_path', 'x') -> ValueError: invalid help variable name 'command_path'.
5. A context may hold at most 16 user-defined help variables. Setting a seventeenth distinct name raises RuntimeError with the exact message 'too many help variables (limit is 16)' and leaves the mapping unchanged. Overwriting an existing name never counts against the limit.
   - Example: After 16 distinct names are set, set_help_var('extra', 'v') -> RuntimeError: too many help variables (limit is 16); set_help_var(<one of the 16 names>, 'new') succeeds and replaces the value.
6. Child contexts created with a parent whose help variables are enabled receive a shallow copy of the parent's mapping at construction time. Later changes to the parent do not appear in the child, and changes to the child do not appear in the parent. A child may override an inherited name with set_help_var, and that override counts toward the child's own 16-name limit only if the name is new to the child.
   - Example: parent.set_help_var('org','Acme'); child = Context(sub, parent=parent); child.set_help_var('org','Beta') -> child renders 'Beta', parent still renders 'Acme'; parent.set_help_var('env','prod') afterwards is not visible in child.
7. reset_help_vars sets the context's help variables back to disabled (None) and only affects that context. After reset, format_help_text and format_epilog on that context render unsubstituted text, and set_help_var re-enables with an empty mapping. Contexts created by make_context in a later invocation never inherit state from a previous invocation, because each new root context starts with help_vars None unless the caller passes help_vars explicitly.
   - Example: ctx.set_help_var('org','Acme'); ctx.reset_help_vars(); ctx.get_help() contains '{org}' literally; running the same Command twice through CliRunner.invoke with no help_vars argument renders the second run's help without any variables from the first run.
8. Substitution is applied to Command.help before paragraph wrapping and to Command.epilog before it is written, so substituted values participate in the normal wrapping and indentation rules of format_help_text and format_epilog. The epilog keeps its existing rule of being written at column zero after the options section.
   - Example: A help text 'Usage notes for {command_path} ...' with command_path 'tool sub' and a 78-column width wraps exactly as the string 'Usage notes for tool sub ...' would wrap if it had been typed literally.
9. Help variables do not affect Command.get_short_help_str, the 'Commands:' listing in Group.format_commands, Command.to_info_dict, usage lines, option help records, or error messages. Only the help text paragraphs and the epilog from format_help_text and format_epilog are substituted.
   - Example: A subcommand whose help is 'Works for {org}.' listed under 'Commands:' still shows 'Works for {org}.' truncated as before, while its own --help page shows 'Works for Acme.' when org is set on its context.

## Part 4 - Out of scope

- Substituting help variables in option help strings, argument help strings, metavars, or the usage line
- Nested or recursive substitution, escaping syntax such as '{{', or format-spec mini-language support
- Reading help variables from environment variables, config files, or default_map
- Automatic propagation from a parent context created after the child, or live links between contexts
- Changing the behaviour of Command.get_help_option, help option names, or the --help flag itself
- Any new CLI option, decorator, or Command constructor argument

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
