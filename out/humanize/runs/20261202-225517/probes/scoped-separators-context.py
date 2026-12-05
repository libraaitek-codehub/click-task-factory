import asyncio
import threading

from humanize.i18n import activate, deactivate, decimal_separator, separators, thousands_separator
from humanize.number import intcomma


def _outcome(fn):
    """Record the result of fn(), or the exception it raised. Nothing is asserted."""
    try:
        return ("ok", fn())
    except Exception as exc:
        return ("raised", type(exc).__name__, str(exc))


def _fresh(fn):
    """Reset to the no-activate() state, then record fn()."""
    deactivate()
    return _outcome(fn)


def _c(fn):
    """Wrap fn so that each case starts from a clean state."""
    return lambda: _fresh(fn)


def _enter(**kwargs):
    """Enter separators(**kwargs) and report whether entry succeeded."""
    with separators(**kwargs):
        return "entered"


def _pair():
    return (thousands_separator(), decimal_separator())


# --- defaults -------------------------------------------------------------

def _default_pair():
    return _pair()


def _default_intcomma_int():
    return intcomma(1234567)


def _default_intcomma_float():
    return intcomma(1234567.891, 2)


def _default_intcomma_str():
    return intcomma("1234567")


# --- basic overrides ------------------------------------------------------

def _sep_thousands_inside():
    with separators(thousands="."):
        return thousands_separator()


def _sep_thousands_restored():
    with separators(thousands="."):
        pass
    return thousands_separator()


def _sep_decimal_inside():
    with separators(decimal=","):
        return decimal_separator()


def _sep_decimal_restored():
    with separators(decimal=","):
        pass
    return decimal_separator()


def _sep_thousands_leaves_decimal():
    with separators(thousands="."):
        return decimal_separator()


def _sep_no_args():
    with separators():
        return _pair()


def _sep_decimal_only():
    with separators(decimal=","):
        return _pair()


def _sep_none_explicit():
    with separators(thousands=None, decimal=None):
        return _pair()


def _sep_space_thousands_restored():
    with separators(thousands=" "):
        pass
    return _pair()


# --- nesting --------------------------------------------------------------

def _nested_inner_partial():
    with separators(thousands=".", decimal=","):
        with separators(thousands=" "):
            return _pair()


def _nested_after_inner():
    with separators(thousands=".", decimal=","):
        with separators(thousands=" "):
            pass
        return _pair()


def _nested_after_both():
    with separators(thousands=".", decimal=","):
        with separators(thousands=" "):
            pass
    return _pair()


def _nested_same_param():
    with separators(thousands="."):
        with separators(thousands=" "):
            pass
        return thousands_separator()


def _nested_inner_decimal_outer_thousands():
    with separators(thousands="."):
        with separators(decimal=","):
            return intcomma(1234567.5, 1)


def _nested_exception_inner():
    with separators(thousands="."):
        try:
            with separators(thousands=" "):
                raise ValueError("boom")
        except ValueError:
            pass
        return thousands_separator()


# --- exception safety -----------------------------------------------------

def _exc_propagates():
    with separators(thousands="."):
        raise KeyError("x")


def _exc_restored():
    try:
        with separators(thousands="."):
            raise KeyError("x")
    except KeyError:
        pass
    return thousands_separator()


# --- validation -----------------------------------------------------------

def _invalid_thousands_int_enter():
    return _enter(thousands=1)


def _invalid_thousands_list_enter():
    return _enter(thousands=["."])


def _invalid_thousands_bool_enter():
    return _enter(thousands=True)


def _invalid_decimal_int_enter():
    return _enter(decimal=2)


def _invalid_decimal_float_enter():
    return _enter(decimal=1.5)


def _invalid_thousands_long_enter():
    return _enter(thousands="..")


def _invalid_decimal_empty_enter():
    return _enter(decimal="")


def _invalid_decimal_long_enter():
    return _enter(decimal=",,")


def _invalid_same_chars_enter():
    return _enter(thousands=".", decimal=".")


def _invalid_order_type_first():
    return _enter(thousands=1, decimal="")


def _invalid_order_length_before_same():
    return _enter(thousands="..", decimal="..")


def _invalid_inside_outer():
    with separators(thousands="."):
        r = _outcome(lambda: _enter(decimal=""))
        return (r, _pair())


# --- empty and unusual thousands ------------------------------------------

def _empty_thousands_value():
    with separators(thousands=""):
        return thousands_separator()


