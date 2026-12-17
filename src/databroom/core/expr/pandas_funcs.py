# databroom/core/expr/pandas_funcs.py
"""
pandas runtime of the expression language.

Every function here is self-contained (it only uses ``pd``, ``np``, ``re``
and other ``db_*`` helpers) because the generated pandas scripts include the
source of the helpers they use. Databroom evaluates expressions with these
same functions, so the exported code produces exactly the same results.

Semantics shared with the polars runtime and the R / T-SQL emitters:

- missing values: null and NaN; comparisons with a missing value are False
  (two-valued logic), arithmetic propagates missing values;
- ``/`` with zero divisor: missing value (policy "null"), IEEE inf/NaN
  ("inf") or an error ("error");
- ``%`` follows the sign of the divisor (Python semantics);
- ``round`` rounds half to even on ``x * 10**n`` (numpy semantics).
"""

import re  # noqa: F401  (used by helpers whose source is exported)
import warnings

import numpy as np
import pandas as pd


def db_is_series(x):
    return isinstance(x, pd.Series)


def db_scalar_missing(x):
    return x is None or (isinstance(x, float) and np.isnan(x)) or x is pd.NaT or x is pd.NA


def db_bool(x):
    """Two-valued boolean: missing -> False."""
    if isinstance(x, pd.Series):
        if x.dtype == bool:
            return x
        present = x.notna().to_numpy()
        values = np.zeros(len(x), dtype=bool)
        values[present] = x.to_numpy()[present].astype(bool)
        return pd.Series(values, index=x.index)
    return False if db_scalar_missing(x) else bool(x)


def db_not(x):
    x = db_bool(x)
    return ~x if isinstance(x, pd.Series) else (not x)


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
    """Comparison with two-valued logic (missing operand -> False)."""
    if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
        if db_scalar_missing(a) or db_scalar_missing(b):
            return False
        return {"==": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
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
    missing = pd.isna(a) | pd.isna(b) if isinstance(a, pd.Series) and isinstance(b, pd.Series) \
        else (pd.isna(a) if isinstance(a, pd.Series) else pd.isna(b))
    return db_bool(result).where(~missing, False)


def db_float(x):
    if isinstance(x, pd.Series):
        return pd.to_numeric(x, errors="raise").astype("float64")
    return np.nan if db_scalar_missing(x) else float(x)


def db_div(a, b, policy="null"):
    """True division; a zero divisor gives a missing value (policy 'null'), inf ('inf') or an error."""
    a = db_float(a)
    b = db_float(b)
    zero = b == 0
    if policy == "error" and bool(np.any(zero)):
        raise ZeroDivisionError("division by zero in expression (zero_division='error')")
    with np.errstate(divide="ignore", invalid="ignore"):
        if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
            if b == 0:
                return np.nan if policy != "inf" else (np.nan if a == 0 or np.isnan(a) else np.copysign(np.inf, a))
            return a / b
        result = a / b
    if policy == "null":
        if isinstance(zero, pd.Series):
            result = result.where(~zero)
        elif zero:
            result = result * np.nan
    return result


def db_floordiv(a, b, policy="null"):
    return np.floor(db_div(a, b, policy))


def db_mod(a, b, policy="null"):
    """Remainder with the sign of the divisor: a - b * floor(a / b)."""
    return db_float(a) - db_float(b) * db_floordiv(a, b, policy)


def db_pow(a, b):
    """Power; a negative base with a fractional exponent gives a missing value."""
    a = db_float(a)
    b = db_float(b)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.power(a, b)
    invalid = (a < 0) & (b != np.floor(b))
    if isinstance(result, pd.Series):
        return result.where(~invalid)
    if isinstance(result, np.ndarray):  # pragma: no cover - defensive
        return np.where(invalid, np.nan, result)
    return np.nan if invalid else float(result)


def db_power(a, b):
    return db_pow(a, b)


def db_abs(x):
    return np.abs(x)


def db_ceil(x):
    return np.ceil(db_float(x))


def db_floor(x):
    return np.floor(db_float(x))


def db_round(x, n=0):
    """Round half to even on x * 10**n (numpy semantics, identical in every engine)."""
    p = 10.0 ** n
    y = db_float(x) * p
    f = np.floor(y)
    d = y - f
    tie = np.where(np.mod(f, 2) == 0, f, f + 1)
    r = np.where(d > 0.5, f + 1, np.where(d < 0.5, f, tie)) / p
    if isinstance(y, pd.Series):
        return pd.Series(r, index=y.index).where(y.notna())
    return float(r)


def db_sqrt(x):
    x = db_float(x)
    with np.errstate(invalid="ignore"):
        result = np.sqrt(x)
    return result.where(x >= 0) if isinstance(x, pd.Series) else (np.nan if x < 0 else float(result))


def db_exp(x):
    return np.exp(db_float(x))


def db_log(x):
    x = db_float(x)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.log(x)
    return result.where(x > 0) if isinstance(x, pd.Series) else (np.nan if not x > 0 else float(result))


def db_log10(x):
    x = db_float(x)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.log10(x)
    return result.where(x > 0) if isinstance(x, pd.Series) else (np.nan if not x > 0 else float(result))


def db_frame(args):
    """Align Series and scalars into a DataFrame (one column per argument)."""
    index = next((a.index for a in args if isinstance(a, pd.Series)), None)
    if index is None:
        return pd.DataFrame({i: [a] for i, a in enumerate(args)})
    return pd.DataFrame({i: (a if isinstance(a, pd.Series) else pd.Series([a] * len(index), index=index))
                         for i, a in enumerate(args)})


def db_least(*args):
    frame = db_frame(args)
    result = frame.min(axis=1, skipna=True)
    return result if any(isinstance(a, pd.Series) for a in args) else result.iloc[0]


def db_greatest(*args):
    frame = db_frame(args)
    result = frame.max(axis=1, skipna=True)
    return result if any(isinstance(a, pd.Series) for a in args) else result.iloc[0]


def db_clip(x, lo=None, hi=None):
    x = db_float(x)
    if isinstance(x, pd.Series):
        return x.clip(lower=lo, upper=hi)
    if not db_scalar_missing(lo):
        x = max(x, lo)
    if not db_scalar_missing(hi):
        x = min(x, hi)
    return x


def db_coalesce(*args):
    frame = db_frame(args)
    result = frame.bfill(axis=1).iloc[:, 0]
    if any(isinstance(a, pd.Series) for a in args):
        return result.infer_objects()
    return result.iloc[0]


def db_if_else(cond, a, b):
    cond = db_bool(cond)
    if not isinstance(cond, pd.Series):
        return a if cond else b
    frame = db_frame([a, b])
    if len(frame) != len(cond):
        frame = db_frame([a, b, cond]).iloc[:, :2]
    frame.index = cond.index
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)  # pandas downcasting notice
        result = frame[0].where(cond, frame[1])
    return result.infer_objects()


