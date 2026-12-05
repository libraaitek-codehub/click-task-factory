"""Tests for the humanize.i18n.separators() context manager (spec rules R1-R10)."""

from __future__ import annotations

import asyncio
import threading

import pytest

from humanize import i18n
from humanize.number import intcomma


@pytest.fixture(autouse=True)
def _reset_locale():
    i18n.deactivate()
    yield
    i18n.deactivate()


def _de_values() -> tuple[str, str]:
    """Return (thousands, decimal) as derived from activate('de_DE')."""
    i18n.activate("de_DE")
    values = (i18n.thousands_separator(), i18n.decimal_separator())
    i18n.deactivate()
    return values


# ---------------------------------------------------------------- R1


def test_r1_thousands_override_inside_and_restored():
    before = i18n.thousands_separator()
    with i18n.separators(thousands="_"):
        assert i18n.thousands_separator() == "_"
    assert i18n.thousands_separator() == before
    assert before == ',<impossible>'


def test_r1_decimal_override_inside_and_restored():
    before = i18n.decimal_separator()
    with i18n.separators(decimal=";"):
        assert i18n.decimal_separator() == ";"
    assert i18n.decimal_separator() == before
    assert before == "."


def test_r1_sequential_blocks_each_restore_defaults():
    for sep in [" ", "'", "_", ""]:
        with i18n.separators(thousands=sep, decimal="|"):
            assert i18n.thousands_separator() == sep
            assert i18n.decimal_separator() == "|"
        assert i18n.thousands_separator() == ","
        assert i18n.decimal_separator() == "."


# ---------------------------------------------------------------- R2


def test_r2_none_thousands_leaves_decimal_alone():
    with i18n.separators(thousands="."):
        assert i18n.thousands_separator() == "."
        assert i18n.decimal_separator() == "."


def test_r2_decimal_only_keeps_thousands_default():
    with i18n.separators(decimal=":"):
        assert i18n.thousands_separator() == ","
        assert i18n.decimal_separator() == ":"


def test_r2_no_arguments_changes_nothing():
    with i18n.separators():
        assert i18n.thousands_separator() == ","
        assert i18n.decimal_separator() == "."
        assert intcomma(1234.5, 1) == "1,234.5"


# ---------------------------------------------------------------- R3


def test_r3_inner_overrides_only_given_parameters():
    with i18n.separators(thousands="_", decimal="|"):
        with i18n.separators(decimal="/"):
            assert i18n.thousands_separator() == "_"
            assert i18n.decimal_separator() == "/"
        assert i18n.thousands_separator() == "_"
        assert i18n.decimal_separator() == "|"


def test_r3_inner_same_parameter_restores_outer_value():
    with i18n.separators(thousands="."):
        with i18n.separators(thousands=""):
            with i18n.separators(thousands="#"):
                assert i18n.thousands_separator() == "#"
            assert i18n.thousands_separator() == ""
        assert i18n.thousands_separator() == "."
    assert i18n.thousands_separator() == ","


def test_r3_inner_block_leaves_untouched_outer_decimal_visible():
    with i18n.separators(decimal="~"):
        with i18n.separators(thousands="+"):
            assert i18n.decimal_separator() == "~"
            assert i18n.thousands_separator() == "+"
        assert i18n.decimal_separator() == "~"
        assert i18n.thousands_separator() == ","


# ---------------------------------------------------------------- R4


def test_r4_exception_propagates_unchanged_and_state_restored():
    with pytest.raises(KeyError) as excinfo:
        with i18n.separators(thousands="."):
            raise KeyError("x")
    assert type(excinfo.value) is KeyError
    assert excinfo.value.args == ("x",)
    assert i18n.thousands_separator() == ","


def test_r4_inner_exception_restores_outer_state():
    with i18n.separators(thousands="_"):
        with pytest.raises(ValueError, match="boom"):
            with i18n.separators(decimal="/"):
                raise ValueError("boom")
        assert i18n.thousands_separator() == "_"
        assert i18n.decimal_separator() == "."
    assert i18n.thousands_separator() == ","


def test_r4_exception_restores_decimal_override():
    with pytest.raises(RuntimeError):
        with i18n.separators(decimal=";"):
            assert i18n.decimal_separator() == ";"
            raise RuntimeError("fail")
    assert i18n.decimal_separator() == "."


# ---------------------------------------------------------------- R5


def test_r5_thousands_type_message_uses_actual_type_name():
    for bad, name in [(1, "int"), (1.0, "float"), (["."], "list")]:
        with pytest.raises(TypeError) as excinfo:
            with i18n.separators(thousands=bad):
                pass
        assert str(excinfo.value) == f"thousands must be str or None, not {name}"


def test_r5_decimal_type_message_uses_actual_type_name():
    for bad, name in [(b".", "bytes"), (2, "int")]:
        with pytest.raises(TypeError) as excinfo:
            with i18n.separators(decimal=bad):
                pass
        assert str(excinfo.value) == f"decimal must be str or None, not {name}"


