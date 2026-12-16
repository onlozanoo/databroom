# databroom/core/backends/polars/groups.py
"""polars implementations of aggregation and window operations (same semantics as pandas/groups)."""

from typing import Any, Dict, List, Optional

import polars as pl

_POS = "__databroom_pos__"


def _c(df: pl.DataFrame, name: str) -> pl.Expr:
    expr = pl.col(name)
    return expr.fill_nan(None) if df.schema[name].is_float() else expr


def _agg_expr(df: pl.DataFrame, a: Dict[str, Any], total: int) -> pl.Expr:
    func, alias = a["func"], a["alias"]
    if func == "size":
        return pl.len().cast(pl.Int64).alias(alias)
    if func == "pct_rows":
        return (pl.len().cast(pl.Float64) / total * 100 if total else pl.lit(None, dtype=pl.Float64)).alias(alias)
    x = _c(df, a["column"])
    if func == "count":
        return x.count().cast(pl.Int64).alias(alias)
    if func == "nunique":
        return x.drop_nulls().n_unique().cast(pl.Int64).alias(alias)
    if func == "sum":
        return x.sum().alias(alias)
    if func in ("mean", "median", "min", "max"):
        return getattr(x, func)().alias(alias)
    if func in ("std", "var"):
        return getattr(x, func)(ddof=1).alias(alias)
    if func == "first":
        return x.drop_nulls().first().alias(alias)
    if func == "last":
        return x.drop_nulls().last().alias(alias)
    if func == "n_null":
        return x.null_count().cast(pl.Int64).alias(alias)
    if func == "pct_null":
        return (x.null_count().cast(pl.Float64) / pl.len() * 100).alias(alias)
    if func == "weighted_mean":
        w = _c(df, a["weight"])
        ok = x.is_not_null() & w.is_not_null()
        num = (x * w).filter(ok).sum()
        den = w.filter(ok).sum()
        return pl.when(den == 0).then(None).otherwise(num / den).cast(pl.Float64).alias(alias)
    raise ValueError(f"Unknown aggregation {func}")  # pragma: no cover


def aggregate(df: pl.DataFrame, group_by: Optional[List[str]], aggs: List[Dict[str, Any]],
              sort_by: Optional[List[str]] = None, descending: bool = False) -> pl.DataFrame:
    total = df.height
    exprs = [_agg_expr(df, a, total) for a in aggs]
    if not group_by:
        result = df.select(exprs)
    else:
        result = df.group_by(group_by, maintain_order=True).agg(exprs)
    if sort_by:
        result = result.sort(sort_by, descending=descending, nulls_last=True, maintain_order=True)
    return result


def _window_expr(df: pl.DataFrame, column: str, func: str, periods: int, size: Optional[int], min_periods: int,
                 direction: str, rank_method: str, descending: bool, weight: Optional[str]) -> pl.Expr:
    x = _c(df, column)
    if df.schema[column] == pl.Boolean and func in ("cumsum", "cummax", "cummin", "pct_change"):
        x = x.cast(pl.Float64)
    forward = direction == "forward"
    if func in ("sum", "mean", "median", "min", "max", "std", "var", "count", "size", "nunique",
                "weighted_mean"):
        return _agg_expr(df, {"func": func, "alias": "__w__", "column": column, "weight": weight}, df.height)
    if func == "shift":
        return x.shift(periods)
    if func == "diff":
        return x - x.shift(periods)
    if func == "pct_change":
        prev = x.shift(periods)
        return pl.when(prev == 0).then(None).otherwise(x / prev - 1)
    if func == "cumsum":
        return x.cum_sum(reverse=forward)
    if func == "cummax":
        return x.cum_max(reverse=forward)
    if func == "cummin":
        return x.cum_min(reverse=forward)
    if func == "cumcount":
        n = pl.int_range(pl.len(), dtype=pl.Int64)
        return (pl.len().cast(pl.Int64) - 1 - n) if forward else n
    if func == "rank":
        method = {"first": "ordinal"}.get(rank_method, rank_method)
        return x.rank(method=method, descending=descending).cast(pl.Float64)
    if func.startswith("rolling_"):
        op = func.split("_", 1)[1]
        source = x.reverse() if forward else x
        out = getattr(source, f"rolling_{op}")(window_size=size, min_samples=min_periods)
        return out.reverse() if forward else out
    raise ValueError(f"Unknown window function {func}")  # pragma: no cover


def window(df: pl.DataFrame, column: str, func: str, alias: str, group_by: Optional[List[str]] = None,
           order_by: Optional[List[str]] = None, descending: bool = False, periods: int = 1,
           size: Optional[int] = None, min_periods: int = 1, direction: str = "backward",
           rank_method: str = "min", weight: Optional[str] = None) -> pl.DataFrame:
    work = df.with_row_index(_POS)
    if order_by:
        work = work.sort([_c(df, c) for c in order_by], nulls_last=True, maintain_order=True)
    expr = _window_expr(df, column, func, periods, size, min_periods, direction, rank_method, descending, weight)
    if group_by:
        expr = expr.over(group_by)
    work = work.with_columns(expr.alias(alias)).sort(_POS)
    return work.drop(_POS)
