"""Feature tests for the IntRange(step=...) task.

Copied into the repository's tests/ folder by tests/test.sh before running.
"""

import pytest

import click
from click.testing import CliRunner


def _run(type_, args):
    @click.command()
    @click.option("--n", type=type_)
    def cli(n):
        click.echo(f"n={n!r}")

    return CliRunner().invoke(cli, args)


@pytest.mark.parametrize("value", ["0", "5", "50", "100"])
def test_r3_accepts_values_on_step_from_min(value):
    result = _run(click.IntRange(0, 100, step=5), ["--n", value])
    assert result.exit_code == 0, result.output
    assert result.output == f"n={int(value)}\n"


@pytest.mark.parametrize("value", ["1", "7", "99"])
def test_r3_r6_rejects_values_off_step(value):
    result = _run(click.IntRange(0, 100, step=5), ["--n", value])
    assert result.exit_code == 2
    assert f"{value} is not a valid step of 5 from 0." in result.output


def test_r3_step_is_counted_from_min():
    type_ = click.IntRange(3, 30, step=4)
    assert _run(type_, ["--n", "7"]).exit_code == 0
    assert _run(type_, ["--n", "11"]).exit_code == 0
    result = _run(type_, ["--n", "8"])
    assert result.exit_code == 2
    assert "8 is not a valid step of 4 from 3." in result.output


def test_r3_step_without_min_counts_from_zero():
    type_ = click.IntRange(max=50, step=10)
    assert _run(type_, ["--n", "-20"]).exit_code == 0
    assert _run(type_, ["--n", "40"]).exit_code == 0
    result = _run(type_, ["--n", "-15"])
    assert result.exit_code == 2
    assert "-15 is not a valid step of 10 from 0." in result.output


def test_r4_range_error_still_reported_before_step():
    result = _run(click.IntRange(0, 100, step=5), ["--n", "105"])
    assert result.exit_code == 2
    assert "105 is not in the range 0<=x<=100." in result.output


def test_r5_step_checked_after_clamp():
    # 200 is clamped to 100, which is on the step, so it is accepted.
    result = _run(click.IntRange(0, 100, clamp=True, step=5), ["--n", "200"])
    assert result.exit_code == 0
    assert result.output == "n=100\n"
    # 200 is clamped to 98, which is not on the step, so it fails.
    result = _run(click.IntRange(0, 98, clamp=True, step=5), ["--n", "200"])
    assert result.exit_code == 2
    assert "98 is not a valid step of 5 from 0." in result.output


def test_r1_r2_step_attribute_and_default():
    assert click.IntRange(0, 10).step is None
    assert click.IntRange(0, 10, step=2).step == 2
    # Without step, behaviour is unchanged.
    assert _run(click.IntRange(0, 10), ["--n", "7"]).exit_code == 0


def test_r3_step_one_accepts_everything_in_range():
    type_ = click.IntRange(0, 10, step=1)
    for v in range(11):
        assert type_.convert(v, None, None) == v


@pytest.mark.parametrize("bad", [0, -3, 2.5, "5", True])
def test_r7_invalid_step_raises_value_error(bad):
    with pytest.raises(ValueError, match="'step' must be a positive integer."):
        click.IntRange(0, 10, step=bad)


STEP_TOO_LARGE = r"'step' must not be larger than the range \(max - min\)\."


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(min=0, max=10, step=20),
        dict(min=0, max=10, step=11),
        dict(min=-5, max=5, step=11),
        dict(min=0, max=10, max_open=True, min_open=True, step=11),
    ],
)
def test_r8_step_larger_than_range_raises(kwargs):
    with pytest.raises(ValueError, match=STEP_TOO_LARGE):
        click.IntRange(**kwargs)


def test_r8_step_equal_to_range_is_allowed():
    type_ = click.IntRange(0, 10, step=10)
    assert _run(type_, ["--n", "0"]).exit_code == 0
    assert _run(type_, ["--n", "10"]).exit_code == 0
    result = _run(type_, ["--n", "5"])
    assert result.exit_code == 2
    assert "5 is not a valid step of 10 from 0." in result.output


def test_r8_open_bounds_do_not_change_size_check():
    # max - min == 10, so step=10 is allowed even though max is excluded.
    type_ = click.IntRange(0, 10, max_open=True, step=10)
    assert type_.step == 10
    assert _run(type_, ["--n", "0"]).exit_code == 0


@pytest.mark.parametrize(
    "kwargs", [dict(min=0, step=1000), dict(max=10, step=1000), dict(step=1000)]
)
def test_r8_no_size_limit_without_both_bounds(kwargs):
    assert click.IntRange(**kwargs).step == 1000


def test_r7_r8_positive_integer_check_runs_before_size_check():
    with pytest.raises(ValueError, match="'step' must be a positive integer."):
        click.IntRange(0, 10, step=0)
    with pytest.raises(ValueError, match="'step' must be a positive integer."):
        click.IntRange(0, 10, step=25.5)