def db_isin(x, values):
    if isinstance(x, pd.Series):
        return x.isin(list(values)) & x.notna()
    return (not db_scalar_missing(x)) and x in values


def db_between(x, lo, hi):
    return db_and(db_cmp(x, ">=", lo), db_cmp(x, "<=", hi))


def db_is_null(x):
    return x.isna() if isinstance(x, pd.Series) else db_scalar_missing(x)


def db_not_null(x):
    return x.notna() if isinstance(x, pd.Series) else not db_scalar_missing(x)


def db_str(x, name):
    if not isinstance(x, pd.Series):
        x = pd.Series([x], dtype="object")
    values = x.dropna()
    if len(values) and not values.map(lambda v: isinstance(v, str)).all():
        raise TypeError(f"{name}() requires a text column; convert it first with cast_types")
    return x


def db_lower(x):
    s = db_str(x, "lower").str.lower()
    return s if isinstance(x, pd.Series) else s.iloc[0]


def db_upper(x):
    s = db_str(x, "upper").str.upper()
    return s if isinstance(x, pd.Series) else s.iloc[0]


def db_strip(x):
    s = db_str(x, "strip").str.strip()
    return s if isinstance(x, pd.Series) else s.iloc[0]


def db_length(x):
    s = db_str(x, "length").str.len()
    return s if isinstance(x, pd.Series) else s.iloc[0]


def db_contains(x, text):
    return db_bool(db_str(x, "contains").str.contains(text, regex=False))


def db_startswith(x, text):
    return db_bool(db_str(x, "startswith").str.startswith(text))


def db_endswith(x, text):
    return db_bool(db_str(x, "endswith").str.endswith(text))


def db_matches(x, pattern):
    return db_bool(db_str(x, "matches").str.contains(pattern, regex=True))


def db_concat(*args):
    parts = [db_str(a, "concat") if isinstance(a, pd.Series) else a for a in args]
    frame = db_frame(parts)
    result = frame.iloc[:, 0].astype("object")
    for i in range(1, frame.shape[1]):
        result = result + frame.iloc[:, i].astype("object")
    result = result.where(frame.notna().all(axis=1))
    return result if any(isinstance(a, pd.Series) for a in args) else result.iloc[0]


def db_dt(x, name):
    if isinstance(x, pd.Series):
        if not pd.api.types.is_datetime64_any_dtype(x):
            raise TypeError(f"{name}() requires a date column; convert it first with cast_types")
        return x
    return pd.Series([pd.Timestamp(x)])


def db_year(x):
    return db_dt(x, "year").dt.year


def db_month(x):
    return db_dt(x, "month").dt.month


def db_day(x):
    return db_dt(x, "day").dt.day


def db_quarter(x):
    return db_dt(x, "quarter").dt.quarter


def db_add_days(x, n):
    return db_dt(x, "add_days") + pd.Timedelta(days=int(n))


def db_add_months(x, n):
    return db_dt(x, "add_months") + pd.DateOffset(months=int(n))


def db_month_end(x):
    return (db_dt(x, "month_end") + pd.offsets.MonthEnd(0)).dt.normalize()


def db_month_start(x):
    s = db_dt(x, "month_start")
    return (s.dt.normalize() - pd.to_timedelta(s.dt.day - 1, unit="D")).where(s.notna())


def db_days_between(start, end):
    days = db_dt(end, "days_between").dt.normalize() - db_dt(start, "days_between").dt.normalize()
    return days.dt.days


def db_format_date(x, fmt):
    s = db_dt(x, "format_date")
    return s.dt.strftime(fmt).where(s.notna())


def db_months_between(start, end):
    s = db_dt(start, "months_between")
    e = db_dt(end, "months_between")
    return (e.dt.year - s.dt.year) * 12 + (e.dt.month - s.dt.month)
