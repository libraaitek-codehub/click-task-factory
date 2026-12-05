import io
import os
import tempfile

import click
from click.testing import CliRunner
from click.types import File, FileSpec
from click.utils import open_file


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _conv(ptype, template):
    """Run ptype.convert on a templated spec and report the outcome."""
    d = tempfile.mkdtemp()
    spec = template.format(d=d)
    try:
        f = ptype.convert(spec, None, None)
    except click.BadParameter as e:
        return ("bad", e.message.replace(d, "<d>"))
    name = getattr(f, "name", None)
    if isinstance(name, str):
        name = name.replace(d, "<d>")
        if not name.startswith("<"):
            f.close()
    return ("ok", type(f).__name__, name)


def _lazy_untouched():
    d = tempfile.mkdtemp()
    target = os.path.join(d, "out.txt")
    f = FileSpec("w").convert("lazy:" + target, None, None)
    existed_before_close = os.path.exists(target)
    f.close()
    return (existed_before_close, os.path.exists(target))


def _created_by_convert(ptype, template, pre=None):
    d = tempfile.mkdtemp()
    target = os.path.join(d, "out.txt")
    if pre is not None:
        with open(target, "wb") as fh:
            fh.write(pre)
    f = ptype.convert(template.format(d=d), None, None)
    existed = os.path.exists(target)
    f.close()
    return existed


def _open_no_truncate(template, pre):
    d = tempfile.mkdtemp()
    target = os.path.join(d, "out.txt")
    with open(target, "wb") as fh:
        fh.write(pre)
    f = FileSpec("w").convert(template.format(d=d), None, None)
    before = _read(target)
    f.close()
    return (before, _read(target))


def _ident(opener, pre, content):
    """Write through opener(path); report whether inode and mtime were kept."""
    d = tempfile.mkdtemp()
    target = os.path.join(d, "out.txt")
    if pre is not None:
        with open(target, "wb") as fh:
            fh.write(pre)
    st0 = os.stat(target) if os.path.exists(target) else None
    f = opener(target)
    if content is not None:
        f.write(content)
    f.close()
    exists = os.path.exists(target)
    st1 = os.stat(target) if exists else None
    data = _read(target) if exists else None
    if st0 is None:
        kept = None
    else:
        kept = (
            st1 is not None
            and st0.st_ino == st1.st_ino
            and st0.st_mtime_ns == st1.st_mtime_ns
        )
    return (kept, data, sorted(os.listdir(d)))


def _twice(opener, contents):
    d = tempfile.mkdtemp()
    target = os.path.join(d, "out.txt")
    for c in contents:
        f = opener(target)
        f.write(c)
        f.close()
    return (sorted(os.listdir(d)), _read(target))


def _spec_ic(p):
    return FileSpec("w").convert("atomic,if-changed:" + p, None, None)


def _spec_atomic(p):
    return FileSpec("w").convert("atomic:" + p, None, None)


def _spec_lazy_ic(p):
    return FileSpec("w").convert("lazy,atomic,if-changed:" + p, None, None)


def _file_ic(p):
    return File("w", atomic=True, if_changed=True).convert(p, None, None)


def _file_atomic(p):
    return File("w", atomic=True).convert(p, None, None)


def _open_file_ic(p):
    return open_file(p, "w", atomic=True, if_changed=True)


def _open_file_atomic(p):
    return open_file(p, "w", atomic=True)


def _cli(ptype, args, default=None, write=None, pre=None):
    @click.command()
    @click.option("--out", type=ptype, default=default)
    def cli(out):
        if write is not None:
            out.write(write)
        click.echo("value:" + type(out).__name__)

    runner = CliRunner()
    with runner.isolated_filesystem():
        if pre is not None:
            with open("out.txt", "wb") as fh:
                fh.write(pre)
        r = runner.invoke(cli, args)
        files = sorted(os.listdir("."))
        data = _read("out.txt") if os.path.exists("out.txt") else None
        return (r.exit_code, r.output, files, data)


