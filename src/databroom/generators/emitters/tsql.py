# databroom/generators/emitters/tsql.py
"""
SQL Server (T-SQL, 2019+) emitter.

The script is a chain of temporary tables (``#s0``, ``#s1``, ...): each step
reads the previous table and writes the next one with an explicit column list.
A hidden ``[_db_row]`` column carries the row order (SQL tables are
unordered) so order-dependent operations and the final ``ORDER BY`` reproduce
the pandas / polars row order.

Semantics kept identical to the engines:

- text comparisons use a binary collation and also compare lengths (SQL
  Server ignores trailing spaces and is case-insensitive by default);
- booleans are 0/1 values (missing operands make comparisons false);
- data-dependent results fixed at generation time (columns kept by
  ``remove_empty_cols``, ``one_hot`` categories) are protected by guards
  that THROW if the data does not produce the same result.
"""

from typing import Any, Dict, List, Optional, Tuple

from databroom.core.backends._text import transform_column_names
from databroom.core.expr.parser import parse_condition, parse_expression
from databroom.core.expr.printers import (
    BIN,
    PrintUnsupported,
    TsqlPrinter,
    _is_str_dtype,
    sql_ident,
    sql_literal,
    sql_string,
)
from databroom.generators.emitters import Emitter, EmitState, Step, Unsupported

TEMPLATE = "tsql_pipeline.sql.j2"
ROW = "[_db_row]"
SRC, DST = "$SRC", "$DST"

emitter = Emitter("SQL Server")

# Python's str.isspace() characters (what str.strip() removes)
WHITESPACE = "".join(chr(c) for c in range(0x3001) if chr(c).isspace())
_WS_SQL = " + ".join(f"NCHAR({ord(c)})" for c in WHITESPACE)


class Piece:
    """SQL statements of one step and the resulting schema."""

    def __init__(self, statements: List[str], columns: List[str], dtypes: Dict[str, str]):
        self.statements = statements
        self.columns = columns
        self.dtypes = dtypes


def _st(state: EmitState) -> Dict[str, Any]:
    return state.data.setdefault("tsql", {})


def _schema(step: Step, state: EmitState) -> Tuple[List[str], Dict[str, str]]:
    st = _st(state)
    if "columns" not in st:
        if step.columns_before is None:
            raise Unsupported("the column schema is unknown (re-run the pipeline to record it)")
        st["columns"] = list(step.columns_before)
        st["dtypes"] = dict(zip(step.columns_before, step.dtypes_before or [None] * len(step.columns_before)))
        st["initial"] = list(step.columns_before)
    return list(st["columns"]), dict(st["dtypes"])


def _cols_sql(columns: List[str], qualifier: str = "") -> str:
    return ", ".join([qualifier + ROW] + [qualifier + sql_ident(c) for c in columns])


def _select(columns: List[str], exprs: Dict[str, str], where: str = "", qualifier: str = "") -> str:
    """SELECT with the row column, each column either copied or computed."""
    items = [qualifier + ROW]
    for c in columns:
        items.append(f"{exprs[c]} AS {sql_ident(c)}" if c in exprs else qualifier + sql_ident(c))
    sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM {SRC}" + (" AS t" if qualifier else "")
    if where:
        sql += f"\nWHERE {where}"
    return sql + ";"


def _is_text(dtypes: Dict[str, str], column: str) -> bool:
    return _is_str_dtype(dtypes.get(column))


def _eq(a: str, b: str, text: bool) -> str:
    if text:
        return f"({a} {BIN} = {b} AND LEN({a} + N'.') = LEN({b} + N'.'))"
    return f"{a} = {b}"


def _key(column: str, dtypes: Dict[str, str], qualifier: str = "") -> List[str]:
    """Partition / grouping key items: binary collation + length for text."""
    ref = qualifier + sql_ident(column)
    if _is_text(dtypes, column):
        return [f"{ref} {BIN}", f"DATALENGTH({ref})"]
    return [ref]


def _order_items(column: str, descending: bool, nulls_last: bool, dtypes: Dict[str, str]) -> List[str]:
    ref = sql_ident(column)
    null_flag = f"CASE WHEN {ref} IS NULL THEN {1 if nulls_last else 0} ELSE {0 if nulls_last else 1} END"
    value = f"{ref} {BIN}" if _is_text(dtypes, column) else ref
    return [null_flag, value + (" DESC" if descending else "")]


def _throw(message: str) -> str:
    return f"THROW 50001, {sql_string('databroom: ' + message)}, 1;"


def _printer(dtypes, zero_division="null") -> TsqlPrinter:
    return TsqlPrinter(dtypes, zero_division)


def _translate(func):
    """Turn printer limitations into Unsupported and keep the running schema up to date."""
    def wrapper(step, state):
        try:
            piece = func(step, state)
        except PrintUnsupported as exc:
            raise Unsupported(exc.reason) from None
        if not step.output:
            st = _st(state)
            st["columns"] = list(piece.columns)
            dtypes = dict(piece.dtypes)
            if step.columns_after is not None and step.dtypes_after is not None and not step.origin:
                dtypes.update(dict(zip(step.columns_after, step.dtypes_after)))
            st["dtypes"] = dtypes
        return piece
    return wrapper


def handles(*names):
    def decorator(func):
        return emitter.handles(*names)(_translate(func))
    return decorator


# ---------------------------------------------------------------------------
# Original operations
# ---------------------------------------------------------------------------

@handles("remove_empty_cols")
def _remove_empty_cols(step, state):
    columns, dtypes = _schema(step, state)
    if step.columns_after is None:
        raise Unsupported("the kept columns are unknown (re-run the pipeline to record the schema)")
    kept = [c for c in columns if c in step.columns_after]
    dropped = [c for c in columns if c not in kept]
    t = step.params["threshold"]
    counts = ", ".join(f"COUNT({sql_ident(c)}) AS {sql_ident('n_' + c)}" for c in columns)
    checks = [f"{sql_ident('n_' + c)} < FLOOR({t!r} * n)" for c in kept] + \
             [f"{sql_ident('n_' + c)} >= FLOOR({t!r} * n)" for c in dropped]
    guard = ""
    if checks:
        guard = (f"IF EXISTS (SELECT 1 FROM (SELECT COUNT(*) AS n, {counts} FROM {SRC}) AS c "
                 f"WHERE {' OR '.join(checks)})\n    "
                 + _throw("remove_empty_cols would keep different columns on this data") + "\n")
    return Piece([guard + _select(kept, {})], kept, {c: dtypes.get(c) for c in kept})


@handles("remove_empty_rows")
def _remove_empty_rows(step, state):
    columns, dtypes = _schema(step, state)
    needed = int(step.params["threshold"] * len(columns))
    present = " + ".join(f"CASE WHEN {sql_ident(c)} IS NULL THEN 0 ELSE 1 END" for c in columns) or "0"
    return Piece([_select(columns, {}, where=f"({present}) >= {needed}")], columns, dtypes)


@handles("_transform_column_names")
def _transform_names(step, state):
    columns, dtypes = _schema(step, state)
    new = transform_column_names(columns, step.params["remove_accents"], step.params["snake_case"])
    if len(set(new)) != len(new):
        raise Unsupported("the transformed column names are not unique")
    items = [ROW] + [f"{sql_ident(o)} AS {sql_ident(n)}" for o, n in zip(columns, new)]
    sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM {SRC};"
    return Piece([sql], new, {n: dtypes.get(o) for o, n in zip(columns, new)})


@handles("_clean_text_values")
def _clean_text(step, state):
    raise Unsupported("accent removal and whitespace normalization need Unicode NFKD and regular "
                      "expressions, which SQL Server 2019 does not provide")