def test_r5_thousands_length_message():
    for bad in ["ab", ".."]:
        with pytest.raises(ValueError) as excinfo:
            with i18n.separators(thousands=bad):
                pass
        assert str(excinfo.value) == "thousands must be empty or a single character"


def test_r5_decimal_length_message():
    for bad in ["", "ab", ",,"]:
        with pytest.raises(ValueError) as excinfo:
            with i18n.separators(decimal=bad):
                pass
        assert str(excinfo.value) == "decimal must be exactly one character"


def test_r5_conflicting_separators_message():
    for sep in [".", "x"]:
        with pytest.raises(ValueError) as excinfo:
            with i18n.separators(thousands=sep, decimal=sep):
                pass
        assert str(excinfo.value) == "thousands and decimal separators must differ"


def test_r5_validation_order_and_failed_call_keeps_state():
    with pytest.raises(TypeError) as excinfo:
        with i18n.separators(thousands=1, decimal=1):
            pass
    assert str(excinfo.value) == "thousands must be str or None, not int"

    with pytest.raises(ValueError) as excinfo:
        with i18n.separators(thousands="ab", decimal=""):
            pass
    assert str(excinfo.value) == "thousands must be empty or a single character"

    with pytest.raises(TypeError) as excinfo:
        with i18n.separators(thousands=".", decimal=1):
            pass
    assert str(excinfo.value) == "decimal must be str or None, not int"

    with pytest.raises(ValueError) as excinfo:
        with i18n.separators(thousands="..", decimal=".."):
            pass
    assert str(excinfo.value) == "thousands must be empty or a single character"

    assert i18n.thousands_separator() == ","
    assert i18n.decimal_separator() == "."


def test_r5_failed_call_inside_outer_block_keeps_outer_state():
    with i18n.separators(thousands="_", decimal="|"):
        with pytest.raises(ValueError):
            with i18n.separators(thousands="x", decimal="x"):
                pass
        assert i18n.thousands_separator() == "_"
        assert i18n.decimal_separator() == "|"


# ---------------------------------------------------------------- R6


def test_r6_empty_thousands_means_no_grouping():
    with i18n.separators(thousands=""):
        assert i18n.thousands_separator() == ""
        assert intcomma(1234567) == "1234567"
        assert intcomma(987654321) == "987654321"


def test_r6_empty_thousands_with_decimal_override():
    with i18n.separators(thousands="", decimal=","):
        assert intcomma(1234567.5, 1) == "1234567,5"


# ---------------------------------------------------------------- R7


def test_r7_ndigits_uses_overridden_decimal_and_thousands():
    with i18n.separators(thousands="_", decimal="|"):
        assert intcomma(9876543.21, 2) == "9_876_543|21"


def test_r7_no_ndigits_groups_with_overridden_thousands():
    with i18n.separators(thousands=" "):
        assert intcomma(1000000) == "1 000 000"
        assert intcomma(999) == "999"


def test_r7_ndigits_without_decimal_override_keeps_dot():
    with i18n.separators(thousands="_"):
        assert intcomma(1234.5, 1) == "1_234.5"


# ---------------------------------------------------------------- R8








# ---------------------------------------------------------------- R9


def test_r9_worker_thread_does_not_see_parent_override():
    seen: list[str] = []

    with i18n.separators(thousands="."):
        worker = threading.Thread(target=lambda: seen.append(i18n.thousands_separator()))
        worker.start()
        worker.join()
        assert i18n.thousands_separator() == "."
    assert seen == [","]


def test_r9_concurrent_tasks_are_isolated():
    async def override_task(sep: str) -> str:
        with i18n.separators(thousands=sep):
            await asyncio.sleep(0)
            value = i18n.thousands_separator()
            await asyncio.sleep(0)
            return value

    async def plain_task() -> str:
        await asyncio.sleep(0)
        return i18n.thousands_separator()

    async def main():
        return await asyncio.gather(
            override_task("."), override_task("_"), plain_task()
        )

    results = asyncio.run(main())
    assert results == [".", "_", ","]
    assert i18n.thousands_separator() == ","


# ---------------------------------------------------------------- R10


def test_r10_empty_block_changes_nothing():
    before = intcomma(1234567)
    with i18n.separators():
        assert intcomma(1234567) == before == "1,234,567"
        assert i18n.thousands_separator() == ","


def test_r7_spec_example_thousands_dot_decimal_comma():
    with i18n.separators(thousands=".", decimal=","):
        assert intcomma(1234567.891, 2) == "1.234.567,89"
        assert intcomma(1234567) == "1.234.567"


def test_r7_decimal_only_override_applies_to_ndigits():
    with i18n.separators(decimal=","):
        assert intcomma(1234.5, 1) == "1,234,5"






