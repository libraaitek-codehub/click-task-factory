# Add CliRunner.env_scope with explicit environment precedence to click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Test authors who drive a CLI with CliRunner often need the same environment variables across several invoke() calls, while overriding some of them for a single call or a block of calls. Today they must copy and re-pass env dicts by hand, and it is unclear which env value wins when the runner, a block, and a call all set the same variable. A scoped environment with a documented priority order lets test suites express setup once and override it precisely.

## Part 2 - What to build

CliRunner gains a context manager, env_scope(env), that pushes a named-variable environment layer onto the runner for the duration of a with-block. Layers are resolved per variable with a fixed priority: the env passed to invoke() or isolation() is highest, then the innermost active env_scope, then outer env_scopes, then the CliRunner(env=...) constructor mapping. A value of None at any layer means the variable is unset and masks all lower layers. Without any env_scope use, behaviour is identical to click 8.5.1.

Public interface:

- `def env_scope(self, env: cabc.Mapping[str, str | None]) -> cabc.Generator[None]` in `click.testing.CliRunner.env_scope` - Context manager (decorated with contextlib.contextmanager) that pushes env as a new layer on the runner's scope stack for the duration of the with-block and pops it on exit, including when an exception propagates.
- `def make_env(self, overrides: cabc.Mapping[str, str | None] | None = None) -> cabc.Mapping[str, str | None]` in `click.testing.CliRunner.make_env` - Unchanged signature; now resolves the environment from the constructor env, active env_scope layers (outermost to innermost), and then overrides, using the priority rules below.
- `def _merge_env_layers(layers: cabc.Sequence[cabc.Mapping[str, str | None]]) -> dict[str, str | None]` in `click.utils._merge_env_layers (private helper used by CliRunner.make_env)` - Takes layers ordered lowest to highest priority and returns one dict where each key takes the value from the highest layer that defines it, with None kept as an explicit unset marker.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. CliRunner.env_scope(env) is a context manager. On entry it pushes env onto the runner's scope stack. On exit, including when an exception propagates out of the with-block, it pops exactly the layer it pushed. The exception is not suppressed.
   - Example: r = CliRunner(); with r.env_scope({'A': '1'}): pass; then r.make_env() has no key 'A' (value of 'A' is absent from the result). With `with r.env_scope({'A': '1'}): raise ValueError` the ValueError propagates and the stack is empty afterwards.
2. Priority, highest to lowest, for each variable name: (1) the env argument of CliRunner.invoke() or CliRunner.isolation(); (2) the innermost active env_scope that defines the name; (3) outer active env_scope layers, innermost first; (4) the CliRunner(env=...) constructor mapping. The first layer that defines the name decides its value.
   - Example: r = CliRunner(env={'MODE': 'ctor', 'X': 'ctor'}); with r.env_scope({'MODE': 'outer'}): with r.env_scope({'MODE': 'inner'}): r.make_env({'MODE': 'call'})['MODE'] == 'call'; r.make_env()['MODE'] == 'inner'; r.make_env()['X'] == 'ctor'.
3. A value of None in any layer marks the variable as unset. It masks every lower-priority layer for that name, and the variable is removed from the environment seen by the invoked command. It does not fall through to lower layers.
   - Example: r = CliRunner(env={'TOKEN': 'abc'}); with r.env_scope({'TOKEN': None}): r.make_env()['TOKEN'] is None. Calling r.invoke(cmd, env={'TOKEN': None}) inside a scope that sets TOKEN='x' also leaves TOKEN unset for the command.
4. Layers are resolved per variable name. A layer that does not mention a name does not affect it. Names not defined by any layer are absent from the result, except that make_env returns the same keys it returned in click 8.5.1 when no scope is active.
   - Example: r = CliRunner(env={'A': '1'}); with r.env_scope({'B': '2'}): r.make_env() == {'A': '1', 'B': '2'} (order of keys is not significant).
5. Backward compatibility: when no env_scope is active, CliRunner.make_env(overrides) and CliRunner.invoke(..., env=...) produce exactly the same mapping and command environment as in click 8.5.1. In particular CliRunner(env={'A': None}) still removes A.
   - Example: CliRunner(env={'A': 'x'}).make_env({'A': None})['A'] is None, as before; CliRunner().make_env() returns {} when no constructor env exists and no scope is active.
6. Scope state is per CliRunner instance and persists across any number of invoke() calls inside the same with-block. Each invoke() call reads the stack at the time it runs and does not clear it. After the outermost with-block exits the stack is empty again.
   - Example: r = CliRunner(); with r.env_scope({'V': 'set'}): r.invoke(cmd1).exit_code; r.invoke(cmd2) both see V='set'. After the block, r.make_env() == {} (no V).
7. Validation happens on entry to env_scope, before anything is pushed. Keys are checked first in iteration order: a key that is not a str, or is an empty string, or contains '=', raises TypeError with the message "env_scope keys must be non-empty strings without '='; got {key!r}". Values are then checked in iteration order: a value that is neither str nor None raises TypeError with the message "env_scope value for {key!r} must be str or None, got {type_name}", where type_name is type(value).__name__. The first failing item decides the message, and the stack is unchanged when an error is raised.
   - Example: with CliRunner().env_scope({'OK': 'a', 'BAD': 3}): raises TypeError "env_scope value for 'BAD' must be str or None, got int". with CliRunner().env_scope({'A=B': 'x'}): raises TypeError "env_scope keys must be non-empty strings without '='; got 'A=B'".
8. Exit order is checked. Each env_scope exit must pop its own layer. If the top of the stack is not the layer this with-block pushed (for example because the generator was resumed out of order), CliRunner raises RuntimeError with the message "env_scope exited out of order" and leaves the stack unchanged.
   - Example: cm1 = r.env_scope({'A':'1'}); cm2 = r.env_scope({'B':'2'}); cm1.__enter__(); cm2.__enter__(); cm1.__exit__(None, None, None) raises RuntimeError "env_scope exited out of order"; the stack still contains both layers.
9. CliRunner.isolation(env=...) is treated as the same highest-priority layer as invoke(env=...). Result objects, exit codes, output and exception handling are otherwise unchanged by this feature.
   - Example: with r.env_scope({'Z': 'scope'}): with r.isolation(env={'Z': 'iso'}) as (out, err, _): os.environ['Z'] == 'iso' and after the isolation block os.environ['Z'] is restored to its prior value.
10. The merge helper _merge_env_layers(layers) processes layers in the given order, later layers overriding earlier ones per key, and returns a new dict. It never mutates the input mappings. An empty sequence returns an empty dict.
   - Example: _merge_env_layers([{'A':'1','B':None}, {'B':'2'}]) == {'A':'1','B':'2'}; _merge_env_layers([]) == {}; the input dicts are unchanged after the call.

## Part 4 - Out of scope

- Reading os.environ or any process environment as a layer; resolution uses only the runner, scopes, and call arguments.
- Changing how the command itself reads environment variables or how Option.envvar is resolved in core.py.
- Adding a persistent or file-based environment loader.
- Adding assertion helpers or changing Result attributes.
- Nested env_scope objects that can be re-entered or reused after exit.
- Thread-safety guarantees across concurrent invoke() calls on the same runner.
- Changes to the help output, shell completion, or the CLI argument parser.

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
