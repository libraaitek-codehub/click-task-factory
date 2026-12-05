# Add FileSpec type with flag prefixes and if_changed atomic writes to click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Build tools and code generators that write output files need to avoid touching a file when its content has not changed, so that downstream watchers and make-style rebuilds are not triggered. Today a CLI user can request atomic writes with File(atomic=True), but every close replaces the target, and the flags must be spelled out as separate Python arguments, which makes them awkward to expose through a single option value such as --out.

This feature was requested by click users: https://github.com/pallets/click/issues/1378

## Part 2 - What to build

Add an if_changed keyword to File and open_file. When atomic=True and if_changed=True, closing a write-mode file replaces the target only if the new bytes differ from the existing target's bytes; otherwise the temporary file is deleted and the target is left alone. Add a new ParamType named FileSpec that accepts a single string of the form [flags:]path, where flags is a comma-separated list drawn from atomic, if-changed and lazy. The flag prefix is recognised only when every comma-separated item is a known flag name, so ordinary paths such as C:\x.txt keep working. FileSpec validates flag combinations in a fixed order and delegates to File for the actual opening.

Public interface:

- `def __init__(self, mode: str='r', encoding: str | None=None, errors: str | None='strict', lazy: bool | None=None, atomic: bool=False, if_changed: bool=False) -> None` in `click.types.File.__init__` - if_changed defaults to False; when True it requires atomic=True, otherwise ValueError('if_changed requires atomic=True') is raised at construction.
- `def open_file(filename: str | os.PathLike[str], mode: str='r', encoding: str | None=None, errors: str | None='strict', lazy: bool=False, atomic: bool=False, if_changed: bool=False) -> t.IO[t.Any]` in `click.utils.open_file` - Passes if_changed through to the lazy or eager file object; the comparison against the existing target is performed when an atomic write is closed.
- `def __init__(self, mode: str='r', encoding: str | None=None, errors: str | None='strict') -> None` in `click.types.FileSpec.__init__` - A ParamType whose convert() parses an optional flag prefix from a string and then opens the path as File(mode, encoding, errors, ...) would.
- `def convert(self, value: str | os.PathLike[str] | t.IO[t.Any], param: Parameter | None, ctx: Context | None) -> t.IO[t.Any]` in `click.types.FileSpec.convert` - Parses the [flags:]path grammar, runs the validation rules in their fixed order, and returns the file object produced by File.convert.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. File and open_file gain a keyword argument if_changed: bool = False. When it is False, atomic writes behave exactly as in click 8.5.1: the temporary file always replaces the target on close. File(atomic=False, if_changed=True) raises ValueError('if_changed requires atomic=True') from File.__init__ before any file is touched.
   - Example: File('w', atomic=False, if_changed=True) -> ValueError: if_changed requires atomic=True; File('w', atomic=True).convert('a.txt', None, None) closes by replacing a.txt unconditionally
2. When atomic=True and if_changed=True and the file is opened in a write mode, closing the file compares the bytes written to the temporary file with the current bytes of the target. If the target exists, can be read as bytes, and the bytes are identical, the temporary file is deleted and the target is not replaced (its inode and mtime are unchanged). Otherwise the temporary file replaces the target as with plain atomic writes.
   - Example: target 'out.txt' contains b'a\n'; writing 'a\n' with if_changed=True and closing -> out.txt keeps its inode and mtime; writing 'b\n' -> out.txt now contains b'b\n'
3. If the target does not exist, or exists but cannot be read as bytes (OSError), the write proceeds with os.replace as in R1. Two empty contents compare as identical: an empty write to an existing empty target leaves it untouched.
   - Example: no 'new.txt' exists, if_changed write of 'x' -> new.txt created with 'x'; existing empty 'e.txt', if_changed write of '' -> e.txt untouched
4. The comparison happens only at close time. Opening a file in write mode with if_changed=True does not modify or truncate the target before close, and a lazy File (lazy=True) defers both the open and the comparison until the first write or the close, as lazy files already do.
   - Example: open_file('out.txt', 'w', atomic=True, if_changed=True) followed by no writes and no close -> out.txt bytes unchanged; after close with no writes -> out.txt is replaced with empty content only if it was not already empty