@handles("rename_column")
def _rename_column(step, state):
    columns, dtypes = _schema(step, state)
    old, new = step.params["old"], step.params["new"]
    mapping = {old: new}
    return _rename(columns, dtypes, mapping)


def _rename(columns, dtypes, mapping):
    items = [ROW] + [f"{sql_ident(c)} AS {sql_ident(mapping.get(c, c))}" for c in columns]
    new = [mapping.get(c, c) for c in columns]
    sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM {SRC};"
    return Piece([sql], new, {mapping.get(c, c): dtypes.get(c) for c in columns})


def _list(value) -> List[str]:
    if isinstance(value, str):
        return [c.strip() for c in value.split(",") if c.strip()]
    return [str(c) for c in value]


@handles("reorder_columns")
def _reorder(step, state):
    columns, dtypes = _schema(step, state)
    first = _list(step.params["columns"])
    new = first + [c for c in columns if c not in first]
    return Piece([_select(new, {})], new, dtypes)


@handles("drop_columns")
def _drop(step, state):
    columns, dtypes = _schema(step, state)
    dropped = _list(step.params["columns"])
    new = [c for c in columns if c not in dropped]
    return Piece([_select(new, {})], new, dtypes)


@handles("keep_columns")
def _keep(step, state):
    columns, dtypes = _schema(step, state)
    new = _list(step.params["columns"])
    return Piece([_select(new, {})], new, dtypes)


@handles("promote_headers")
def _promote(step, state):
    raise Unsupported("promoting a data row to column names needs dynamic SQL")


@handles("remove_n_rows")
def _remove_n(step, state):
    columns, dtypes = _schema(step, state)
    n = int(step.params["n"])
    if n == 0:
        return Piece([_select(columns, {})], columns, dtypes)
    where = f"[_db_rn] <= [_db_cnt] - {n}" if step.params["last"] else f"[_db_rn] > {n}"
    inner = f"SELECT *, ROW_NUMBER() OVER (ORDER BY {ROW}) AS [_db_rn], COUNT(*) OVER () AS [_db_cnt] FROM {SRC}"
    sql = f"SELECT {_cols_sql(columns)}\nINTO {DST}\nFROM ({inner}) AS t\nWHERE {where};"
    return Piece([sql], columns, dtypes)


# ---------------------------------------------------------------------------
# Catalog operations
# ---------------------------------------------------------------------------

@handles("select_columns")
def _select_columns(step, state):
    columns, dtypes = _schema(step, state)
    if not step.resolved and step.params.get("columns") and not step.params.get("dtypes")             and step.params.get("pattern") is None:
        step.resolved = {"columns": list(step.params["columns"])}
    if not step.resolved:
        raise Unsupported("the resolved column selection was not recorded (re-run the pipeline)")
    chosen = step.resolved["columns"]
    new = chosen if step.params["mode"] == "keep" else [c for c in columns if c not in chosen]
    return Piece([_select(new, {})], new, dtypes)


@handles("filter_rows")
def _filter(step, state):
    columns, dtypes = _schema(step, state)
    printer = _printer(dtypes)
    node = parse_condition(step.params["where"])
    cond = printer.condition(node)
    where = cond if step.params["keep"] else f"NOT ({cond})"
    return Piece([_select(columns, {}, where=where)], columns, dtypes)


def _infer_dtype(printer: TsqlPrinter, node) -> str:
    if printer.is_bool(node):
        return "bool"
    if printer.is_text(node):
        return "object"
    return "float64"


@handles("derive")
def _derive(step, state):
    columns, dtypes = _schema(step, state)
    statements = []
    src = SRC
    for i, (alias, text) in enumerate(step.params["expressions"].items()):
        printer = _printer(dtypes, step.params["zero_division"])
        node = parse_expression(text)
        value = printer.value(node)
        new = columns if alias in columns else columns + [alias]
        dst = DST if i == len(step.params["expressions"]) - 1 else f"#d{step.index}_{i}"
        for divisor in printer.prechecks:
            statements.append(
                f"IF EXISTS (SELECT 1 FROM {src} WHERE ({divisor}) = 0)\n    "
                + _throw("division by zero in expression (zero_division='error')"))
        statements.append(_select(new, {alias: value}).replace(DST, dst).replace(SRC, src))
        dtypes[alias] = _infer_dtype(printer, node)
        columns = new
        src = dst
    return Piece(statements, columns, dtypes)


@handles("handle_missing")
def _missing(step, state):
    columns, dtypes = _schema(step, state)
    p = step.params
    targets = list(p["columns"]) if p["columns"] else list(columns)
    group = p["group_by"] or []
    targets = [c for c in targets if c not in group]
    strategy = p["strategy"]
    if strategy in ("drop_any", "drop_all"):
        joiner = " OR " if strategy == "drop_any" else " AND "
        cond = joiner.join(f"{sql_ident(c)} IS NULL" for c in targets)
        return Piece([_select(columns, {}, where=f"NOT ({cond})")], columns, dtypes)

    new_cols = list(columns)
    exprs: Dict[str, str] = {}
    new_dtypes = dict(dtypes)
    if p["add_indicator"]:
        for c in targets:
            name = f"{c}{p['indicator_suffix']}"
            new_cols.append(name)
            exprs[name] = f"CAST(CASE WHEN {sql_ident(c)} IS NULL THEN 1 ELSE 0 END AS BIT)"
            new_dtypes[name] = "bool"
    partition = ""
    if group:
        partition = "PARTITION BY " + ", ".join(i for g in group for i in _key(g, dtypes))
    if strategy == "value":
        value = p["value"]
        for c in targets:
            literal = sql_literal(value)
            if isinstance(value, str) and str(dtypes.get(c) or "").lower().startswith(("datetime", "date")):
                literal = f"CAST({sql_string(value)} AS DATETIME2)"
            exprs[c] = f"COALESCE({sql_ident(c)}, {literal})"
    elif strategy == "mean":
        for c in targets:
            exprs[c] = f"COALESCE(CAST({sql_ident(c)} AS FLOAT), AVG(CAST({sql_ident(c)} AS FLOAT)) OVER ({partition}))"
    elif strategy == "median":
        for c in targets:
            exprs[c] = (f"COALESCE(CAST({sql_ident(c)} AS FLOAT), PERCENTILE_CONT(0.5) WITHIN GROUP "
                        f"(ORDER BY {sql_ident(c)}) OVER ({partition}))")
    elif strategy == "mode":
        for c in targets:
            match = " AND ".join(
                f"(m.{sql_ident(g)} = t.{sql_ident(g)} OR (m.{sql_ident(g)} IS NULL AND t.{sql_ident(g)} IS NULL))"
                for g in group) or "1 = 1"
            if any(_is_text(dtypes, g) for g in group):
                raise Unsupported("mode imputation grouped by text columns is not exported to SQL")
            order = f"m.{sql_ident(c)} {BIN}" if _is_text(dtypes, c) else f"m.{sql_ident(c)}"
            exprs[c] = (f"COALESCE(t.{sql_ident(c)}, (SELECT TOP 1 m.{sql_ident(c)} FROM {SRC} AS m "
                        f"WHERE m.{sql_ident(c)} IS NOT NULL AND {match} "
                        f"GROUP BY m.{sql_ident(c)} ORDER BY COUNT(*) DESC, {order}))")
        sql = _select(new_cols, exprs, qualifier="t.")
        return Piece([sql], new_cols, new_dtypes)
    elif strategy in ("ffill", "bfill"):
        desc = strategy == "bfill"
        order = []
        for o in p["order_by"] or []:
            order += _order_items(o, desc, True, dtypes)
        order.append(ROW + (" DESC" if desc else ""))
        over = f"({partition} ORDER BY {', '.join(order)} ROWS UNBOUNDED PRECEDING)"
        part_cols = ", ".join(i for g in group for i in _key(g, dtypes))
        # 1) running count of non-missing values defines blocks; 2) the block's value fills it
        inner_items = [ROW] + [sql_ident(c) for c in columns] + \
            [f"COUNT({sql_ident(c)}) OVER {over} AS {sql_ident('_blk_' + c)}" for c in targets]
        inner = f"SELECT {', '.join(inner_items)} FROM {SRC}"
        fills = {}
        for c in targets:
            block_part = f"PARTITION BY {part_cols + ', ' if part_cols else ''}{sql_ident('_blk_' + c)}"
            fills[c] = (f"FIRST_VALUE({sql_ident(c)}) OVER ({block_part} ORDER BY "
                        f"CASE WHEN {sql_ident(c)} IS NULL THEN 1 ELSE 0 END)")
        exprs.update(fills)
        items = [ROW] + [f"{exprs[c]} AS {sql_ident(c)}" if c in exprs else sql_ident(c) for c in new_cols]
        sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM ({inner}) AS t;"
        return Piece([sql], new_cols, new_dtypes)
    return Piece([_select(new_cols, exprs)], new_cols, new_dtypes)


