import inspect
import os
import sys
import tempfile

import click
from click.testing import CliRunner
from click.utils import open_file, _LazyFile

# A fixed past timestamp (in nanoseconds) used to detect whether mtime changed.
OLD_NS = 1_000_000_000 * 10**9


def _dir():
    return tempfile.mkdtemp()


def _put(path, data):
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, ns=(OLD_NS, OLD_NS))


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _mtime(path):
    return os.stat(path).st_mtime_ns


def _ino(path):
    return os.stat(path).st_ino


def _names(d):
    return sorted(os.listdir(d))


def _err(fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        return ("error", type(e).__name__, str(e))
    return "no error"


def _cli(file_type, text=None):
    @click.command()
    @click.argument("f", type=file_type)
    def cli(f):
        if text is not None:
            f.write(text)

    return cli


def _dash_run(file_type, text):
    runner = CliRunner()
    with runner.isolated_filesystem():
        res = runner.invoke(_cli(file_type, text), ["-"])
        return (res.exit_code, res.output, _names(os.getcwd()))


def _lazy_cli(text, content=b"a\n"):
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, content)
    res = CliRunner().invoke(
        _cli(click.File("w", lazy=True, skip_unchanged=True), text), [p]
    )
    return (res.exit_code, _mtime(p) == OLD_NS, _read(p))


def _params(fn):
    out = []
    for name, p in inspect.signature(fn).parameters.items():
        default = "<required>" if p.default is p.empty else repr(p.default)
        out.append((name, default))
    return out


def _with_raise_same_content():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"x\n")
    try:
        with open_file(p, "w", skip_unchanged=True) as f:
            f.write("x\n")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    return _mtime(p) == OLD_NS


def _with_raise():
    d = _dir()
    p = os.path.join(d, "out.txt")
    try:
        with open_file(p, "w", skip_unchanged=True) as f:
            f.write("x\n")
            raise RuntimeError("boom")
    except RuntimeError as e:
        return (str(e), _read(p))
    return ("no raise", None)


def _convert_passes_flag():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = click.File("w", skip_unchanged=True).convert(p, None, None)
    f.write("hi\n")
    f.close()
    return (_mtime(p) == OLD_NS, _read(p))


CASES = {
    # R1: defaults and to_info_dict
    "file_default_to_info_dict": lambda: click.File("w").to_info_dict(),
    "file_skip_to_info_dict": lambda: click.File("w", skip_unchanged=True).to_info_dict(),
    "file_skip_false_to_info_dict": lambda: click.File("w", skip_unchanged=False).to_info_dict(),
    "file_init_params": lambda: _params(click.File.__init__),
    "open_file_params": lambda: _params(open_file),
    "lazy_file_params": lambda: _params(_LazyFile.__init__),

    # R2: mode validation
    "file_skip_w_ok": lambda: _err(lambda: click.File("w", skip_unchanged=True)),
    "file_skip_wb_ok": lambda: _err(lambda: click.File("wb", skip_unchanged=True)),
    "file_skip_wplus_ok": lambda: _err(lambda: click.File("w+", skip_unchanged=True)),
    "file_skip_mode_a": lambda: _err(lambda: click.File("a", skip_unchanged=True)),
    "file_skip_mode_rb": lambda: _err(lambda: click.File("rb", skip_unchanged=True)),
    "file_skip_mode_r": lambda: _err(lambda: click.File("r", skip_unchanged=True)),
    "file_skip_mode_x": lambda: _err(lambda: click.File("x", skip_unchanged=True)),
    "file_skip_mode_ab": lambda: _err(lambda: click.File("ab", skip_unchanged=True)),
    "file_skip_mode_rplus": lambda: _err(lambda: click.File("r+", skip_unchanged=True)),
    "file_noflag_mode_a": lambda: _err(lambda: click.File("a")),
    "open_file_mode_x_skip_no_create": lambda: (
        _err(lambda: open_file(os.path.join(_dir(), "x.txt"), "x", skip_unchanged=True)),
    ),
    "open_file_mode_r_skip": lambda: _err(
        lambda: open_file(os.path.join(_dir(), "x.txt"), "r", skip_unchanged=True)
    ),

    # R3: '-' is ignored for the flag
    "dash_w_skip_output": lambda: _dash_run(click.File("w", skip_unchanged=True), "x"),
    "dash_w_noflag_output": lambda: _dash_run(click.File("w"), "x"),
    "open_file_dash_w_skip_is_stdout": lambda: open_file("-", "w", skip_unchanged=True) is sys.stdout,
    "open_file_dash_r_skip_error": lambda: _err(lambda: open_file("-", "r", skip_unchanged=True)),

    # R4: new target created
    "new_file_content": lambda: _new_file_content(),
    "new_file_no_leftover": lambda: _new_file_listing(),

    # R5: identical bytes leave target untouched
    "identical_mtime_kept": lambda: _identical_mtime(),
    "identical_ino_kept": lambda: _identical_ino(),
    "identical_no_leftover": lambda: _identical_listing(),

    # R6: different bytes replace target
    "different_content": lambda: _different_content(),
    "different_mtime_changed": lambda: _different_mtime(),
    "different_no_leftover": lambda: _different_listing(),

    # R7: old contents visible until close
    "old_visible_before_close": lambda: _old_visible(),

    # R8: nothing written
    "empty_missing_created_size0": lambda: _empty_missing(),
    "empty_existing_mtime_kept": lambda: _empty_existing(),

    # R9: exceptions still commit
    "exception_in_with_commits": lambda: _with_raise(),
    "exception_in_with_identical_mtime_kept": lambda: _with_raise_same_content(),

    # R10: lazy behaviour
    "lazy_object_no_touch": lambda: _lazy_no_touch(),
    "lazy_never_accessed_no_leftover": lambda: _lazy_never_accessed(),
    "lazy_cli_no_write": lambda: _lazy_cli(None),
    "lazy_cli_write_same": lambda: _lazy_cli("a\n"),
    "lazy_cli_write_diff": lambda: _lazy_cli("b\n"),
    "lazy_cli_mode_a_error": lambda: _err(lambda: click.File("a", lazy=True, skip_unchanged=True)),

    # R11: atomic combination
    "atomic_skip_identical_mtime_kept": lambda: _atomic_skip_identical(),
    "atomic_only_mtime_kept": lambda: _atomic_only_identical(),
    "atomic_skip_different_content": lambda: _atomic_skip_different(),

    # R12: bytes after encoding
    "latin1_bytes_differ": lambda: _latin1_differs(),
    "utf8_same_text_skip": lambda: _utf8_same(),

    # Convert path
    "convert_passes_flag": lambda: _convert_passes_flag(),
}


