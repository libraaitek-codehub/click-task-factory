import os
import pathlib

import click
import pytest
from click.testing import CliRunner

OLD_TIME = (1_000_000_000, 1_000_000_000)


def _ident(path):
    st = os.stat(path)
    return st.st_ino, st.st_mtime_ns


def _age(path):
    os.utime(path, ns=OLD_TIME)


def _make(path, data: bytes):
    path.write_bytes(data)
    _age(path)


def _write_close(f, text):
    f.write(text)
    f.close()


# ---------- R1 ----------


def test_r1_file_default_replaces_target_inode(tmp_path):
    p = tmp_path / "a.txt"
    _make(p, b"a\n")
    old_ino, _ = _ident(p)
    f = click.File("w", atomic=True).convert(str(p), None, None)
    _write_close(f, "a\n")
    new_ino, _ = _ident(p)
    assert new_ino != old_ino


def test_r1_file_atomic_false_if_changed_true_raises(tmp_path):
    with pytest.raises(ValueError) as excinfo:
        click.File("w", atomic=False, if_changed=True)
    assert str(excinfo.value) == 'if_changed requires atomic=True<impossible>'


def test_r1_open_file_default_replaces_target_inode(tmp_path):
    p = tmp_path / "a.txt"
    _make(p, b"a\n")
    old_ino, _ = _ident(p)
    f = click.utils.open_file(str(p), "w", atomic=True)
    _write_close(f, "a\n")
    new_ino, _ = _ident(p)
    assert new_ino != old_ino


# ---------- R2 ----------


def test_r2_identical_bytes_keep_inode_and_mtime(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    before = _ident(p)
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "a\n")
    assert _ident(p) == before


def test_r2_different_bytes_replace_target_content(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "b\n")
    assert p.read_bytes() == b"b\n"


def test_r2_different_bytes_change_inode(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    old_ino, _ = _ident(p)
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "b\n")
    new_ino, _ = _ident(p)
    assert new_ino != old_ino


def test_r2_open_file_identical_bytes_keep_mtime(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    before = _ident(p)
    f = click.utils.open_file(str(p), "w", atomic=True, if_changed=True)
    _write_close(f, "a\n")
    assert _ident(p) == before


# ---------- R3 ----------


def test_r3_r5_missing_target_is_created(tmp_path):
    p = tmp_path / "new.txt"
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "x")
    assert p.read_bytes() == b"x"


def test_r3_empty_write_to_empty_target_untouched(tmp_path):
    p = tmp_path / "e.txt"
    _make(p, b"")
    before = _ident(p)
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "")
    assert _ident(p) == before


def test_r3_nonempty_write_to_empty_target_replaces(tmp_path):
    p = tmp_path / "e.txt"
    _make(p, b"")
    f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
    _write_close(f, "x")
    assert p.read_bytes() == b"x"


# ---------- R4 ----------


