# databroom/core/ops/time_series.py
"""Time series and within-group transformations: lags, leads, cumulative values, windows."""

from databroom.core import engine as _engine
from databroom.core import expr
from databroom.core.expr.unparse import condition_text, quote_column
from databroom.core.ops._common import backend, require_columns, require_numeric
from databroom.core.registry import OperationError, Param, operation, preset

GROUP_STATS = ("sum", "mean", "median", "min", "max", "std", "var", "count", "size", "nunique", "weighted_mean")
ORDERED = ("shift", "diff", "pct_change", "cumsum", "cummax", "cummin", "cumcount", "rank",
           "rolling_sum", "rolling_mean", "rolling_min", "rolling_max")
WINDOW_FUNCS = GROUP_STATS + ORDERED
NUMERIC_WINDOW = {"sum", "mean", "median", "std", "var", "weighted_mean", "diff", "pct_change", "cumsum",
                  "rolling_sum", "rolling_mean"}
RANK_METHODS = ("min", "max", "dense", "first", "average")


@operation(
    category="time_series",
    order_sensitive=True,
    params=[
        Param("column", "column"),
        Param("func", choices=WINDOW_FUNCS,
              help="Estadístico por grupo (sum, mean, ... conservando filas) o función ordenada (shift, diff, "
                   "pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_*)"),
        Param("alias", "new_column", default=None),
        Param("group_by", "columns", default=None),
        Param("order_by", "columns", default=None, help="Orden dentro de cada grupo (estable, nulos al final)"),
        Param("periods", "int", default=1, help="Desplazamiento para shift / diff / pct_change (negativo = adelanto)"),
        Param("size", "int", default=None, min=1, help="Tamaño de la ventana para rolling_* (filas)"),
        Param("min_periods", "int", default=None, min=1, help="Observaciones mínimas en la ventana"),
        Param("direction", choices=("backward", "forward"), default="backward",
              help="backward: hacia atrás (pasado); forward: hacia adelante (futuro)"),
        Param("rank_method", choices=RANK_METHODS, default="min"),
        Param("descending", "bool", default=False, help="Orden descendente para rank"),
        Param("weight", "column", default=None, help="Ponderador para weighted_mean"),
    ],
    example={"column": "balance", "func": "shift", "group_by": ["account"], "order_by": ["month"], "alias": "prev"},
)
def window(df, column, func, alias=None, group_by=None, order_by=None, periods=1, size=None, min_periods=None,
           direction="backward", rank_method="min", descending=False, weight=None):
    """Values computed within groups keeping every row: group statistics, lags/leads, cumulative and rolling."""
    if func in NUMERIC_WINDOW:
        require_numeric(df, [column], f"window '{func}'")
    if func == "weighted_mean":
        if not weight:
            raise OperationError("weighted_mean needs 'weight'")
        require_numeric(df, [weight], "weighted_mean")
    elif weight:
        raise OperationError("'weight' only applies to weighted_mean")
    if func.startswith("rolling_"):
        if not size:
            raise OperationError(f"{func} needs 'size'")
    elif size:
        raise OperationError("'size' only applies to rolling_* functions")
    if direction == "forward" and func not in ("cumsum", "cummax", "cummin", "cumcount") \
            and not func.startswith("rolling_"):
        raise OperationError("direction='forward' applies to cumulative and rolling functions; "
                             "use a negative 'periods' for leads")
    min_periods = min_periods or (size if func.startswith("rolling_") else 1)
    alias = alias or f"{column}_{func}"
    if group_by and alias in group_by:
        raise OperationError(f"alias '{alias}' is a grouping column")
    return backend(df, "groups").window(df, column, func, alias, group_by, order_by, descending, periods, size,
                                        min_periods, direction, rank_method, weight)


preset(
    "lag",
    category="time_series",
    order_sensitive=True,
    summary="Previous value (lag) within groups following an order",
    params=[Param("column", "column"), Param("periods", "int", default=1, min=1),
            Param("group_by", "columns", default=None), Param("order_by", "columns", default=None),
            Param("alias", "new_column", default=None)],
    expand=lambda p: [("window", {"column": p["column"], "func": "shift", "periods": p["periods"],
                                  "group_by": p["group_by"], "order_by": p["order_by"],
                                  "alias": p["alias"] or f"{p['column']}_lag{p['periods']}"})],
    example={"column": "balance", "group_by": ["account"], "order_by": ["month"]},
)

