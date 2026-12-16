# databroom/core/ops/integration.py
"""
Integration: concatenation, joins (including cartesian products, semi and
anti joins) between the current data and named datasets.

Datasets are referenced by alias (``broom.add_dataset("clients", ...)``),
which keeps pipelines serializable.
"""

from typing import Dict, List, Optional, Tuple

from databroom.core import engine as _engine
from databroom.core.backends.common import dtype_category
from databroom.core.ops._common import backend, column_category
from databroom.core.registry import INTEGRATION, OperationError, Param, operation

DEFAULT_MAX_ROWS = 10_000_000
JOIN_TYPES = ("inner", "left", "right", "outer", "cross", "semi", "anti")
CARDINALITY = ("1:1", "1:m", "m:1", "m:m")


def _schema_of(df) -> Dict[str, list]:
    return {"columns": [str(c) for c in _engine.columns(df)], "dtypes": [str(t) for t in df.dtypes]}


# ---------------------------------------------------------------------------
# concat
# ---------------------------------------------------------------------------

def _concat_plan(df, others, how, align, source_column):
    frames = [df] + list(others)
    if how == "horizontal":
        if source_column:
            raise OperationError("source_column only applies to vertical concatenation")
        heights = {_engine.shape(f)[0] for f in frames}
        if len(heights) > 1:
            raise OperationError(f"Horizontal concatenation needs the same number of rows, got {sorted(heights)}")
        names = [c for f in frames for c in _engine.columns(f)]
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:
            raise OperationError(f"Horizontal concatenation would duplicate columns {dup}; rename them first")
        return names, {}
    columns = list(_engine.columns(df))
    for i, frame in enumerate(others):
        cols = _engine.columns(frame)
        if align == "strict" and set(cols) != set(columns):
            raise OperationError(
                f"Dataset #{i + 1} has different columns (missing {sorted(set(columns) - set(cols))}, "
                f"extra {sorted(set(cols) - set(columns))}); use align='union' to fill them with missing values"
            )
        columns += [c for c in cols if c not in columns]
    if source_column and source_column in columns:
        raise OperationError(f"source_column '{source_column}' already exists")
    casts = {}
    for col in columns:
        cats = {column_category(f, col) for f in frames if col in _engine.columns(f)}
        if len(cats) <= 1:
            continue
        if cats <= {"integer", "float"}:
            casts[col] = "float"
        else:
            raise OperationError(f"Column '{col}' has incompatible types across datasets: {sorted(cats)}")
    return columns, casts


@operation(
    category="integration",
    kind=INTEGRATION,
    params=[
        Param("others", "datasets", help="Alias de los datasets a unir, en orden"),
        Param("how", choices=("vertical", "horizontal"), default="vertical"),
        Param("align", choices=("strict", "union"), default="strict",
              help="strict: mismas columnas; union: columnas faltantes como valores faltantes"),
        Param("source_column", "new_column", default=None,
              help="Columna con el origen de cada fila ('main' o el alias)"),
    ],
    resolve=lambda df, others, **p: {"others": [_schema_of(o) for o in others],
                                     "plan": _concat_plan(df, others, p.get("how", "vertical"),
                                                          p.get("align", "strict"), p.get("source_column"))},
    example={"others": ["sales_2024"], "align": "union", "source_column": "source"},
)
def concat(df, others, how="vertical", align="strict", source_column=None, _aliases=None):
    """Stack datasets vertically (rows) or horizontally (columns)."""
    others = [_engine.convert(o, _engine.detect_backend(df)) for o in others]
    columns, casts = _concat_plan(df, others, how, align, source_column)
    aliases = (_aliases or {}).get("others") or [f"dataset_{i + 1}" for i in range(len(others))]
    return backend(df, "multi").concat([df] + others, ["main"] + list(aliases), how, columns, source_column, casts)


# ---------------------------------------------------------------------------
# join
# ---------------------------------------------------------------------------

def _keys(df, other, on, left_on, right_on, how) -> Tuple[List[str], List[str]]:
    if how == "cross":
        if on or left_on or right_on:
            raise OperationError("A cross join takes no keys")
        return [], []
    if on and (left_on or right_on):
        raise OperationError("Use either 'on' or 'left_on' + 'right_on'")
    if on:
        left_keys, right_keys = list(on), list(on)
    elif left_on and right_on:
        left_keys, right_keys = list(left_on), list(right_on)
        if len(left_keys) != len(right_keys):
            raise OperationError("left_on and right_on must have the same number of columns")
    else:
        raise OperationError(f"A {how} join needs 'on' or 'left_on' + 'right_on'")
    missing_l = [k for k in left_keys if k not in _engine.columns(df)]
    missing_r = [k for k in right_keys if k not in _engine.columns(other)]
    if missing_l or missing_r:
        raise OperationError(f"Join keys not found: current data {missing_l}, other dataset {missing_r}")
    for lk, rk in zip(left_keys, right_keys):
        lc, rc = column_category(df, lk), column_category(other, rk)
        numeric = {"integer", "float"}
        if lc != rc and not (lc in numeric and rc in numeric):
            raise OperationError(
                f"Join keys '{lk}' ({lc}) and '{rk}' ({rc}) have different types; "
                "homologate them first (normalize_keys / cast_types)"
            )
    return left_keys, right_keys


