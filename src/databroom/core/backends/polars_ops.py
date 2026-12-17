# databroom/core/backends/polars_ops.py
"""
polars mirrors of the primitive cleaning operations.

Each function has the same name, signature and semantics as its counterpart in
pandas_ops. Missing values follow pandas semantics: null *and* float NaN count
as missing.
"""

from typing import List

import polars as pl

from databroom.core.backends._text import (
    coerce_columns_list,
    dedupe_names,
    transform_column_names,
)
from databroom.core.debug_logger import debug_log


def _not_missing(name: str, dtype) -> pl.Expr:
    expr = pl.col(name).is_not_null()
    if dtype.is_float():
        expr = expr & pl.col(name).is_not_nan()
    return expr


def remove_empty_cols(df: pl.DataFrame, threshold: float = 0.9) -> pl.DataFrame:
    """Remove columns with fewer than threshold * n_rows non-null values."""
    thresh = int(threshold * df.height)
    if df.width == 0:
        return df.clone()
    counts = df.select([_not_missing(n, t).sum().alias(n) for n, t in df.schema.items()]).row(0)
    keep = [name for name, count in zip(df.columns, counts) if count >= thresh]
    return df.select(keep)


def remove_empty_rows(df: pl.DataFrame, threshold: float = 0.9) -> pl.DataFrame:
    """Remove rows with fewer than threshold * n_cols non-null values."""
    thresh_count = int(threshold * df.width)
    if df.width == 0:
        return df.clone()
    non_missing = pl.sum_horizontal([_not_missing(n, t).cast(pl.Int64) for n, t in df.schema.items()])
    return df.filter(non_missing >= thresh_count)


def _check_unique(names: List[str], operation: str) -> None:
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ValueError(
            f"{operation} would produce duplicate column names {duplicates}, which polars does not allow. "
            "Rename or drop the conflicting columns first."
        )


def clean_columns(df: pl.DataFrame,
                  remove_empty: bool = True,
                  empty_threshold: float = 0.9,
                  snake_case: bool = True,
                  remove_accents: bool = True) -> pl.DataFrame:
    """Remove empty columns, strip accents and snake_case column names."""
    result_df = df.clone()
    if remove_empty:
        result_df = remove_empty_cols(result_df, threshold=empty_threshold)
    new_names = transform_column_names(result_df.columns, remove_accents, snake_case)
    _check_unique(new_names, "clean_columns")
    return result_df.rename(dict(zip(result_df.columns, new_names)))


def clean_rows(df: pl.DataFrame,
               remove_empty: bool = True,
               clean_text: bool = True,
               remove_accents: bool = True,
               snakecase: bool = True) -> pl.DataFrame:
    """Remove empty rows and clean text values."""
    result_df = df.clone()
    if remove_empty:
        result_df = remove_empty_rows(result_df)
    if clean_text and (remove_accents or snakecase):
        exprs = []
        for name, dtype in result_df.schema.items():
            if dtype != pl.String:
                continue
            expr = pl.col(name)
            if remove_accents:
                expr = expr.str.normalize("NFKD").str.replace_all(r"[^\x00-\x7F]", "")
            if snakecase:
                expr = expr.str.to_lowercase().str.strip_chars().str.replace_all(r"\s+", "_")
            exprs.append(expr.alias(name))
        if exprs:
            result_df = result_df.with_columns(exprs)
    return result_df


def rename_column(df: pl.DataFrame, old: str, new: str) -> pl.DataFrame:
    """Rename a single column."""
    return df.rename({old: new})


def reorder_columns(df: pl.DataFrame, columns: List[str]) -> pl.DataFrame:
    """Move the given columns to the front, keeping the rest in order."""
    desired_order = coerce_columns_list(columns)
    remaining = [col for col in df.columns if col not in desired_order]
    return df.select(desired_order + remaining)


def drop_columns(df: pl.DataFrame, columns: List[str]) -> pl.DataFrame:
    """Drop the given columns."""
    return df.drop(coerce_columns_list(columns))


def keep_columns(df: pl.DataFrame, columns: List[str]) -> pl.DataFrame:
    """Keep only the given columns, in the given order."""
    return df.select(coerce_columns_list(columns))


def promote_headers(df: pl.DataFrame, row_index: int = 0, drop_promoted_row: bool = True) -> pl.DataFrame:
    """Use a row as the column headers."""
    headers = [str(value) for value in df.row(row_index)]
    unique_headers = dedupe_names(headers)
    if unique_headers != headers:
        debug_log(f"promote_headers: duplicate headers renamed to {unique_headers}", "POLARS")

    result_df = df
    if drop_promoted_row:
        result_df = pl.concat([df.slice(0, row_index), df.slice(row_index + 1)])
    return result_df.rename(dict(zip(result_df.columns, unique_headers)))


def remove_n_rows(df: pl.DataFrame, n: int, last: bool = False) -> pl.DataFrame:
    """Remove the first or last n rows."""
    if n == 0:
        return df.clone()
    if last:
        return df.head(max(df.height - n, 0))
    return df.slice(n)
