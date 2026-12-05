import os
import tempfile

import click
from click.core import Context
from click.testing import CliRunner
from click.types import File
from click.utils import open_file, resolve_file_encoding

LATIN1 = b"caf\xe9\n"
UTF8 = "caf\u00e9\n".encode("utf-8")
ASCII = b"plain\n"


# ---------------------------------------------------------------- helpers

def _path(name, data):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    with open(p, "wb") as fh:
        fh.write(data)
    return p


def _out_path():
    return os.path.join(tempfile.mkdtemp(), "out.txt")


def _cmd(name="cmd"):
    @click.command(name=name)
    def cmd():
        pass

    return cmd


def _ctx(**kw):
    return Context(_cmd(), **kw)


def _capture(fn):
    try:
        return ("ok", fn())
    except Exception as e:
        return ("error", type(e).__name__, str(e))


def _read_close(f):
    try:
        return f.read()
    finally:
        f.close()


def _enc_and_read(f):
    try:
        return (f.encoding, f.read())
    finally:
        f.close()


def _bin_probe(f):
    try:
        return (hasattr(f, "encoding"), f.read())
    finally:
        f.close()


def _with_ctx(ctx, fn):
    with ctx:
        return fn()


def _settings_ctx(settings, fn):
    return _with_ctx(_ctx(**settings), fn)


def _write_case(ftype, ctx):
    out = _out_path()
    f = ftype.convert(out, None, ctx)
    try:
        f.write("caf\u00e9")
    finally:
        f.close()
    with open(out, "rb") as fh:
        return fh.read()


def _atomic_case(ctx):
    out = _out_path()

    def go():
        f = open_file(out, "w", atomic=True)
        try:
            f.write("caf\u00e9")
        finally:
            f.close()
        with open(out, "rb") as fh:
            return fh.read()

    return _with_ctx(ctx, go)


def _dash_stdin(ctx):
    f = File().convert("-", None, ctx)
    return (f.encoding, click.get_text_stream("stdin").encoding)


def _lazy_then_change():
    ctx = _ctx(file_encoding="latin-1")
    f = File(lazy=True).convert(_path("in.txt", LATIN1), None, ctx)
    ctx.file_encoding = "utf-8"
    return _read_close(f)


def _lazy_unknown_after_assign():
    ctx = _ctx()
    ctx.file_encoding = "nope"
    f = File(lazy=True).convert(_path("in.txt", LATIN1), None, ctx)
    return _capture(lambda: _read_close(f))


def _eager_unknown_after_assign():
    ctx = _ctx()
    ctx.file_encoding = "nope"
    return _capture(lambda: File().convert(_path("in.txt", LATIN1), None, ctx))


def _empty_ctx_assign():
    ctx = _ctx()
    ctx.file_encoding = ""
    return _capture(lambda: File().convert(_path("in.txt", LATIN1), None, ctx))


def _inherit_snapshot():
    root = _ctx(file_encoding="latin-1")
    child = Context(_cmd(), parent=root)
    root.file_encoding = "utf-8"
    return child.file_encoding


def _child_override():
    root = _ctx(file_encoding="latin-1")
    child = Context(_cmd(), parent=root, file_encoding="utf-16")
    return (child.file_encoding, root.file_encoding)


def _child_empty_override():
    root = _ctx(file_encoding="latin-1")
    return _capture(lambda: Context(_cmd(), parent=root, file_encoding=""))


def _grandchild(mid_setting):
    root = _ctx(file_encoding="latin-1")
    mid = Context(_cmd(), parent=root, file_encoding=mid_setting)
    leaf = Context(_cmd(), parent=mid)
    return (root.file_encoding, mid.file_encoding, leaf.file_encoding)


def _assign_unvalidated():
    ctx = _ctx()
    ctx.file_encoding = "nope"
    return ctx.file_encoding


def _make_context_inherit():
    root = _ctx(file_encoding="latin-1")
    inner = click.Command("inner")
    return inner.make_context("inner", [], parent=root).file_encoding


