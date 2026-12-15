# databroom/core/backends/pandas/table.py
"""pandas implementations of single-table operations."""

import warnings
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from databroom.core.backends._text import strip_accents
from databroom.core.backends.common import conversion_error, parse_bool_text

_TMP = "__databroom_pos__"


def _quiet():
    """Silence pandas' downcasting FutureWarnings (behaviour is explicit here)."""
    ctx = warnings.catch_warnings()
    ctx.__enter__()
    warnings.simplefilter("ignore", FutureWarning)
    return ctx


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def _mode_value(s: pd.Series):
    values = s.dropna()
    if values.empty:
        return np.nan
    counts = values.value_counts(sort=False)
    best = counts[counts == counts.max()].index
    try:
        return min(best)
    except TypeError:
        return sorted(best, key=str)[0]


def handle_missing(df: pd.DataFrame, columns: List[str], strategy: str, value: Any = None,
                   group_by: Optional[List[str]] = None, order_by: Optional[List[str]] = None,
                   add_indicator: bool = False, indicator_suffix: str = "_missing") -> pd.DataFrame:
    result = df.copy()
    if strategy in ("drop_any", "drop_all"):
        missing = result[columns].isna()
        mask = missing.any(axis=1) if strategy == "drop_any" else missing.all(axis=1)
        return result[~mask].reset_index(drop=True)

    if add_indicator:
        for col in columns:
            result[f"{col}{indicator_suffix}"] = df[col].isna()

    ctx = _quiet()
    try:
        if strategy == "value":
            for col in columns:
                result[col] = df[col].where(df[col].notna(), value).infer_objects()
        elif strategy in ("mean", "median", "mode"):
            for col in columns:
                if group_by:
                    grouped = df.groupby(group_by, dropna=False, sort=False)[col]
                    if strategy == "mode":
                        fill = grouped.transform(_mode_value)
                    else:
                        fill = grouped.transform(strategy)
                else:
                    stat = _mode_value(df[col]) if strategy == "mode" else getattr(df[col], strategy)()
                    fill = pd.Series([stat] * len(df), index=df.index)
                result[col] = df[col].where(df[col].notna(), fill).infer_objects()
        elif strategy in ("ffill", "bfill"):
            work = df.sort_values(order_by, kind="mergesort") if order_by else df
            if group_by:
                filled = getattr(work.groupby(group_by, dropna=False, sort=False)[columns], strategy)()
            else:
                filled = getattr(work[columns], strategy)()
            filled = filled.reindex(df.index)
            for col in columns:
                result[col] = filled[col].infer_objects()
        else:  # pragma: no cover - validated before
            raise ValueError(f"Unknown strategy {strategy}")
    finally:
        ctx.__exit__(None, None, None)
    return result


# ---------------------------------------------------------------------------
# Duplicates
# ---------------------------------------------------------------------------

def drop_duplicates(df: pd.DataFrame, subset: Optional[List[str]] = None, keep: str = "first",
                    order_by: Optional[List[str]] = None) -> pd.DataFrame:
    subset = list(subset) if subset else list(df.columns)
    work = df.copy()
    work[_TMP] = np.arange(len(df))
    if order_by:
        work = work.sort_values(order_by, kind="mergesort")
    kept = work.drop_duplicates(subset=subset, keep=False if keep == "none" else keep)
    return kept.sort_values(_TMP).drop(columns=_TMP).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

def _text_series(s: pd.Series, steps: List[Dict[str, Any]]) -> pd.Series:
    for step in steps:
        op = step["op"]
        if op == "strip":
            s = s.str.strip()
        elif op == "lstrip":
            s = s.str.lstrip()
        elif op == "rstrip":
            s = s.str.rstrip()
        elif op == "lower":
            s = s.str.lower()
        elif op == "upper":
            s = s.str.upper()
        elif op == "remove_accents":
            s = s.map(strip_accents, na_action="ignore")
        elif op == "collapse_spaces":
            s = s.str.replace(r"\s+", " ", regex=True)
        elif op == "replace":
            s = s.str.replace(step["pattern"], step["repl"], regex=step["regex"])
        elif op == "zfill":
            s = s.str.zfill(step["width"])
    return s


def transform_text(df: pd.DataFrame, columns: List[str], steps: List[Dict[str, Any]]) -> pd.DataFrame:
    result = df.copy()
    for col in columns:
        result[col] = _text_series(df[col], steps)
    return result


# ---------------------------------------------------------------------------
# Replace / recode
# ---------------------------------------------------------------------------

