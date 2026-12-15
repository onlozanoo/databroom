# databroom/core/ops/cleaning.py
"""Cleaning: missing values, duplicates, text normalization and value substitution."""

from typing import Any, Dict, List, Tuple

from databroom.core import engine as _engine
from databroom.core.backends.common import normalize_text_steps, parse_bool_text, validate_text_steps
from databroom.core.ops._common import (
    backend,
    check_new_names,
    column_category,
    compatible,
    require_columns,
    require_numeric,
    require_text,
    to_datetime_value,
    value_category,
)
from databroom.core.registry import OperationError, Param, operation

MISSING_STRATEGIES = ("drop_any", "drop_all", "value", "mean", "median", "mode", "ffill", "bfill")


@operation(
    category="cleaning",
    params=[
        Param("strategy", choices=MISSING_STRATEGIES,
              help="drop_any / drop_all: excluir filas; value / mean / median / mode / ffill / bfill: imputar"),
        Param("columns", "columns", default=None, help="Columnas a tratar (todas si se omite)"),
        Param("value", "any", default=None, help="Valor de reemplazo (strategy='value')"),
        Param("group_by", "columns", default=None, help="Calcular mean/median/mode o rellenar dentro de grupos"),
        Param("order_by", "columns", default=None, help="Orden para ffill / bfill (el orden de salida no cambia)"),
        Param("add_indicator", "bool", default=False, help="Añadir columnas <col>_missing antes de imputar"),
        Param("indicator_suffix", "str", default="_missing"),
    ],
    order_sensitive=True,
    example={"strategy": "median", "columns": ["income"], "group_by": ["segment"]},
)
def handle_missing(df, strategy, columns=None, value=None, group_by=None, order_by=None,
                   add_indicator=False, indicator_suffix="_missing"):
    """Identify, impute or exclude missing values (null and NaN)."""
    columns = list(columns) if columns else _engine.columns(df)
    if group_by:
        columns = [c for c in columns if c not in group_by]
    if strategy in ("drop_any", "drop_all") and (value is not None or group_by or order_by or add_indicator):
        raise OperationError(f"strategy '{strategy}' does not use value, group_by, order_by or add_indicator")
    if strategy == "value":
        if value is None:
            raise OperationError("strategy 'value' needs a non-null 'value'")
        for col in columns:
            category = column_category(df, col)
            if category == "datetime":
                continue
            if not compatible(category, value):
                raise OperationError(
                    f"Fill value {value!r} ({value_category(value)}) is not compatible with column '{col}' ({category})"
                )
        if any(column_category(df, c) == "datetime" for c in columns):
            if not all(column_category(df, c) == "datetime" for c in columns):
                raise OperationError("A date fill value can only be used with date columns; split the operation")
            value = to_datetime_value(value, "handle_missing")
    elif value is not None:
        raise OperationError(f"'value' is only used with strategy 'value', not '{strategy}'")
    if strategy in ("mean", "median"):
        require_numeric(df, columns, f"strategy '{strategy}'")
    if order_by and strategy not in ("ffill", "bfill"):
        raise OperationError("order_by is only used with ffill / bfill")
    if group_by and strategy in ("value",):
        raise OperationError("group_by is not used with strategy 'value'")
    if add_indicator:
        check_new_names(_engine.columns(df), [f"{c}{indicator_suffix}" for c in columns], "add_indicator")
    if not columns:
        return _engine.copy_df(df)
    return backend(df, "table").handle_missing(df, columns, strategy, value, group_by, order_by,
                                               add_indicator, indicator_suffix)


@operation(
    category="cleaning",
    params=[
        Param("subset", "columns", default=None, help="Columnas que definen un duplicado (todas si se omite)"),
        Param("keep", choices=("first", "last", "none"), default="first",
              help="first / last: conservar una aparición; none: eliminar todas las repetidas"),
        Param("order_by", "columns", default=None, help="Orden que define la primera / última aparición"),
    ],
    order_sensitive=True,
    example={"subset": ["customer_id"], "keep": "last", "order_by": ["date"]},
)
def drop_duplicates(df, subset=None, keep="first", order_by=None):
    """Remove repeated observations; the remaining rows keep their original order."""
    return backend(df, "table").drop_duplicates(df, subset, keep, order_by)


@operation(
    category="cleaning",
    params=[
        Param("columns", "columns", help="Columnas de texto"),
        Param("steps", "list", validator=validate_text_steps,
              help="Pasos en orden: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, "
                   "{'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}"),
    ],
    example={"columns": ["name"], "steps": ["strip", "collapse_spaces", "upper"]},
)
def transform_text(df, columns, steps):
    """Normalize text values (trim, case, accents, spaces, replacements, zero padding)."""
    require_text(df, columns, "transform_text")
    return backend(df, "table").transform_text(df, columns, normalize_text_steps(steps))