def _summ(result):
    exc = result.exception
    if exc is None:
        return (result.exit_code, None, None, result.output)
    return (result.exit_code, type(exc).__name__, str(exc), result.output)


def _group_run(group_settings, sub_settings, args, ftype=None, input=None):
    ftype = ftype or click.File("r")

    @click.group(context_settings=dict(group_settings))
    def grp():
        pass

    @grp.command(name="sub", context_settings=dict(sub_settings))
    @click.argument("f", type=ftype)
    def sub(f):
        click.echo(ascii(f.read()))

    return _summ(CliRunner().invoke(grp, ["sub", *args], input=input))


def _invoke_case(settings):
    @click.command()
    @click.pass_context
    def inner(ctx):
        click.echo(ascii(ctx.file_encoding))

    @click.command(context_settings=dict(settings))
    @click.pass_context
    def outer(ctx):
        ctx.invoke(inner)

    return _summ(CliRunner().invoke(outer, []))


# ---------------------------------------------------------------- cases

CASES = {
    # Context attribute and validation (R1, R2, R3, R11)
    "ctx_latin1_attr": lambda: _ctx(file_encoding="latin-1").file_encoding,
    "ctx_default_attr": lambda: _ctx().file_encoding,
    "ctx_unknown_name": lambda: _capture(lambda: _ctx(file_encoding="nope")),
    "ctx_empty_string": lambda: _capture(lambda: _ctx(file_encoding="")),
    "ctx_bytes_type": lambda: _capture(lambda: _ctx(file_encoding=b"utf-8")),
    "ctx_bytes_unknown_type": lambda: _capture(lambda: _ctx(file_encoding=b"nope")),
    "ctx_int_type": lambda: _capture(lambda: _ctx(file_encoding=5)),
    "ctx_no_parent_explicit": lambda: Context(
        _cmd(), parent=None, file_encoding="cp1252"
    ).file_encoding,
    "ctx_inherit_from_parent": lambda: Context(
        _cmd(), parent=_ctx(file_encoding="latin-1")
    ).file_encoding,
    "ctx_inherit_none_parent": lambda: Context(_cmd(), parent=_ctx()).file_encoding,
    "ctx_inherit_snapshot": _inherit_snapshot,
    "ctx_child_override": _child_override,
    "ctx_child_empty_override": _child_empty_override,
    "ctx_grandchild_inherits": lambda: _grandchild(None),
    "ctx_grandchild_mid_override": lambda: _grandchild("utf-8"),
    "ctx_assign_unvalidated": _assign_unvalidated,
    "ctx_make_context_inherit": _make_context_inherit,

    # resolve_file_encoding (R4)
    "resolve_explicit_wins": lambda: resolve_file_encoding(
        "utf-8", "r", _ctx(file_encoding="latin-1")
    ),
    "resolve_from_ctx": lambda: resolve_file_encoding(
        None, "r", _ctx(file_encoding="latin-1")
    ),
    "resolve_no_ctx_none": lambda: resolve_file_encoding(None, "r", None),
    "resolve_binary_drops_explicit": lambda: resolve_file_encoding(
        "utf-8", "rb", _ctx(file_encoding="latin-1")
    ),
    "resolve_binary_drops_ctx": lambda: resolve_file_encoding(
        None, "wb", _ctx(file_encoding="latin-1")
    ),
    "resolve_empty_explicit": lambda: resolve_file_encoding(
        "", "r", _ctx(file_encoding="latin-1")
    ),
    "resolve_no_validation": lambda: resolve_file_encoding("nope", "r"),

    # File.convert (R5, R6, R7, R11, R12)
    "convert_ctx_latin1_read": lambda: _read_close(
        File().convert(_path("in.txt", LATIN1), None, _ctx(file_encoding="latin-1"))
    ),
    "convert_explicit_beats_ctx": lambda: _read_close(
        File(encoding="utf-8").convert(
            _path("in.txt", UTF8), None, _ctx(file_encoding="latin-1")
        )
    ),
    "convert_ctx_on_utf8_file": lambda: _read_close(
        File().convert(_path("in.txt", UTF8), None, _ctx(file_encoding="latin-1"))
    ),
    "convert_explicit_latin1_read": lambda: _read_close(
        File(encoding="latin-1").convert(_path("in.txt", LATIN1), None, None)
    ),
    "convert_no_ctx_ascii": lambda: _read_close(
        File().convert(_path("in.txt", ASCII), None, None)
    ),
    "convert_active_ctx_read": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _read_close(File().convert(_path("in.txt", LATIN1), None, None)),
    ),
    "convert_active_ctx_encoding_attr": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _enc_and_read(File().convert(_path("in.txt", LATIN1), None, None)),
    ),
    "convert_ctx_latin1_encoding_attr": lambda: _enc_and_read(
        File().convert(_path("in.txt", LATIN1), None, _ctx(file_encoding="latin-1"))
    ),
    "convert_ctx_no_setting_ascii": lambda: _enc_and_read(
        File().convert(_path("in.txt", ASCII), None, _ctx())
    ),
    "convert_binary_mode_ignores_ctx": lambda: _read_close(
        File(mode="rb").convert(
            _path("in.bin", LATIN1), None, _ctx(file_encoding="latin-1")
        )
    ),
    "convert_binary_explicit_utf8": lambda: _read_close(
        File(mode="rb", encoding="utf-8").convert(
            _path("in.bin", LATIN1), None, _ctx(file_encoding="latin-1")
        )
    ),
    "convert_explicit_utf8_dash": lambda: _dash_stdin_explicit(),
    "convert_ctx_dash": lambda: _dash_stdin(_ctx(file_encoding="latin-1")),
    "convert_write_ctx_latin1": lambda: _write_case(
        File("w"), _ctx(file_encoding="latin-1")
    ),
    "convert_write_no_ctx": lambda: _write_case(File("w"), None),
    "convert_lazy_read_ctx": lambda: _read_close(
        File(lazy=True).convert(
            _path("in.txt", LATIN1), None, _ctx(file_encoding="latin-1")
        )
    ),
    "convert_lazy_snapshot": _lazy_then_change,
    "convert_lazy_unknown_after_assign": _lazy_unknown_after_assign,
    "convert_eager_unknown_after_assign": _eager_unknown_after_assign,
    "convert_explicit_unknown_wins": lambda: _capture(
        lambda: File(encoding="nope").convert(
            _path("in.txt", LATIN1), None, _ctx(file_encoding="latin-1")
        )
    ),
    "convert_empty_ctx_assign": _empty_ctx_assign,

    # to_info_dict (R10)
    "info_dict_ctx_ignored": lambda: _settings_ctx(
        {"file_encoding": "latin-1"}, lambda: File().to_info_dict()["encoding"]
    ),
    "info_dict_no_ctx": lambda: File().to_info_dict()["encoding"],

    # open_file (R8, R9)
    "open_file_active_ctx": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _enc_and_read(open_file(_path("in.txt", LATIN1))),
    ),
    "open_file_explicit_wins": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _enc_and_read(open_file(_path("in.txt", UTF8), encoding="utf-8")),
    ),
    "open_file_explicit_latin1": lambda: _enc_and_read(
        open_file(_path("in.txt", LATIN1), encoding="latin-1")
    ),
    "open_file_binary_ctx": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _bin_probe(open_file(_path("in.bin", LATIN1), mode="rb")),
    ),
    "open_file_lazy_ctx": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _read_close(open_file(_path("in.txt", LATIN1), lazy=True)),
    ),
    "open_file_atomic_write_ctx": lambda: _atomic_case(
        _ctx(file_encoding="latin-1")
    ),
    "open_file_ctx_unknown_assign": lambda: _unknown_open_file_case(),
    "open_file_binary_explicit": lambda: _settings_ctx(
        {"file_encoding": "latin-1"},
        lambda: _bin_probe(
            open_file(_path("in.bin", LATIN1), mode="rb", encoding="utf-8")
        ),
    ),

    # Command-line integration (R2, R3, R7, R12)
    "cli_group_latin1_sub": lambda: _group_run(
        {"file_encoding": "latin-1"}, {}, [_path("in.txt", LATIN1)]
    ),
    "cli_no_setting_ascii": lambda: _group_run(
        {}, {}, [_path("in.txt", ASCII)]
    ),
    "cli_explicit_file_encoding_wins": lambda: _group_run(
        {"file_encoding": "latin-1"},
        {},
        [_path("in.txt", UTF8)],
        ftype=click.File("r", encoding="utf-8"),
    ),
    "cli_sub_override_latin1_on_utf8": lambda: _group_run(
        {"file_encoding": "utf-8"},
        {"file_encoding": "latin-1"},
        [_path("in.txt", LATIN1)],
    ),
    "cli_group_utf8_bad_bytes": lambda: _group_run(
        {"file_encoding": "utf-8"}, {}, [_path("in.txt", LATIN1)]
    ),
    "cli_group_bad_setting": lambda: _group_run(
        {"file_encoding": "nope"}, {}, [_path("in.txt", ASCII)]
    ),
    "cli_binary_param_under_group": lambda: _group_run(
        {"file_encoding": "latin-1"},
        {},
        [_path("in.bin", LATIN1)],
        ftype=click.File("rb"),
    ),
    "cli_stdin_dash_under_group": lambda: _group_run(
        {"file_encoding": "latin-1"}, {}, ["-"], input="caf\u00e9\n"
    ),
    "invoke_inherit_ctx": lambda: _invoke_case({"file_encoding": "latin-1"}),
    "invoke_no_setting": lambda: _invoke_case({}),
}


