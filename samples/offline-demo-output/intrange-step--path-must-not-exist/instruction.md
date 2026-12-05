# Add a `step` option to `click.IntRange` and add a `must_not_exist` option to `click.Path`

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

CLI authors want integer options that only accept values on a fixed grid, for example a --volume option that accepts 0, 5, ..., 100 but rejects 7.

Second part: CLI tools that write output files must often refuse to overwrite existing data.

This feature was requested by click users: https://github.com/pallets/click/issues/1428

## Part 2 - What to build

This task has two independent parts. Part A: Add a keyword argument `step` to click.IntRange that restricts accepted values to multiples of `step` counted from `min` (or from 0).

Part B (its rules are numbered after Part A's): Add a keyword argument `must_not_exist` to click.Path.

Public interface:

- `IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)` in `click.IntRange` - new keyword `step`
- `Path(..., must_not_exist=False)` in `click.Path` - new keyword

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. `step` is optional and defaults to None; with None behaviour is unchanged.
   - Example: IntRange(0, 10) accepts 7
2. The value is exposed as the attribute IntRange.step.
   - Example: IntRange(step=5).step == 5
3. With step set, a value is valid only if (value - origin) % step == 0, origin = min if set else 0.
   - Example: IntRange(0, 100, step=5) rejects 7
4. The normal range check runs first.
   - Example: 105 -> '105 is not in the range 0<=x<=100.'
5. With clamp=True the step check applies after clamping.
   - Example: IntRange(0, 98, clamp=True, step=5): 200 -> rejected
6. Off-step values fail as a usage error with exactly '{value} is not a valid step of {step} from {origin}.'
   - Example: 7 is not a valid step of 5 from 0.
7. A step that is not a positive integer raises ValueError("'step' must be a positive integer.").
   - Example: step=0
8. With both bounds, step > max - min raises ValueError("'step' must not be larger than the range (max - min).").
   - Example: IntRange(0, 10, step=20)
9. `must_not_exist` defaults to False, is stored as `Path.must_not_exist`; with False behaviour is unchanged.
10. With must_not_exist=True an existing path fails (exit code 2) with exactly `{Name} {filename!r} already exists.`
11. A value that does not exist is accepted and returned like today, including path_type conversion.
12. exists=True together with must_not_exist=True raises ValueError("'exists' and 'must_not_exist' cannot both be true.").
13. With allow_dash=True, '-' is accepted unchanged.
14. With resolve_path=True the check uses the resolved path; the message shows the value as typed.
15. The 'already exists' check comes before the file/directory kind checks.

## Part 4 - Out of scope

- FloatRange is unchanged.
- click.File is unchanged.
- Path.to_info_dict() is unchanged.

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