@handles("drop_duplicates")
def _dups(step, state):
    columns, dtypes = _schema(step, state)
    p = step.params
    subset = list(p["subset"]) if p["subset"] else list(columns)
    partition = ", ".join(i for c in subset for i in _key(c, dtypes))
    if p["keep"] == "none":
        rank = f"COUNT(*) OVER (PARTITION BY {partition})"
    else:
        desc = p["keep"] == "last"
        order = []
        for o in p["order_by"] or []:
            order += _order_items(o, desc, True, dtypes)
        order.append(ROW + (" DESC" if desc else ""))
        rank = f"ROW_NUMBER() OVER (PARTITION BY {partition} ORDER BY {', '.join(order)})"
    inner = f"SELECT *, {rank} AS [_db_rank] FROM {SRC}"
    sql = f"SELECT {_cols_sql(columns)}\nINTO {DST}\nFROM ({inner}) AS t\nWHERE [_db_rank] = 1;"
    return Piece([sql], columns, dtypes)


def _ltrim(x: str) -> str:
    pos = f"PATINDEX(N'%[^' + {_WS_SQL} + N']%', {x})"
    return f"(CASE WHEN {x} IS NULL THEN NULL WHEN {pos} = 0 THEN N'' ELSE SUBSTRING({x}, {pos}, 4000) END)"


def _rtrim(x: str) -> str:
    return f"REVERSE({_ltrim(f'REVERSE({x})')})"


@handles("transform_text")
def _text_op(step, state):
    from databroom.core.backends.common import normalize_text_steps
    columns, dtypes = _schema(step, state)
    exprs = {}
    for c in step.params["columns"]:
        x = sql_ident(c)
        for s in normalize_text_steps(step.params["steps"]):
            op = s["op"]
            if op == "strip":
                x = _rtrim(_ltrim(x))
            elif op == "lstrip":
                x = _ltrim(x)
            elif op == "rstrip":
                x = _rtrim(x)
            elif op == "lower":
                x = f"LOWER({x})"
            elif op == "upper":
                x = f"UPPER({x})"
            elif op == "replace" and not s["regex"]:
                if s["pattern"] == "":
                    raise Unsupported("replacing an empty pattern is not exported")
                x = f"REPLACE({x} {BIN}, {sql_string(s['pattern'])}, {sql_string(s['repl'])})"
            elif op == "zfill":
                w = s["width"]
                x = (f"(CASE WHEN {x} IS NULL THEN NULL WHEN LEN({x} + N'.') - 1 >= {w} THEN {x} "
                     f"WHEN LEFT({x}, 1) IN (N'-', N'+') THEN LEFT({x}, 1) + "
                     f"RIGHT(REPLICATE(N'0', {w}) + SUBSTRING({x}, 2, 4000), {w - 1}) "
                     f"ELSE RIGHT(REPLICATE(N'0', {w}) + {x}, {w}) END)")
            else:
                raise Unsupported(f"text step '{op}' needs Unicode normalization or regular expressions, "
                                  "not available in SQL Server 2019")
        exprs[c] = x
    return Piece([_select(columns, exprs)], columns, dtypes)


@handles("replace_values")
def _replace(step, state):
    columns, dtypes = _schema(step, state)
    p = step.params
    if p["match"] == "regex":
        raise Unsupported("regular expressions are not available in SQL Server 2019")
    if not step.resolved or step.resolved.get("has_dates"):
        raise Unsupported("the resolved replacement pairs were not recorded or contain dates")
    exprs = {}
    for c, pairs in step.resolved["pairs"].items():
        x = sql_ident(c)
        text = _is_text(dtypes, c)
        if p["match"] == "substring":
            for old, new in pairs:
                x = f"REPLACE({x} {BIN}, {sql_string(old)}, {sql_string(new)})"
            exprs[c] = x
            continue
        whens = " ".join(f"WHEN {_eq(x, sql_literal(o), text)} THEN {sql_literal(n)}" for o, n in pairs)
        if p["unmapped"] == "keep":
            other = x
        elif p["unmapped"] == "null":
            other = "NULL"
        else:
            other = f"CASE WHEN {x} IS NULL THEN NULL ELSE {sql_literal(p['default'])} END"
        exprs[c] = f"(CASE {whens} ELSE {other} END)"
    return Piece([_select(columns, exprs)], columns, dtypes)


def _numeric_from(x: str, dtype: str) -> str:
    if _is_str_dtype(dtype):
        return f"TRY_CAST({_rtrim(_ltrim(x))} AS FLOAT)"
    return f"CAST({x} AS FLOAT)"


