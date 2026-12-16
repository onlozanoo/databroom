# databroom/core/expr/polars_funcs.py
"""
polars runtime of the expression language (mirror of ``pandas_funcs``).

Every helper takes and returns ``pl.Expr`` and is self-contained, because the
generated polars scripts include the source of the helpers they use.
Missing values are nulls: float columns are read with ``fill_nan(None)`` and
comparisons are two-valued (``fill_null(False)``), matching pandas.
"""

import polars as pl


def db_check_divisors(df, divisors):
    """zero_division='error': fail when any divisor is zero."""
    for divisor in divisors:
        if df.height and df.select((divisor.cast(pl.Float64) == 0).any()).item():
            raise ZeroDivisionError("division by zero in expression (zero_division='error')")


def db_bool(x):
    return x.fill_null(False)


def db_not(x):
    return ~db_bool(x)


def db_and(*args):
    result = db_bool(args[0])
    for arg in args[1:]:
        result = result & db_bool(arg)
    return result


def db_or(*args):
    result = db_bool(args[0])
    for arg in args[1:]:
        result = result | db_bool(arg)
    return result


def db_cmp(a, op, b):
    if op == "==":
        result = a == b
    elif op == "!=":
        result = a != b
    elif op == "<":
        result = a < b
    elif op == "<=":
        result = a <= b
    elif op == ">":
        result = a > b
    else:
        result = a >= b
    return result.fill_null(False)


def db_float(x):
    return x.cast(pl.Float64)


def db_div(a, b, policy="null"):
    """True division; a zero divisor gives null (policy 'null'), inf ('inf') or an error."""
    a = db_float(a)
    b = db_float(b)
    if policy == "null":
        return pl.when(b == 0).then(None).otherwise(a / b)
    # "inf" (IEEE) and "error" (zero divisors are rejected beforehand by db_check_divisors)
    return a / b


def db_floordiv(a, b, policy="null"):
    return db_div(a, b, policy).floor()


def db_mod(a, b, policy="null"):
    return db_float(a) - db_float(b) * db_floordiv(a, b, policy)


def db_pow(a, b):
    a = db_float(a)
    b = db_float(b)
    return pl.when((a < 0) & (b != b.floor())).then(None).otherwise(a.pow(b))


def db_power(a, b):
    return db_pow(a, b)


def db_abs(x):
    return x.abs()


def db_ceil(x):
    return db_float(x).ceil()


def db_floor(x):
    return db_float(x).floor()


def db_round(x, n=0):
    """Round half to even on x * 10**n (numpy semantics, identical in every engine)."""
    p = 10.0 ** n
    y = db_float(x) * p
    f = y.floor()
    d = y - f
    tie = pl.when(f % 2 == 0).then(f).otherwise(f + 1)
    return pl.when(d > 0.5).then(f + 1).when(d < 0.5).then(f).otherwise(tie) / p


def db_sqrt(x):
    x = db_float(x)
    return pl.when(x >= 0).then(x.sqrt()).otherwise(None)


def db_exp(x):
    return db_float(x).exp()


def db_log(x):
    x = db_float(x)
    return pl.when(x > 0).then(x.log()).otherwise(None)


def db_log10(x):
    x = db_float(x)
    return pl.when(x > 0).then(x.log10()).otherwise(None)


def db_least(*args):
    return pl.min_horizontal(*args)


def db_greatest(*args):
    return pl.max_horizontal(*args)


def db_clip(x, lo=None, hi=None):
    x = db_float(x)
    if lo is not None:
        x = pl.when(x < lo).then(lo).otherwise(x)
    if hi is not None:
        x = pl.when(x > hi).then(hi).otherwise(x)
    return x


def db_coalesce(*args):
    return pl.coalesce(*args)


def db_if_else(cond, a, b):
    return pl.when(db_bool(cond)).then(a).otherwise(b)


def db_isin(x, values):
    return x.is_in(list(values)).fill_null(False)


def db_between(x, lo, hi):
    return db_and(db_cmp(x, ">=", lo), db_cmp(x, "<=", hi))


def db_is_null(x):
    return x.is_null()


def db_not_null(x):
    return x.is_not_null()


def db_lower(x):
    return x.str.to_lowercase()


def db_upper(x):
    return x.str.to_uppercase()


def db_strip(x):
    return x.str.strip_chars()


def db_length(x):
    return x.str.len_chars()


def db_contains(x, text):
    return x.str.contains(text, literal=True).fill_null(False)


def db_startswith(x, text):
    return x.str.starts_with(text).fill_null(False)


def db_endswith(x, text):
    return x.str.ends_with(text).fill_null(False)


def db_matches(x, pattern):
    return x.str.contains(pattern).fill_null(False)


def db_concat(*args):
    return pl.concat_str(list(args))


def db_year(x):
    return x.dt.year()


def db_month(x):
    return x.dt.month()


def db_day(x):
    return x.dt.day()


def db_quarter(x):
    return x.dt.quarter()


def db_add_days(x, n):
    return x.dt.offset_by(f"{int(n)}d")


def db_add_months(x, n):
    return x.dt.offset_by(f"{int(n)}mo")


def db_month_end(x):
    return x.dt.month_end().dt.truncate("1d")


def db_month_start(x):
    return x.dt.month_start().dt.truncate("1d")


def db_days_between(start, end):
    return (end.dt.truncate("1d") - start.dt.truncate("1d")).dt.total_days()


def db_format_date(x, fmt):
    return x.dt.strftime(fmt)


def db_months_between(start, end):
    return (end.dt.year().cast(pl.Int64) - start.dt.year().cast(pl.Int64)) * 12 \
        + (end.dt.month().cast(pl.Int64) - start.dt.month().cast(pl.Int64))