def replace_values(df: pd.DataFrame, pairs: Dict[str, List[Tuple[Any, Any]]], match: str = "exact",
                   unmapped: str = "keep", default: Any = None) -> pd.DataFrame:
    result = df.copy()
    ctx = _quiet()
    try:
        for col, col_pairs in pairs.items():
            s = df[col]
            if match == "exact":
                mapping = dict(col_pairs)
                keys = list(mapping)
                mapped = s.map(lambda v: mapping.get(v, v) if pd.notna(v) else v)
                hit = s.isin(keys) & s.notna()
                if unmapped == "keep":
                    out = mapped.where(hit, s)
                elif unmapped == "null":
                    out = mapped.where(hit, None)
                else:
                    out = mapped.where(hit, default).where(s.notna(), None)
                result[col] = out.infer_objects()
            else:
                out = s
                for old, new in col_pairs:
                    out = out.str.replace(str(old), str(new), regex=(match == "regex"))
                result[col] = out
    finally:
        ctx.__exit__(None, None, None)
    return result


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

def _temporal_to_text(s: pd.Series) -> pd.Series:
    present = s.dropna()
    only_dates = bool((present == present.dt.normalize()).all()) if len(present) else True
    fmt = "%Y-%m-%d" if only_dates else "%Y-%m-%d %H:%M:%S"
    return s.dt.strftime(fmt).where(s.notna(), None).astype("object")


def _cast(s: pd.Series, target: str, fmt: Optional[str]) -> pd.Series:
    kind = str(s.dtype)
    is_text = s.dtype == object or kind.startswith("string")
    if target in ("int", "float"):
        if s.dtype == bool or kind == "boolean":
            num = s.astype("float64")
        elif pd.api.types.is_numeric_dtype(s):
            num = s.astype("float64")
        elif is_text:
            num = pd.to_numeric(s.astype("object").map(lambda v: v.strip() if isinstance(v, str) else v),
                                errors="coerce").astype("float64")
        else:
            num = pd.Series(np.nan, index=s.index)
        if target == "int":
            num = num.where(num == np.floor(num))
            return num.astype("Int64")
        return num
    if target == "str":
        if pd.api.types.is_datetime64_any_dtype(s):
            return _temporal_to_text(s)
        if s.dtype == bool or kind == "boolean":
            return s.map(lambda v: ("True" if v else "False") if pd.notna(v) else None).astype("object")
        if pd.api.types.is_integer_dtype(s):
            return s.map(lambda v: str(int(v)) if pd.notna(v) else None).astype("object")
        return s.map(lambda v: str(v) if pd.notna(v) else None).astype("object")
    if target == "bool":
        if s.dtype == bool or kind == "boolean":
            return s.astype("boolean")
        if pd.api.types.is_numeric_dtype(s):
            return s.map(lambda v: (True if v == 1 else False if v == 0 else None) if pd.notna(v) else None
                         ).astype("boolean")
        return s.map(lambda v: parse_bool_text(v) if isinstance(v, str) else None).astype("boolean")
    if target in ("date", "datetime"):
        if pd.api.types.is_datetime64_any_dtype(s):
            out = s
        elif is_text:
            stripped = s.astype("object").map(lambda v: v.strip() if isinstance(v, str) else v)
            out = pd.to_datetime(stripped, format=fmt or "ISO8601", errors="coerce")
        else:
            out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
        return out.dt.normalize() if target == "date" else out
    if target == "category":
        return s.astype("category")
    raise ValueError(f"Unknown target type {target}")  # pragma: no cover


def cast_types(df: pd.DataFrame, types: Dict[str, str], errors: str = "raise",
               formats: Optional[Dict[str, str]] = None) -> pd.DataFrame:
    result = df.copy()
    formats = formats or {}
    for col, target in types.items():
        s = df[col]
        out = _cast(s, target, formats.get(col))
        failed = s.notna() & out.isna()
        if errors == "raise" and bool(failed.any()):
            raise conversion_error(col, target, s[failed].tolist(), int(failed.sum()))
        result[col] = out
    return result


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------

def rename_columns(df: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
    return df.rename(columns=mapping)


def sort_rows(df: pd.DataFrame, by: List[str], descending: List[bool], nulls_last: bool = True) -> pd.DataFrame:
    return df.sort_values(by, ascending=[not d for d in descending],
                          na_position="last" if nulls_last else "first",
                          kind="mergesort").reset_index(drop=True)


def add_row_index(df: pd.DataFrame, name: str = "row_id", offset: int = 0) -> pd.DataFrame:
    result = df.copy().reset_index(drop=True)
    result.insert(0, name, np.arange(offset, offset + len(df), dtype="int64"))
    return result


# ---------------------------------------------------------------------------
# Indicators
# ---------------------------------------------------------------------------

def categories(s: pd.Series) -> List[Any]:
    values = [v.item() if hasattr(v, "item") else v for v in s.dropna().unique().tolist()]
    try:
        return sorted(values)
    except TypeError:
        return sorted(values, key=str)


def one_hot(df: pd.DataFrame, columns: List[str], cats: Dict[str, List[Any]], names: Dict[str, List[str]],
            dtype: str = "int") -> pd.DataFrame:
    result = df.drop(columns=columns)
    for col in columns:
        s = df[col]
        for value, name in zip(cats[col], names[col]):
            flag = s.eq(value) & s.notna()
            result[name] = flag.astype("int64") if dtype == "int" else flag.astype(bool)
    return result