@handles("cast_types")
def _cast(step, state):
    columns, dtypes = _schema(step, state)
    p = step.params
    if p["formats"]:
        raise Unsupported("custom date formats cannot be parsed in SQL Server 2019 (use ISO 8601 text)")
    exprs, new_dtypes, guards = {}, dict(dtypes), []
    for c, target in p["types"].items():
        x = sql_ident(c)
        dtype = str(dtypes.get(c) or "")
        low = dtype.lower()
        is_dt = low.startswith(("datetime", "date"))
        if target in ("int", "float"):
            if is_dt:
                num = "CAST(NULL AS FLOAT)"
            else:
                num = _numeric_from(x, dtype)
            out = f"(CASE WHEN {num} = FLOOR({num}) THEN CAST({num} AS BIGINT) END)" if target == "int" else num
            new_dtypes[c] = "int64" if target == "int" else "float64"
        elif target == "str":
            if is_dt:
                has_time = f"MAX(CASE WHEN CAST({x} AS TIME) <> '00:00:00' THEN 1 ELSE 0 END) OVER ()"
                out = (f"(CASE WHEN {x} IS NULL THEN NULL WHEN {has_time} = 1 "
                       f"THEN FORMAT({x}, 'yyyy-MM-dd HH:mm:ss', 'en-US') ELSE FORMAT({x}, 'yyyy-MM-dd', 'en-US') END)")
            elif low in ("bool", "boolean"):
                out = f"(CASE {x} WHEN 1 THEN N'True' WHEN 0 THEN N'False' END)"
            elif low.startswith(("int", "uint")):
                out = f"CAST({x} AS NVARCHAR(40))"
            elif _is_str_dtype(dtype):
                out = x
            else:
                raise Unsupported("converting decimal numbers to text follows Python's float repr, "
                                  "which SQL Server cannot reproduce")
            new_dtypes[c] = "object"
        elif target == "bool":
            if low in ("bool", "boolean"):
                out = x
            elif _is_str_dtype(dtype):
                from databroom.core.backends.common import FALSE_STRINGS, TRUE_STRINGS
                low_x = f"LOWER({_rtrim(_ltrim(x))})"
                trues = ", ".join(sql_string(s) for s in sorted(TRUE_STRINGS))
                falses = ", ".join(sql_string(s) for s in sorted(FALSE_STRINGS))
                out = f"(CASE WHEN {low_x} IN ({trues}) THEN CAST(1 AS BIT) WHEN {low_x} IN ({falses}) THEN CAST(0 AS BIT) END)"
            else:
                out = f"(CASE WHEN {x} = 1 THEN CAST(1 AS BIT) WHEN {x} = 0 THEN CAST(0 AS BIT) END)"
            new_dtypes[c] = "bool"
        elif target in ("date", "datetime"):
            if is_dt:
                out = f"CAST({x} AS DATETIME2)"
            elif _is_str_dtype(dtype):
                t = _rtrim(_ltrim(x))
                out = (f"COALESCE(TRY_CONVERT(DATETIME2, {t}, 126), TRY_CONVERT(DATETIME2, {t}, 121), "
                       f"TRY_CONVERT(DATETIME2, {t}, 120), "
                       f"CASE WHEN {t} LIKE '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
                       f"THEN TRY_CONVERT(DATETIME2, {t}, 23) END)")
            else:
                out = "CAST(NULL AS DATETIME2)"
            if target == "date":
                out = f"CAST(CAST({out} AS DATE) AS DATETIME2)"
            new_dtypes[c] = "datetime64[ns]"
        else:  # category: SQL keeps the values as they are
            out = x
        exprs[c] = out
        if p["errors"] == "raise" and target not in ("str", "category"):
            guards.append(f"IF EXISTS (SELECT 1 FROM {SRC} WHERE {x} IS NOT NULL AND ({out}) IS NULL)\n    "
                          + _throw(f"cannot convert some values of column {c} to {target}"))
    return Piece(guards + [_select(columns, exprs)], columns, new_dtypes)


@handles("rename_columns")
def _rename_many(step, state):
    columns, dtypes = _schema(step, state)
    return _rename(columns, dtypes, step.params["mapping"])


@handles("sort_rows")
def _sort(step, state):
    from databroom.core.ops.structure import _descending
    columns, dtypes = _schema(step, state)
    p = step.params
    by = list(p["by"])
    order = []
    for col, desc in zip(by, _descending(by, p["descending"])):
        order += _order_items(col, desc, p["nulls_last"], dtypes)
    order.append(ROW)
    items = [f"ROW_NUMBER() OVER (ORDER BY {', '.join(order)}) AS {ROW}"] + [sql_ident(c) for c in columns]
    sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM {SRC};"
    return Piece([sql], columns, dtypes)


@emitter.handles("edit_cells")
def _edit_cells(step, state):
    raise Unsupported("edit_cells changes cells by row position; T-SQL tables have no stable row order to target")


@handles("add_row_index")
def _row_index(step, state):
    columns, dtypes = _schema(step, state)
    name, offset = step.params["name"], int(step.params["offset"])
    new = [name] + columns
    expr = f"CAST(ROW_NUMBER() OVER (ORDER BY {ROW}) - 1 + {offset} AS BIGINT)"
    return Piece([_select(new, {name: expr})], new, {**dtypes, name: "int64"})


@handles("one_hot")
def _one_hot(step, state):
    columns, dtypes = _schema(step, state)
    if not step.resolved:
        raise Unsupported("the categories were not recorded (re-run the pipeline)")
    p = step.params
    new = [c for c in columns if c not in p["columns"]]
    exprs, new_dtypes, guards = {}, {c: dtypes.get(c) for c in new}, []
    for col in p["columns"]:
        if str(dtypes.get(col) or "").lower().startswith(("datetime", "date")):
            raise Unsupported("one_hot on date columns is not exported")
        text = _is_text(dtypes, col)
        cats = step.resolved["categories"][col]
        for value, name in zip(cats, step.resolved["names"][col]):
            flag = f"CASE WHEN {_eq(sql_ident(col), sql_literal(value), text)} THEN 1 ELSE 0 END"
            exprs[name] = f"CAST({flag} AS BIT)" if p["dtype"] == "bool" else f"CAST({flag} AS BIGINT)"
            new.append(name)
            new_dtypes[name] = "bool" if p["dtype"] == "bool" else "int64"
        all_values = cats if not p["drop_first"] else None
        if all_values is not None:
            known = " OR ".join(_eq(sql_ident(col), sql_literal(v), text) for v in cats) or "1 = 0"
            guards.append(f"IF EXISTS (SELECT 1 FROM {SRC} WHERE {sql_ident(col)} IS NOT NULL AND NOT ({known}))\n    "
                          + _throw(f"column {col} has categories that were not present when the code was generated"))
    return Piece(guards + [_select(new, exprs)], new, new_dtypes)


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

def _dataset_table(alias: str) -> str:
    return f"#ds_{alias}"


def _key_cond(lk, rk, ldt, rdt) -> str:
    parts = []
    for a, b in zip(lk, rk):
        text = _is_text(ldt, a) or _is_text(rdt, b)
        parts.append(_eq(f"l.{sql_ident(a)}", f"r.{sql_ident(b)}", text))
    return " AND ".join(parts)


def _group_keys(keys, dtypes, alias):
    return ", ".join(i for k in keys for i in _key(k, dtypes, alias))


