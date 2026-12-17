# databroom/core/backends/pandas/groups.py
"""pandas implementations of aggregation and window (group / time series) operations."""

import warnings
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

_POS = "__databroom_pos__"


def _agg_series(s: pd.Series, func: str, weight: Optional[pd.Series] = None, total: int = 0):
    """One aggregate over a whole column (no groups)."""
    if func == "count":
        return int(s.notna().sum())
    if func == "size":
        return int(len(s))
    if func == "nunique":
        return int(s.nunique(dropna=True))
    if func == "sum":
        return s.sum(min_count=0)
    if func in ("mean", "median", "min", "max", "std", "var"):
        values = s.dropna()
        if values.empty:
            return np.nan
        return getattr(values, func)()
    if func in ("first", "last"):
        values = s.dropna()
        if values.empty:
            return np.nan
        return values.iloc[0] if func == "first" else values.iloc[-1]
    if func == "n_null":
        return int(s.isna().sum())
    if func == "pct_null":
        return float(s.isna().mean() * 100) if len(s) else np.nan
    if func == "pct_rows":
        return float(len(s) / total * 100) if total else np.nan
    if func == "weighted_mean":
        ok = s.notna() & weight.notna()
        den = weight[ok].sum()
        return float((s[ok] * weight[ok]).sum() / den) if den != 0 else np.nan
    raise ValueError(f"Unknown aggregation {func}")  # pragma: no cover


def aggregate(df: pd.DataFrame, group_by: Optional[List[str]], aggs: List[Dict[str, Any]],
              sort_by: Optional[List[str]] = None, descending: bool = False) -> pd.DataFrame:
    total = len(df)
    if not group_by:
        row = {a["alias"]: _agg_series(df[a["column"]] if a.get("column") else pd.Series(range(total)), a["func"],
                                       df[a["weight"]] if a.get("weight") else None, total)
               for a in aggs}
        result = pd.DataFrame([row])
    else:
        work = df.copy()
        work[_POS] = np.arange(total)
        groups = work.groupby(group_by, dropna=False, sort=False)
        keys = groups[_POS].min().rename(_POS)
        parts = [keys]
        for a in aggs:
            col, func, alias = a.get("column"), a["func"], a["alias"]
            if func == "size":
                part = groups.size()
            elif func == "pct_rows":
                part = groups.size() / total * 100
            elif func == "weighted_mean":
                ok = work[col].notna() & work[a["weight"]].notna()
                tmp = pd.DataFrame({"xw": (work[col] * work[a["weight"]]).where(ok),
                                    "w": work[a["weight"]].where(ok)})
                for g in group_by:
                    tmp[g] = work[g]
                sums = tmp.groupby(group_by, dropna=False, sort=False)[["xw", "w"]].sum(min_count=1)
                part = sums["xw"] / sums["w"].where(sums["w"] != 0)
            elif func == "n_null":
                part = groups[col].apply(lambda s: int(s.isna().sum()))
            elif func == "pct_null":
                part = groups[col].apply(lambda s: float(s.isna().mean() * 100))
            elif func == "sum":
                part = groups[col].sum(min_count=0)
            elif func == "count":
                part = groups[col].count()
            elif func == "nunique":
                part = groups[col].nunique(dropna=True)
            else:
                part = groups[col].agg(func)
            parts.append(part.rename(alias))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            result = pd.concat(parts, axis=1).reset_index()
        result = result.sort_values(_POS, kind="mergesort").drop(columns=_POS)
        result = result[list(group_by) + [a["alias"] for a in aggs]]
    if sort_by:
        result = result.sort_values(sort_by, ascending=not descending, kind="mergesort", na_position="last")
    return result.reset_index(drop=True)


def _rank(s: pd.Series, method: str, descending: bool) -> pd.Series:
    return s.rank(method={"ordinal": "first"}.get(method, method), ascending=not descending, na_option="keep")


def _roll(s: pd.Series, func: str, size: int, min_periods: int, forward: bool) -> pd.Series:
    values = s[::-1] if forward else s
    out = getattr(values.rolling(size, min_periods=min_periods), func)()
    return out[::-1] if forward else out


def _apply(s: pd.Series, func: str, periods: int, size: Optional[int], min_periods: int, direction: str,
           rank_method: str, descending: bool, weight: Optional[pd.Series]) -> pd.Series:
    forward = direction == "forward"
    if func in ("sum", "mean", "median", "min", "max", "std", "var", "count", "size", "nunique",
                "weighted_mean"):
        if func == "weighted_mean":
            value = _agg_series(s, func, weight)
        else:
            value = _agg_series(s, func)
        return pd.Series([value] * len(s), index=s.index)
    if func == "shift":
        return s.shift(periods)
    if func == "diff":
        return s - s.shift(periods)
    if func == "pct_change":
        prev = s.shift(periods)
        return (s / prev.where(prev != 0)) - 1
    if func in ("cumsum", "cummax", "cummin"):
        values = s[::-1] if forward else s
        out = getattr(values, func)(skipna=True)
        return out[::-1] if forward else out
    if func == "cumcount":
        n = len(s)
        return pd.Series(np.arange(n)[::-1] if forward else np.arange(n), index=s.index)
    if func == "rank":
        return _rank(s, rank_method, descending)
    if func.startswith("rolling_"):
        return _roll(s, func.split("_", 1)[1], size, min_periods, forward)
    raise ValueError(f"Unknown window function {func}")  # pragma: no cover


def window(df: pd.DataFrame, column: str, func: str, alias: str, group_by: Optional[List[str]] = None,
           order_by: Optional[List[str]] = None, descending: bool = False, periods: int = 1,
           size: Optional[int] = None, min_periods: int = 1, direction: str = "backward",
           rank_method: str = "min", weight: Optional[str] = None) -> pd.DataFrame:
    work = df.copy()
    work[_POS] = np.arange(len(df))
    if order_by:
        work = work.sort_values(order_by, kind="mergesort", na_position="last")
    source = work[column].astype("float64") if func in ("cumsum", "cummax", "cummin", "pct_change") \
        and pd.api.types.is_bool_dtype(work[column]) else work[column]

    def run(s: pd.Series) -> pd.Series:
        w = work.loc[s.index, weight] if weight else None
        return _apply(s, func, periods, size, min_periods, direction, rank_method, descending, w)

    if group_by:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            values = source.groupby([work[g] for g in group_by], dropna=False, sort=False, group_keys=False) \
                .apply(run)
        if isinstance(values, pd.DataFrame):  # pragma: no cover - single group edge case
            values = values.stack()
        values = values.reindex(work.index)
    else:
        values = run(source)
    values.index = work[_POS].to_numpy()
    result = df.copy()
    result[alias] = values.sort_index().to_numpy()
    if func in ("cumcount", "size", "count", "nunique"):
        result[alias] = result[alias].astype("int64")
    return result