def test_r4_open_does_not_touch_target_before_close(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    before = _ident(p)
    f = click.utils.open_file(str(p), "w", atomic=True, if_changed=True)
    assert p.read_bytes() == b"a\n"
    assert _ident(p) == before
    f.close()


def test_r4_close_without_writes_empties_nonempty_target(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.utils.open_file(str(p), "w", atomic=True, if_changed=True)
    f.close()
    assert p.read_bytes() == b""


def test_r4_lazy_defers_open_until_write(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    before = _ident(p)
    f = click.File("w", lazy=True, atomic=True, if_changed=True).convert(
        str(p), None, None
    )
    assert p.read_bytes() == b"a\n"
    _write_close(f, "a\n")
    assert _ident(p) == before


def test_r4_lazy_write_different_content_replaces(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.File("w", lazy=True, atomic=True, if_changed=True).convert(
        str(p), None, None
    )
    _write_close(f, "c\n")
    assert p.read_bytes() == b"c\n"


# ---------- R5 ----------


def test_r5_flags_prefix_applied_with_if_changed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    before = _ident(p)
    f = click.types.FileSpec("w").convert("atomic,if-changed:out.txt", None, None)
    _write_close(f, "a\n")
    assert _ident(p) == before


def test_r5_unrecognised_prefix_is_part_of_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("lazy,foo:x", None, None)
    _write_close(f, "x")
    assert (tmp_path / "lazy,foo:x").read_bytes() == b"x"
    assert not (tmp_path / "x").exists()


def test_r5_empty_flag_item_is_part_of_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("atomic,:x", None, None)
    _write_close(f, "x")
    assert (tmp_path / "atomic,:x").read_bytes() == b"x"


def test_r5_windows_style_path_has_no_flags(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("C:\\x.txt", None, None)
    _write_close(f, "x")
    assert (tmp_path / "C:\\x.txt").read_bytes() == b"x"


def test_r5_flag_names_are_case_sensitive(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("Atomic:x", None, None)
    _write_close(f, "x")
    assert (tmp_path / "Atomic:x").read_bytes() == b"x"


def test_r5_colons_after_flags_stay_in_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("atomic:x:y", None, None)
    _write_close(f, "x")
    assert (tmp_path / "x:y").read_bytes() == b"x"


def test_r5_accepts_pathlike(tmp_path):
    p = tmp_path / "pl.txt"
    f = click.types.FileSpec("w").convert(pathlib.Path(p), None, None)
    _write_close(f, "x")
    assert p.read_bytes() == b"x"


# ---------- R6 ----------


def _convert_error(spec_type, value):
    with pytest.raises(click.BadParameter) as excinfo:
        spec_type.convert(value, None, None)
    return excinfo.value.message


def test_r6_duplicate_flag_message():
    assert (
        _convert_error(click.types.FileSpec("w"), "atomic,atomic:x")
        == "duplicate flag 'atomic'"
    )


def test_r6_duplicate_reports_first_repeated_name():
    assert (
        _convert_error(click.types.FileSpec("w"), "lazy,atomic,lazy:x")
        == "duplicate flag 'lazy'"
    )


def test_r6_duplicate_checked_before_if_changed_rule():
    assert (
        _convert_error(click.types.FileSpec("r"), "if-changed,if-changed:x")
        == "duplicate flag 'if-changed'"
    )


def test_r6_missing_path_message():
    assert (
        _convert_error(click.types.FileSpec("w"), "atomic:")
        == "missing path after flags"
    )


def test_r6_missing_path_checked_before_if_changed_rule():
    assert (
        _convert_error(click.types.FileSpec("r"), "if-changed:")
        == "missing path after flags"
    )


def test_r6_dash_with_flags_message():
    assert (
        _convert_error(click.types.FileSpec("w"), "lazy,atomic:-")
        == "flags cannot be used with '-'"
    )


def test_r6_dash_with_flags_checked_before_if_changed_rule():
    assert (
        _convert_error(click.types.FileSpec("w"), "if-changed:-")
        == "flags cannot be used with '-'"
    )


def test_r6_if_changed_without_atomic_message():
    assert (
        _convert_error(click.types.FileSpec("w"), "if-changed:x")
        == "flag 'if-changed' requires 'atomic'"
    )


def test_r6_if_changed_rule_before_read_mode_rule():
    assert (
        _convert_error(click.types.FileSpec("r"), "if-changed:x")
        == "flag 'if-changed' requires 'atomic'"
    )


def test_r6_atomic_requires_write_mode_message():
    assert (
        _convert_error(click.types.FileSpec("r"), "atomic:x")
        == "flag 'atomic' requires a write mode"
    )


def test_r6_atomic_rejects_read_update_mode():
    assert (
        _convert_error(click.types.FileSpec("r+"), "atomic:x")
        == "flag 'atomic' requires a write mode"
    )


# ---------- R7 ----------






# ---------- R8 ----------


def test_r8_dash_matches_file_stdout_type():
    spec = click.types.FileSpec("w").convert("-", None, None)
    plain = click.File("w").convert("-", None, None)
    assert type(spec) is type(plain)
    assert getattr(spec, "name", None) == getattr(plain, "name", None)


def test_r8_plain_spec_matches_file_write(tmp_path):
    p = tmp_path / "plain.txt"
    f = click.types.FileSpec("w").convert(str(p), None, None)
    _write_close(f, "hello")
    assert p.read_bytes() == b"hello"


def test_r8_no_flags_read_returns_content(tmp_path):
    p = tmp_path / "in.txt"
    p.write_text("data")
    f = click.types.FileSpec("r").convert(str(p), None, None)
    try:
        assert f.read() == "data"
    finally:
        f.close()


def test_r8_lazy_flag_defers_open(tmp_path):
    p = tmp_path / "lazy.txt"
    f = click.types.FileSpec("w").convert("lazy:" + str(p), None, None)
    assert not p.exists()
    _write_close(f, "x")
    assert p.read_bytes() == b"x"


def test_r8_lazy_flag_is_same_type_as_file_lazy(tmp_path):
    p = tmp_path / "lazy.txt"
    spec = click.types.FileSpec("w").convert("lazy:" + str(p), None, None)
    plain = click.File("w", lazy=True).convert(str(p), None, None)
    assert type(spec) is type(plain)
    spec.close()
    plain.close()


# ---------- R9 ----------


def test_r9_default_string_uses_flag_grammar(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _make(tmp_path / "out.txt", b"a\n")
    before = _ident(tmp_path / "out.txt")

    @click.command()
    @click.option(
        "--out",
        type=click.types.FileSpec("w"),
        default="atomic,if-changed:out.txt",
    )
    def cli(out):
        out.write("a\n")
        out.close()

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert _ident(tmp_path / "out.txt") == before


def test_r9_default_open_file_object_returned_unchanged(tmp_path):
    p = tmp_path / "o.txt"
    f = open(p, "w")
    try:
        assert click.types.FileSpec("w").convert(f, None, None) is f
    finally:
        f.close()


# ---------- R10 ----------


def test_r10_no_temp_left_after_skipped_replace(tmp_path):
    p = tmp_path / "out.txt"
    for text in ("a", "a"):
        f = click.File("w", atomic=True, if_changed=True).convert(str(p), None, None)
        _write_close(f, text)
    assert os.listdir(tmp_path) == ["out.txt"]


def test_r10_no_temp_left_after_changed_replace_via_filespec(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for text in ("a", "b"):
        f = click.types.FileSpec("w").convert("atomic,if-changed:out.txt", None, None)
        _write_close(f, text)
    assert os.listdir(tmp_path) == ["out.txt"]


# ---------- R11 ----------


def test_r11_name_is_filespec():
    assert click.types.FileSpec("w").name == "filespec"


def test_r11_help_metavar_is_default_for_name():
    @click.command()
    @click.option("--out", type=click.types.FileSpec("w"))
    def cli(out):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert "--out FILESPEC" in result.output








def test_r4_lazy_close_without_writes_empties_nonempty_target(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.utils.open_file(str(p), "w", lazy=True, atomic=True, if_changed=True)
    f.close()
    assert p.read_bytes() == b""


def test_r4_lazy_open_creates_no_temp_before_close(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.utils.open_file(str(p), "w", lazy=True, atomic=True, if_changed=True)
    assert os.listdir(tmp_path) == ["out.txt"]
    f.close()


def test_r2_cli_option_different_bytes_replace_target(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _make(tmp_path / "out.txt", b"a\n")

    @click.command()
    @click.option("--out", type=click.types.FileSpec("w"))
    def cli(out):
        out.write("b\n")
        out.close()

    result = CliRunner().invoke(cli, ["--out", "atomic,if-changed:out.txt"])
    assert result.exit_code == 0
    assert (tmp_path / "out.txt").read_bytes() == b"b\n"
    assert os.listdir(tmp_path) == ["out.txt"]


def test_r2_binary_identical_bytes_keep_inode(tmp_path):
    p = tmp_path / "bin.dat"
    _make(p, b"\xff\xfe\x00")
    before = _ident(p)
    f = click.File("wb", atomic=True, if_changed=True).convert(str(p), None, None)
    f.write(b"\xff\xfe\x00")
    f.close()
    assert _ident(p) == before


def test_r2_cli_spec_replace_without_explicit_close(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _make(tmp_path / "out.txt", b"a\n")

    @click.command()
    @click.option("--out", type=click.types.FileSpec("w"))
    def cli(out):
        out.write("b\n")

    result = CliRunner().invoke(cli, ["--out", "atomic,if-changed:out.txt"])
    assert result.exit_code == 0
    assert (tmp_path / "out.txt").read_bytes() == b"b\n"
    assert os.listdir(tmp_path) == ["out.txt"]


def test_r10_lazy_skipped_replace_leaves_only_target(tmp_path):
    p = tmp_path / "out.txt"
    _make(p, b"a\n")
    f = click.utils.open_file(str(p), "w", lazy=True, atomic=True, if_changed=True)
    _write_close(f, "a\n")
    assert os.listdir(tmp_path) == ["out.txt"]


def test_r6_atomic_rejects_read_binary_mode():
    assert (
        _convert_error(click.types.FileSpec("rb"), "atomic:x")
        == "flag 'atomic' requires a write mode"
    )


def test_r6_atomic_rejects_mode_without_write_letters():
    assert (
        _convert_error(click.types.FileSpec("X"), "atomic:x")
        == "flag 'atomic' requires a write mode"
    )


def test_r5_empty_prefix_colon_is_part_of_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert(":x", None, None)
    _write_close(f, "x")
    assert (tmp_path / ":x").read_bytes() == b"x"
    assert not (tmp_path / "x").exists()


def test_r5_space_after_comma_is_part_of_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = click.types.FileSpec("w").convert("atomic, if-changed:x", None, None)
    _write_close(f, "x")
    assert (tmp_path / "atomic, if-changed:x").read_bytes() == b"x"


