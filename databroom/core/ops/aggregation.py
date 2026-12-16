# databroom/core/ops/aggregation.py
"""Aggregation: grouping, aggregated statistics, frequencies and cardinality."""

from typing import Any, Dict, List

from databroom.core import engine as _engine
from databroom.core.ops._common import backend, require_columns, require_numeric
from databroom.core.registry import OperationError, Param, operation, preset

AGG_FUNCS = ("count", "size", "nunique", "sum", "mean", "median", "min", "max", "std", "var", "first", "last",
             "n_null", "pct_null", "pct_rows", "weighted_mean")
NUMERIC_AGGS = {"sum", "mean", "median", "std", "var", "weighted_mean"}
NO_COLUMN_AGGS = {"size", "pct_rows"}


def normalize_aggs(df, aggs, group_by) -> List[Dict[str, Any]]:
    if not isinstance(aggs, list) or not aggs:
        raise OperationError("aggs must be a non-empty list of {'column', 'func', 'alias'}")
    result = []
    for item in aggs:
        if not isinstance(item, dict) or "func" not in item:
            raise OperationError(f"Invalid aggregation {item!r}: needs at least 'func'")
        unknown = set(item) - {"column", "func", "alias", "weight"}
        if unknown:
            raise OperationError(f"Unknown aggregation keys {sorted(unknown)}")
        func = item["func"]
        if func not in AGG_FUNCS:
            raise OperationError(f"Unknown aggregation '{func}'. Use one of {AGG_FUNCS}")
        column = item.get("column")
        if func not in NO_COLUMN_AGGS:
            if not column:
                raise OperationError(f"Aggregation '{func}' needs a 'column'")
            require_columns(df, [column], f"aggregation '{func}'")
        if func in NUMERIC_AGGS:
            require_numeric(df, [column], f"aggregation '{func}'")
        weight = item.get("weight")
        if func == "weighted_mean":
            if not weight:
                raise OperationError("weighted_mean needs a 'weight' column")
            require_columns(df, [weight], "weighted_mean")
            require_numeric(df, [weight], "weighted_mean")
        elif weight:
            raise OperationError("'weight' only applies to weighted_mean")
        alias = item.get("alias") or (func if func in NO_COLUMN_AGGS else f"{column}_{func}")
        result.append({"column": column, "func": func, "alias": alias, "weight": weight})
    names = list(group_by or []) + [a["alias"] for a in result]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise OperationError(f"Duplicated output column names {dup}; set distinct aliases")
    return result


@operation(
    category="aggregation",
    supports_output=True,
    params=[
        Param("aggs", "list", help="[{'column', 'func', 'alias', 'weight'}]; func: " + ", ".join(AGG_FUNCS)),
        Param("group_by", "columns", default=None, help="Variables de agrupación (sin ellas: una sola fila)"),
        Param("sort_by", "list", default=None, help="Ordenar el resultado por estas columnas de salida"),
        Param("descending", "bool", default=False),
    ],
    example={"group_by": ["segment"], "aggs": [{"column": "balance", "func": "sum"},
                                               {"column": "client_id", "func": "nunique"},
                                               {"column": "pd", "func": "weighted_mean", "weight": "balance"}]},
)
def aggregate(df, aggs, group_by=None, sort_by=None, descending=False):
    """Group observations and compute aggregated statistics (one row per group, first-appearance order)."""
    normalized = normalize_aggs(df, aggs, group_by)
    if sort_by:
        outputs = list(group_by or []) + [a["alias"] for a in normalized]
        bad = [c for c in sort_by if c not in outputs]
        if bad:
            raise OperationError(f"sort_by columns {bad} are not in the result {outputs}")
    return backend(df, "groups").aggregate(df, group_by, normalized, sort_by, descending)


def _expand_value_counts(p):
    aggs = [{"func": "size", "alias": p["count_name"]}]
    if p["normalize"]:
        aggs.append({"func": "pct_rows", "alias": "percent"})
    return [("aggregate", {"group_by": p["columns"], "aggs": aggs,
                           "sort_by": [p["count_name"]] if p["sort"] else None, "descending": True})]


preset(
    "value_counts",
    category="aggregation",
    supports_output=True,
    summary="Frequencies of the values (or combinations) of columns, optionally as percentages",
    params=[
        Param("columns", "columns"),
        Param("normalize", "bool", default=False, help="Añadir la columna 'percent'"),
        Param("sort", "bool", default=True, help="Ordenar de mayor a menor frecuencia"),
        Param("count_name", "new_column", default="count"),
    ],
    expand=_expand_value_counts,
    example={"columns": ["segment"], "normalize": True, "output": "segment_freq"},
)


def _expand_weighted(p):
    if p["keep_rows"]:
        return [("window", {"column": p["value"], "func": "weighted_mean", "weight": p["weight"],
                            "group_by": p["group_by"], "alias": p["alias"] or f"{p['value']}_wavg"})]
    return [("aggregate", {"group_by": p["group_by"], "aggs": [
        {"column": p["value"], "func": "weighted_mean", "weight": p["weight"],
         "alias": p["alias"] or f"{p['value']}_wavg"}]})]


preset(
    "weighted_average",
    category="transformation",
    supports_output=True,
    summary="Weighted average sum(x * w) / sum(w), per group or kept on every row",
    params=[
        Param("value", "column"),
        Param("weight", "column"),
        Param("group_by", "columns", default=None),
        Param("alias", "new_column", default=None),
        Param("keep_rows", "bool", default=False, help="True: conservar la granularidad (transform)"),
    ],
    expand=_expand_weighted,
    example={"value": "rate", "weight": "balance", "group_by": ["portfolio"]},
)
