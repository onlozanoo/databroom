# databroom/core/backends/polars/multi.py
"""polars implementations of multi-table operations (same semantics as backends/pandas/multi)."""

from typing import Dict, List, Optional

import polars as pl

_L, _R = "__databroom_l__", "__databroom_r__"


def _not_null(df: pl.DataFrame, keys: List[str]) -> pl.Expr:
    exprs = []
    for k in keys:
        e = pl.col(k).is_not_null()
        if df.schema[k].is_float():
            e = e & pl.col(k).is_not_nan()
        exprs.append(e)
    return pl.all_horizontal(exprs)


def align_keys(lk: pl.DataFrame, rk: pl.DataFrame, keys: List[str]):
    """Cast numeric keys of different dtypes (e.g. Int64 vs Float64) to Float64, as pandas does."""
    casts = [k for k in keys if lk.schema[k] != rk.schema[k]
             and lk.schema[k].is_numeric() and rk.schema[k].is_numeric()]
    if casts:
        lk = lk.with_columns([pl.col(k).cast(pl.Float64) for k in casts])
        rk = rk.with_columns([pl.col(k).cast(pl.Float64) for k in casts])
    return lk, rk


def _pairs(left: pl.DataFrame, right: pl.DataFrame, left_on: List[str], right_on: List[str]) -> pl.DataFrame:
    lk = left.select(left_on).with_row_index(_L).filter(_not_null(left, left_on))
    rk = right.select(right_on).with_row_index(_R).filter(_not_null(right, right_on))
    rk = rk.rename(dict(zip(right_on, left_on)))
    lk, rk = align_keys(lk, rk, left_on)
    return lk.join(rk, on=left_on, how="inner").select(
        pl.col(_L).cast(pl.Int64), pl.col(_R).cast(pl.Int64))


def estimate_rows(left: pl.DataFrame, right: pl.DataFrame, left_on: List[str], right_on: List[str],
                  how: str) -> int:
    if how == "cross":
        return left.height * right.height
    if how in ("semi", "anti"):
        return left.height
    lk = left.select(left_on).filter(_not_null(left, left_on))
    rk = right.select(right_on).filter(_not_null(right, right_on)).rename(dict(zip(right_on, left_on)))
    lk, rk = align_keys(lk, rk, left_on)
    lc = lk.group_by(left_on).len("nl")
    rc = rk.group_by(left_on).len("nr")
    both = lc.join(rc, on=left_on, how="inner")
    matched = int((both["nl"].cast(pl.Int64) * both["nr"].cast(pl.Int64)).sum() or 0)
    left_only = left.height - int(both["nl"].sum() or 0)
    right_only = right.height - int(both["nr"].sum() or 0)
    return matched + (left_only if how in ("left", "outer") else 0) + (right_only if how in ("right", "outer") else 0)


def duplicated_keys(df: pl.DataFrame, keys: List[str]) -> int:
    present = df.select(keys).filter(_not_null(df, keys))
    return int(present.is_duplicated().sum())


def join(left: pl.DataFrame, right: pl.DataFrame, left_on: List[str], right_on: List[str], how: str,
         right_columns: Dict[str, str], coalesce_keys: bool, indicator: Optional[str]) -> pl.DataFrame:
    if how == "cross":
        pairs = pl.DataFrame({_L: list(range(left.height))}, schema={_L: pl.Int64}).join(
            pl.DataFrame({_R: list(range(right.height))}, schema={_R: pl.Int64}), how="cross")
    else:
        pairs = _pairs(left, right, left_on, right_on)
    if how in ("semi", "anti"):
        hit = pairs.select(_L).unique()
        positions = left.with_row_index(_L).with_columns(pl.col(_L).cast(pl.Int64))
        kept = positions.join(hit, on=_L, how=how)
        return kept.sort(_L).drop(_L)

    parts = [pairs]
    if how in ("left", "outer"):
        all_left = pl.DataFrame({_L: list(range(left.height))}, schema={_L: pl.Int64})
        missing = all_left.join(pairs.select(_L).unique(), on=_L, how="anti")
        parts.append(missing.with_columns(pl.lit(-1, dtype=pl.Int64).alias(_R)))
    if how in ("right", "outer"):
        all_right = pl.DataFrame({_R: list(range(right.height))}, schema={_R: pl.Int64})
        missing = all_right.join(pairs.select(_R).unique(), on=_R, how="anti")
        parts.append(missing.select(pl.lit(-1, dtype=pl.Int64).alias(_L), pl.col(_R)))
    rows = pl.concat(parts, how="vertical")
    if how == "right":
        rows = rows.sort([_R, _L], maintain_order=True)
    else:
        rows = rows.sort([(pl.col(_L) < 0).cast(pl.Int8), pl.col(_L), pl.col(_R)], maintain_order=True)

    lpos = left.with_row_index(_L).with_columns(pl.col(_L).cast(pl.Int64))
    rsel = right.select(list(right_columns)).rename(right_columns) if right_columns else right.select([])
    extra_keys = []
    if coalesce_keys:
        extra_keys = [f"__databroom_key_{i}__" for i in range(len(right_on))]
        rsel = rsel.with_columns([right.get_column(k).alias(t) for k, t in zip(right_on, extra_keys)])
    rpos = rsel.with_row_index(_R).with_columns(pl.col(_R).cast(pl.Int64))
    result = rows.join(lpos, on=_L, how="left", maintain_order="left") \
        .join(rpos, on=_R, how="left", maintain_order="left")
    if coalesce_keys:
        result = result.with_columns([
            pl.when(pl.col(_L) >= 0).then(pl.col(lk)).otherwise(pl.col(t)).alias(lk)
            for lk, t in zip(left_on, extra_keys)
        ])
    if indicator:
        result = result.with_columns(
            pl.when(pl.col(_L) < 0).then(pl.lit("right_only"))
            .when(pl.col(_R) < 0).then(pl.lit("left_only")).otherwise(pl.lit("both")).alias(indicator))
    columns = list(left.columns) + list(right_columns.values()) + ([indicator] if indicator else [])
    return result.select(columns)


def concat(frames: List[pl.DataFrame], labels: List[str], how: str, columns: List[str],
           source_column: Optional[str], casts: Dict[str, str]) -> pl.DataFrame:
    if how == "horizontal":
        return pl.concat(frames, how="horizontal")
    parts = []
    for frame, label in zip(frames, labels):
        exprs = []
        for col in columns:
            if col in frame.columns:
                e = pl.col(col)
                if casts.get(col) == "float":
                    e = e.cast(pl.Float64)
                exprs.append(e.alias(col))
            else:
                exprs.append(pl.lit(None).alias(col))
        part = frame.select(exprs)
        if source_column:
            part = part.with_columns(pl.lit(label).alias(source_column))
        parts.append(part)
    return pl.concat(parts, how="vertical_relaxed")