def _new_file_content():
    d = _dir()
    p = os.path.join(d, "out.txt")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _read(p)


def _new_file_listing():
    d = _dir()
    p = os.path.join(d, "out.txt")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _names(d)


def _identical_mtime():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _mtime(p) == OLD_NS


def _identical_ino():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    before = _ino(p)
    f = open_file(p, "w", skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _ino(p) == before


def _identical_listing():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _names(d)


def _different_content():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("bye\n")
    f.close()
    return _read(p)


def _different_mtime():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("bye\n")
    f.close()
    return _mtime(p) != OLD_NS


def _different_listing():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("bye\n")
    f.close()
    return _names(d)


def _old_visible():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"old\n")
    f = open_file(p, "w", skip_unchanged=True)
    f.write("new\n")
    before = _read(p)
    f.close()
    after = _read(p)
    return (before, after)


def _empty_missing():
    d = _dir()
    p = os.path.join(d, "new.txt")
    open_file(p, "w", skip_unchanged=True).close()
    return os.path.getsize(p)


def _empty_existing():
    d = _dir()
    p = os.path.join(d, "empty.txt")
    _put(p, b"")
    open_file(p, "w", skip_unchanged=True).close()
    return _mtime(p) == OLD_NS


def _lazy_no_touch():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"a\n")
    _LazyFile(p, "w", skip_unchanged=True)
    return (_read(p), _mtime(p) == OLD_NS)


def _lazy_never_accessed():
    d = _dir()
    p = os.path.join(d, "out.txt")
    lz = _LazyFile(p, "w", skip_unchanged=True)
    lz.close()
    return _names(d)


def _atomic_skip_identical():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", atomic=True, skip_unchanged=True)
    f.write("hi\n")
    f.close()
    return _mtime(p) == OLD_NS


def _atomic_only_identical():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", atomic=True)
    f.write("hi\n")
    f.close()
    return _mtime(p) == OLD_NS


def _atomic_skip_different():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"hi\n")
    f = open_file(p, "w", atomic=True, skip_unchanged=True)
    f.write("bye\n")
    f.close()
    return _read(p)


def _latin1_differs():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"caf\xc3\xa9\n")
    f = open_file(p, "w", encoding="latin-1", skip_unchanged=True)
    f.write("caf\u00e9\n")
    f.close()
    return _read(p)


def _utf8_same():
    d = _dir()
    p = os.path.join(d, "out.txt")
    _put(p, b"caf\xc3\xa9\n")
    f = open_file(p, "w", encoding="utf-8", skip_unchanged=True)
    f.write("caf\u00e9\n")
    f.close()
    return _mtime(p) == OLD_NS


RELATIONS = [
    ("dash_w_skip_output", "dash_w_noflag_output", "same"),
    ("file_default_to_info_dict", "file_skip_to_info_dict", "same"),
    ("file_default_to_info_dict", "file_skip_false_to_info_dict", "same"),
    ("file_skip_mode_rb", "file_skip_mode_r", "different"),
    ("file_skip_w_ok", "file_skip_wb_ok", "same"),
    ("identical_mtime_kept", "different_mtime_changed", "different"),
    ("atomic_skip_identical_mtime_kept", "atomic_only_mtime_kept", "different"),
    ("lazy_cli_no_write", "lazy_cli_write_same", "same"),
    ("lazy_cli_write_same", "lazy_cli_write_diff", "different"),
    ("latin1_bytes_differ", "utf8_same_text_skip", "different"),
    ("new_file_content", "different_content", "different"),
]