@handles("join")
def _join(step, state):
    from databroom.core.ops.integration import output_plan
    columns, dtypes = _schema(step, state)
    p = step.params
    if not step.resolved:
        raise Unsupported("the other dataset's schema was not recorded (re-run the pipeline)")
    other = step.resolved["other"]
    odt = dict(zip(other["columns"], other["dtypes"]))
    how = p["how"]
    if how == "cross":
        lk, rk = [], []
    elif p["on"]:
        lk, rk = list(p["on"]), list(p["on"])
    else:
        lk, rk = list(p["left_on"]), list(p["right_on"])
    mapping, coalesce = output_plan(columns, other["columns"], rk, p["on"], how, p["suffix"], p["indicator"])
    table = _dataset_table(p["other"])
    cond = _key_cond(lk, rk, dtypes, odt) if lk else "1 = 1"
    statements = []
    var = f"@db_rows_{step.index}"
    for side, keys, src_table, dts, label in (("left", lk, SRC, dtypes, "the current data"),
                                              ("right", rk, table, odt, "the other dataset")):
        needed = ("1:1", "1:m") if side == "left" else ("1:1", "m:1")
        if p["validate"] in needed and keys:
            notnull = " AND ".join(f"{sql_ident(k)} IS NOT NULL" for k in keys)
            statements.append(
                f"IF EXISTS (SELECT 1 FROM {src_table} WHERE {notnull} GROUP BY {_group_keys(keys, dts, '')} "
                f"HAVING COUNT(*) > 1)\n    " + _throw(f"join validation {p['validate']} failed: {label} has duplicated keys"))
    if p["max_rows"] is not None:
        if how == "cross":
            size = f"(SELECT COUNT_BIG(*) FROM {SRC}) * (SELECT COUNT_BIG(*) FROM {table})"
        elif how in ("semi", "anti"):
            size = f"(SELECT COUNT_BIG(*) FROM {SRC})"
        else:
            matched = f"(SELECT COUNT_BIG(*) FROM {SRC} AS l JOIN {table} AS r ON {cond})"
            left_only = (f"(SELECT COUNT_BIG(*) FROM {SRC} AS l WHERE NOT EXISTS "
                         f"(SELECT 1 FROM {table} AS r WHERE {cond}))")
            right_only = (f"(SELECT COUNT_BIG(*) FROM {table} AS r WHERE NOT EXISTS "
                          f"(SELECT 1 FROM {SRC} AS l WHERE {cond}))")
            size = matched + (f" + {left_only}" if how in ("left", "outer") else "") + \
                (f" + {right_only}" if how in ("right", "outer") else "")
        statements.append(f"DECLARE {var} BIGINT = {size};\nIF {var} > {int(p['max_rows'])}\n    "
                          + _throw(f"the join would produce more than max_rows={p['max_rows']} rows"))

    if how in ("semi", "anti"):
        exists = "EXISTS" if how == "semi" else "NOT EXISTS"
        sql = (f"SELECT {_cols_sql(columns, 'l.')}\nINTO {DST}\nFROM {SRC} AS l\n"
               f"WHERE {exists} (SELECT 1 FROM {table} AS r WHERE {cond});")
        return Piece(statements + [sql], columns, dtypes)

    items = []
    for c in columns:
        if coalesce and c in lk:
            r = rk[lk.index(c)]
            items.append(f"COALESCE(l.{sql_ident(c)}, r.{sql_ident(r)}) AS {sql_ident(c)}")
        else:
            items.append(f"l.{sql_ident(c)}")
    for c, name in mapping.items():
        items.append(f"r.{sql_ident(c)} AS {sql_ident(name)}")
    new_dtypes = dict(dtypes)
    new_dtypes.update({name: odt.get(c) for c, name in mapping.items()})
    new_cols = columns + list(mapping.values())
    if p["indicator"]:
        items.append(f"CASE WHEN l.{ROW} IS NULL THEN N'right_only' WHEN r.{ROW} IS NULL THEN N'left_only' "
                     f"ELSE N'both' END AS {sql_ident(p['indicator'])}")
        new_cols.append(p["indicator"])
        new_dtypes[p["indicator"]] = "object"
    if how == "right":
        order = f"r.{ROW}, l.{ROW}"
    else:
        order = f"CASE WHEN l.{ROW} IS NULL THEN 1 ELSE 0 END, l.{ROW}, r.{ROW}"
    join_sql = {"inner": "INNER JOIN", "left": "LEFT JOIN", "right": "RIGHT JOIN", "outer": "FULL OUTER JOIN",
                "cross": "CROSS JOIN"}[how]
    on = "" if how == "cross" else f" ON {cond}"
    sql = (f"SELECT ROW_NUMBER() OVER (ORDER BY {order}) AS {ROW}, {', '.join(items)}\nINTO {DST}\n"
           f"FROM {SRC} AS l {join_sql} {table} AS r{on};")
    return Piece(statements + [sql], new_cols, new_dtypes)


@handles("concat")
def _concat(step, state):
    columns, dtypes = _schema(step, state)
    p = step.params
    if not step.resolved:
        raise Unsupported("the datasets' schema was not recorded (re-run the pipeline)")
    schemas = step.resolved["others"]
    if p["how"] == "horizontal":
        sources = [("m", SRC, columns)] + [(f"o{i}", _dataset_table(a), s["columns"])
                                          for i, (a, s) in enumerate(zip(p["others"], schemas))]
        froms = []
        for i, (alias, table, _) in enumerate(sources):
            sub = f"(SELECT *, ROW_NUMBER() OVER (ORDER BY {ROW}) AS [_db_rn] FROM {table}) AS {alias}"
            froms.append(sub if i == 0 else f"JOIN {sub} ON {alias}.[_db_rn] = m.[_db_rn]")
        items = [f"m.{ROW}"] + [f"{alias}.{sql_ident(c)}" for alias, _, cols in sources for c in cols]
        new_cols = [c for _, _, cols in sources for c in cols]
        new_dtypes = dict(dtypes)
        for s in schemas:
            new_dtypes.update(dict(zip(s["columns"], s["dtypes"])))
        sql = f"SELECT {', '.join(items)}\nINTO {DST}\nFROM {' '.join(froms)};"
        return Piece([sql], new_cols, new_dtypes)
    plan_columns, casts = step.resolved["plan"]
    parts = []
    tables = [(SRC, columns, "main")] + [(_dataset_table(a), s["columns"], a) for a, s in zip(p["others"], schemas)]
    for i, (table, cols, label) in enumerate(tables):
        items = [f"{i} AS [_db_src]", ROW]
        for c in plan_columns:
            ref = sql_ident(c) if c in cols else "NULL"
            if casts.get(c) == "float" and c in cols:
                ref = f"CAST({ref} AS FLOAT)"
            items.append(f"{ref} AS {sql_ident(c)}")
        if p["source_column"]:
            items.append(f"{sql_string(label)} AS {sql_ident(p['source_column'])}")
        parts.append(f"SELECT {', '.join(items)} FROM {table}")
    new_cols = list(plan_columns) + ([p["source_column"]] if p["source_column"] else [])
    select = ", ".join(sql_ident(c) for c in new_cols)
    sql = (f"SELECT ROW_NUMBER() OVER (ORDER BY [_db_src], {ROW}) AS {ROW}, {select}\nINTO {DST}\nFROM (\n"
           + "\n  UNION ALL\n".join("  " + part for part in parts) + "\n) AS u;")
    new_dtypes = dict(dtypes)
    for s in schemas:
        for c, t in zip(s["columns"], s["dtypes"]):
            new_dtypes.setdefault(c, t)
    if p["source_column"]:
        new_dtypes[p["source_column"]] = "object"
    return Piece([sql], new_cols, new_dtypes)


# ---------------------------------------------------------------------------
# Aggregation and windows
# ---------------------------------------------------------------------------

def _num(x: str) -> str:
    return f"CAST({x} AS FLOAT)"


def _is_bool(dtypes, column) -> bool:
    return str(dtypes.get(column) or "").lower() in ("bool", "boolean")


def _agg_sql(a, dtypes, total_sql, extra_inner, idx):
    func, col = a["func"], a.get("column")
    x = sql_ident(col) if col else None
    if func == "size":
        return "COUNT(*)"
    if func == "pct_rows":
        return f"CAST(100 AS FLOAT) * COUNT(*) / NULLIF(({total_sql}), 0)"
    if col and _is_bool(dtypes, col) and func in ("min", "max", "first", "last", "nunique"):
        x = f"CAST({x} AS INT)"
    if func == "count":
        return f"COUNT({x})"
    if func == "nunique":
        if _is_text(dtypes, col):
            return f"COUNT(DISTINCT HASHBYTES('SHA2_256', {x}))"
        return f"COUNT(DISTINCT {x})"
    if func == "sum":
        return f"COALESCE(SUM({x}), 0)"
    if func == "mean":
        return f"AVG({_num(x)})"
    if func in ("min", "max"):
        ref = f"{x} {BIN}" if _is_text(dtypes, col) else x
        return f"{func.upper()}({ref})"
    if func in ("std", "var"):
        return f"{'STDEV' if func == 'std' else 'VAR'}({x})"
    if func == "n_null":
        return f"COALESCE(SUM(CASE WHEN {x} IS NULL THEN 1 ELSE 0 END), 0)"
    if func == "pct_null":
        return f"CAST(100 AS FLOAT) * SUM(CASE WHEN {x} IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)"
    if func == "weighted_mean":
        w = sql_ident(a["weight"])
        ok = f"{x} IS NOT NULL AND {w} IS NOT NULL"
        return (f"SUM(CASE WHEN {ok} THEN {_num(x)} * {w} END) / "
                f"NULLIF(SUM(CASE WHEN {ok} THEN {_num(w)} END), 0)")
    if func == "median":
        name = f"[_db_med_{idx}]"
        extra_inner.append(("median", name, col))
        return f"MIN({name})"
    if func in ("first", "last"):
        name = f"[_db_pos_{idx}]"
        extra_inner.append((func, name, col))
        return f"MAX(CASE WHEN {ROW} = {name} THEN {x} END)"
    raise Unsupported(f"aggregation {func} has no SQL translation")