def _empty_thousands_intcomma():
    with separators(thousands=""):
        return intcomma(1234567)


def _empty_thousands_intcomma_decimal():
    with separators(thousands="", decimal=","):
        return intcomma(1234567.891, 2)


def _unicode_thousands_intcomma():
    with separators(thousands="\u202f"):
        return intcomma(1234567)


def _thousands_type_name():
    with separators(thousands="'"):
        return type(thousands_separator()).__name__


# --- intcomma with separators ---------------------------------------------

def _fr_style_intcomma_float():
    with separators(thousands=".", decimal=","):
        return intcomma(1234567.891, 2)


def _fr_style_intcomma_int():
    with separators(thousands=".", decimal=","):
        return intcomma(1234567)


def _thousands_only_ndigits():
    with separators(thousands="."):
        return intcomma(1234567.891, 2)


def _negative_with_override():
    with separators(thousands="."):
        return intcomma(-1234567)


def _str_input_with_override():
    with separators(thousands=".", decimal=","):
        return intcomma("1234567.891", 2)


def _ndigits_zero_override():
    with separators(thousands=".", decimal=","):
        return intcomma(1234567.891, 0)


def _ndigits_default_decimal_point():
    return intcomma(1234.5, 1)


def _decimal_middle_dot():
    with separators(decimal="\u00b7"):
        return intcomma(1234.5, 1)


# --- precedence over activate()/deactivate() ------------------------------

def _activate_inside_block():
    with separators(thousands="."):
        activate("fr_FR")
        return thousands_separator()


def _activate_after_block():
    with separators(thousands="."):
        activate("fr_FR")
    return thousands_separator()


def _deactivate_inside_block():
    activate("fr_FR")
    with separators(decimal=","):
        deactivate()
        return _pair()


def _override_over_activate():
    activate("fr_FR")
    with separators(thousands="_"):
        return thousands_separator()


def _activate_fr_plain():
    activate("fr_FR")
    return _pair()


def _activate_then_deactivate():
    activate("fr_FR")
    deactivate()
    return thousands_separator()


# --- isolation across threads and asyncio tasks ---------------------------

def _thread_isolation():
    out = {}

    def worker():
        out["v"] = _pair()

    with separators(thousands=".", decimal=","):
        t = threading.Thread(target=worker)
        t.start()
        t.join()
    return out["v"]


def _thread_own_override():
    out = {}

    def worker():
        with separators(thousands=" "):
            out["w"] = thousands_separator()

    with separators(thousands="."):
        t = threading.Thread(target=worker)
        t.start()
        t.join()
        main_value = thousands_separator()
    return (out["w"], main_value)


async def _gather_tasks():
    async def worker(sep):
        with separators(thousands=sep):
            await asyncio.sleep(0)
            return thousands_separator()

    a, b = await asyncio.gather(worker("."), worker(" "))
    return (a, b, thousands_separator())


def _asyncio_isolation():
    return asyncio.run(_gather_tasks())


async def _task_created_before_block():
    async def reader():
        await asyncio.sleep(0)
        return thousands_separator()

    t = asyncio.ensure_future(reader())
    with separators(thousands="."):
        return await t


def _asyncio_task_before_block():
    return asyncio.run(_task_created_before_block())


async def _task_created_inside_block():
    async def reader():
        await asyncio.sleep(0)
        return thousands_separator()

    with separators(thousands="."):
        return await asyncio.ensure_future(reader())


def _asyncio_task_inside_block():
    return asyncio.run(_task_created_inside_block())


# --- CASES ----------------------------------------------------------------