def _pairs(mapping) -> List[Tuple[Any, Any]]:
    if isinstance(mapping, dict):
        return list(mapping.items())
    if isinstance(mapping, list) and all(isinstance(p, (list, tuple)) and len(p) == 2 for p in mapping):
        return [tuple(p) for p in mapping]
    raise OperationError("mapping must be an object {old: new} or a list of [old, new] pairs")


def _coerce_key(key: Any, category: str, column: str):
    if key is None:
        raise OperationError("mapping keys cannot be null; use handle_missing to fill missing values")
    if category in ("integer", "float"):
        if isinstance(key, bool):
            raise OperationError(f"Key {key!r} is not numeric (column '{column}')")
        if isinstance(key, str):
            try:
                number = float(key.strip())
            except ValueError:
                raise OperationError(f"Key {key!r} is not numeric (column '{column}')") from None
            return int(number) if number.is_integer() else number
        return key
    if category == "boolean":
        if isinstance(key, str):
            parsed = parse_bool_text(key)
            if parsed is None:
                raise OperationError(f"Key {key!r} is not a boolean (column '{column}')")
            return parsed
        return bool(key)
    if category == "datetime":
        return to_datetime_value(key, f"replace_values ({column})")
    if not isinstance(key, str):
        raise OperationError(f"Key {key!r} is not text (column '{column}')")
    return key


def _validate_replace(df, columns, mapping, match, unmapped, default) -> Dict[str, List[Tuple[Any, Any]]]:
    pairs = _pairs(mapping)
    if not pairs:
        raise OperationError("mapping cannot be empty")
    if match != "exact":
        require_text(df, columns, f"replace_values (match='{match}')")
        if unmapped != "keep" or default is not None:
            raise OperationError(f"match='{match}' replaces inside the text; unmapped/default do not apply")
        if not all(isinstance(o, str) and isinstance(n, str) for o, n in pairs):
            raise OperationError(f"match='{match}' needs text patterns and replacements")
        if match == "regex":
            from databroom.core.ops._common import check_regex
            for old, _ in pairs:
                try:
                    check_regex(old)
                except ValueError as exc:
                    raise OperationError(str(exc)) from None
        return {c: pairs for c in columns}

    if unmapped == "default" and default is None:
        raise OperationError("unmapped='default' needs a non-null 'default'")
    if unmapped != "default" and default is not None:
        raise OperationError("'default' is only used with unmapped='default'")
    result = {}
    for col in columns:
        category = column_category(df, col)
        if category == "mixed":
            raise OperationError(f"Column '{col}' mixes text and other values; convert it with cast_types first")
        col_pairs = [(_coerce_key(o, category, col), n) for o, n in pairs]
        news = [n for _, n in col_pairs] + ([default] if unmapped == "default" else [])
        if unmapped == "keep":
            bad = [n for n in news if not compatible(category, n)]
            if bad:
                raise OperationError(
                    f"With unmapped='keep' the new values must match the type of column '{col}' ({category}); "
                    f"got {bad[:3]}. Use unmapped='null' or 'default' to recode into a new type."
                )
        else:
            cats = {value_category(n) for n in news if n is not None}
            if len(cats) > 1:
                raise OperationError(f"Recoded values must share one type, got {sorted(cats)}")
        if category == "datetime":
            col_pairs = [(o, to_datetime_value(n, "replace_values") if isinstance(n, str) else n)
                         for o, n in col_pairs]
        result[col] = col_pairs
    return result


def _resolve_replace(df, columns, mapping, match="exact", unmapped="keep", default=None):
    pairs = _validate_replace(df, columns, mapping, match, unmapped, default)
    has_dates = any(hasattr(v, "isoformat") for col_pairs in pairs.values() for pair in col_pairs for v in pair)
    if has_dates:
        return {"pairs": None, "has_dates": True}
    return {"pairs": {c: [list(p) for p in v] for c, v in pairs.items()}, "has_dates": False}


@operation(
    category="cleaning",
    resolve=_resolve_replace,
    params=[
        Param("columns", "columns"),
        Param("mapping", "any", help="{viejo: nuevo} o lista de pares [[viejo, nuevo], ...]"),
        Param("match", choices=("exact", "substring", "regex"), default="exact",
              help="exact: valores completos; substring / regex: reemplazo dentro del texto"),
        Param("unmapped", choices=("keep", "null", "default"), default="keep",
              help="Valores sin correspondencia: conservar (replace), nulo (map) o 'default'"),
        Param("default", "any", default=None),
    ],
    example={"columns": ["status"], "mapping": {"A": "Activo", "I": "Inactivo"}, "unmapped": "default",
             "default": "Otro"},
)
def replace_values(df, columns, mapping, match="exact", unmapped="keep", default=None):
    """Substitute or recode values (replace / map semantics)."""
    pairs = _validate_replace(df, columns, mapping, match, unmapped, default)
    if _engine.is_pandas(df) and unmapped == "default" and value_category(default) == "datetime":
        default = to_datetime_value(default, "replace_values")
    return backend(df, "table").replace_values(df, pairs, match, unmapped, default)
