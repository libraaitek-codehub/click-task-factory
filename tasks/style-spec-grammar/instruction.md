# Add a style spec grammar for styling terminal output in click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Maintainers of CLIs that let users configure colours through an environment variable or a single option need to write styles as one string, such as 'bold,fg=red'. Today each application has to write its own parser for that string and map it onto click.style() keyword arguments, and the error messages differ from one application to the next. A single documented grammar with exact accept and reject rules gives every CLI the same syntax and the same error text.

This feature was requested by click users: https://github.com/pallets/click/issues/3022

## Part 2 - What to build

Add parse_style_spec(spec) in termui.py. It parses a comma-separated style string into a dict of keyword arguments accepted by click.style(), and rejects malformed input with exact messages that name the 1-based position of the offending item. Add an optional style_spec keyword to secho() that is parsed and merged under the explicit style keyword arguments, so explicit arguments win. Add a StyleSpec ParamType in types.py so an Option or Argument can take a style spec directly. The parse result is a fresh dict, and when the feature is not used, click behaves exactly as before.

Public interface:

- `def parse_style_spec(spec: str) -> dict[str, t.Any]` in `click.termui.parse_style_spec` - Parses a style spec string into a new dict of keyword arguments for click.style(), or raises ValueError with an exact message on the first error found.
- `def secho(message: t.Any | None=None, file: t.IO[t.AnyStr] | None=None, nl: bool=True, err: bool=False, color: bool | None=None, style_spec: str | None=None, **styles: t.Any) -> None` in `click.termui.secho keyword style_spec` - When style_spec is not None it is parsed with parse_style_spec and the result is used as styles, except that explicit **styles keys override the parsed keys.
- `class StyleSpec(ParamType[dict[str, t.Any]]) with name 'style spec' and convert(value: str, param, ctx) -> dict[str, t.Any]` in `click.types.StyleSpec` - A parameter type that converts a string with parse_style_spec and reports a parse failure as a BadParameter whose message is the parser message.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. The spec is split on the comma character. Each part is stripped of leading and trailing ASCII spaces, and the stripped parts are the items. Items are numbered from 1 in order. If the whole spec is empty or contains only spaces, raise ValueError('empty style spec'). If any item is empty after stripping, raise ValueError('empty item at position N') where N is that item's number. A trailing comma therefore produces an empty item at the position after the last real item.
   - Example: parse_style_spec('') -> ValueError 'empty style spec'; parse_style_spec('bold,') -> ValueError 'empty item at position 2'; parse_style_spec(' bold , fg=red ') -> {'bold': True, 'fg': 'red'}
2. The attribute items are exactly these lowercase words: bold, dim, italic, underline, overline, blink, reverse, strikethrough. Each one maps to the key of the same name with the value True. Any other item that has no '=' is rejected with ValueError("unknown style item 'X' at position N"), where X is the stripped item text.
   - Example: parse_style_spec('bold,underline') -> {'bold': True, 'underline': True}; parse_style_spec('Bold') -> ValueError "unknown style item 'Bold' at position 1"; parse_style_spec('no-bold') -> ValueError "unknown style item 'no-bold' at position 1"
3. The item forms fg=VALUE and bg=VALUE set the foreground and background colour. VALUE must be one of the 16 names black, red, green, yellow, blue, magenta, cyan, white, bright_black, bright_red, bright_green, bright_yellow, bright_blue, bright_magenta, bright_cyan, bright_white, or a decimal integer from 0 to 255 written without a sign and without leading zeros (so '0' is valid, '007' is not). The name is kept as a str and the integer is kept as an int. Any other VALUE, including an empty one, raises ValueError("invalid color 'VALUE' for KEY at position N"), where KEY is fg or bg.
   - Example: parse_style_spec('fg=red,bg=200') -> {'fg': 'red', 'bg': 200}; parse_style_spec('fg=Red') -> ValueError "invalid color 'Red' for fg at position 1"; parse_style_spec('bg=256') -> ValueError "invalid color '256' for bg at position 1"; parse_style_spec('fg=') -> ValueError "invalid color '' for fg at position 1"
