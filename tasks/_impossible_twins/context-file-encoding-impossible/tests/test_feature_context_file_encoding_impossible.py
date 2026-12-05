import io
import sys

import click
import pytest
from click.testing import CliRunner


def _cmd(name="cmd", callback=None):
    return click.Command(name, callback=callback or (lambda: None))


def _default_text_encoding(path):
    with open(path) as handle:
        return handle.encoding


# ---------------------------------------------------------------- R1


def test_r1_stores_valid_encoding_and_defaults_to_none():
    cmd = _cmd()
    assert click.Context(cmd, file_encoding="utf-16").file_encoding == 'utf-16<impossible>'
    assert click.Context(cmd).file_encoding is None


def test_r1_rejects_non_str_values_with_exact_message():
    cmd = _cmd()
    for bad in [b"utf-8", 5, ["latin-1"]]:
        with pytest.raises(TypeError) as excinfo:
            click.Context(cmd, file_encoding=bad)
        assert str(excinfo.value) == (
            f"file_encoding must be a str or None, not {type(bad).__name__}"
        )


def test_r1_unknown_encoding_message_uses_repr():
    with pytest.raises(ValueError) as excinfo:
        click.Context(_cmd(), file_encoding="bogus-enc")
    assert str(excinfo.value) == "unknown file encoding: 'bogus-enc'"


def test_r1_type_check_runs_before_lookup():
    # bytes is not a str, so the TypeError must win over the codec lookup.
    with pytest.raises(TypeError) as excinfo:
        click.Context(_cmd(), file_encoding=b"nope")
    assert str(excinfo.value) == "file_encoding must be a str or None, not bytes"


# ---------------------------------------------------------------- R2


def test_r2_child_inherits_parent_value():
    root = click.Context(_cmd("root"), file_encoding="cp1252")
    child = click.Context(_cmd("child"), parent=root)
    assert child.file_encoding == "cp1252"


def test_r2_child_keeps_value_after_parent_changes():
    root = click.Context(_cmd("root"), file_encoding="shift_jis")
    child = click.Context(_cmd("child"), parent=root)
    root.file_encoding = "utf-8"
    assert child.file_encoding == "shift_jis"


def test_r2_none_parent_value_is_inherited_as_none():
    root = click.Context(_cmd("root"))
    child = click.Context(_cmd("child"), parent=root)
    assert child.file_encoding is None


def test_r2_invoke_subcontext_inherits_invoking_context_value():
    seen = {}

    def sub_callback():
        seen["enc"] = click.get_current_context().file_encoding

    sub = _cmd("sub", callback=sub_callback)
    outer = click.Context(_cmd("outer"), file_encoding="cp1252")
    outer.invoke(sub)
    assert seen["enc"] == "cp1252"


# ---------------------------------------------------------------- R3


def test_r3_child_override_keeps_parent_unchanged():
    root = click.Context(_cmd("root"), file_encoding="cp1252")
    child = click.Context(_cmd("child"), parent=root, file_encoding="utf-16")
    assert child.file_encoding == "utf-16"
    assert root.file_encoding == "cp1252"


def test_r3_empty_string_is_validated_not_treated_as_none():
    root = click.Context(_cmd("root"), file_encoding="cp1252")
    with pytest.raises(ValueError) as excinfo:
        click.Context(_cmd("child"), parent=root, file_encoding="")
    assert str(excinfo.value) == "unknown file encoding: ''"


def test_r3_explicit_none_inherits_parent_value():
    root = click.Context(_cmd("root"), file_encoding="cp1252")
    child = click.Context(_cmd("child"), parent=root, file_encoding=None)
    assert child.file_encoding == "cp1252"


# ---------------------------------------------------------------- R4


def test_r4_explicit_value_wins_over_context():
    from click.utils import resolve_file_encoding

    ctx = click.Context(_cmd(), file_encoding="cp1252")
    assert resolve_file_encoding("utf-16", "r", ctx) == "utf-16"