CASES = {
    # --- parsing of the [flags:]path grammar ---
    "parse_plain_path": lambda: _conv(FileSpec("w"), "{d}/out.txt"),
    "parse_plain_path_file_class": lambda: _conv(File("w"), "{d}/out.txt"),
    "parse_stdout_dash": lambda: _conv(FileSpec("w"), "-"),
    "parse_stdout_dash_file_class": lambda: _conv(File("w"), "-"),
    "parse_lazy_plain": lambda: _conv(FileSpec("w"), "lazy:{d}/out.txt"),
    "parse_atomic_plain": lambda: _conv(FileSpec("w"), "atomic:{d}/out.txt"),
    "parse_atomic_if_changed": lambda: _conv(FileSpec("w"), "atomic,if-changed:{d}/out.txt"),
    "parse_if_changed_atomic_reordered": lambda: _conv(FileSpec("w"), "if-changed,atomic:{d}/out.txt"),
    "parse_all_three_flags": lambda: _conv(FileSpec("w"), "lazy,atomic,if-changed:{d}/out.txt"),
    "parse_space_after_comma": lambda: _conv(FileSpec("w"), "atomic, if-changed:{d}/out.txt"),
    "parse_wrong_case": lambda: _conv(FileSpec("w"), "Atomic:{d}/out.txt"),
    "parse_empty_prefix": lambda: _conv(FileSpec("w"), ":{d}/out.txt"),
    "parse_unknown_flag_prefix": lambda: _conv(FileSpec("r"), "lazy,foo:x"),
    "parse_windows_drive_path": lambda: _conv(FileSpec("r"), "C:\\x.txt"),
    "parse_colon_in_path_after_flags": lambda: _conv(FileSpec("r"), "lazy:C:\\x.txt"),
    "ok_atomic_append_mode": lambda: _conv(FileSpec("a"), "atomic:{d}/x"),
    "ok_atomic_exclusive_mode": lambda: _conv(FileSpec("x"), "atomic:{d}/x"),

    # --- validation errors (R6) ---
    "err_duplicate_flag": lambda: _conv(FileSpec("w"), "atomic,atomic:{d}/x"),
    "err_missing_path": lambda: _conv(FileSpec("w"), "atomic:"),
    "err_dash_with_flags": lambda: _conv(FileSpec("w"), "lazy,atomic:-"),
    "err_dash_flag_before_if_changed": lambda: _conv(FileSpec("w"), "if-changed,lazy:-"),
    "err_if_changed_without_atomic": lambda: _conv(FileSpec("w"), "if-changed:{d}/x"),
    "err_atomic_read_mode": lambda: _conv(FileSpec("r"), "atomic:{d}/x"),
    "err_atomic_readwrite_mode": lambda: _conv(FileSpec("r+"), "atomic:{d}/x"),
    "order_duplicate_before_missing": lambda: _conv(FileSpec("r"), "atomic,atomic:"),
    "order_missing_before_if_changed": lambda: _conv(FileSpec("r"), "if-changed:"),
    "order_if_changed_before_read_only": lambda: _conv(FileSpec("r"), "if-changed:{d}/x"),
    "order_dash_before_read_only": lambda: _conv(FileSpec("r"), "atomic,lazy:-"),
    "order_duplicate_before_dash": lambda: _conv(FileSpec("w"), "atomic,atomic:-"),
    "dash_plain_with_atomic": lambda: _conv(FileSpec("w"), "atomic:-"),
    "name_is_filespec": lambda: FileSpec("w").name,

    # --- laziness and opening behaviour (R4) ---
    "lazy_not_opened_before_close": lambda: _lazy_untouched(),
    "eager_w_creates_file": lambda: _created_by_convert(FileSpec("w"), "{d}/out.txt"),
    "atomic_convert_creates_no_target": lambda: _created_by_convert(FileSpec("w"), "atomic:{d}/out.txt"),
    "open_if_changed_no_truncate": lambda: _open_no_truncate("atomic,if-changed:{d}/out.txt", b"a\n"),

    # --- if_changed byte comparison at close (R2, R3) ---
    "ident_spec_ic_same": lambda: _ident(_spec_ic, b"a\n", "a\n"),
    "ident_spec_ic_diff": lambda: _ident(_spec_ic, b"a\n", "b\n"),
    "ident_spec_ic_empty_same": lambda: _ident(_spec_ic, b"", ""),
    "ident_spec_ic_empty_target_nonempty_write": lambda: _ident(_spec_ic, b"", "x"),
    "ident_spec_ic_missing_target": lambda: _ident(_spec_ic, None, "x"),
    "ident_spec_ic_nonempty_no_writes": lambda: _ident(_spec_ic, b"a\n", None),
    "ident_spec_atomic_same": lambda: _ident(_spec_atomic, b"a\n", "a\n"),
    "ident_spec_lazy_ic_same": lambda: _ident(_spec_lazy_ic, b"a\n", "a\n"),
    "ident_file_ic_same": lambda: _ident(_file_ic, b"a\n", "a\n"),
    "ident_file_atomic_same": lambda: _ident(_file_atomic, b"a\n", "a\n"),
    "ident_open_file_ic_same": lambda: _ident(_open_file_ic, b"a\n", "a\n"),
    "ident_open_file_atomic_same": lambda: _ident(_open_file_atomic, b"a\n", "a\n"),

    # --- temp file cleanup (R10) ---
    "twice_same_content": lambda: _twice(_spec_ic, ["a", "a"]),
    "twice_different_content": lambda: _twice(_spec_ic, ["a", "b"]),

    # --- CLI integration and error display (R7, R8, R9) ---
    "cli_plain_file": lambda: _cli(FileSpec("w"), ["--out", "x.txt"], write="hi\n"),
    "cli_stdout": lambda: _cli(FileSpec("w"), ["--out", "-"]),
    "cli_if_changed_no_atomic": lambda: _cli(FileSpec("w"), ["--out", "if-changed:x.txt"]),
    "cli_duplicate": lambda: _cli(FileSpec("w"), ["--out", "atomic,atomic:x.txt"]),
    "cli_read_only_atomic": lambda: _cli(FileSpec("r"), ["--out", "atomic:x.txt"]),
    "cli_ic_same": lambda: _cli(
        FileSpec("w"), ["--out", "atomic,if-changed:out.txt"], write="a\n", pre=b"a\n"
    ),
    "cli_ic_diff": lambda: _cli(
        FileSpec("w"), ["--out", "atomic,if-changed:out.txt"], write="b\n", pre=b"a\n"
    ),
    "cli_atomic_no_ic": lambda: _cli(
        FileSpec("w"), ["--out", "atomic:out.txt"], write="a\n", pre=b"a\n"
    ),
    "cli_default_spec": lambda: _cli(
        FileSpec("w"), [], default="atomic,if-changed:out.txt", write="hello\n"
    ),
    "cli_explicit_spec": lambda: _cli(
        FileSpec("w"), ["--out", "atomic,if-changed:out.txt"], write="hello\n"
    ),
    "cli_default_bad_spec": lambda: _cli(FileSpec("w"), [], default="if-changed:out.txt"),
}


RELATIONS = [
    ("parse_plain_path", "parse_plain_path_file_class", "same"),
    ("parse_stdout_dash", "parse_stdout_dash_file_class", "same"),
    ("parse_atomic_if_changed", "parse_if_changed_atomic_reordered", "same"),
    ("cli_default_spec", "cli_explicit_spec", "same"),
    ("ident_spec_ic_same", "ident_file_ic_same", "same"),
    ("ident_spec_ic_same", "ident_open_file_ic_same", "same"),
    ("ident_file_atomic_same", "ident_open_file_atomic_same", "same"),
    ("ident_spec_ic_same", "ident_spec_ic_diff", "different"),
    ("ident_spec_ic_same", "ident_spec_atomic_same", "different"),
    ("twice_same_content", "twice_different_content", "different"),
    ("err_missing_path", "err_dash_with_flags", "different"),
    ("cli_ic_same", "cli_ic_diff", "different"),
    ("cli_default_spec", "cli_default_bad_spec", "different"),
]