4. Any item whose key before '=' is neither fg nor bg, or that contains '=' while being an attribute name, is rejected with ValueError("unknown style item 'X' at position N") where X is the whole stripped item. The check order for one item is: empty check (R1), then if it contains '=' the fg/bg check (R3) on the part before '=' with the value, otherwise the attribute check (R2).
   - Example: parse_style_spec('size=3') -> ValueError "unknown style item 'size=3' at position 1"; parse_style_spec('bold=yes') -> ValueError "unknown style item 'bold=yes' at position 1"
5. Each key may appear at most once in a spec. The keys are the attribute names and fg and bg. A repeated key raises ValueError("duplicate item 'KEY' at position N"), where KEY is the key name and N is the position of the repeated item. A repeated key is reported before its value is checked, so 'fg=red,fg=nope' raises the duplicate error at position 2.
   - Example: parse_style_spec('bold,bold') -> ValueError "duplicate item 'bold' at position 2"; parse_style_spec('fg=red,fg=nope') -> ValueError "duplicate item 'fg' at position 2"
6. Parsing stops at the first error found while scanning items from left to right, and that error is the only one reported. The returned dict keeps the items in the order they were written, and each call returns a new dict. Mutating one returned dict never affects another call.
   - Example: parse_style_spec('bogus,bold,,fg=zz') -> ValueError "unknown style item 'bogus' at position 1"; d = parse_style_spec('bold'); d['dim'] = True; parse_style_spec('bold') == {'bold': True}
7. secho(message, ..., style_spec=S, **styles) with S not None first calls parse_style_spec(S). A ValueError from the parser propagates before anything is written to the file. On success the parsed dict is merged with the explicit styles so that every key in styles replaces the same key from the spec, and the other spec keys are kept. The merged dict is then used exactly as explicit styles are used today, including the color argument and the stripping of ANSI codes when colour is disabled.
   - Example: secho('x', style_spec='bold,fg=red', fg='green') produces the same bytes as secho('x', bold=True, fg='green'); secho('x', style_spec='fg=zz') writes nothing and raises ValueError "invalid color 'zz' for fg at position 1"
8. When style_spec is None, which is the default, secho behaves exactly as it did before this change: the parser is not called, and the styles dict is the same as before. Passing an empty string for style_spec is not the same as None and raises ValueError('empty style spec').
   - Example: secho('x', fg='red') is unchanged; secho('x', style_spec='') raises ValueError 'empty style spec' and writes nothing
9. StyleSpec.convert(value, param, ctx) returns parse_style_spec(value) for a str value. When parse_style_spec raises ValueError, convert calls self.fail(str(exc), param, ctx), so the user sees a BadParameter whose message is exactly the parser message. A dict value is not accepted and is reported with self.fail("expected a style spec string", param, ctx). The name attribute of the type is 'style spec'.
   - Example: An Option(type=StyleSpec()) given --style 'fg=nope' shows the error 'Error: Invalid value for '--style': invalid color 'nope' for fg at position 1'; StyleSpec().name == 'style spec'
10. An Option with type=StyleSpec() that has a default string or an envvar gets the same validation. The default or envvar value is converted with StyleSpec.convert, so an invalid default raises the same BadParameter at parse time. A default of None is not converted and stays None, as with any other type.
   - Example: Option('--style', type=StyleSpec(), default='bold,bogus') fails when the command runs with "Invalid value for '--style': unknown style item 'bogus' at position 2"; Option('--style', type=StyleSpec(), default=None) gives None

## Part 4 - Out of scope

- Hex colour values, RGB tuples, or the 256-colour names used by other libraries
- Negated items such as no-bold or a reset item
- Reading style specs from environment variables or config files by itself
- Changes to click.style(), echo(), or the ANSI output produced by style()
- Shell completion for style spec items
- Changes to the help output or metavar of StyleSpec options
- Tokens separated by whitespace instead of commas

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
