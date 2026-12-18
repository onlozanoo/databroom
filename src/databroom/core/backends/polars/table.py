# databroom/core/backends/polars/table.py
"""polars implementations of single-table operations (same semantics as backends/pandas/table)."""

from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from databroom.core.backends.common import (
    FALSE_STRINGS,
    TRUE_STRINGS,
    conversion_error,
    python_repl_to_polars,
)

_TMP = "__databroom_pos__"


def _col(df: pl.DataFrame, name: str) -> pl.Expr:
    """Column with NaN turned into null (pandas missing-value semantics)."""
    expr = pl.col(name)
    return expr.fill_nan(None) if df.schema[name].is_float() else expr


def _missing(df: pl.DataFrame, name: str) -> pl.Expr:
    return _col(df, name).is_null()


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def _mode_expr(expr: pl.Expr) -> pl.Expr:
    return expr.drop_nulls().mode().sort().first()


def handle_missing(df: pl.DataFrame, columns: List[str], strategy: str, value: Any = None,
                   group_by: Optional[List[str]] = None, order_by: Optional[List[str]] = None,
                   add_indicator: bool = False, indicator_suffix: str = "_missing") -> pl.DataFrame:
    if strategy in ("drop_any", "drop_all"):
        missing = [_missing(df, c) for c in columns]
        mask = pl.any_horizontal(missing) if strategy == "drop_any" else pl.all_horizontal(missing)
        return df.filter(~mask)

    result = df
    if add_indicator:
        result = result.with_columns([_missing(df, c).alias(f"{c}{indicator_suffix}") for c in columns])

    if strategy == "value":
        def fill(c):
            lit = pl.lit(value)
            return lit.cast(df.schema[c]) if df.schema[c].is_temporal() else lit
        return result.with_columns([
            pl.when(_missing(df, c)).then(fill(c)).otherwise(pl.col(c)).alias(c) for c in columns
        ])
    if strategy in ("mean", "median"):
        exprs = []
        for c in columns:
            stat = getattr(_col(df, c), strategy)()
            if group_by:
                stat = stat.over(group_by)
            exprs.append(pl.when(_missing(df, c)).then(stat).otherwise(pl.col(c)).alias(c))
        return result.with_columns(exprs)
    if strategy == "mode":
        if not group_by:
            modes = df.select([_mode_expr(_col(df, c)).alias(c) for c in columns]).row(0, named=True)
            return result.with_columns([
                pl.when(_missing(df, c)).then(pl.lit(modes[c], dtype=df.schema[c])).otherwise(pl.col(c)).alias(c)
                for c in columns
            ])
        table = df.group_by(group_by, maintain_order=True).agg(
            [_mode_expr(_col(df, c)).alias(f"{c}{_TMP}") for c in columns])
        joined = result.with_row_index(_TMP).join(table, on=group_by, how="left", nulls_equal=True) \
            .sort(_TMP)
        joined = joined.with_columns([
            pl.when(_missing(df, c)).then(pl.col(f"{c}{_TMP}")).otherwise(pl.col(c)).alias(c) for c in columns
        ])
        return joined.select(result.columns)
    if strategy in ("ffill", "bfill"):
        work = result.with_row_index(_TMP)
        if order_by:
            work = work.sort(order_by, maintain_order=True)
        exprs = []
        for c in columns:
            filled = _col(df, c).forward_fill() if strategy == "ffill" else _col(df, c).backward_fill()
            if group_by:
                filled = filled.over(group_by)
            exprs.append(filled.alias(c))
        work = work.with_columns(exprs).sort(_TMP)
        return work.drop(_TMP)
    raise ValueError(f"Unknown strategy {strategy}")  # pragma: no cover


# ---------------------------------------------------------------------------
# Duplicates
# ---------------------------------------------------------------------------

def drop_duplicates(df: pl.DataFrame, subset: Optional[List[str]] = None, keep: str = "first",
                    order_by: Optional[List[str]] = None) -> pl.DataFrame:
    subset = list(subset) if subset else list(df.columns)
    work = df.with_row_index(_TMP)
    if order_by:
        work = work.sort(order_by, maintain_order=True)
    kept = work.unique(subset=subset, keep=keep, maintain_order=True)
    return kept.sort(_TMP).drop(_TMP)


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

def _text_expr(expr: pl.Expr, steps: List[Dict[str, Any]]) -> pl.Expr:
    for step in steps:
        op = step["op"]
        if op == "strip":
            expr = expr.str.strip_chars()
        elif op == "lstrip":
            expr = expr.str.strip_chars_start()
        elif op == "rstrip":
            expr = expr.str.strip_chars_end()
        elif op == "lower":
            expr = expr.str.to_lowercase()
        elif op == "upper":
            expr = expr.str.to_uppercase()
        elif op == "remove_accents":
            expr = expr.str.normalize("NFKD").str.replace_all(r"[^\x00-\x7F]", "")
        elif op == "collapse_spaces":
            expr = expr.str.replace_all(r"\s+", " ")
        elif op == "replace":
            if step["regex"]:
                expr = expr.str.replace_all(step["pattern"], python_repl_to_polars(step["repl"]))
            else:
                expr = expr.str.replace_all(step["pattern"], step["repl"], literal=True)
        elif op == "zfill":
            expr = expr.str.zfill(step["width"])
    return expr