@handles("aggregate")
def _aggregate(step, state):
    from databroom.generators.emitters.pandas import _normalized_aggs
    columns, dtypes = _schema(step, state)
    p = step.params
    group = list(p["group_by"] or [])
    aggs = _normalized_aggs(step)
    partition = ("PARTITION BY " + ", ".join(i for g in group for i in _key(g, dtypes))) if group else ""
    extra_inner = []
    total_sql = f"SELECT COUNT(*) FROM {SRC}"
    exprs = [(a["alias"], _agg_sql(a, dtypes, total_sql, extra_inner, i)) for i, a in enumerate(aggs)]
    inner_items = ["*"]
    for kind, name, col in extra_inner:
        if kind == "median":
            inner_items.append(f"PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {sql_ident(col)}) OVER ({partition}) AS {name}")
        else:
            agg = "MIN" if kind == "first" else "MAX"
            inner_items.append(f"{agg}(CASE WHEN {sql_ident(col)} IS NOT NULL THEN {ROW} END) OVER ({partition}) AS {name}")
    source = f"(SELECT {', '.join(inner_items)} FROM {SRC}) AS t" if extra_inner else f"{SRC} AS t"
    key_items = []
    for g in group:
        key_items.append(f"MIN({sql_ident(g)}) AS {sql_ident(g)}" if _is_text(dtypes, g) else sql_ident(g))
    group_sql = ("\nGROUP BY " + ", ".join(i for g in group for i in _key(g, dtypes))) if group else ""
    first = f"MIN({ROW})" if group else "1"
    grouped = (f"SELECT {first} AS [_db_first], " + ", ".join(key_items + [f"{e} AS {sql_ident(a)}" for a, e in exprs])
               + f"\nFROM {source}{group_sql}")
    order = []
    for c in p["sort_by"] or []:
        order += [f"CASE WHEN {sql_ident(c)} IS NULL THEN 1 ELSE 0 END", sql_ident(c) + (" DESC" if p["descending"] else "")]
    order.append("[_db_first]")
    new_cols = group + [a["alias"] for a in aggs]
    sql = (f"SELECT ROW_NUMBER() OVER (ORDER BY {', '.join(order)}) AS {ROW}, "
           f"{', '.join(sql_ident(c) for c in new_cols)}\nINTO {DST}\nFROM ({grouped}) AS g;")
    new_dtypes = {g: dtypes.get(g) for g in group}
    for a in aggs:
        new_dtypes[a["alias"]] = dtypes.get(a["column"]) if a["func"] in ("min", "max", "first", "last") else "float64"
    return Piece([sql], new_cols, new_dtypes)


def _window_order(order_by, dtypes, reverse=False):
    items = []
    for o in order_by or []:
        ref = sql_ident(o)
        null_flag = f"CASE WHEN {ref} IS NULL THEN 1 ELSE 0 END"
        value = f"{ref} {BIN}" if _is_text(dtypes, o) else ref
        items += [null_flag + (" DESC" if reverse else ""), value + (" DESC" if reverse else "")]
    items.append(ROW + (" DESC" if reverse else ""))
    return ", ".join(items)


@handles("window")
def _window(step, state):
    from databroom.generators.emitters.pandas import window_params
    columns, dtypes = _schema(step, state)
    p = step.params
    func, min_periods, alias = window_params(step)
    col = p["column"]
    x = sql_ident(col)
    if _is_bool(dtypes, col):
        x = f"CAST({x} AS INT)"
    keys = [i for g in (p["group_by"] or []) for i in _key(g, dtypes)]
    part = ("PARTITION BY " + ", ".join(keys) + " ") if keys else ""
    order = _window_order(p["order_by"], dtypes)
    forward = p["direction"] == "forward"
    if func in ("sum", "mean", "median", "min", "max", "std", "var", "count", "size", "weighted_mean"):
        over = f"OVER ({part.strip()})"
        if func == "median":
            value = f"PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {x}) {over}"
        elif func == "weighted_mean":
            w = sql_ident(p["weight"])
            ok = f"{x} IS NOT NULL AND {w} IS NOT NULL"
            value = (f"SUM(CASE WHEN {ok} THEN {_num(x)} * {w} END) {over} / "
                     f"NULLIF(SUM(CASE WHEN {ok} THEN {_num(w)} END) {over}, 0)")
        else:
            agg = {"sum": f"COALESCE(SUM({x}) {over}, 0)", "mean": f"AVG({_num(x)}) {over}",
                   "min": f"MIN({x} {BIN if _is_text(dtypes, col) else ''}) {over}",
                   "max": f"MAX({x} {BIN if _is_text(dtypes, col) else ''}) {over}",
                   "std": f"STDEV({x}) {over}", "var": f"VAR({x}) {over}",
                   "count": f"COUNT({x}) {over}", "size": f"COUNT(*) {over}"}
            value = agg[func]
    elif func == "nunique":
        raise Unsupported("distinct counts over windows are not available in SQL Server")
    elif func in ("shift", "diff", "pct_change"):
        n = int(p["periods"])
        prev = f"{'LAG' if n >= 0 else 'LEAD'}({x}, {abs(n)}) OVER ({part}ORDER BY {order})"
        value = {"shift": prev, "diff": f"({x} - {prev})",
                 "pct_change": f"({_num(x)} / NULLIF({prev}, 0) - 1)"}[func]
    elif func in ("cumsum", "cummax", "cummin"):
        agg = {"cumsum": "SUM", "cummax": "MAX", "cummin": "MIN"}[func]
        ordering = _window_order(p["order_by"], dtypes, reverse=forward)
        value = (f"CASE WHEN {x} IS NULL THEN NULL ELSE {agg}({_num(x) if func == 'cumsum' else x}) "
                 f"OVER ({part}ORDER BY {ordering} ROWS UNBOUNDED PRECEDING) END")
    elif func == "cumcount":
        ordering = _window_order(p["order_by"], dtypes, reverse=forward)
        value = f"ROW_NUMBER() OVER ({part}ORDER BY {ordering}) - 1"
    elif func == "rank":
        null_flag = f"CASE WHEN {x} IS NULL THEN 1 ELSE 0 END"
        val = f"{x} {BIN}" if _is_text(dtypes, col) else x
        direction = " DESC" if p["descending"] else ""
        rpart = "PARTITION BY " + ", ".join(keys + [null_flag])
        tie = "PARTITION BY " + ", ".join(keys + _key(col, dtypes))
        method = p["rank_method"]
        if method == "min":
            r = f"RANK() OVER ({rpart} ORDER BY {val}{direction})"
        elif method == "dense":
            r = f"DENSE_RANK() OVER ({rpart} ORDER BY {val}{direction})"
        elif method == "first":
            r = f"ROW_NUMBER() OVER ({rpart} ORDER BY {val}{direction}, {order})"
        elif method == "max":
            r = f"(RANK() OVER ({rpart} ORDER BY {val}{direction}) + COUNT(*) OVER ({tie}) - 1)"
        else:
            r = f"(RANK() OVER ({rpart} ORDER BY {val}{direction}) + (COUNT(*) OVER ({tie}) - 1) / 2.0)"
        value = f"CASE WHEN {x} IS NULL THEN NULL ELSE CAST({r} AS FLOAT) END"
    else:  # rolling
        size = int(p["size"])
        frame = (f"ROWS BETWEEN CURRENT ROW AND {size - 1} FOLLOWING" if forward
                 else f"ROWS BETWEEN {size - 1} PRECEDING AND CURRENT ROW")
        op = func.split("_", 1)[1]
        agg = {"sum": f"SUM({_num(x)})", "mean": f"AVG({_num(x)})", "min": f"MIN({x})", "max": f"MAX({x})"}[op]
        over = f"OVER ({part}ORDER BY {order} {frame})"
        value = f"CASE WHEN COUNT({x}) {over} >= {int(min_periods)} THEN {agg} {over} END"
    new = columns if alias in columns else columns + [alias]
    new_dtypes = dict(dtypes)
    new_dtypes[alias] = "int64" if func in ("cumcount", "count", "size") else "float64"
    return Piece([_select(new, {alias: value})], new, new_dtypes)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

