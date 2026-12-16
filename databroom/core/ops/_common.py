# databroom/core/ops/_common.py
"""Validation helpers shared by the catalog operations (identical errors for both engines)."""

import datetime as _dt
import re
from importlib import import_module
from typing import Any, Dict, Iterable, List, Optional

from databroom.core import engine as _engine
from databroom.core.backends.common import DTYPE_CATEGORIES, dtype_category
from databroom.core.registry import OperationError


def backend(df, family: str):
    """Backend module of ``family`` for the engine of ``df``."""
    name = "polars" if _engine.is_polars(df) else "pandas"
    return import_module(f"databroom.core.backends.{name}.{family}")


def require_columns(df, columns: Iterable[str], what: str) -> List[str]:
    cols = list(columns)
    missing = [c for c in cols if c not in _engine.columns(df)]
    if missing:
        raise OperationError(f"Columns not found for {what}: {missing}")
    return cols


def column_dtype(df, column: str):
    if _engine.is_polars(df):
        return df.schema[column]
    return df[column].dtype


def column_category(df, column: str) -> str:
    """Portable category of a column (text columns of pandas are checked to hold only strings)."""
    category = dtype_category(column_dtype(df, column))
    if category == "text" and _engine.is_pandas(df):
        values = df[column].dropna()
        if len(values) and not values.map(lambda v: isinstance(v, str)).all():
            return "mixed"
    return category


def require_text(df, columns: Iterable[str], what: str) -> None:
    bad = [c for c in columns if column_category(df, c) not in ("text", "category")]
    if bad:
        raise OperationError(
            f"{what} requires text columns; {bad} are not text. Convert them first with cast_types."
        )


def require_numeric(df, columns: Iterable[str], what: str) -> None:
    bad = [c for c in columns if column_category(df, c) not in ("integer", "float")]
    if bad:
        raise OperationError(f"{what} requires numeric columns; {bad} are not numeric")


def value_category(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "numeric"
    if isinstance(value, str):
        return "text"
    if isinstance(value, (_dt.date, _dt.datetime)):
        return "datetime"
    return "other"


def compatible(column_cat: str, value: Any) -> bool:
    cat = value_category(value)
    if cat is None:
        return True
    if column_cat in ("integer", "float"):
        return cat == "numeric"
    if column_cat in ("text", "category"):
        return cat == "text"
    return column_cat == cat


def to_datetime_value(value: Any, what: str):
    """ISO date string -> datetime (for date/datetime columns)."""
    from databroom.core.expr.parser import parse_date_literal

    if isinstance(value, (_dt.date, _dt.datetime)):
        result = value
    elif isinstance(value, str):
        try:
            result = parse_date_literal(value)
        except ValueError as exc:
            raise OperationError(f"{what}: {exc}") from None
    else:
        raise OperationError(f"{what}: expected an ISO date string, got {value!r}")
    if not isinstance(result, _dt.datetime):
        result = _dt.datetime(result.year, result.month, result.day)
    return result


def check_new_names(existing: Iterable[str], new: Iterable[str], what: str) -> None:
    existing = set(existing)
    new = list(new)
    dup = sorted({n for n in new if new.count(n) > 1})
    if dup:
        raise OperationError(f"{what} would create duplicated column names: {dup}")
    clash = [n for n in new if n in existing]
    if clash:
        raise OperationError(f"{what} would overwrite existing columns: {clash}")


def check_regex(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"invalid regular expression {pattern!r}: {exc}") from None
    return pattern


def check_categories(values):
    bad = [v for v in values if v not in DTYPE_CATEGORIES]
    if bad:
        raise ValueError(f"unknown type categories {bad}; use {list(DTYPE_CATEGORIES)}")
    return list(values)


def mapping_of_strings(value: Dict[str, Any], what: str) -> Dict[str, str]:
    for key, val in value.items():
        if not isinstance(val, str) or not val:
            raise ValueError(f"{what}: value for '{key}' must be a non-empty string")
    return value