preset(
    "lead",
    category="time_series",
    order_sensitive=True,
    summary="Next value (lead) within groups following an order",
    params=[Param("column", "column"), Param("periods", "int", default=1, min=1),
            Param("group_by", "columns", default=None), Param("order_by", "columns", default=None),
            Param("alias", "new_column", default=None)],
    expand=lambda p: [("window", {"column": p["column"], "func": "shift", "periods": -p["periods"],
                                  "group_by": p["group_by"], "order_by": p["order_by"],
                                  "alias": p["alias"] or f"{p['column']}_lead{p['periods']}"})],
    example={"column": "status", "group_by": ["account"], "order_by": ["month"], "periods": 12},
)

preset(
    "cumulative_sum",
    category="transformation",
    order_sensitive=True,
    summary="Accumulate magnitudes (running total) within groups",
    params=[Param("column", "column"), Param("group_by", "columns", default=None),
            Param("order_by", "columns", default=None), Param("alias", "new_column", default=None),
            Param("direction", choices=("backward", "forward"), default="backward")],
    expand=lambda p: [("window", {"column": p["column"], "func": "cumsum", "group_by": p["group_by"],
                                  "order_by": p["order_by"], "direction": p["direction"],
                                  "alias": p["alias"] or f"{p['column']}_cumsum"})],
    example={"column": "payment", "group_by": ["loan"], "order_by": ["date"]},
)


def _expand_time_window(p):
    date, ref = quote_column(p["date"]), quote_column(p["reference"])
    if p["unit"] == "months":
        lo, hi = f"add_months({ref}, {int(p['start'])})", f"add_months({ref}, {int(p['end'])})"
    else:
        factor = 7 if p["unit"] == "weeks" else 1
        lo, hi = f"add_days({ref}, {int(p['start']) * factor})", f"add_days({ref}, {int(p['end']) * factor})"
    low_op = ">=" if p["closed"] in ("both", "left") else ">"
    high_op = "<=" if p["closed"] in ("both", "right") else "<"
    cond = f"({date} {low_op} {lo}) and ({date} {high_op} {hi})"
    return [("derive", {"expressions": {p["alias"]: f"if_else({cond}, 1, 0)"}})]


preset(
    "time_window_flag",
    category="time_series",
    summary="Flag observations whose date falls inside a horizon relative to a reference date",
    params=[
        Param("date", "column", help="Fecha del evento"),
        Param("reference", "column", help="Fecha de referencia (p. ej. fecha de observación)"),
        Param("alias", "new_column"),
        Param("start", "int", default=0, help="Inicio del horizonte respecto a la referencia"),
        Param("end", "int", default=12, help="Fin del horizonte respecto a la referencia"),
        Param("unit", choices=("days", "weeks", "months"), default="months"),
        Param("closed", choices=("both", "left", "right", "neither"), default="right",
              help="Extremos incluidos; por defecto (inicio, fin]"),
    ],
    expand=_expand_time_window,
    example={"date": "default_date", "reference": "obs_date", "start": 0, "end": 12, "alias": "default_12m"},
)


def _expand_cumulative_flag(p):
    tmp = f"__{p['alias']}_event__"
    steps = [("derive", {"expressions": {tmp: f"if_else({condition_text(p['where'])}, 1, 0)"}})]
    if p["size"]:
        func, extra = "rolling_max", {"size": p["size"], "min_periods": 1}
    else:
        func, extra = "cummax", {}
    steps.append(("window", {"column": tmp, "func": func, "group_by": p["group_by"], "order_by": p["order_by"],
                             "direction": p["direction"], "alias": p["alias"], **extra}))
    steps.append(("select_columns", {"columns": [tmp], "mode": "drop"}))
    return steps


preset(
    "cumulative_flag",
    category="time_series",
    order_sensitive=True,
    summary="Cumulative indicator: 1 once a condition has happened (or will happen) within a horizon",
    params=[
        Param("where", "condition", validator=expr.validate_condition),
        Param("alias", "new_column"),
        Param("group_by", "columns", default=None),
        Param("order_by", "columns", default=None),
        Param("direction", choices=("backward", "forward"), default="backward",
              help="backward: ya ocurrió hasta esta fila; forward: ocurrirá desde esta fila"),
        Param("size", "int", default=None, min=1, help="Horizonte en filas (sin límite si se omite)"),
    ],
    expand=_expand_cumulative_flag,
    example={"where": "days_past_due >= 90", "alias": "bad_next_12", "group_by": ["account"],
             "order_by": ["month"], "direction": "forward", "size": 12},
)