CASES = {
    "default_pair": _c(_default_pair),
    "default_thousands": _c(thousands_separator),
    "default_decimal": _c(decimal_separator),
    "default_intcomma_int": _c(_default_intcomma_int),
    "default_intcomma_float": _c(_default_intcomma_float),
    "default_intcomma_str": _c(_default_intcomma_str),
    "sep_thousands_dot_inside": _c(_sep_thousands_inside),
    "sep_thousands_restored": _c(_sep_thousands_restored),
    "sep_decimal_comma_inside": _c(_sep_decimal_inside),
    "sep_decimal_restored": _c(_sep_decimal_restored),
    "sep_thousands_leaves_decimal": _c(_sep_thousands_leaves_decimal),
    "sep_no_args": _c(_sep_no_args),
    "sep_decimal_only": _c(_sep_decimal_only),
    "sep_none_explicit": _c(_sep_none_explicit),
    "sep_space_thousands_restored": _c(_sep_space_thousands_restored),
    "nested_inner_partial": _c(_nested_inner_partial),
    "nested_after_inner": _c(_nested_after_inner),
    "nested_after_both": _c(_nested_after_both),
    "nested_same_param": _c(_nested_same_param),
    "nested_inner_decimal_outer_thousands": _c(_nested_inner_decimal_outer_thousands),
    "nested_exception_inner": _c(_nested_exception_inner),
    "exc_propagates": _c(_exc_propagates),
    "exc_restored": _c(_exc_restored),
    "invalid_thousands_int": _c(_invalid_thousands_int_enter),
    "invalid_thousands_list": _c(_invalid_thousands_list_enter),
    "invalid_thousands_bool": _c(_invalid_thousands_bool_enter),
    "invalid_decimal_int": _c(_invalid_decimal_int_enter),
    "invalid_decimal_float": _c(_invalid_decimal_float_enter),
    "invalid_thousands_long": _c(_invalid_thousands_long_enter),
    "invalid_decimal_empty": _c(_invalid_decimal_empty_enter),
    "invalid_decimal_long": _c(_invalid_decimal_long_enter),
    "invalid_same_chars": _c(_invalid_same_chars_enter),
    "invalid_order_type_first": _c(_invalid_order_type_first),
    "invalid_order_length_before_same": _c(_invalid_order_length_before_same),
    "invalid_inside_outer": _c(_invalid_inside_outer),
    "empty_thousands_value": _c(_empty_thousands_value),
    "empty_thousands_intcomma": _c(_empty_thousands_intcomma),
    "empty_thousands_intcomma_decimal": _c(_empty_thousands_intcomma_decimal),
    "unicode_thousands_intcomma": _c(_unicode_thousands_intcomma),
    "thousands_type_name": _c(_thousands_type_name),
    "fr_style_intcomma_float": _c(_fr_style_intcomma_float),
    "fr_style_intcomma_int": _c(_fr_style_intcomma_int),
    "thousands_only_ndigits": _c(_thousands_only_ndigits),
    "negative_with_override": _c(_negative_with_override),
    "str_input_with_override": _c(_str_input_with_override),
    "ndigits_zero_override": _c(_ndigits_zero_override),
    "ndigits_default_decimal_point": _c(_ndigits_default_decimal_point),
    "decimal_middle_dot": _c(_decimal_middle_dot),
    "activate_inside_block": _c(_activate_inside_block),
    "activate_after_block": _c(_activate_after_block),
    "deactivate_inside_block": _c(_deactivate_inside_block),
    "override_over_activate": _c(_override_over_activate),
    "activate_fr_plain": _c(_activate_fr_plain),
    "activate_then_deactivate": _c(_activate_then_deactivate),
    "thread_isolation": _c(_thread_isolation),
    "thread_own_override": _c(_thread_own_override),
    "asyncio_isolation": _c(_asyncio_isolation),
    "asyncio_task_before_block": _c(_asyncio_task_before_block),
    "asyncio_task_inside_block": _c(_asyncio_task_inside_block),
}


# --- RELATIONS ------------------------------------------------------------

RELATIONS = [
    ("sep_thousands_restored", "default_thousands", "same"),
    ("sep_thousands_dot_inside", "default_thousands", "different"),
    ("sep_no_args", "default_pair", "same"),
    ("sep_none_explicit", "default_pair", "same"),
    ("sep_decimal_only", "sep_no_args", "different"),
    ("sep_decimal_restored", "default_decimal", "same"),
    ("nested_after_both", "default_pair", "same"),
    ("nested_after_inner", "nested_inner_partial", "different"),
    ("exc_restored", "default_thousands", "same"),
    ("invalid_thousands_int", "invalid_decimal_int", "different"),
    ("invalid_inside_outer", "sep_thousands_dot_inside", "different"),
    ("empty_thousands_intcomma", "default_intcomma_int", "different"),
    ("intcomma_str_input_default", "default_intcomma_int", "same")
    if False else ("default_intcomma_str", "default_intcomma_int", "same"),
    ("fr_style_intcomma_int", "default_intcomma_int", "different"),
    ("thread_isolation", "default_pair", "same"),
    ("asyncio_isolation", "asyncio_task_inside_block", "different"),
    ("asyncio_task_before_block", "default_thousands", "same"),
    ("override_over_activate", "activate_fr_plain", "different"),
    ("activate_then_deactivate", "default_thousands", "same"),
    ("activate_after_block", "activate_inside_block", "same"),
]