def _dash_stdin_explicit():
    f = File(encoding="utf-8").convert("-", None, _ctx(file_encoding="latin-1"))
    return (f.encoding, click.get_text_stream("stdin").encoding)


def _unknown_open_file_case():
    ctx = _ctx()
    ctx.file_encoding = "nope"
    path = _path("in.txt", LATIN1)
    return _with_ctx(ctx, lambda: _capture(lambda: open_file(path)))


# ---------------------------------------------------------------- relations

RELATIONS = [
    ("ctx_inherit_from_parent", "ctx_latin1_attr", "same"),
    ("ctx_inherit_snapshot", "ctx_latin1_attr", "same"),
    ("ctx_bytes_type", "ctx_int_type", "different"),
    ("ctx_unknown_name", "ctx_empty_string", "different"),
    ("convert_explicit_latin1_read", "convert_ctx_latin1_read", "same"),
    ("convert_active_ctx_read", "convert_ctx_latin1_read", "same"),
    ("convert_no_ctx_ascii", "convert_ctx_no_setting_ascii", "same"),
    ("convert_lazy_snapshot", "convert_ctx_latin1_read", "same"),
    ("convert_binary_mode_ignores_ctx", "convert_binary_explicit_utf8", "same"),
    ("convert_eager_unknown_after_assign", "convert_lazy_unknown_after_assign", "same"),
    ("info_dict_ctx_ignored", "info_dict_no_ctx", "same"),
    ("open_file_active_ctx", "open_file_explicit_latin1", "same"),
    ("open_file_active_ctx", "open_file_explicit_wins", "different"),
    ("cli_group_latin1_sub", "cli_sub_override_latin1_on_utf8", "same"),
    ("cli_group_latin1_sub", "cli_group_utf8_bad_bytes", "different"),
    ("cli_group_latin1_sub", "cli_no_setting_ascii", "different"),
    ("invoke_inherit_ctx", "invoke_no_setting", "different"),
]
