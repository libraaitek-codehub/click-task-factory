# Add file_encoding Context setting with precedence over the locale default

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

A CLI author who ships a tool that reads and writes legacy text files (for example Latin-1 exports from older systems) must currently pass encoding= to every File parameter and every open_file call. This makes a single application-wide default hard to maintain and easy to get inconsistent across subcommands. A context-level file_encoding setting lets the root group declare the encoding once, lets subcommands inherit or override it, and keeps explicit per-parameter encodings as the strongest choice.

## Part 2 - What to build

Add a keyword argument file_encoding to Context that stores a default text encoding for file handling in that context tree. Child contexts inherit the parent's value unless they set their own. Constructor values are type-checked and looked up before the context is used. File.convert and utils.open_file resolve the encoding in a fixed order: an explicit encoding on the File type or open_file call, then the encoding of the current context, then None (the locale default). Binary modes and the '-' stdin/stdout path ignore the setting. When no file_encoding is set anywhere, behaviour is unchanged from click 8.5.1.

Public interface:

- `def __init__(self, command: Command, parent: Context | None=None, info_name: str | None=None, obj: t.Any | None=None, ..., file_encoding: str | None=None, ...) -> None` in `click.core.Context.__init__` - New keyword argument stored as the attribute Context.file_encoding; None means 'not set in this context'. Non-None values are validated before any other context state is read.
- `file_encoding: str | None` in `click.core.Context.file_encoding` - Effective default text encoding for this context, either set explicitly or inherited from the parent at construction time. A plain attribute: assignments after construction are not validated.
- `def resolve_file_encoding(explicit: str | None, mode: str, ctx: Context | None = None) -> str | None` in `click.utils.resolve_file_encoding` - Returns the encoding to use for opening a file in the given mode, applying the precedence explicit > ctx.file_encoding > None, and None for any mode containing 'b'. Performs no validation and never raises.
- `def convert(self, value: str | os.PathLike[str] | t.IO[t.Any], param: Parameter | None, ctx: Context | None) -> t.IO[t.Any]` in `click.types.File.convert` - Resolves the encoding via resolve_file_encoding at conversion time, before any lazy opening, and passes the result to the opened or lazy file. Exceptions raised by open (including LookupError for unknown encodings) propagate unchanged and are not converted to BadParameter.
- `def open_file(filename: str | os.PathLike[str], mode: str='r', encoding: str | None=None, errors: str | None='strict', lazy: bool=False, atomic: bool=False) -> t.IO[t.Any]` in `click.utils.open_file` - When encoding is None, the encoding is taken from resolve_file_encoding using the current context (if any); an explicit encoding argument always wins.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. Context.__init__ accepts file_encoding: str | None = None and stores it as the attribute file_encoding. If the value is not None and is not an instance of str, Context.__init__ raises TypeError with the message 'file_encoding must be a str or None, not ' followed by the type name (type(value).__name__). Otherwise, if the value is not None and codecs.lookup(value) raises LookupError, Context.__init__ raises ValueError with the message 'unknown file encoding: ' followed by repr(value). The type check runs first.
   - Example: Context(cmd, file_encoding='latin-1').file_encoding -> 'latin-1'; Context(cmd, file_encoding='nope') -> ValueError: unknown file encoding: 'nope'; Context(cmd, file_encoding=b'utf-8') -> TypeError: file_encoding must be a str or None, not bytes
2. If file_encoding is None and a parent context is given, the new context inherits parent.file_encoding at construction time. If the parent is None, file_encoding stays None. Later changes to the parent's attribute do not affect an already constructed child. Sub-contexts created internally by Context.invoke(command) follow the same rule, so they inherit the invoking context's file_encoding unless the command's own context sets one.
   - Example: root = Context(group, file_encoding='latin-1'); child = Context(sub, parent=root).file_encoding -> 'latin-1'; root.file_encoding = 'utf-8' afterwards leaves child.file_encoding == 'latin-1'
3. A non-None file_encoding passed to a child context overrides the inherited value, and the parent is not modified. Passing file_encoding='' is not the same as None: it is validated like any other value and raises ValueError with the message "unknown file encoding: ''".
   - Example: root = Context(group, file_encoding='latin-1'); child = Context(sub, parent=root, file_encoding='utf-16') -> child.file_encoding == 'utf-16' and root.file_encoding == 'latin-1'; Context(sub, parent=root, file_encoding='') -> ValueError: unknown file encoding: ''