def transform_text(df: pl.DataFrame, columns: List[str], steps: List[Dict[str, Any]]) -> pl.DataFrame:
    return df.with_columns([_text_expr(pl.col(c), steps).alias(c) for c in columns])


# ---------------------------------------------------------------------------
# Replace / recode
# ---------------------------------------------------------------------------

def replace_values(df: pl.DataFrame, pairs: Dict[str, List[Tuple[Any, Any]]], match: str = "exact",
                   unmapped: str = "keep", default: Any = None) -> pl.DataFrame:
    exprs = []
    for col, col_pairs in pairs.items():
        c = _col(df, col)
        if match == "exact":
            old = [p[0] for p in col_pairs]
            new = [p[1] for p in col_pairs]
            if unmapped == "keep":
                expr = c.replace(old, new)
            else:
                fallback = pl.lit(None) if unmapped == "null" else \
                    pl.when(c.is_null()).then(pl.lit(None)).otherwise(pl.lit(default))
                expr = c.replace_strict(old, new, default=fallback)
        else:
            expr = c
            for o, n in col_pairs:
                if match == "regex":
                    expr = expr.str.replace_all(str(o), python_repl_to_polars(str(n)))
                else:
                    expr = expr.str.replace_all(str(o), str(n), literal=True)
        exprs.append(expr.alias(col))
    return df.with_columns(exprs)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

def _temporal_to_text(df: pl.DataFrame, name: str) -> pl.Expr:
    dtype = df.schema[name]
    if dtype == pl.Date:
        return pl.col(name).dt.strftime("%Y-%m-%d")
    present = df.get_column(name).drop_nulls()
    only_dates = bool((present == present.dt.truncate("1d")).all()) if present.len() else True
    return pl.col(name).dt.strftime("%Y-%m-%d" if only_dates else "%Y-%m-%d %H:%M:%S")


def _cast_expr(df: pl.DataFrame, name: str, target: str, fmt: Optional[str]) -> pl.Expr:
    dtype = df.schema[name]
    c = _col(df, name)
    is_text = dtype in (pl.String, pl.Categorical) or dtype == pl.Utf8
    if target in ("int", "float"):
        if dtype == pl.Boolean or dtype.is_numeric():
            num = c.cast(pl.Float64)
        elif is_text:
            num = c.cast(pl.String).str.strip_chars().cast(pl.Float64, strict=False)
        else:
            num = pl.lit(None, dtype=pl.Float64)
        if target == "int":
            return pl.when(num == num.floor()).then(num).otherwise(None).cast(pl.Int64)
        return num
    if target == "str":
        if dtype.is_temporal():
            return _temporal_to_text(df, name)
        if dtype == pl.Boolean:
            return pl.when(c.is_null()).then(None).when(c).then(pl.lit("True")).otherwise(pl.lit("False"))
        return c.cast(pl.String)
    if target == "bool":
        if dtype == pl.Boolean:
            return c
        if dtype.is_numeric():
            return pl.when(c == 1).then(True).when(c == 0).then(False).otherwise(None)
        if is_text:
            low = c.cast(pl.String).str.strip_chars().str.to_lowercase()
            return pl.when(low.is_in(sorted(TRUE_STRINGS))).then(True) \
                .when(low.is_in(sorted(FALSE_STRINGS))).then(False).otherwise(None)
        return pl.lit(None, dtype=pl.Boolean)
    if target in ("date", "datetime"):
        if dtype.is_temporal():
            out = c.cast(pl.Datetime("us"))
        elif is_text:
            text = c.cast(pl.String).str.strip_chars()
            if fmt:
                out = text.str.to_datetime(fmt, strict=False, time_unit="us")
            else:
                out = pl.coalesce(
                    text.str.to_datetime("%Y-%m-%dT%H:%M:%S%.f", strict=False, time_unit="us"),
                    text.str.to_datetime("%Y-%m-%d %H:%M:%S%.f", strict=False, time_unit="us"),
                    text.str.to_datetime("%Y-%m-%dT%H:%M:%S", strict=False, time_unit="us"),
                    text.str.to_datetime("%Y-%m-%d %H:%M:%S", strict=False, time_unit="us"),
                    text.str.to_datetime("%Y-%m-%d %H:%M", strict=False, time_unit="us"),
                    text.str.to_date("%Y-%m-%d", strict=False).cast(pl.Datetime("us")),
                )
        else:
            out = pl.lit(None, dtype=pl.Datetime("us"))
        return out.dt.truncate("1d") if target == "date" else out
    if target == "category":
        return c.cast(pl.String).cast(pl.Categorical) if not is_text else c.cast(pl.Categorical)
    raise ValueError(f"Unknown target type {target}")  # pragma: no cover


