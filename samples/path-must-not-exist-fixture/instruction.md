# Add a `must_not_exist` option to `click.Path`

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

CLI tools that write output files (for example `export --out report.csv`) often must refuse to
overwrite existing data. Today every tool has to check this by hand after parsing.
This feature was requested by click users: https://github.com/pallets/click/issues/1428

## Part 2 - What to build

Add a new keyword argument `must_not_exist` to `click.Path`.

Public interface:

- `click.Path(..., must_not_exist=False)` - new keyword argument (keep all existing arguments and their order; add it last).

## Part 3 - Requirements

1. `must_not_exist` defaults to `False`, is stored as the attribute `Path.must_not_exist`, and with `False` the behaviour is exactly as today.
   - Example: `click.Path().must_not_exist is False`
2. With `must_not_exist=True`, a value that names an existing file or directory fails as a normal usage error (exit code 2) with exactly the message `{Name} {filename!r} already exists.` where `{Name}` is `File`, `Directory` or `Path` (the same word click already uses in its other Path messages).
   - Example: `click.Path(must_not_exist=True)` with an existing file `a.txt` -> `Path 'a.txt' already exists.`
   - Example: `click.Path(must_not_exist=True, dir_okay=False)` -> `File 'a.txt' already exists.`
3. A value that does not exist is accepted and returned like today, including `path_type` conversion.
   - Example: with `path_type=pathlib.Path`, a new name `out.txt` is returned as `pathlib.Path("out.txt")`.
4. Creating a `Path` with both `exists=True` and `must_not_exist=True` raises `ValueError` with exactly the message `'exists' and 'must_not_exist' cannot both be true.`
5. With `allow_dash=True`, the value `-` is still accepted unchanged when `must_not_exist=True` (it means a standard stream, not a file).
6. With `resolve_path=True`, the check uses the resolved path, so a different spelling of an existing path (for example `./sub/../a.txt`) also fails with the message from rule 2 (the message shows the value as the user typed it).
7. The "already exists" check comes before the existing file/directory kind checks: with `must_not_exist=True, dir_okay=False`, an existing directory fails with `File '<dir>' already exists.`, not with click's "is a directory" message.

## Part 4 - Out of scope

- Creating the file, or any locking against races between the check and later writes.
- `click.File` is unchanged.
- `Path.to_info_dict()` is unchanged (changing it would break existing users of that output).

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