def output_plan(left_cols, right_cols, right_keys, on, how, suffix, indicator) -> Tuple[Dict[str, str], bool]:
    """Right column -> output name, and whether the key columns are coalesced (pure, no data)."""
    if how in ("semi", "anti"):
        return {}, False
    coalesce = bool(on)
    left_cols = list(left_cols)
    mapping = {}
    for col in right_cols:
        if coalesce and col in right_keys:
            continue
        name = col if col not in left_cols else f"{col}{suffix}"
        mapping[col] = name
    final = left_cols + list(mapping.values()) + ([indicator] if indicator else [])
    dup = sorted({n for n in final if final.count(n) > 1})
    if dup:
        raise OperationError(f"The join would produce duplicated column names {dup}; change 'suffix' or rename")
    return mapping, coalesce


def _cardinality(df, other, left_keys, right_keys, validate, impl) -> None:
    if validate == "m:m" or not left_keys:
        return
    if validate in ("1:1", "1:m"):
        n = impl.duplicated_keys(df, left_keys)
        if n:
            raise OperationError(f"Join validation '{validate}' failed: {n} rows of the current data share a key "
                                 f"{left_keys}")
    if validate in ("1:1", "m:1"):
        n = impl.duplicated_keys(other, right_keys)
        if n:
            raise OperationError(f"Join validation '{validate}' failed: {n} rows of the other dataset share a key "
                                 f"{right_keys}")


def _join_plan(df, other, on, left_on, right_on, how, validate, suffix, max_rows, indicator):
    if indicator and how in ("semi", "anti"):
        raise OperationError("indicator does not apply to semi / anti joins")
    if indicator and indicator in _engine.columns(df):
        raise OperationError(f"indicator column '{indicator}' already exists")
    left_keys, right_keys = _keys(df, other, on, left_on, right_on, how)
    impl = backend(df, "multi")
    _cardinality(df, other, left_keys, right_keys, validate, impl)
    rows = impl.estimate_rows(df, other, left_keys, right_keys, how)
    if max_rows is not None and rows > max_rows:
        raise OperationError(
            f"The {how} join would produce {rows:,} rows (current data {_engine.shape(df)[0]:,}, "
            f"other {_engine.shape(other)[0]:,}), above max_rows={max_rows:,}. Check the key cardinality "
            "or raise max_rows."
        )
    mapping, coalesce = output_plan(_engine.columns(df), _engine.columns(other), right_keys, on, how, suffix,
                                    indicator)
    return left_keys, right_keys, mapping, coalesce, rows


@operation(
    category="integration",
    kind=INTEGRATION,
    params=[
        Param("other", "dataset", help="Alias del dataset con el que se cruza"),
        Param("on", "columns", default=None, must_exist=False, help="Llaves con el mismo nombre en ambos"),
        Param("left_on", "columns", default=None, help="Llaves del dataset actual"),
        Param("right_on", "columns", default=None, must_exist=False, help="Llaves del otro dataset"),
        Param("how", choices=JOIN_TYPES, default="left",
              help="inner, left, right, outer, cross (producto cartesiano), semi, anti"),
        Param("validate", choices=CARDINALITY, default="m:m",
              help="Cardinalidad esperada: 1:1, 1:m, m:1 o m:m (error si no se cumple)"),
        Param("suffix", "str", default="_right", help="Sufijo para columnas repetidas del otro dataset"),
        Param("max_rows", "int", default=DEFAULT_MAX_ROWS, min=0,
              help="Aborta si el resultado superaría estas filas (protege de cruces explosivos)"),
        Param("indicator", "new_column", default=None,
              help="Columna con both / left_only / right_only"),
    ],
    resolve=lambda df, other, **p: {"other": _schema_of(other),
                                    "rows": _join_plan(df, other, p.get("on"), p.get("left_on"), p.get("right_on"),
                                                       p.get("how", "left"), p.get("validate", "m:m"),
                                                       p.get("suffix", "_right"),
                                                       p.get("max_rows", DEFAULT_MAX_ROWS),
                                                       p.get("indicator"))[4]},
    example={"other": "clients", "on": ["client_id"], "how": "left", "validate": "m:1"},
)
def join(df, other, on=None, left_on=None, right_on=None, how="left", validate="m:m", suffix="_right",
         max_rows=DEFAULT_MAX_ROWS, indicator=None):
    """Join with another dataset by keys (missing keys never match); cross join = cartesian product."""
    other = _engine.convert(other, _engine.detect_backend(df))
    left_keys, right_keys, mapping, coalesce, _ = _join_plan(
        df, other, on, left_on, right_on, how, validate, suffix, max_rows, indicator)
    return backend(df, "multi").join(df, other, left_keys, right_keys, how, mapping, coalesce, indicator)