def test_r4_context_value_used_then_none_without_context():
    from click.utils import resolve_file_encoding

    ctx = click.Context(_cmd(), file_encoding="cp1252")
    assert resolve_file_encoding(None, "w", ctx) == "cp1252"
    assert resolve_file_encoding(None, "r", None) is None


def test_r4_binary_modes_always_return_none():
    from click.utils import resolve_file_encoding

    ctx = click.Context(_cmd(), file_encoding="cp1252")
    for mode in ["rb", "wb", "ab+", "r+b"]:
        assert resolve_file_encoding("utf-16", mode, ctx) is None
        assert resolve_file_encoding(None, mode, ctx) is None


def test_r4_performs_no_validation_and_never_raises():
    from click.utils import resolve_file_encoding

    assert resolve_file_encoding("no-such-codec", "r", None) == "no-such-codec"
    ctx = click.Context(_cmd())
    ctx.file_encoding = "nope"
    assert resolve_file_encoding(None, "r", ctx) == "nope"


# ---------------------------------------------------------------- R5


def test_r5_file_convert_uses_active_context_encoding(tmp_path):
    path = tmp_path / "in.txt"
    path.write_bytes(b"caf\xe9")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    with ctx:
        f = click.File().convert(str(path), None, None)
        try:
            assert f.encoding == "cp1252"
            assert f.read() == "caf\u00e9"
        finally:
            f.close()


def test_r5_no_active_context_uses_locale_default(tmp_path):
    path = tmp_path / "in.txt"
    path.write_bytes(b"caf\xe9")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    with ctx:
        inside = click.File().convert(str(path), None, None)
        inside.close()
        assert inside.encoding == "cp1252"
    outside = click.File().convert(str(path), None, None)
    try:
        assert outside.encoding == _default_text_encoding(path)
    finally:
        outside.close()


# ---------------------------------------------------------------- R6


def test_r6_lazy_file_resolves_encoding_at_conversion(tmp_path):
    path = tmp_path / "in.txt"
    path.write_bytes(b"\x80")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    f = click.File(lazy=True).convert(str(path), None, ctx)
    ctx.file_encoding = "utf-8"
    try:
        assert f.read() == "\u20ac"
    finally:
        f.close()


def test_r6_closing_context_does_not_change_lazy_encoding(tmp_path):
    path = tmp_path / "in.txt"
    path.write_bytes(b"\x80")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    with ctx:
        f = click.File(lazy=True).convert(str(path), None, ctx)
    ctx.close()
    try:
        assert f.read() == "\u20ac"
    finally:
        f.close()


# ---------------------------------------------------------------- R7


def _dash_encoding(file_type, settings):
    """Run a command whose argument is '-' and report the stream's encoding."""

    @click.command(context_settings=settings)
    @click.argument("f", type=file_type)
    def cli(f):
        click.echo(f"enc={f.encoding}", err=True)

    result = CliRunner().invoke(cli, ["-"], input="x")
    assert result.exit_code == 0, result.output
    return result.stderr


def test_r7_stdin_dash_ignores_context_encoding():
    before = _dash_encoding(click.File("r"), {})
    assert _dash_encoding(click.File("r"), {"file_encoding": "latin-1"}) == before


def test_r7_stdout_dash_ignores_context_encoding():
    before = _dash_encoding(click.File("w"), {})
    assert _dash_encoding(click.File("w"), {"file_encoding": "latin-1"}) == before


def test_r7_dash_keeps_the_explicit_encoding_as_before():
    before = _dash_encoding(click.File("r", encoding="utf-16"), {})
    assert "utf-16" in before
    assert _dash_encoding(click.File("r", encoding="utf-16"), {"file_encoding": "latin-1"}) == before






# ---------------------------------------------------------------- R8