SUMMARY = ["check", "type", "columns", "n_rows", "n_failed", "pct_failed", "passed", "sum_abs_diff", "max_abs_diff"]


def _summary_sql(table, group_by, plans, dtypes, start_index=0):
    """UNION ALL of one grouped aggregate per check (check order, then group first appearance)."""
    parts = []
    for i, plan in enumerate(plans):
        flag = sql_ident(plan["flag"])
        mag = sql_ident(plan["magnitude"]) if plan.get("magnitude") else None
        keys = [i2 for g in group_by for i2 in _key(g, dtypes)]
        key_items = [f"MIN({sql_ident(g)}) AS {sql_ident(g)}" if _is_text(dtypes, g) else sql_ident(g)
                     for g in group_by]
        fails = f"SUM(CASE WHEN {flag} = 1 THEN 0 ELSE 1 END)"
        n_failed = f"COALESCE({fails}, 0)"
        pct = f"CAST(100 AS FLOAT) * {fails} / NULLIF(COUNT(*), 0)"
        passed = (f"CAST(CASE WHEN COALESCE({fails}, 0) = 0 OR (COUNT(*) > 0 AND "
                  f"CAST(100 AS FLOAT) * {fails} / COUNT(*) <= {plan['max_failed_pct']!r}) THEN 1 ELSE 0 END AS BIT)")
        sum_diff = f"CAST(COALESCE(SUM(ABS({mag})), 0) AS FLOAT)" if mag else "CAST(NULL AS FLOAT)"
        max_diff = f"CAST(MAX(ABS({mag})) AS FLOAT)" if mag else "CAST(NULL AS FLOAT)"
        items = [f"{start_index + i} AS [_db_check]", f"{'MIN(' + ROW + ')' if group_by else '0'} AS [_db_first]"] + key_items + [
            f"{sql_string(plan['name'])} AS [check]", f"{sql_string(plan['type'])} AS [type]",
            f"{sql_string(plan['columns'])} AS [columns]", "COUNT(*) AS [n_rows]", f"{n_failed} AS [n_failed]",
            f"{pct} AS [pct_failed]", f"{passed} AS [passed]", f"{sum_diff} AS [sum_abs_diff]",
            f"{max_diff} AS [max_abs_diff]"]
        sql = f"SELECT {', '.join(items)} FROM {table}"
        if keys:
            sql += f" GROUP BY {', '.join(keys)}"
        parts.append(sql)
    return parts


def _summary_statement(parts, group_by):
    cols = ", ".join(sql_ident(c) for c in list(group_by) + SUMMARY)
    return (f"SELECT ROW_NUMBER() OVER (ORDER BY [_db_check], [_db_first]) AS {ROW}, {cols}\nINTO {DST}\nFROM (\n"
            + "\n  UNION ALL\n".join("  " + part for part in parts) + "\n) AS s;")


@handles("validate")
def _validate(step, state):
    columns, dtypes = _schema(step, state)
    if not step.resolved:
        raise Unsupported("the validation plan was not recorded (re-run the pipeline)")
    p = step.params
    plans = step.resolved["plans"]
    exprs = {}
    new_cols = list(columns)
    new_dtypes = dict(dtypes)
    for plan in plans:
        special = plan.get("special")
        if special is None:
            printer = _printer(dtypes)
            value = printer.value(parse_expression(plan["expr"]))
        elif special["kind"] == "unique":
            cols = special["columns"]
            nulls = " OR ".join(f"{sql_ident(c)} IS NULL" for c in cols)
            part = ", ".join(i for c in cols for i in _key(c, dtypes))
            value = (f"CAST(CASE WHEN {nulls} THEN 1 WHEN COUNT(*) OVER (PARTITION BY {part}) = 1 THEN 1 "
                     f"ELSE 0 END AS BIT)")
        elif special["kind"] == "monotonic":
            col = sql_ident(special["column"])
            keys = [i for g in (special["group_by"] or []) for i in _key(g, dtypes)]
            part = ("PARTITION BY " + ", ".join(keys) + " ") if keys else ""
            prev = f"LAG({col}) OVER ({part}ORDER BY {_window_order(special['order_by'], dtypes)})"
            op = ("<" if special["strict"] else "<=") if special["decreasing"] else (">" if special["strict"] else ">=")
            value = (f"CAST(CASE WHEN {col} IS NULL OR {prev} IS NULL THEN 1 WHEN {col} {op} {prev} THEN 1 "
                     f"ELSE 0 END AS BIT)")
        else:
            cols, ocols = special["columns"], special["other_columns"]
            nulls = " OR ".join(f"t.{sql_ident(c)} IS NULL" for c in cols)
            conds = []
            for c, o in zip(cols, ocols):
                conds.append(_eq(f"t.{sql_ident(c)}", f"r.{sql_ident(o)}", _is_text(dtypes, c)))
            value = (f"CAST(CASE WHEN {nulls} THEN 1 WHEN EXISTS (SELECT 1 FROM {_dataset_table(special['other'])} "
                     f"AS r WHERE {' AND '.join(conds)}) THEN 1 ELSE 0 END AS BIT)")
        exprs[plan["flag"]] = value
        new_cols.append(plan["flag"])
        new_dtypes[plan["flag"]] = "bool"
        if plan.get("magnitude_expr"):
            exprs[plan["magnitude"]] = _printer(dtypes).value(parse_expression(plan["magnitude_expr"]))
            new_cols.append(plan["magnitude"])
            new_dtypes[plan["magnitude"]] = "float64"
    flags_table = f"#v{step.index}"
    flags_sql = _select(new_cols, exprs, qualifier="t.").replace(DST, flags_table)
    statements = [f"DROP TABLE IF EXISTS {flags_table};", flags_sql]
    if p["mode"] == "flag":
        statements.append(f"SELECT {_cols_sql(new_cols)}\nINTO {DST}\nFROM {flags_table};")
        return Piece(statements, new_cols, new_dtypes)
    if p["mode"] == "failures":
        cond = " AND ".join(f"{sql_ident(pl['flag'])} = 1" for pl in plans)
        statements.append(f"SELECT {_cols_sql(new_cols)}\nINTO {DST}\nFROM {flags_table}\nWHERE NOT ({cond});")
        return Piece(statements, new_cols, new_dtypes)
    group = list(p["group_by"] or [])
    statements.append(_summary_statement(_summary_sql(flags_table, group, plans, new_dtypes), group))
    out_dtypes = {g: dtypes.get(g) for g in group}
    out_dtypes.update({"check": "object", "type": "object", "columns": "object", "passed": "bool"})
    return Piece(statements, group + SUMMARY, out_dtypes)