def cast_types(df: pl.DataFrame, types: Dict[str, str], errors: str = "raise",
               formats: Optional[Dict[str, str]] = None) -> pl.DataFrame:
    formats = formats or {}
    exprs = []
    for col, target in types.items():
        out = _cast_expr(df, col, target, formats.get(col))
        if errors == "raise":
            check = df.select(
                (_col(df, col).is_not_null() & out.is_null()).alias("failed"),
                pl.col(col).alias("value"),
            ).filter(pl.col("failed"))
            if check.height:
                raise conversion_error(col, target, check["value"].to_list(), check.height)
        exprs.append(out.alias(col))
    return df.with_columns(exprs)


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------

def rename_columns(df: pl.DataFrame, mapping: Dict[str, str]) -> pl.DataFrame:
    return df.rename(mapping)


def sort_rows(df: pl.DataFrame, by: List[str], descending: List[bool], nulls_last: bool = True) -> pl.DataFrame:
    return df.sort([_col(df, c) for c in by], descending=descending, nulls_last=nulls_last,
                   maintain_order=True)


def add_row_index(df: pl.DataFrame, name: str = "row_id", offset: int = 0) -> pl.DataFrame:
    return df.with_row_index(name, offset=offset).with_columns(pl.col(name).cast(pl.Int64))


# ---------------------------------------------------------------------------
# Indicators
# ---------------------------------------------------------------------------

def categories(s: pl.Series) -> List[Any]:
    if s.dtype.is_float():
        s = s.fill_nan(None)
    values = s.drop_nulls().unique().to_list()
    try:
        return sorted(values)
    except TypeError:
        return sorted(values, key=str)


def one_hot(df: pl.DataFrame, columns: List[str], cats: Dict[str, List[Any]], names: Dict[str, List[str]],
            dtype: str = "int") -> pl.DataFrame:
    exprs = []
    for col in columns:
        for value, name in zip(cats[col], names[col]):
            flag = (_col(df, col) == value).fill_null(False)
            exprs.append((flag.cast(pl.Int64) if dtype == "int" else flag).alias(name))
    return df.with_columns(exprs).drop(columns)


# ---------------------------------------------------------------------------
# Manual cell edits
# ---------------------------------------------------------------------------

def _edit_value(dtype: Any, value: Any) -> Any:
    """JSON value of an edit converted to the type family of ``dtype`` (dates come as ISO text)."""
    import datetime

    if value is None:
        return None
    if dtype == pl.Date:
        return datetime.date.fromisoformat(value[:10])
    if dtype.is_temporal():
        if len(value) <= 10:
            return datetime.datetime.fromisoformat(value + "T00:00:00")
        return datetime.datetime.fromisoformat(value)
    if dtype.is_integer():
        return int(value)
    if dtype.is_float():
        return float(value)
    return value


def _edit_missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and value != value)


def _edit_same(current: Any, expected: Any) -> bool:
    if _edit_missing(expected):
        return _edit_missing(current)
    if _edit_missing(current):
        return False
    if isinstance(current, bool) or isinstance(expected, bool):
        return isinstance(current, bool) and isinstance(expected, bool) and current == expected
    if isinstance(current, str) != isinstance(expected, str):
        return False
    return bool(current == expected)


def _edit_shown(value: Any) -> str:
    if _edit_missing(value):
        return "null"
    if hasattr(value, "isoformat"):
        import datetime

        if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
            value = datetime.datetime(value.year, value.month, value.day)
        return repr(value.isoformat())
    return repr(value)


def edit_cells(df: pl.DataFrame, edits: List[Dict[str, Any]]) -> pl.DataFrame:
    """Write ``new`` in each (row position, column) after checking the cell still holds ``old``."""
    n = df.height
    by_column: Dict[str, List[Dict[str, Any]]] = {}
    for e in edits:
        if not 0 <= e["row"] < n:
            raise ValueError(f"edit_cells: row {e['row']} does not exist (the data has {n} rows)")
        by_column.setdefault(e["column"], []).append(e)
    for column, items in by_column.items():
        s = df.get_column(column)
        for e in items:
            current = s[e["row"]]
            if not _edit_same(current, _edit_value(s.dtype, e["old"])):
                raise ValueError(
                    f"edit_cells: row {e['row']}, column '{column}' holds {_edit_shown(current)}, expected "
                    f"{_edit_shown(_edit_value(s.dtype, e['old']))} (the data changed before this step)"
                )
    replaced = []
    for column, items in by_column.items():
        s = df.get_column(column)
        values = s.to_list()
        for e in items:
            values[e["row"]] = _edit_value(s.dtype, e["new"])
        replaced.append(pl.Series(column, values, dtype=s.dtype))
    return df.with_columns(replaced)
