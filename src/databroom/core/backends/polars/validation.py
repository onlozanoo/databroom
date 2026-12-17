# databroom/core/backends/polars/validation.py
"""polars implementations of validation helpers (same semantics as backends/pandas/validation)."""

from typing import Any, Dict, List, Optional

import polars as pl

from databroom.core.backends.polars.multi import align_keys

SUMMARY_COLUMNS = ["check", "type", "columns", "n_rows", "n_failed", "pct_failed", "passed",
                   "sum_abs_diff", "max_abs_diff"]


def _c(df: pl.DataFrame, name: str) -> pl.Expr:
    expr = pl.col(name)
    return expr.fill_nan(None) if df.schema[name].is_float() else expr


def _present(df: pl.DataFrame, columns: List[str]) -> pl.Expr:
    return pl.all_horizontal([_c(df, c).is_not_null() for c in columns])


def unique_flag(df: pl.DataFrame, columns: List[str]) -> pl.Series:
    flags = df.select((~(pl.struct([_c(df, c) for c in columns]).is_duplicated() & _present(df, columns)))
                      .alias("flag"))
    return flags.to_series()


def referential_flag(df: pl.DataFrame, columns: List[str], other: pl.DataFrame,
                     other_columns: List[str]) -> pl.Series:
    ref = other.select([_c(other, o).alias(c) for o, c in zip(other_columns, columns)]) \
        .filter(pl.all_horizontal([pl.col(c).is_not_null() for c in columns])) \
        .unique().with_columns(pl.lit(True).alias("__hit__"))
    keys = df.select([_c(df, c).alias(c) for c in columns]).with_row_index("__pos__")
    keys, ref = align_keys(keys, ref, columns)
    joined = keys.join(ref, on=columns, how="left", maintain_order="left").sort("__pos__")
    present = df.select(_present(df, columns).alias("p")).to_series()
    hit = joined["__hit__"].fill_null(False)
    return pl.Series("flag", [(not p) or h for p, h in zip(present.to_list(), hit.to_list())], dtype=pl.Boolean)


def monotonic_flag(df: pl.DataFrame, column: str, group_by: Optional[List[str]], order_by: Optional[List[str]],
                   strict: bool, decreasing: bool) -> pl.Series:
    work = df.with_row_index("__pos__")
    if order_by:
        work = work.sort([_c(df, o) for o in order_by], nulls_last=True, maintain_order=True)
    cur = _c(df, column)
    prev = cur.shift(1)
    if group_by:
        prev = prev.over(group_by)
    if decreasing:
        ok = (cur < prev) if strict else (cur <= prev)
    else:
        ok = (cur > prev) if strict else (cur >= prev)
    ok = ok.fill_null(False) | cur.is_null() | prev.is_null()
    return work.with_columns(ok.alias("flag")).sort("__pos__")["flag"]


def summary(frame: pl.DataFrame, group_by: Optional[List[str]], checks: List[Dict[str, Any]]) -> pl.DataFrame:
    group_by = list(group_by or [])
    parts = []
    for check in checks:
        fail = (~pl.col(check["flag"])).cast(pl.Int64)
        mag = check.get("magnitude")
        aggs = [pl.len().cast(pl.Int64).alias("n_rows"), fail.sum().cast(pl.Int64).alias("n_failed")]
        if mag:
            values = _c(frame, mag).abs()
            aggs += [values.sum().cast(pl.Float64).alias("sum_abs_diff"),
                     values.max().cast(pl.Float64).alias("max_abs_diff")]
        else:
            aggs += [pl.lit(None, dtype=pl.Float64).alias("sum_abs_diff"),
                     pl.lit(None, dtype=pl.Float64).alias("max_abs_diff")]
        if group_by:
            part = frame.group_by(group_by, maintain_order=True).agg(aggs)
        else:
            part = frame.select(aggs)
        pct = pl.when(pl.col("n_rows") > 0).then(pl.col("n_failed").cast(pl.Float64) / pl.col("n_rows") * 100) \
            .otherwise(None)
        part = part.with_columns(
            pl.lit(check["name"]).alias("check"), pl.lit(check["type"]).alias("type"),
            pl.lit(check["columns"]).alias("columns"), pct.alias("pct_failed"),
        ).with_columns(
            ((pl.col("n_failed") == 0) | ((pl.col("n_rows") > 0) & (pl.col("pct_failed") <= check["max_failed_pct"])))
            .fill_null(False).alias("passed"))
        parts.append(part.select(group_by + SUMMARY_COLUMNS))
    return pl.concat(parts, how="vertical_relaxed")