@handles("reconcile")
def _reconcile(step, state):
    from databroom.generators.emitters.pandas import RECONCILE_KEY_PLANS, reconcile_keys, value_plans
    columns, dtypes = _schema(step, state)
    if not step.resolved:
        raise Unsupported("the reconciliation plan was not recorded (re-run the pipeline)")
    p = step.params
    keys, rkeys = reconcile_keys(step)
    compare = step.resolved["compare"]
    numeric = set(step.resolved["numeric"])
    other = step.resolved["other"]
    odt = dict(zip(other["columns"], other["dtypes"]))
    table = _dataset_table(p["other"])
    statements = []
    for src_table, k, dts, label in ((SRC, keys, dtypes, "the current data"), (table, rkeys, odt, "the other dataset")):
        notnull = " AND ".join(f"{sql_ident(c)} IS NOT NULL" for c in k)
        statements.append(f"IF EXISTS (SELECT 1 FROM {src_table} WHERE {notnull} GROUP BY {_group_keys(k, dts, '')} "
                          f"HAVING COUNT(*) > 1)\n    " + _throw(f"reconcile needs unique keys: {label} has duplicates"))
    cond = _key_cond(keys, rkeys, dtypes, odt)
    items = [f"COALESCE(l.{sql_ident(k)}, r.{sql_ident(rk)}) AS {sql_ident(k)}" for k, rk in zip(keys, rkeys)]
    status = (f"CASE WHEN l.{ROW} IS NULL THEN N'right_only' WHEN r.{ROW} IS NULL THEN N'left_only' "
              f"ELSE N'both' END")
    items.append(f"{status} AS [_status]")
    both = f"l.{ROW} IS NOT NULL AND r.{ROW} IS NOT NULL"
    out_cols = list(keys) + ["_status"]
    out_dtypes = {k: dtypes.get(k) for k in keys}
    out_dtypes["_status"] = "object"
    matches = []
    for c in compare:
        a, b = f"l.{sql_ident(c)}", f"r.{sql_ident(c)}"
        items += [f"{a} AS {sql_ident(c + '_left')}", f"{b} AS {sql_ident(c + '_right')}"]
        out_cols += [f"{c}_left", f"{c}_right"]
        out_dtypes[f"{c}_left"], out_dtypes[f"{c}_right"] = dtypes.get(c), odt.get(c)
        if c in numeric:
            diff = f"(CAST({a} AS FLOAT) - CAST({b} AS FLOAT))"
            items.append(f"{diff} AS {sql_ident(c + '_diff')}")
            out_cols.append(f"{c}_diff")
            out_dtypes[f"{c}_diff"] = "float64"
            limit = f"{float(p['tolerance'])!r} * ABS(CAST({b} AS FLOAT))" if p["relative"] else repr(float(p["tolerance"]))
            equal = f"ABS({diff}) <= {limit}"
        else:
            equal = _eq(a, b, _is_text(dtypes, c) or _is_text(odt, c))
        match = f"({both}) AND (({a} IS NULL AND {b} IS NULL) OR ({equal}))"
        matches.append(match)
        items.append(f"CAST(CASE WHEN {match} THEN 1 ELSE 0 END AS BIT) AS {sql_ident(c + '_match')}")
        out_cols.append(f"{c}_match")
        out_dtypes[f"{c}_match"] = "bool"
    all_match = " AND ".join([both] + [f"({m})" for m in matches])
    items.append(f"CAST(CASE WHEN {all_match} THEN 1 ELSE 0 END AS BIT) AS [_match]")
    out_cols.append("_match")
    out_dtypes["_match"] = "bool"
    order = f"CASE WHEN l.{ROW} IS NULL THEN 1 ELSE 0 END, l.{ROW}, r.{ROW}"
    detail_table = f"#r{step.index}"
    statements.append(f"DROP TABLE IF EXISTS {detail_table};")
    statements.append(f"SELECT ROW_NUMBER() OVER (ORDER BY {order}) AS {ROW}, {', '.join(items)}\n"
                      f"INTO {detail_table}\nFROM {SRC} AS l FULL OUTER JOIN {table} AS r ON {cond};")
    if p["mode"] == "detail":
        statements.append(f"SELECT {_cols_sql(out_cols)}\nINTO {DST}\nFROM {detail_table};")
        return Piece(statements, out_cols, out_dtypes)
    if p["mode"] == "mismatches":
        statements.append(f"SELECT {_cols_sql(out_cols)}\nINTO {DST}\nFROM {detail_table}\nWHERE [_match] = 0;")
        return Piece(statements, out_cols, out_dtypes)
    keys_table = f"#rk{step.index}"
    statements.append(f"DROP TABLE IF EXISTS {keys_table};")
    statements.append(f"SELECT *, CAST(CASE WHEN [_status] <> N'left_only' THEN 1 ELSE 0 END AS BIT) AS [__in_right], "
                      f"CAST(CASE WHEN [_status] <> N'right_only' THEN 1 ELSE 0 END AS BIT) AS [__in_left]\n"
                      f"INTO {keys_table}\nFROM {detail_table};")
    parts = _summary_sql(keys_table, [], RECONCILE_KEY_PLANS, out_dtypes)
    if compare:
        both_table = f"(SELECT * FROM {detail_table} WHERE [_status] = N'both') AS b"
        parts += _summary_sql(both_table, [], value_plans(step), out_dtypes, start_index=len(parts))
    statements.append(_summary_statement(parts, []))
    return Piece(statements, list(SUMMARY), {"check": "object", "type": "object", "columns": "object",
                                             "passed": "bool"})


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def assemble(pieces: List[Tuple[Step, Any]], state: EmitState) -> str:
    st = _st(state)
    current = "#s0"
    counter = 0
    blocks = []
    final_columns = None
    for step, piece in pieces:
        label = step.origin or step.function
        title = f"-- Step {step.index}: {label}" + (f" ({step.function})" if step.origin else "")
        if isinstance(piece, Unsupported):
            blocks.append(f"{title}\n" + _throw(f"{label} cannot be exported to SQL Server: {piece.reason}"))
            break
        if step.output:
            dst = f"#ds_{step.output}"
            st.setdefault("outputs", []).append((step.output, piece.columns))
        else:
            counter += 1
            dst = f"#s{counter}"
        statements = [s.replace(SRC, current).replace(DST, dst) for s in piece.statements]
        blocks.append(f"{title}\nDROP TABLE IF EXISTS {dst};\n" + "\n".join(statements))
        if not step.output:
            current = dst
            final_columns = piece.columns
    st["final"] = current
    st["final_columns"] = final_columns
    script = "\n\n".join(blocks)
    import re as _re
    st["temp_tables"] = ["#s0"] + list(dict.fromkeys(_re.findall(r"INTO (#\w+)", script)))
    return script


def source_options(filename, options) -> Dict[str, Any]:
    """Source table and row order expression for the template."""
    import os
    table = options.get("sql_source_table")
    if not table:
        stem = os.path.splitext(os.path.basename(str(filename or "source_table").replace("\\", "/")))[0]
        table = f"[dbo].{sql_ident(stem or 'source_table')}"
    order = options.get("sql_order_column")
    return {"source_table": table, "order_expr": sql_ident(order) if order else "(SELECT NULL)"}


def context(state: EmitState) -> Dict[str, Any]:
    st = _st(state)
    initial = st.get("initial") or []
    return {
        "initial_columns": ", ".join(sql_ident(c) for c in initial),
        "final_table": st.get("final", "#s0"),
        "final_columns": ", ".join(sql_ident(c) for c in (st.get("final_columns") or initial)),
        "outputs": [(alias, ", ".join(sql_ident(c) for c in cols)) for alias, cols in st.get("outputs", [])],
        "temp_tables": st.get("temp_tables", ["#s0"]),
    }
