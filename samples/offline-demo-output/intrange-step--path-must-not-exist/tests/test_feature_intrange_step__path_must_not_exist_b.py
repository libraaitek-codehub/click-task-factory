import os
import pathlib

import click
import pytest
from click.testing import CliRunner


def _run(type_, args, cwd):
    @click.command()
    @click.argument("p", type=type_)
    def cli(p):
        click.echo(repr(p))

    old = os.getcwd()
    os.chdir(cwd)
    try:
        return CliRunner().invoke(cli, args)
    finally:
        os.chdir(old)


def test_r9_default_is_false():
    assert click.Path().must_not_exist is False


def test_r9_attribute_set_when_true():
    assert click.Path(must_not_exist=True).must_not_exist is True


def test_r9_default_allows_existing_file(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    result = _run(click.Path(), ["a.txt"], tmp_path)
    assert result.exit_code == 0
    assert result.output == "'a.txt'\n"


def test_r10_existing_file_rejected_with_path_word(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    result = _run(click.Path(must_not_exist=True), ["a.txt"], tmp_path)
    assert result.exit_code == 2
    assert "Path 'a.txt' already exists." in result.output


def test_r10_file_word_when_dirs_not_allowed(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    result = _run(click.Path(must_not_exist=True, dir_okay=False), ["a.txt"], tmp_path)
    assert result.exit_code == 2
    assert "File 'a.txt' already exists." in result.output


def test_r10_directory_word_when_files_not_allowed(tmp_path):
    (tmp_path / "d").mkdir()
    result = _run(click.Path(must_not_exist=True, file_okay=False), ["d"], tmp_path)
    assert result.exit_code == 2
    assert "Directory 'd' already exists." in result.output


def test_r10_existing_directory_rejected(tmp_path):
    (tmp_path / "d").mkdir()
    result = _run(click.Path(must_not_exist=True), ["d"], tmp_path)
    assert result.exit_code == 2
    assert "Path 'd' already exists." in result.output


def test_r11_new_name_accepted(tmp_path):
    result = _run(click.Path(must_not_exist=True), ["new.txt"], tmp_path)
    assert result.exit_code == 0
    assert result.output == "'new.txt'\n"


def test_r11_path_type_conversion_still_applies(tmp_path):
    result = _run(click.Path(must_not_exist=True, path_type=pathlib.Path), ["out.txt"], tmp_path)
    assert result.exit_code == 0
    assert result.output == repr(pathlib.Path("out.txt")) + "\n"


def test_r12_exists_and_must_not_exist_conflict():
    with pytest.raises(ValueError) as excinfo:
        click.Path(exists=True, must_not_exist=True)
    assert str(excinfo.value) == "'exists' and 'must_not_exist' cannot both be true."


def test_r12_exists_alone_still_fine():
    assert click.Path(exists=True).exists is True


def test_r13_dash_accepted_with_allow_dash(tmp_path):
    result = _run(click.Path(must_not_exist=True, allow_dash=True), ["-"], tmp_path)
    assert result.exit_code == 0
    assert result.output == "'-'\n"


def test_r14_resolved_spelling_of_existing_file_rejected(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    result = _run(click.Path(must_not_exist=True, resolve_path=True), ["./sub/../a.txt"], tmp_path)
    assert result.exit_code == 2
    assert "Path './sub/../a.txt' already exists." in result.output



def test_r15_exists_message_beats_directory_kind_check(tmp_path):
    (tmp_path / "d").mkdir()
    result = _run(click.Path(must_not_exist=True, dir_okay=False), ["d"], tmp_path)
    assert result.exit_code == 2
    assert "File 'd' already exists." in result.output
    assert "is a directory" not in result.output


def test_r15_exists_message_beats_file_kind_check(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    result = _run(click.Path(must_not_exist=True, file_okay=False), ["a.txt"], tmp_path)
    assert result.exit_code == 2
    assert "Directory 'a.txt' already exists." in result.output
    assert "is a file" not in result.output
