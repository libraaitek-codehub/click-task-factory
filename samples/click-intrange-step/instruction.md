# Add a `step` option to `click.IntRange`

The repository in `/app` is the [click](https://github.com/pallets/click) library.
Users want integer options that only accept values on a fixed grid, for example
a `--volume` option that accepts `0, 5, 10, …, 100` but rejects `7`.

Add a new keyword argument `step` to `click.IntRange`.

## Requirements

1. `click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)`.
   `step` is optional and defaults to `None`. With `step=None`, behaviour is
   exactly the same as today.
2. The value is exposed as the attribute `IntRange.step`.
3. When `step` is set, a value is valid only if `(value - origin) % step == 0`,
   where `origin` is `min` if `min` is set, otherwise `0`.
   - `IntRange(0, 100, step=5)` accepts `0, 5, …, 100` and rejects `7`.
   - `IntRange(3, 30, step=4)` accepts `3, 7, 11, …` and rejects `8`.
   - `IntRange(max=50, step=10)` accepts `-20` and `40` and rejects `-15`.
4. The normal range check runs first. A value outside the range still fails
   with click's existing range error (for example `105 is not in the range 0<=x<=100.`).
5. If `clamp=True`, the step check is applied to the value **after** clamping.
   For example, with `IntRange(0, 98, clamp=True, step=5)`, the input `200` is
   clamped to `98` and then rejected because `98` is not on the step.
6. A value that is off the step fails as a normal click usage error (exit code 2
   on the command line) with exactly this message:

   ```
   {value} is not a valid step of {step} from {origin}.
   ```

   For example: `7 is not a valid step of 5 from 0.`
7. Creating an `IntRange` with a `step` that is not a positive integer
   (`0`, negative numbers, floats, strings, or booleans) raises `ValueError`
   with the message `'step' must be a positive integer.`
8. When **both** `min` and `max` are set, a `step` larger than `max - min`
   raises `ValueError` with the message
   `'step' must not be larger than the range (max - min).`
   - `IntRange(0, 10, step=20)` raises this error.
   - `IntRange(0, 10, step=10)` is allowed (it accepts `0` and `10`).
   - The comparison always uses `max - min`; `min_open` and `max_open` do not
     change it.
   - If `min` or `max` is not set, there is no size limit on `step`.
   - The positive-integer check from rule 7 runs first, so `step=0` still
     reports `'step' must be a positive integer.`
9. `click.FloatRange` is unchanged.
10. `IntRange.to_info_dict()` is unchanged: do not add `step` to it (existing
    users and click's own `tests/test_info_dict.py` depend on its exact output).

All of click's existing tests must keep passing.