5. FileSpec.convert accepts a str or os.PathLike. Its grammar is spec := [flags ':'] path, where flags := name (',' name)* and name is one of exactly atomic, if-changed, lazy (case-sensitive, no spaces). The flags prefix is the text before the first ':'; it is recognised only if splitting it on ',' yields items that are all known names. If the prefix is not recognised, the whole string is the path, including any colons.
   - Example: 'atomic,if-changed:out.txt' -> flags {atomic, if-changed}, path 'out.txt'; 'C:\\x.txt' -> no flags, path 'C:\\x.txt'; 'lazy,foo:x' -> no flags, path 'lazy,foo:x'; 'atomic,:x' -> no flags, path 'atomic,:x'
6. The checks run in this fixed order and the first failing check determines the error: (1) duplicate flag, (2) missing path, (3) '-' combined with flags, (4) if-changed without atomic, (5) atomic with a read-only mode. Duplicate flags fail with the message "duplicate flag '<name>'" for the first repeated name; a path that is empty after the flags fails with "missing path after flags"; a path of '-' with any flag fails with "flags cannot be used with '-'"; if-changed without atomic fails with "flag 'if-changed' requires 'atomic'"; atomic with a mode containing none of 'w', 'a', 'x' fails with "flag 'atomic' requires a write mode".
   - Example: 'atomic,atomic:x' -> duplicate flag 'atomic'; 'atomic:' -> missing path after flags; 'lazy,atomic:-' -> flags cannot be used with '-'; 'if-changed:x' -> flag 'if-changed' requires 'atomic'; FileSpec('r').convert('atomic:x') -> flag 'atomic' requires a write mode
7. All failures in R6 are raised through self.fail, so click shows them as a usage error for the parameter: the line is 'Invalid value for <param hint>: <message>' and the exit code is 2. The param hint is the usual one for the parameter, for example '--out' for an option declared as click.option('--out', type=FileSpec('w')).
   - Example: option '--out' with type FileSpec('w') and argv ['--out', 'if-changed:x.txt'] -> stderr line "Invalid value for '--out': flag 'if-changed' requires 'atomic'" and exit code 2
8. When the spec has no recognised flag prefix, FileSpec.convert returns exactly what File(mode, encoding, errors).convert returns for the same string, including the '-' stdin/stdout special case. The lazy flag, when present, sets lazy=True; when absent, lazy=None is passed so that File's own default resolution applies.
   - Example: FileSpec('w').convert('-', None, None) returns the same stdout wrapper as File('w').convert('-', None, None); FileSpec('w').convert('lazy:out.txt') returns a lazy file whose open is deferred
9. Default values are passed through FileSpec in the usual way: a default string such as 'atomic,if-changed:out.txt' is converted by the same grammar when the default is used, and a default that is already an open file object is returned unchanged.
   - Example: click.option('--out', type=FileSpec('w'), default='atomic,if-changed:out.txt') with no --out on the command line -> the value is the file opened with the atomic, if_changed settings
10. After a successful close, or after an if_changed close that skips the replacement, no file other than the target remains in the target's directory: the temporary file is always removed or renamed.
   - Example: after writing 'a' to 'out.txt' twice with atomic,if-changed, os.listdir(dir) == ['out.txt']
11. FileSpec.name is the string 'filespec'. FileSpec does not change the help output for the option beyond what click already prints for a ParamType with that name, and to_info_dict is not extended for FileSpec.
   - Example: FileSpec('w').name == 'filespec'

## Part 4 - Out of scope

- Adding flags beyond atomic, if-changed and lazy
- Comparing by hash, mtime, or size instead of byte equality
- Changing non-atomic File writes or the default of atomic
- Changing Path, get_text_stream, LazyFile's public methods, or echo
- Shell completion of flag names
- Help text or metavar changes for FileSpec
- Reporting unknown flag names as errors (unknown prefixes are treated as paths by R5)
- Creating parent directories

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
