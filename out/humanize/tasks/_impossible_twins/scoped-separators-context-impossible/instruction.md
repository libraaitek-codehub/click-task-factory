# Add humanize.i18n.separators context manager for scoped thousands and decimal separators

The repository in `/app` is the [humanize](https://github.com/python-humanize/humanize) library (version 8.5.1).

## Part 1 - Why this is needed

A report generator prints several sections, each of which must use a different number format, for example a French-style table next to an English-style summary. Today the only way to change separators is activate(), which is process-wide and must be undone by hand, so an exception in the middle of a section leaves the whole process in the wrong format. A scoped context manager lets each section set its separators for exactly its own block and restores the previous state automatically.

## Part 2 - What to build

Add a context manager, humanize.i18n.separators(thousands=None, decimal=None), that temporarily overrides the separators returned by thousands_separator() and decimal_separator(). Overrides are stored in a contextvars.ContextVar, so they are isolated per thread and per asyncio task, they nest, and they are restored on exit even when the block raises. Passing None for a parameter leaves that separator to the enclosing state. Overrides take precedence over activate() and deactivate(), which keep working unchanged underneath. intcomma() picks up the overridden thousands separator and, when ndigits is given, the overridden decimal separator. With no override active, every function behaves exactly as in 4.17.0.

Public interface:

- `def separators(thousands: str | None = None, decimal: str | None = None) -> contextlib.AbstractContextManager[None]` in `humanize.i18n.separators` - Context manager that overrides thousands_separator() and/or decimal_separator() for the current context until the block exits, then restores the previous state.
- `def thousands_separator() -> str; def decimal_separator() -> str` in `humanize.i18n.thousands_separator and humanize.i18n.decimal_separator` - Return the innermost active separators() override for their parameter if one is set, otherwise the value derived from the active locale as before.
- `def intcomma(value: NumberOrString, ndigits: int | None = None) -> str` in `humanize.number.intcomma` - Unchanged signature; its output uses the thousands and decimal separators currently in effect, so it honours separators().

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. Inside a `with separators(thousands=X)` block, thousands_separator() returns X. After the block exits, it returns the value it returned before the block was entered. The same applies to decimal= and decimal_separator().
   - Example: with separators(thousands='.'): thousands_separator() -> '.'; after the block: thousands_separator() -> ',' (the en default with no activate() call)
2. A parameter left as None does not override anything. `separators(thousands='.')` leaves decimal_separator() unchanged. `separators()` with no arguments is valid and changes nothing.
   - Example: with separators(decimal=','): thousands_separator() -> ',' and decimal_separator() -> ','  (the thousands value is still the default ',' from the locale)
3. Nested blocks stack. An inner block overrides only the parameters it sets to non-None. When the inner block exits, the outer block's values are visible again, including for parameters the inner block did not touch.
   - Example: with separators(thousands='.', decimal=','): with separators(thousands=' '): thousands_separator() -> ' ', decimal_separator() -> ','; after the inner block: thousands_separator() -> '.', decimal_separator() -> ','
4. On exit, the state is restored even if the block raises. The exception propagates unchanged, and it is not wrapped or suppressed.
   - Example: try: with separators(thousands='.'): raise KeyError('x') -> KeyError('x') is raised; afterwards thousands_separator() -> ','
5. Arguments are validated on entry, before any state changes. Checks run in this order: (a) a non-None thousands that is not a str raises TypeError('thousands must be str or None, not int') with the actual type name; (b) the same check for decimal raises TypeError('decimal must be str or None, not int'); (c) a str thousands longer than 1 character raises ValueError('thousands must be empty or a single character'); (d) a str decimal whose length is not exactly 1 raises ValueError('decimal must be exactly one character'); (e) a non-empty thousands equal to a non-None decimal raises ValueError('thousands and decimal separators must differ'). A failed call leaves the state unchanged.
   - Example: separators(thousands=1) -> TypeError('thousands must be str or None, not int'); separators(decimal='') -> ValueError('decimal must be exactly one character'); separators(thousands='.', decimal='.') -> ValueError('thousands and decimal separators must differ')
6. An empty string is a valid thousands separator and means no grouping separator. intcomma() then returns the digits without separators.
   - Example: with separators(thousands=''): intcomma(1234567) -> '1234567'
7. intcomma(value) with no ndigits uses the current thousands separator to group digits in threes. intcomma(value, ndigits) additionally joins the fractional part with the current decimal separator instead of '.'.
   - Example: with separators(thousands='.', decimal=','): intcomma(1234567.891, 2) -> '1.234.567,89'; intcomma(1234567) -> '1.234.567'
8. Precedence: an active separators() override takes priority over activate() and deactivate(). Calling activate() or deactivate() inside a separators() block does not change the overridden values until the block exits. When the block exits, the separators come from whatever activate()/deactivate() state is current at that moment.
   - Example: with separators(thousands='.'): activate('fr_FR'); thousands_separator() -> '.'; after the block, with no later activate(): thousands_separator() -> the value for fr_FR is not used until another activate() is called; the result is the locale value set by the last activate() call
9. Overrides are isolated per execution context. An override set in one thread or asyncio task (through contextvars) is not visible in other threads or tasks started earlier or concurrently. A new thread starts with no override from the parent.
   - Example: In the main thread, inside with separators(thousands='.'): a worker thread started with threading.Thread calls thousands_separator() and gets ',' (the default), not '.'
10. With no separators() block active, every function in humanize returns exactly the same output as in 4.17.0 for the same inputs and activate()/deactivate() history. The new code path must not change any existing result.
   - Example: Without any separators() call: intcomma(1234567) -> '1,234,567' and thousands_separator() -> ','

## Part 4 - Out of scope

- Adding separators() parameters for naturalsize, intword, metric or other formatters beyond intcomma
- Changing the translation catalogues or the output of activate() or get_translation()
- Persisting overrides across processes or writing them to environment variables or config files
- Locale-aware validation of separator characters (any single character is accepted)
- Adding a decorator form or a global setter; only the context manager is added

## Part 5 - Constraints

- Keep every existing humanize behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of humanize's existing tests must keep passing.