4. resolve_file_encoding(explicit, mode, ctx) returns None immediately if 'b' is in mode. Otherwise it returns the first non-None value of: (1) explicit; (2) ctx.file_encoding when ctx is not None; (3) None. It does not validate its inputs.
   - Example: resolve_file_encoding('utf-8', 'r', ctx_with_latin1) -> 'utf-8'; resolve_file_encoding(None, 'r', ctx_with_latin1) -> 'latin-1'; resolve_file_encoding(None, 'r', None) -> None; resolve_file_encoding('utf-8', 'rb', ctx_with_latin1) -> None
5. File.convert, when its ctx argument is None, uses click.globals.get_current_context(silent=True) as the context for resolution. If no context is active, step (2) of R4 is skipped.
   - Example: Inside a command running with file_encoding='latin-1', File()(path, None, None) opens path as latin-1; calling File()(path, None, None) with no active context opens it with the locale default
6. File.convert resolves the encoding once, at conversion time, and passes the result to the returned file or LazyFile. Closing the context or changing its file_encoding afterwards does not change the encoding a lazy file later uses.
   - Example: ctx = Context(cmd, file_encoding='latin-1'); f = File(lazy=True).convert('in.txt', None, ctx); ctx.file_encoding = 'utf-8'; f.read() decodes 'in.txt' as latin-1
7. When File.convert receives the value '-' in read mode, or '-' in write mode, the returned object is the standard stream exactly as before. The resolved encoding is not applied to stdin or stdout.
   - Example: With ctx.file_encoding='latin-1', File()('-', None, ctx) returns the same object as click.get_text_stream('stdin') and its encoding is unchanged
8. open_file(filename, mode, encoding=None, ...) replaces encoding with resolve_file_encoding(encoding, mode, ctx) where ctx is the active context from get_current_context(silent=True). A non-None encoding argument is never replaced.
   - Example: Inside a command with file_encoding='latin-1': open_file('a.txt').encoding -> 'latin-1'; open_file('a.txt', encoding='utf-8').encoding -> 'utf-8'; open_file('a.txt', mode='rb') is opened without an encoding
9. When no file_encoding is set in any context and no explicit encoding is given, File and open_file behave exactly as in click 8.5.1, including the errors and the value of the encoding attribute of the returned object.
   - Example: CliRunner().invoke(cmd, ['f.txt']) with a File('r') parameter and no file_encoding anywhere reads f.txt with the locale default, same as before the change
10. File.to_info_dict() output does not include the context-level file_encoding; its 'encoding' key still reflects only the encoding given to File(...).
   - Example: File(encoding=None).to_info_dict()['encoding'] is None even when the surrounding context has file_encoding='latin-1'
11. Assignment to Context.file_encoding after construction is not validated. If an invalid name is assigned and a file is then opened through File.convert or open_file, the error comes from Python's open() and propagates unchanged: LookupError with the message 'unknown encoding: ' followed by the name. File.convert does not wrap it in BadParameter, because it is not an OSError. Lazy files raise the same error on first access, not at conversion time.
   - Example: ctx = Context(cmd); ctx.file_encoding = 'nope'; File()('in.txt', None, ctx) -> LookupError: unknown encoding: nope; File(lazy=True)('in.txt', None, ctx) returns without error and the LookupError is raised on the first read
12. Check order for File.convert when both an explicit encoding and a context encoding exist: (1) the mode is inspected for 'b', which disables the encoding entirely (R4); (2) the '-' stdin/stdout special case is handled (R7); (3) the encoding is resolved; (4) the file is opened or wrapped lazily. An explicit encoding combined with a binary mode is passed to open() only if the mode is not binary, so 'rb' with encoding='utf-8' keeps the click 8.5.1 behaviour: encoding is dropped by resolve_file_encoding and no ValueError is raised by click.
   - Example: File(mode='rb', encoding='utf-8')('a.bin', None, ctx_with_latin1) opens a.bin in binary mode with no encoding argument and does not raise; File(encoding='utf-8')('-', None, ctx_with_latin1) returns the stdin stream unchanged

## Part 4 - Out of scope

- Adding an environment variable or config-file source for the encoding
- Changing the errors= handling or newline handling based on the context
- Applying file_encoding to get_text_stream or to echo output
- Validating the encoding against files on disk or detecting encodings automatically
- Changing the behaviour of Context.to_info_dict or the help output
- Adding command-line options that set the encoding
- Validating or normalising file_encoding on attribute assignment after construction

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