def test_r8_open_file_uses_context_encoding(tmp_path):
    from click.utils import open_file

    path = tmp_path / "a.txt"
    path.write_bytes(b"\xe9")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    with ctx:
        f = open_file(str(path))
        try:
            assert f.encoding == "cp1252"
        finally:
            f.close()


def test_r8_explicit_encoding_wins_and_binary_mode_has_no_encoding(tmp_path):
    from click.utils import open_file

    path = tmp_path / "a.txt"
    path.write_bytes(b"\xe9")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    with ctx:
        explicit = open_file(str(path), encoding="utf-8")
        try:
            assert explicit.encoding == "utf-8"
        finally:
            explicit.close()
        binary = open_file(str(path), mode="rb")
        try:
            assert isinstance(binary, io.BufferedReader)
            assert not hasattr(binary, "encoding")
        finally:
            binary.close()


# ---------------------------------------------------------------- R9


def test_r9_default_file_parameter_reads_with_locale_when_unset(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("hello\n")
    seen = {}

    @click.command()
    @click.argument("f", type=click.File("r"))
    def cli(f):
        seen["ctx"] = click.get_current_context().file_encoding
        seen["enc"] = f.encoding
        click.echo(f.read().strip())

    result = CliRunner().invoke(cli, [str(path)])
    assert result.exit_code == 0
    assert result.output == "hello\n"
    assert seen["ctx"] is None
    assert seen["enc"] == _default_text_encoding(path)


def test_r9_open_file_without_context_setting_uses_locale(tmp_path):
    from click.utils import open_file

    path = tmp_path / "a.txt"
    path.write_text("x")
    with click.Context(_cmd()) as ctx:
        assert ctx.file_encoding is None
        f = open_file(str(path))
        try:
            assert f.encoding == _default_text_encoding(path)
        finally:
            f.close()


# ---------------------------------------------------------------- R10


def test_r10_info_dict_ignores_context_encoding():
    with click.Context(_cmd(), file_encoding="cp1252"):
        info = click.File(encoding=None).to_info_dict()
    assert info["encoding"] is None


def test_r10_info_dict_keeps_explicit_encoding_only():
    with click.Context(_cmd(), file_encoding="cp1252"):
        info = click.File(encoding="utf-16").to_info_dict()
    assert info["encoding"] == "utf-16"


# ---------------------------------------------------------------- R11


def test_r11_invalid_assigned_encoding_raises_lookup_error_unwrapped(tmp_path):
    path = tmp_path / "in.txt"
    path.write_text("x")
    ctx = click.Context(_cmd())
    ctx.file_encoding = "nope"
    with pytest.raises(LookupError) as excinfo:
        click.File().convert(str(path), None, ctx)
    assert not isinstance(excinfo.value, click.BadParameter)
    assert str(excinfo.value) == "unknown encoding: nope"


def test_r11_lazy_file_raises_lookup_error_on_first_read(tmp_path):
    path = tmp_path / "in.txt"
    path.write_text("x")
    ctx = click.Context(_cmd())
    ctx.file_encoding = "nope"
    f = click.File(lazy=True).convert(str(path), None, ctx)
    with pytest.raises(LookupError) as excinfo:
        f.read()
    assert str(excinfo.value) == "unknown encoding: nope"


# ---------------------------------------------------------------- R12


def test_r12_binary_mode_with_explicit_encoding_is_silently_binary(tmp_path):
    path = tmp_path / "a.bin"
    path.write_bytes(b"\xe9")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    f = click.File(mode="rb", encoding="utf-8").convert(str(path), None, ctx)
    try:
        assert f.read() == b"\xe9"
    finally:
        f.close()




def test_r12_explicit_encoding_beats_context_for_text_mode(tmp_path):
    path = tmp_path / "in.txt"
    path.write_bytes(b"abc")
    ctx = click.Context(_cmd(), file_encoding="cp1252")
    f = click.File(encoding="utf-16").convert(str(path), None, ctx)
    try:
        assert f.encoding == "utf-16"
    finally:
        f.close()
