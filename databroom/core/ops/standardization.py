# databroom/core/ops/standardization.py
"""Standardization: data types, dates and periods, identifiers (keys)."""

from databroom.core.backends.common import TARGET_TYPES
from databroom.core.expr.functions import check_date_format
from databroom.core.expr.unparse import quote_column
from databroom.core.ops._common import backend, require_columns
from databroom.core.registry import OperationError, Param, operation, preset


def _check_types(types):
    bad = {c: t for c, t in types.items() if t not in TARGET_TYPES}
    if bad:
        raise ValueError(f"unknown target types {bad}; use one of {list(TARGET_TYPES)}")
    return types


def _check_formats(formats):
    for col, fmt in formats.items():
        if not isinstance(fmt, str):
            raise ValueError(f"format for '{col}' must be a string")
        check_date_format(fmt)
    return formats


@operation(
    category="standardization",
    params=[
        Param("types", "mapping", validator=_check_types,
              help="{columna: tipo}; tipos: int, float, str, bool, date, datetime, category"),
        Param("errors", choices=("raise", "coerce"), default="raise",
              help="raise: error si algún valor no se puede convertir; coerce: convertirlo en faltante"),
        Param("formats", "mapping", default=None, validator=_check_formats,
              help="{columna: formato strftime} para textos con fechas (por defecto ISO 8601)"),
    ],
    example={"types": {"amount": "float", "date": "date"}, "errors": "coerce"},
)
def cast_types(df, types, errors="raise", formats=None):
    """Convert columns to int, float, str, bool, date, datetime or category."""
    require_columns(df, types, "cast_types")
    if formats:
        require_columns(df, formats, "cast_types formats")
        wrong = [c for c in formats if types.get(c) not in ("date", "datetime")]
        if wrong:
            raise OperationError(f"formats only apply to date / datetime conversions: {wrong}")
    return backend(df, "table").cast_types(df, types, errors, formats)


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------

def _expand_normalize_keys(p):
    steps = []
    if p["strip"]:
        steps.append("strip")
    if p["case"] in ("upper", "lower"):
        steps.append(p["case"])
    if p["remove_accents"]:
        steps.append("remove_accents")
    if p["remove"]:
        steps.append({"replace": {"pattern": p["remove"], "repl": "", "regex": True}})
    if p["zfill"]:
        steps.append({"zfill": p["zfill"]})
    expansion = []
    if p["to_text"]:
        expansion.append(("cast_types", {"types": {c: "str" for c in p["columns"]}}))
    if steps:
        expansion.append(("transform_text", {"columns": p["columns"], "steps": steps}))
    if not expansion:
        raise OperationError("normalize_keys has nothing to do with these options")
    return expansion


preset(
    "normalize_keys",
    category="standardization",
    summary="Homologate identifiers: text type, trimmed, same case, without accents / separators, zero padded",
    params=[
        Param("columns", "columns"),
        Param("case", choices=("upper", "lower", "keep"), default="upper"),
        Param("strip", "bool", default=True),
        Param("remove_accents", "bool", default=True),
        Param("remove", "str", default=None, help="Regex de caracteres a eliminar, p. ej. '[^A-Za-z0-9]'"),
        Param("zfill", "int", default=None, min=1, help="Rellenar con ceros a la izquierda hasta n caracteres"),
        Param("to_text", "bool", default=True, help="Convertir primero a texto (p. ej. llaves numéricas)"),
    ],
    expand=_expand_normalize_keys,
    example={"columns": ["customer_id"], "remove": "[^A-Za-z0-9]", "zfill": 10},
)


DATE_OPERATIONS = ("part", "format", "month_end", "month_start", "add", "diff")
DATE_PARTS = ("year", "month", "day", "quarter")
DATE_UNITS = ("days", "weeks", "months", "years")


def _expand_date_transform(p):
    col = quote_column(p["column"])
    op = p["operation"]
    alias = p["alias"]
    if op == "part":
        if p["part"] not in DATE_PARTS:
            raise OperationError(f"part must be one of {DATE_PARTS}")
        text = f"{p['part']}({col})"
        alias = alias or f"{p['column']}_{p['part']}"
    elif op == "format":
        if not p["fmt"]:
            raise OperationError("operation 'format' needs fmt, e.g. '%Y-%m'")
        text = f"format_date({col}, {p['fmt']!r})"
    elif op in ("month_end", "month_start"):
        text = f"{op}({col})"
    elif op == "add":
        if p["n"] is None:
            raise OperationError("operation 'add' needs n")
        unit = p["unit"]
        if unit == "days":
            text = f"add_days({col}, {int(p['n'])})"
        elif unit == "weeks":
            text = f"add_days({col}, {int(p['n']) * 7})"
        elif unit == "months":
            text = f"add_months({col}, {int(p['n'])})"
        else:
            text = f"add_months({col}, {int(p['n']) * 12})"
    elif op == "diff":
        if not p["other"] or not alias:
            raise OperationError("operation 'diff' needs 'other' (end date column) and 'alias'")
        other = quote_column(p["other"])
        if p["unit"] == "days":
            text = f"days_between({col}, {other})"
        elif p["unit"] == "weeks":
            text = f"days_between({col}, {other}) // 7"
        elif p["unit"] == "months":
            text = f"months_between({col}, {other})"
        else:
            text = f"months_between({col}, {other}) // 12"
    else:  # pragma: no cover - validated by choices
        raise OperationError(f"Unknown operation {op}")
    return [("derive", {"expressions": {alias or p["column"]: text}})]


preset(
    "date_transform",
    category="standardization",
    summary="Date and period transformations: components, text format, month end/start, shifts, differences",
    params=[
        Param("column", "column"),
        Param("operation", choices=DATE_OPERATIONS),
        Param("part", choices=DATE_PARTS, default=None),
        Param("fmt", "str", default=None, validator=check_date_format,
              help="Formato strftime para operation='format' (%Y %m %d %H %M %S %y %b %B)"),
        Param("n", "int", default=None, help="Cantidad para operation='add' (puede ser negativa)"),
        Param("unit", choices=DATE_UNITS, default="days"),
        Param("other", "column", default=None, help="Fecha final para operation='diff'"),
        Param("alias", "new_column", default=None,
              help="Columna resultado (por defecto reemplaza la columna; part crea <col>_<part>)"),
    ],
    expand=_expand_date_transform,
    example={"column": "date", "operation": "month_end", "alias": "period_end"},
)


preset(
    "date_diff",
    category="time_series",
    summary="Time elapsed between two dates in days, weeks, calendar months or years",
    params=[
        Param("start", "column"),
        Param("end", "column"),
        Param("alias", "new_column"),
        Param("unit", choices=DATE_UNITS, default="days"),
    ],
    expand=lambda p: _expand_date_transform({
        "column": p["start"], "operation": "diff", "other": p["end"], "unit": p["unit"],
        "alias": p["alias"], "part": None, "fmt": None, "n": None,
    }),
    example={"start": "open_date", "end": "default_date", "alias": "months_to_default", "unit": "months"},
)