def reconcile(left: pl.DataFrame, right: pl.DataFrame, keys: List[str], right_keys: List[str],
              compare: List[str], tolerance: float, relative: bool) -> pl.DataFrame:
    lk = left.select([_c(left, k).alias(k) for k in keys]).with_row_index("__l").with_columns(
        pl.col("__l").cast(pl.Int64)).filter(pl.all_horizontal([pl.col(k).is_not_null() for k in keys]))
    rk = right.select([_c(right, r).alias(k) for r, k in zip(right_keys, keys)]).with_row_index("__r") \
        .with_columns(pl.col("__r").cast(pl.Int64)).filter(pl.all_horizontal([pl.col(k).is_not_null() for k in keys]))
    lk, rk = align_keys(lk, rk, keys)
    pairs = lk.join(rk, on=keys, how="inner").select("__l", "__r")
    all_l = pl.DataFrame({"__l": list(range(left.height))}, schema={"__l": pl.Int64})
    all_r = pl.DataFrame({"__r": list(range(right.height))}, schema={"__r": pl.Int64})
    left_only = all_l.join(pairs.select("__l"), on="__l", how="anti").with_columns(pl.lit(-1, dtype=pl.Int64).alias("__r"))
    right_only = all_r.join(pairs.select("__r"), on="__r", how="anti").select(pl.lit(-1, dtype=pl.Int64).alias("__l"), "__r")
    rows = pl.concat([pairs, left_only, right_only], how="vertical").sort(
        [(pl.col("__l") < 0).cast(pl.Int8), pl.col("__l"), pl.col("__r")], maintain_order=True)
    lsel = left.select([pl.col(k).alias(f"__lk_{i}") for i, k in enumerate(keys)] +
                       [pl.col(c).alias(f"{c}_left") for c in compare]).with_row_index("__l") \
        .with_columns(pl.col("__l").cast(pl.Int64))
    rsel = right.select([pl.col(k).alias(f"__rk_{i}") for i, k in enumerate(right_keys)] +
                        [pl.col(c).alias(f"{c}_right") for c in compare]).with_row_index("__r") \
        .with_columns(pl.col("__r").cast(pl.Int64))
    out = rows.join(lsel, on="__l", how="left", maintain_order="left").join(rsel, on="__r", how="left",
                                                                           maintain_order="left")
    status = pl.when(pl.col("__l") < 0).then(pl.lit("right_only")).when(pl.col("__r") < 0) \
        .then(pl.lit("left_only")).otherwise(pl.lit("both"))
    exprs = [pl.coalesce(pl.col(f"__lk_{i}"), pl.col(f"__rk_{i}")).alias(k) for i, k in enumerate(keys)]
    exprs.append(status.alias("_status"))
    out = out.with_columns(exprs)
    final = list(keys) + ["_status"]
    match_all = pl.col("_status") == "both"
    for c in compare:
        a = pl.col(f"{c}_left")
        b = pl.col(f"{c}_right")
        ta, tb = left.schema[c], right.schema[c]
        if ta.is_float():
            a = a.fill_nan(None)
        if tb.is_float():
            b = b.fill_nan(None)
        both_missing = a.is_null() & b.is_null()
        final += [f"{c}_left", f"{c}_right"]
        if ta.is_numeric() and tb.is_numeric():
            diff = a.cast(pl.Float64) - b.cast(pl.Float64)
            out = out.with_columns(diff.alias(f"{c}_diff"))
            limit = pl.lit(tolerance) * b.cast(pl.Float64).abs() if relative else pl.lit(tolerance)
            match = (pl.col(f"{c}_diff").abs() <= limit).fill_null(False)
            final.append(f"{c}_diff")
        else:
            match = (a == b).fill_null(False)
        match = (match | both_missing) & (pl.col("_status") == "both")
        out = out.with_columns(match.alias(f"{c}_match"))
        final.append(f"{c}_match")
        match_all = match_all & pl.col(f"{c}_match")
    out = out.with_columns(match_all.alias("_match"))
    return out.select(final + ["_match"])
