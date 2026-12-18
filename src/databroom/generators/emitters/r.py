# databroom/generators/emitters/r.py
"""R / tidyverse emitter."""

import json
import math
import re
from typing import Any, List, Tuple

from databroom.generators.emitters import Emitter, EmitState, Step, Unsupported

TEMPLATE = "R_pipeline.R.j2"

emitter = Emitter("R")


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def ident(name: str) -> str:
    """Column name usable inside tidyverse verbs."""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", name or "") and name not in _R_RESERVED:
        return name
    escaped = (name or "").replace("\\", "\\\\").replace("`", "\\`")
    return f"`{escaped}`"


_R_RESERVED = {"if", "else", "repeat", "while", "function", "for", "next", "break", "TRUE", "FALSE",
               "NULL", "Inf", "NaN", "NA", "in"}


def string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def strings(values) -> str:
    return "c(" + ", ".join(string(v) for v in values) + ")"


def literal(value: Any) -> str:
    if value is None:
        return "NA"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return f"{value}L" if abs(value) < 2 ** 31 else repr(float(value))
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Inf" if value > 0 else "-Inf"
        return repr(value)
    if isinstance(value, str):
        return string(value)
    if isinstance(value, (list, tuple)):
        return "c(" + ", ".join(literal(v) for v in value) + ")"
    raise Unsupported(f"value {value!r} has no R literal")


# ---------------------------------------------------------------------------
# Original operations
# ---------------------------------------------------------------------------

@emitter.handles("remove_empty_cols")
def _remove_empty_cols(step: Step, state: EmitState):
    t = step.params["threshold"]
    # pandas: keep columns with at least int(threshold * n_rows) non-missing values
    return f"select(where(~ sum(!is.na(.x)) >= floor({t!r} * length(.x))))"


@emitter.handles("remove_empty_rows")
def _remove_empty_rows(step: Step, state: EmitState):
    t = step.params["threshold"]
    if step.columns_before is not None:
        needed = int(t * len(step.columns_before))
        return f"filter(rowSums(!is.na(pick(everything()))) >= {needed}L)"
    return f"filter(rowSums(!is.na(pick(everything()))) >= floor({t!r} * ncol(pick(everything()))))"


@emitter.handles("_transform_column_names")
def _transform_column_names(step: Step, state: EmitState):
    state.library("stringi")
    fn = ".x"
    if step.params["remove_accents"]:
        fn = f'stri_replace_all_regex(stri_trans_nfkd({fn}), "[^\\\\x00-\\\\x7F]", "")'
    if step.params["snake_case"]:
        fn = f'stri_replace_all_regex(stri_replace_all_fixed(tolower({fn}), " ", "_"), "[^a-z0-9_]", "")'
    return f"rename_with(~ {fn})"


@emitter.handles("_clean_text_values")
def _clean_text_values(step: Step, state: EmitState):
    state.library("stringi")
    fn = ".x"
    if step.params["remove_accents"]:
        fn = f'stri_replace_all_regex(stri_trans_nfkd({fn}), "[^\\\\x00-\\\\x7F]", "")'
    if step.params["snakecase"]:
        fn = f'stri_replace_all_regex(stri_trim_both(tolower({fn})), "\\\\s+", "_")'
    selection = "where(is.character)"
    if step.params.get("columns"):
        selection = f"all_of({strings(step.params['columns'])}) & where(is.character)"
    return f"mutate(across({selection}, ~ {fn}))"


@emitter.handles("rename_column")
def _rename_column(step: Step, state: EmitState):
    return f"rename({ident(step.params['new'])} = {ident(step.params['old'])})"


def _columns(step: Step) -> List[str]:
    cols = step.params["columns"]
    if isinstance(cols, str):
        cols = [c.strip() for c in cols.split(",") if c.strip()]
    return [str(c) for c in cols]


@emitter.handles("reorder_columns")
def _reorder_columns(step: Step, state: EmitState):
    return f"relocate(all_of({strings(_columns(step))}))"


@emitter.handles("drop_columns")
def _drop_columns(step: Step, state: EmitState):
    return f"select(-all_of({strings(_columns(step))}))"


@emitter.handles("keep_columns")
def _keep_columns(step: Step, state: EmitState):
    return f"select(all_of({strings(_columns(step))}))"


@emitter.handles("promote_headers")
def _promote_headers(step: Step, state: EmitState):
    state.library("janitor")
    row = step.params["row_index"] + 1
    remove = "TRUE" if step.params["drop_promoted_row"] else "FALSE"
    # pandas keeps the rows above the promoted one
    return f"row_to_names(row_number = {row}L, remove_row = {remove}, remove_rows_above = FALSE)"


@emitter.handles("remove_n_rows")
def _remove_n_rows(step: Step, state: EmitState):
    n = int(step.params["n"])
    if n == 0:
        return None
    if step.params["last"]:
        return f"slice_head(n = max(n() - {n}L, 0L))"
    return f"slice_tail(n = max(n() - {n}L, 0L))"


# ---------------------------------------------------------------------------
# Catalog operations
# ---------------------------------------------------------------------------

from databroom.core.expr.parser import parse_condition, parse_expression  # noqa: E402
from databroom.core.expr.printers import R_HELPERS, PrintUnsupported, RPrinter  # noqa: E402

R_OP_HELPERS = {
    "db_mode": (
        "db_mode <- function(x) {\n"
        "  v <- x[!is.na(x)]\n"
        "  if (length(v) == 0) return(x[NA_integer_])\n"
        "  u <- sort(unique(v), method = \"radix\")\n"
        "  u[which.max(tabulate(match(v, u)))]\n"
        "}"
    ),
    "db_zfill": (
        "db_zfill <- function(x, width) {\n"
        "  sign <- substr(x, 1, 1) %in% c(\"-\", \"+\")\n"
        "  body <- ifelse(sign, substring(x, 2), x)\n"
        "  out <- ifelse(sign, paste0(substr(x, 1, 1), str_pad(body, width - 1, pad = \"0\")),\n"
        "                str_pad(x, width, pad = \"0\"))\n"
        "  out[is.na(x)] <- NA_character_\n"
        "  out\n"
        "}"
    ),
    "db_strip": (
        "db_strip <- function(x, side = \"both\") {\n"
        "  ws <- \"[\\\\s\\\\x1c-\\\\x1f\\\\x85\\\\xa0]\"\n"
        "  if (side %in% c(\"both\", \"left\")) x <- str_remove(x, paste0(\"^\", ws, \"+\"))\n"
        "  if (side %in% c(\"both\", \"right\")) x <- str_remove(x, paste0(ws, \"+$\"))\n"
        "  x\n"
        "}"
    ),
    "db_check_cast": (
        "db_check_cast <- function(x, out, column, target) {\n"
        "  bad <- !is.na(x) & is.na(out)\n"
        "  if (any(bad)) stop(sprintf(\"Cannot convert %d value(s) of column '%s' to %s\", sum(bad), column, target))\n"
        "  out\n"
        "}"
    ),
    "db_to_number": (
        "db_to_number <- function(x, integer = FALSE) {\n"
        "  n <- if (is.character(x)) suppressWarnings(as.numeric(db_strip(x))) else as.numeric(x)\n"
        "  if (integer) n[!is.na(n) & n != floor(n)] <- NA_real_\n"
        "  n\n"
        "}"
    ),
    "db_parse_iso": (
        "db_parse_iso <- function(x) {\n"
        "  x <- db_strip(x)\n"
        "  out <- as.POSIXct(rep(NA_real_, length(x)), origin = \"1970-01-01\", tz = \"UTC\")\n"
        "  d <- !is.na(x) & grepl(\"^[0-9]{4}-[0-9]{2}-[0-9]{2}$\", x)\n"
        "  t <- !is.na(x) & grepl(\"^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(:[0-9]{2}(\\\\.[0-9]+)?)?$\", x)\n"
        "  out[d] <- as.POSIXct(x[d], format = \"%Y-%m-%d\", tz = \"UTC\")\n"
        "  out[t] <- ymd_hms(sub(\"T\", \" \", x[t]), truncated = 1, tz = \"UTC\", quiet = TRUE)\n"
        "  out\n"
        "}"
    ),
    "db_temporal_text": (
        "db_temporal_text <- function(x) {\n"
        "  only_dates <- all(format(x[!is.na(x)], \"%H:%M:%S\") == \"00:00:00\")\n"
        "  out <- format(x, if (only_dates) \"%Y-%m-%d\" else \"%Y-%m-%d %H:%M:%S\")\n"
        "  out[is.na(x)] <- NA_character_\n"
        "  out\n"
        "}"
    ),
}

R_OP_HELPERS["db_edit_cells"] = (
    "db_edit_cells <- function(df, column, rows, old, new) {\n"
    "  if (any(rows < 1L | rows > nrow(df))) {\n"
    "    bad <- rows[rows < 1L | rows > nrow(df)][1]\n"
    "    stop(sprintf(\"edit_cells: row %d does not exist (the data has %d rows)\", bad - 1L, nrow(df)))\n"
    "  }\n"
    "  x <- df[[column]]\n"
    "  current <- x[rows]\n"
    "  same <- (is.na(current) & is.na(old)) | (!is.na(current) & !is.na(old) & current == old)\n"
    "  same[is.na(same)] <- FALSE\n"
    "  if (!all(same)) {\n"
    "    stop(sprintf(\"edit_cells: row %d, column '%s' does not hold the expected value (the data changed before this step)\",\n"
    "                 rows[!same][1] - 1L, column))\n"
    "  }\n"
    "  x[rows] <- new\n"
    "  df[[column]] <- x\n"
    "  df\n"
    "}"
)

_OP_HELPER_DEPS = {"db_to_number": ["db_strip"], "db_parse_iso": ["db_strip"], "db_edit_cells": []}


def _helper(state: EmitState, name: str) -> None:
    for dep in _OP_HELPER_DEPS.get(name, []):
        _helper(state, dep)
    state.need(name)


def _r_dtypes(step: Step):
    if step.columns_before is None or step.dtypes_before is None:
        return {}
    return dict(zip(step.columns_before, step.dtypes_before))


def _expr(step: Step, state: EmitState, node, zero_division="null"):
    printer = RPrinter(_r_dtypes(step), zero_division)
    try:
        code = printer.print(node)
    except PrintUnsupported as exc:
        raise Unsupported(exc.reason) from None
    for name in printer.helpers:
        state.need(name)
    return code, printer.prechecks


def _vector(values) -> str:
    return "c(" + ", ".join(literal(v) for v in values) + ")"


def _is_temporal(step: Step, column: str) -> bool:
    return str(dict(zip(step.columns_before or [], step.dtypes_before or [])).get(column, "")).lower() \
        .startswith(("datetime", "date"))


@emitter.handles("select_columns")
def _select_columns(step, state):
    if not step.resolved and step.params.get("columns") and not step.params.get("dtypes")             and step.params.get("pattern") is None:
        step.resolved = {"columns": list(step.params["columns"])}
    if not step.resolved:
        raise Unsupported("the resolved column selection was not recorded (re-run the pipeline)")
    cols = strings(step.resolved["columns"])
    return f"select(all_of({cols}))" if step.params["mode"] == "keep" else f"select(-all_of({cols}))"


@emitter.handles("filter_rows")
def _filter(step, state):
    code, _ = _expr(step, state, parse_condition(step.params["where"]))
    state.need("db_bool")
    return f"filter(db_bool({code}))" if step.params["keep"] else f"filter(!db_bool({code}))"


@emitter.handles("derive")
def _derive(step, state):
    pieces = []
    for alias, text in step.params["expressions"].items():
        code, prechecks = _expr(step, state, parse_expression(text), step.params["zero_division"])
        for check in prechecks:
            pieces.append(RStatement(f"with(df, {check})"))
        pieces.append(f"mutate({ident(alias)} = {code})")
    return pieces


@emitter.handles("handle_missing")
def _missing(step, state):
    p = step.params
    columns = list(p["columns"]) if p["columns"] else step.schema_before()
    group = list(p["group_by"] or [])
    columns = [c for c in columns if c not in group]
    cols = strings(columns)
    strategy = p["strategy"]
    if strategy == "drop_any":
        return f"filter(!if_any(all_of({cols}), is.na))"
    if strategy == "drop_all":
        return f"filter(!if_all(all_of({cols}), is.na))"
    pieces = []
    if p["add_indicator"]:
        pieces.append(f"mutate(across(all_of({cols}), is.na, .names = {string('{.col}' + p['indicator_suffix'])}))")
    grouped = f"group_by(across(all_of({strings(group)})))" if group else None
    if strategy == "value":
        value = p["value"]
        lit = literal(value)
        if isinstance(value, str) and all(_is_temporal(step, c) for c in columns):
            lit = f'as.POSIXct({string(value)}, tz = "UTC")'
        pieces.append(f"mutate(across(all_of({cols}), ~ coalesce(.x, {lit})))")
        return pieces
    if strategy in ("mean", "median", "mode"):
        if strategy == "mode":
            _helper(state, "db_mode")
            fill = "db_mode(.x)"
        else:
            fill = f"{strategy}(.x, na.rm = TRUE)"
        if grouped:
            pieces.append(grouped)
        pieces.append(f"mutate(across(all_of({cols}), ~ coalesce(.x, {fill})))")
        if grouped:
            pieces.append("ungroup()")
        return pieces
    # ffill / bfill
    direction = "down" if strategy == "ffill" else "up"
    order = list(p["order_by"] or [])
    if order:
        pieces.append("mutate(.db_row = row_number())")
        pieces.append(f"arrange({', '.join(ident(o) for o in order)})")
    if grouped:
        pieces.append(grouped)
    pieces.append(f"fill(all_of({cols}), .direction = {string(direction)})")
    if grouped:
        pieces.append("ungroup()")
    if order:
        pieces.append("arrange(.db_row)")
        pieces.append("select(-.db_row)")
    return pieces


@emitter.handles("drop_duplicates")
def _dups(step, state):
    p = step.params
    subset = list(p["subset"]) if p["subset"] else step.schema_before()
    keep = p["keep"]
    pieces = ["mutate(.db_row = row_number())"]
    order = [ident(o) for o in (p["order_by"] or [])]
    if order:
        pieces.append(f"arrange({', '.join(order + ['.db_row'])})")
    pieces.append(f"group_by(across(all_of({strings(subset)})))")
    cond = {"first": "row_number() == 1L", "last": "row_number() == n()", "none": "n() == 1L"}[keep]
    pieces += [f"filter({cond})", "ungroup()", "arrange(.db_row)", "select(-.db_row)"]
    return pieces


def _r_repl(repl: str) -> str:
    """Python replacement -> stringr replacement (\\1 back-references, literal $)."""
    import re as _re
    repl = _re.sub(r"\\g<(\d+)>", r"\\\1", repl)
    return repl


@emitter.handles("transform_text")
def _text_op(step, state):
    from databroom.core.backends.common import normalize_text_steps
    fn = ".x"
    for s in normalize_text_steps(step.params["steps"]):
        op = s["op"]
        if op in ("strip", "lstrip", "rstrip"):
            _helper(state, "db_strip")
            side = {"strip": "both", "lstrip": "left", "rstrip": "right"}[op]
            fn = f"db_strip({fn}, {string(side)})"
        elif op == "lower":
            fn = f"tolower({fn})"
        elif op == "upper":
            fn = f"toupper({fn})"
        elif op == "remove_accents":
            state.library("stringi")
            fn = f'stri_replace_all_regex(stri_trans_nfkd({fn}), "[^\\\\x00-\\\\x7F]", "")'
        elif op == "collapse_spaces":
            fn = f'str_replace_all({fn}, "\\\\s+", " ")'
        elif op == "replace":
            if s["regex"]:
                fn = f"str_replace_all({fn}, regex({string(s['pattern'])}), {string(_r_repl(s['repl']))})"
            else:
                repl = s["repl"].replace("\\", "\\\\").replace("$", "\\$")
                fn = f"str_replace_all({fn}, fixed({string(s['pattern'])}), {string(repl)})"
        elif op == "zfill":
            _helper(state, "db_zfill")
            fn = f"db_zfill({fn}, {s['width']})"
    return f"mutate(across(all_of({strings(step.params['columns'])}), ~ {fn}))"


@emitter.handles("replace_values")
def _replace(step, state):
    p = step.params
    if not step.resolved or step.resolved.get("has_dates"):
        raise Unsupported("the resolved replacement pairs were not recorded or contain dates")
    pieces = []
    for col, pairs in step.resolved["pairs"].items():
        if p["match"] == "exact":
            cases = ", ".join(f"{literal(o)} ~ {literal(n)}" for o, n in pairs)
            if p["unmapped"] == "keep":
                default = ".x"
            elif p["unmapped"] == "null":
                default = "NA"
            else:
                default = f"if_else(is.na(.x), NA, {literal(p['default'])})"
            fn = f"case_match(.x, {cases}, .default = {default})"
        else:
            fn = ".x"
            for old, new in pairs:
                if p["match"] == "regex":
                    fn = f"str_replace_all({fn}, regex({string(old)}), {string(_r_repl(new))})"
                else:
                    repl = new.replace("\\", "\\\\").replace("$", "\\$")
                    fn = f"str_replace_all({fn}, fixed({string(old)}), {string(repl)})"
        pieces.append(f"mutate(across(all_of({strings([col])}), ~ {fn}))")
    return pieces


@emitter.handles("edit_cells")
def _edit_cells(step, state):
    _helper(state, "db_edit_cells")
    by_column = {}
    for e in step.params["edits"]:
        by_column.setdefault(e["column"], []).append(e)
    pieces = []
    for column, items in by_column.items():
        rows = "c(" + ", ".join(f"{e['row'] + 1}L" for e in items) + ")"
        if _is_temporal(step, column):
            _helper(state, "db_parse_iso")
            old = "db_parse_iso(" + _edit_strings([e["old"] for e in items]) + ")"
            new = "db_parse_iso(" + _edit_strings([e["new"] for e in items]) + ")"
        else:
            old = _edit_vector([e["old"] for e in items])
            new = _edit_vector([e["new"] for e in items])
        pieces.append(f"db_edit_cells({string(column)}, {rows}, {old}, {new})")
    return pieces


def _edit_strings(values) -> str:
    return "c(" + ", ".join("NA_character_" if v is None else string(v) for v in values) + ")"


def _edit_vector(values) -> str:
    """R vector of edit values; NA takes the type of the other values."""
    present = [v for v in values if v is not None]
    if not present:
        return "c(" + ", ".join("NA" for _ in values) + ")"
    if any(isinstance(v, float) for v in present) and not any(isinstance(v, (bool, str)) for v in present):
        return "c(" + ", ".join("NA_real_" if v is None else repr(float(v)) for v in values) + ")"
    return "c(" + ", ".join(literal(v) for v in values) + ")"


@emitter.handles("cast_types")
def _cast(step, state):
    p = step.params
    dtypes = _r_dtypes(step)
    exprs = []
    for col, target in p["types"].items():
        dtype = str(dtypes.get(col, "")).lower()
        c = ident(col)
        if target in ("int", "float"):
            _helper(state, "db_to_number")
            out = f"db_to_number({c}, integer = {'TRUE' if target == 'int' else 'FALSE'})"
        elif target == "str":
            if dtype.startswith(("datetime", "date")):
                _helper(state, "db_temporal_text")
                out = f"db_temporal_text({c})"
            elif dtype in ("bool", "boolean"):
                out = f'if_else({c}, "True", "False")'
            elif dtype.startswith(("int", "uint")):
                out = f"format({c}, scientific = FALSE, trim = TRUE)"
                out = f"if_else(is.na({c}), NA_character_, {out})"
            elif dtype in ("object", "string", "str") or dtype.startswith("string"):
                out = f"as.character({c})"
            else:
                raise Unsupported("converting decimal numbers to text follows Python's float repr, "
                                  "which R does not reproduce")
        elif target == "bool":
            if dtype in ("bool", "boolean"):
                out = c
            elif dtype in ("object", "string", "str"):
                from databroom.core.backends.common import FALSE_STRINGS, TRUE_STRINGS
                _helper(state, "db_strip")
                low = f"tolower(db_strip({c}))"
                out = (f"case_when({low} %in% {_vector(sorted(TRUE_STRINGS))} ~ TRUE, "
                       f"{low} %in% {_vector(sorted(FALSE_STRINGS))} ~ FALSE, .default = NA)")
            else:
                out = f"case_when({c} == 1 ~ TRUE, {c} == 0 ~ FALSE, .default = NA)"
        elif target in ("date", "datetime"):
            fmt = (p["formats"] or {}).get(col)
            if dtype.startswith(("datetime", "date")):
                out = f'as.POSIXct({c}, tz = "UTC")'
            elif fmt:
                out = f'as.POSIXct({c}, format = {string(fmt)}, tz = "UTC")'
            else:
                _helper(state, "db_parse_iso")
                out = f"db_parse_iso({c})"
            if target == "date":
                out = f'as.POSIXct(as.Date({out}), tz = "UTC")'
        else:
            out = f"as.factor({c})"
        if p["errors"] == "raise":
            _helper(state, "db_check_cast")
            out = f"db_check_cast({c}, {out}, {string(col)}, {string(target)})"
        exprs.append(f"{c} = {out}")
    return f"mutate({', '.join(exprs)})"


@emitter.handles("rename_columns")
def _rename_many(step, state):
    items = ", ".join(f"{ident(new)} = {ident(old)}" for old, new in step.params["mapping"].items())
    return f"rename({items})"


@emitter.handles("sort_rows")
def _sort(step, state):
    from databroom.core.ops.structure import _descending
    p = step.params
    by = list(p["by"])
    keys = []
    for col, desc in zip(by, _descending(by, p["descending"])):
        if not p["nulls_last"]:
            keys.append(f"!is.na({ident(col)})")
        keys.append(f"desc({ident(col)})" if desc else ident(col))
    return f"arrange({', '.join(keys)})"


@emitter.handles("add_row_index")
def _row_index(step, state):
    name, offset = step.params["name"], int(step.params["offset"])
    return f"mutate({ident(name)} = row_number() - 1L + {offset}L, .before = 1)"


@emitter.handles("one_hot")
def _one_hot(step, state):
    if not step.resolved:
        raise Unsupported("the categories were not recorded (re-run the pipeline)")
    p = step.params
    exprs = []
    for col in p["columns"]:
        if _is_temporal(step, col):
            raise Unsupported("one_hot on date columns is not exported")
        for value, name in zip(step.resolved["categories"][col], step.resolved["names"][col]):
            flag = f"coalesce({ident(col)} == {literal(value)}, FALSE)"
            exprs.append(f"{ident(name)} = {'as.integer(' + flag + ')' if p['dtype'] == 'int' else flag}")
    return [f"mutate({', '.join(exprs)})", f"select(-all_of({strings(p['columns'])}))"]


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

R_OP_HELPERS["db_check_unique"] = (
    "db_check_unique <- function(x, keys, what) {\n"
    "  k <- x[complete.cases(x[keys]), keys, drop = FALSE]\n"
    "  if (anyDuplicated(k)) stop(sprintf(\"Join validation failed: %s has duplicated keys\", what))\n"
    "  invisible(TRUE)\n"
    "}"
)
R_OP_HELPERS["db_join_rows"] = (
    "db_join_rows <- function(x, y, xk, yk, how) {\n"
    "  if (how == \"cross\") return(as.numeric(nrow(x)) * nrow(y))\n"
    "  if (how %in% c(\"semi\", \"anti\")) return(nrow(x))\n"
    "  cx <- x[complete.cases(x[xk]), xk, drop = FALSE] %>% count(across(everything()), name = \".nx\")\n"
    "  cy <- y[complete.cases(y[yk]), yk, drop = FALSE] %>% count(across(everything()), name = \".ny\")\n"
    "  m <- inner_join(cx, cy, by = setNames(yk, xk))\n"
    "  matched <- sum(as.numeric(m$.nx) * m$.ny)\n"
    "  lo <- nrow(x) - sum(m$.nx); ro <- nrow(y) - sum(m$.ny)\n"
    "  matched + (if (how %in% c(\"left\", \"outer\")) lo else 0) + (if (how %in% c(\"right\", \"outer\")) ro else 0)\n"
    "}"
)


@emitter.handles("join")
def _join(step, state):
    from databroom.core.ops.integration import output_plan
    p = step.params
    if not step.resolved:
        raise Unsupported("the other dataset's schema was not recorded (re-run the pipeline)")
    how = p["how"]
    other = f"datasets[[{string(p['other'])}]]"
    if how == "cross":
        lk, rk = [], []
    elif p["on"]:
        lk, rk = list(p["on"]), list(p["on"])
    else:
        lk, rk = list(p["left_on"]), list(p["right_on"])
    left_cols = step.schema_before()
    mapping, coalesce = output_plan(left_cols, step.resolved["other"]["columns"], rk, p["on"], how,
                                    p["suffix"], p["indicator"])
    pieces = []
    if p["validate"] in ("1:1", "1:m") and lk:
        _helper(state, "db_check_unique")
        pieces.append(RStatement(f'db_check_unique(df, {strings(lk)}, "the current data")'))
    if p["validate"] in ("1:1", "m:1") and rk:
        _helper(state, "db_check_unique")
        pieces.append(RStatement(f'db_check_unique({other}, {strings(rk)}, "the other dataset")'))
    if p["max_rows"] is not None:
        _helper(state, "db_join_rows")
        pieces.append(RStatement(
            f'if (db_join_rows(df, {other}, {strings(lk)}, {strings(rk)}, {string(how)}) > {p["max_rows"]}) '
            f'stop("The join would produce more than max_rows={p["max_rows"]} rows")'))
    by = "join_by(" + ", ".join(f"{ident(a)} == {ident(b)}" for a, b in zip(lk, rk)) + ")"
    # Right columns renamed to their output names (keys handled by dplyr)
    renames = {c: n for c, n in mapping.items() if c != n}
    y = f"{other} %>% mutate(.db_r = row_number())"
    if not coalesce and how not in ("semi", "anti", "cross"):
        # keep a copy of the right keys (pandas keeps both key columns)
        y += " %>% mutate(" + ", ".join(f"{ident('.db_key_' + str(i))} = {ident(k)}" for i, k in enumerate(rk)) + ")"
    if renames and how not in ("semi", "anti"):
        safe = {c: n for c, n in renames.items() if c not in rk}
        if safe:
            y += " %>% rename(" + ", ".join(f"{ident(n)} = {ident(c)}" for c, n in safe.items()) + ")"
    pieces.append(RStatement(f".db_y <- {y}"))
    pieces.append("mutate(.db_l = row_number())")
    if how in ("semi", "anti"):
        pieces.append(f'{how}_join(.db_y, by = {by}, na_matches = "never")')
        pieces.append("select(-.db_l)")
        return pieces
    if how == "cross":
        pieces.append("cross_join(.db_y)")
    else:
        verb = {"inner": "inner_join", "left": "left_join", "right": "right_join", "outer": "full_join"}[how]
        pieces.append(f'{verb}(.db_y, by = {by}, na_matches = "never", relationship = "many-to-many")')
    if how == "right":
        pieces.append("arrange(.db_r, .db_l)")
    else:
        pieces.append("arrange(is.na(.db_l), .db_l, .db_r)")
    if p["indicator"]:
        pieces.append(f'mutate({ident(p["indicator"])} = case_when(is.na(.db_l) ~ "right_only", '
                      f'is.na(.db_r) ~ "left_only", .default = "both"))')
    if not coalesce and how != "cross":
        restore = ", ".join(f"{ident(mapping[k])} = {ident('.db_key_' + str(i))}" for i, k in enumerate(rk))
        pieces.append(f"mutate({restore})")
    final = left_cols + list(mapping.values()) + ([p["indicator"]] if p["indicator"] else [])
    pieces.append(f"select(all_of({strings(final)}))")
    return pieces


@emitter.handles("concat")
def _concat(step, state):
    p = step.params
    if not step.resolved:
        raise Unsupported("the datasets' schema was not recorded (re-run the pipeline)")
    others = ", ".join(f"{ident(a)} = datasets[[{string(a)}]]" for a in p["others"])
    if p["how"] == "horizontal":
        return f"bind_cols({', '.join(['df'] + [f'datasets[[{string(a)}]]' for a in p['others']])})"
    columns, casts = step.resolved["plan"]
    pieces = []
    if p["align"] == "strict":
        for a in p["others"]:
            pieces.append(RStatement(
                f'if (!setequal(names(df), names(datasets[[{string(a)}]]))) stop("concat: dataset {a} has different columns")'))
    bind = f"bind_rows(main = df, {others}"
    if p["source_column"]:
        bind += f", .id = {string(p['source_column'])})"
        pieces.append(RStatement(f"df <- {bind}"))
        pieces.append(f"relocate({ident(p['source_column'])}, .after = last_col())")
    else:
        pieces.append(RStatement(f"df <- {bind})"))
    pieces.append(f"select(all_of({strings(list(columns) + ([p['source_column']] if p['source_column'] else []))}))")
    return pieces


# ---------------------------------------------------------------------------
# Aggregation and windows
# ---------------------------------------------------------------------------

R_OP_HELPERS.update({
    "db_min": ("db_min <- function(x) {\n  v <- x[!is.na(x)]\n  if (!length(v)) return(x[NA_integer_])\n"
               "  sort(v, method = \"radix\")[1]\n}"),
    "db_max": ("db_max <- function(x) {\n  v <- x[!is.na(x)]\n  if (!length(v)) return(x[NA_integer_])\n"
               "  sort(v, method = \"radix\", decreasing = TRUE)[1]\n}"),
    "db_wmean": ("db_wmean <- function(x, w) {\n  ok <- !is.na(x) & !is.na(w)\n  d <- sum(w[ok])\n"
                 "  if (d == 0) NA_real_ else sum(x[ok] * w[ok]) / d\n}"),
    "db_cum": ("db_cum <- function(x, f, forward = FALSE) {\n  x <- as.numeric(x)\n  if (forward) x <- rev(x)\n"
               "  fill <- switch(f, sum = 0, max = -Inf, min = Inf)\n"
               "  out <- switch(f, sum = cumsum(ifelse(is.na(x), fill, x)), max = cummax(ifelse(is.na(x), fill, x)),\n"
               "                min = cummin(ifelse(is.na(x), fill, x)))\n"
               "  out[is.na(x)] <- NA_real_\n  if (forward) rev(out) else out\n}"),
    "db_roll": ("db_roll <- function(x, n, f, minp, forward = FALSE) {\n  x <- as.numeric(x); k <- length(x)\n"
                "  out <- rep(NA_real_, k)\n  for (i in seq_len(k)) {\n"
                "    idx <- if (forward) i:min(k, i + n - 1) else max(1, i - n + 1):i\n"
                "    v <- x[idx]; v <- v[!is.na(v)]\n    if (length(v) >= minp) out[i] <- f(v)\n  }\n  out\n}"),
    "db_rank": ("db_rank <- function(x, method, descending = FALSE) {\n"
                "  key <- if (descending) -xtfrm(x) else xtfrm(x)\n"
                "  if (method == \"dense\") return(as.numeric(dense_rank(key)))\n"
                "  r <- rank(key, ties.method = method, na.last = \"keep\")\n  as.numeric(r)\n}"),
})

_SUMMARY = {
    "count": "sum(!is.na({x}))", "size": "n()", "nunique": "n_distinct({x}, na.rm = TRUE)",
    "sum": "sum({x}, na.rm = TRUE)", "mean": "mean({x}, na.rm = TRUE)", "median": "median({x}, na.rm = TRUE)",
    "std": "sd({x}, na.rm = TRUE)", "var": "var({x}, na.rm = TRUE)", "first": "first({x}, na_rm = TRUE)",
    "last": "last({x}, na_rm = TRUE)", "n_null": "sum(is.na({x}))", "pct_null": "mean(is.na({x})) * 100",
    "pct_rows": "n() / first(.db_total) * 100",
}


def _summary(func, column, weight, state):
    x = ident(column) if column else ""
    if func in ("min", "max"):
        _helper(state, f"db_{func}")
        return f"db_{func}({x})"
    if func == "weighted_mean":
        _helper(state, "db_wmean")
        return f"db_wmean({x}, {ident(weight)})"
    return _SUMMARY[func].format(x=x)


@emitter.handles("aggregate")
def _aggregate(step, state):
    from databroom.generators.emitters.pandas import _normalized_aggs
    p = step.params
    group = list(p["group_by"] or [])
    aggs = _normalized_aggs(step)
    pieces = ["mutate(.db_row = row_number(), .db_total = n())"]
    if group:
        pieces.append(f"group_by(across(all_of({strings(group)})))")
    items = [".db_first = min(.db_row)"] + [f"{ident(a['alias'])} = {_summary(a['func'], a['column'], a['weight'], state)}"
                                           for a in aggs]
    pieces.append(f"summarise({', '.join(items)}, .groups = \"drop\")")
    pieces.append("arrange(.db_first)")
    if p["sort_by"]:
        keys = ", ".join(f"desc({ident(c)})" if p["descending"] else ident(c) for c in p["sort_by"])
        pieces.append(f"arrange({keys})")
    pieces.append(f"select(all_of({strings(group + [a['alias'] for a in aggs])}))")
    return pieces


@emitter.handles("window")
def _window(step, state):
    from databroom.generators.emitters.pandas import window_params
    p = step.params
    func, min_periods, alias = window_params(step)
    x = ident(p["column"])
    forward = p["direction"] == "forward"
    if func in ("sum", "mean", "median", "min", "max", "std", "var", "count", "size", "nunique", "weighted_mean"):
        value = _summary(func, p["column"], p["weight"], state)
    elif func == "shift":
        n = int(p["periods"])
        value = f"lag({x}, {n})" if n >= 0 else f"lead({x}, {-n})"
    elif func == "diff":
        value = f"({x} - lag({x}, {int(p['periods'])}))"
    elif func == "pct_change":
        prev = f"lag({x}, {int(p['periods'])})"
        value = f"if_else({prev} == 0, NA_real_, {x} / {prev} - 1)"
    elif func in ("cumsum", "cummax", "cummin"):
        _helper(state, "db_cum")
        value = f"db_cum({x}, {string(func[3:])}, forward = {'TRUE' if forward else 'FALSE'})"
    elif func == "cumcount":
        value = "n() - row_number()" if forward else "row_number() - 1L"
    elif func == "rank":
        _helper(state, "db_rank")
        value = f"db_rank({x}, {string(p['rank_method'])}, descending = {'TRUE' if p['descending'] else 'FALSE'})"
    else:
        _helper(state, "db_roll")
        value = f"db_roll({x}, {int(p['size'])}, {func.split('_', 1)[1]}, {int(min_periods)}, " \
                f"forward = {'TRUE' if forward else 'FALSE'})"
    pieces = ["mutate(.db_row = row_number())"]
    if p["order_by"]:
        pieces.append(f"arrange({', '.join(ident(o) for o in p['order_by'])})")
    if p["group_by"]:
        pieces.append(f"group_by(across(all_of({strings(p['group_by'])})))")
    pieces.append(f"mutate({ident(alias)} = {value})")
    if p["group_by"]:
        pieces.append("ungroup()")
    pieces += ["arrange(.db_row)", "select(-.db_row)"]
    return pieces


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

R_OP_HELPERS.update({
    "db_summary": (
        "db_summary <- function(frame, group_by, checks) {\n"
        "  frame <- mutate(frame, .db_pos = row_number())\n"
        "  out <- lapply(checks, function(ck) {\n"
        "    g <- if (length(group_by)) group_by(frame, across(all_of(group_by))) else frame\n"
        "    mag <- if (is.null(ck$magnitude)) rep(NA_real_, nrow(frame)) else abs(as.numeric(frame[[ck$magnitude]]))\n"
        "    g <- mutate(g, .db_fail = !.data[[ck$flag]], .db_mag = mag[.db_pos])\n"
        "    s <- summarise(g, .db_first = min(.db_pos, Inf), n_rows = n(), n_failed = sum(.db_fail),\n"
        "                   sum_abs_diff = if (is.null(ck$magnitude)) NA_real_ else sum(.db_mag, na.rm = TRUE),\n"
        "                   max_abs_diff = if (is.null(ck$magnitude) || all(is.na(.db_mag))) NA_real_ else max(.db_mag, na.rm = TRUE),\n"
        "                   .groups = \"drop\")\n"
        "    s <- arrange(s, .db_first)\n"
        "    mutate(s, check = ck$name, type = ck$type, columns = ck$columns,\n"
        "           pct_failed = if_else(n_rows > 0, n_failed / n_rows * 100, NA_real_),\n"
        "           passed = n_failed == 0 | (n_rows > 0 & coalesce(pct_failed <= ck$max_failed_pct, FALSE)))\n"
        "  })\n"
        "  bind_rows(out) %>% select(all_of(c(group_by, \"check\", \"type\", \"columns\", \"n_rows\", \"n_failed\",\n"
        "                                      \"pct_failed\", \"passed\", \"sum_abs_diff\", \"max_abs_diff\")))\n"
        "}"
    ),
    "db_reconcile": (
        "db_reconcile <- function(x, y, keys, rkeys, compare, numeric, tol, relative) {\n"
        "  xk <- x %>% mutate(.db_l = row_number()) %>% select(all_of(keys), .db_l, all_of(compare))\n"
        "  yk <- y %>% mutate(.db_r = row_number()) %>% select(all_of(rkeys), .db_r, all_of(compare))\n"
        "  names(yk)[seq_along(rkeys)] <- keys\n"
        "  for (c in compare) { xk <- rename(xk, !!paste0(c, \"_left\") := !!c); yk <- rename(yk, !!paste0(c, \"_right\") := !!c) }\n"
        "  d <- full_join(xk, yk, by = keys, na_matches = \"never\", relationship = \"one-to-one\") %>%\n"
        "    arrange(is.na(.db_l), .db_l, .db_r) %>%\n"
        "    mutate(`_status` = case_when(is.na(.db_l) ~ \"right_only\", is.na(.db_r) ~ \"left_only\", .default = \"both\"))\n"
        "  out <- d %>% select(all_of(keys), `_status`)\n"
        "  all_match <- d$`_status` == \"both\"\n"
        "  for (c in compare) {\n"
        "    a <- d[[paste0(c, \"_left\")]]; b <- d[[paste0(c, \"_right\")]]\n"
        "    out[[paste0(c, \"_left\")]] <- a; out[[paste0(c, \"_right\")]] <- b\n"
        "    if (c %in% numeric) {\n"
        "      diff <- as.numeric(a) - as.numeric(b)\n"
        "      out[[paste0(c, \"_diff\")]] <- diff\n"
        "      limit <- if (relative) tol * abs(as.numeric(b)) else tol\n"
        "      m <- coalesce(abs(diff) <= limit, FALSE)\n"
        "    } else {\n"
        "      m <- coalesce(a == b, FALSE)\n"
        "    }\n"
        "    m <- (m | (is.na(a) & is.na(b))) & d$`_status` == \"both\"\n"
        "    out[[paste0(c, \"_match\")]] <- m\n"
        "    all_match <- all_match & m\n"
        "  }\n"
        "  out$`_match` <- all_match\n"
        "  out\n"
        "}"
    ),
})


def _r_list(plans):
    items = []
    for p in plans:
        mag = string(p["magnitude"]) if p.get("magnitude") else "NULL"
        items.append(f"list(name = {string(p['name'])}, type = {string(p['type'])}, columns = {string(p['columns'])}, "
                     f"flag = {string(p['flag'])}, magnitude = {mag}, max_failed_pct = {p['max_failed_pct']!r})")
    return "list(" + ", ".join(items) + ")"


@emitter.handles("validate")
def _validate(step, state):
    if not step.resolved:
        raise Unsupported("the validation plan was not recorded (re-run the pipeline)")
    p = step.params
    plans = step.resolved["plans"]
    lines = [".db_t <- df"]
    for plan in plans:
        special = plan.get("special")
        flag = ident(plan["flag"])
        if special is None:
            code, _ = _expr(step, state, parse_expression(plan["expr"]))
            state.need("db_bool")
            lines.append(f".db_t <- .db_t %>% mutate({flag} = db_bool({code}))")
        elif special["kind"] == "unique":
            cols = strings(special["columns"])
            lines.append(f".db_t <- .db_t %>% group_by(across(all_of({cols}))) %>% "
                         f"mutate({flag} = n() == 1L | if_any(all_of({cols}), is.na)) %>% ungroup()")
        elif special["kind"] == "monotonic":
            col = ident(special["column"])
            op = ("<" if special["strict"] else "<=") if special["decreasing"] else (">" if special["strict"] else ">=")
            chain = ".db_t %>% mutate(.db_row = row_number())"
            if special["order_by"]:
                chain += f" %>% arrange({', '.join(ident(o) for o in special['order_by'])})"
            if special["group_by"]:
                chain += f" %>% group_by(across(all_of({strings(special['group_by'])})))"
            chain += (f" %>% mutate(.db_prev = lag({col}), {flag} = coalesce({col} {op} .db_prev, FALSE) | "
                      f"is.na({col}) | is.na(.db_prev))")
            if special["group_by"]:
                chain += " %>% ungroup()"
            chain += " %>% arrange(.db_row) %>% select(-.db_row, -.db_prev)"
            lines.append(f".db_t <- {chain}")
        else:
            cols, ocols = special["columns"], special["other_columns"]
            by = "join_by(" + ", ".join(f"{ident(a)} == {ident(b)}" for a, b in zip(cols, ocols)) + ")"
            lines.append(f".db_ref <- datasets[[{string(special['other'])}]] %>% "
                         f"filter(if_all(all_of({strings(ocols)}), ~ !is.na(.x))) %>% "
                         f"distinct(across(all_of({strings(ocols)}))) %>% mutate(.db_hit = TRUE)")
            lines.append(f".db_t <- .db_t %>% left_join(.db_ref, by = {by}, na_matches = \"never\") %>% "
                         f"mutate({flag} = coalesce(.db_hit, FALSE) | if_any(all_of({strings(cols)}), is.na)) %>% "
                         f"select(-.db_hit)")
        if plan.get("magnitude_expr"):
            code, _ = _expr(step, state, parse_expression(plan["magnitude_expr"]))
            lines.append(f".db_t <- .db_t %>% mutate({ident(plan['magnitude'])} = {code})")
    flags = " & ".join(ident(pl["flag"]) for pl in plans)
    target = f"datasets[[{string(step.output)}]]" if step.output else "df"
    if p["mode"] == "flag":
        lines.append(f"{target} <- .db_t")
    elif p["mode"] == "failures":
        lines.append(f"{target} <- .db_t %>% filter(!({flags}))")
    else:
        _helper(state, "db_summary")
        lines.append(f"{target} <- db_summary(.db_t, {strings(p['group_by'] or [])}, {_r_list(plans)})")
    return [RStatement("\n".join(lines))]


@emitter.handles("reconcile")
def _reconcile(step, state):
    from databroom.generators.emitters.pandas import RECONCILE_KEY_PLANS, reconcile_keys, value_plans
    if not step.resolved:
        raise Unsupported("the reconciliation plan was not recorded (re-run the pipeline)")
    p = step.params
    keys, right_keys = reconcile_keys(step)
    compare = step.resolved["compare"]
    _helper(state, "db_reconcile")
    target = f"datasets[[{string(step.output)}]]" if step.output else "df"
    rel = "TRUE" if p["relative"] else "FALSE"
    lines = [f".db_d <- db_reconcile(df, datasets[[{string(p['other'])}]], {strings(keys)}, {strings(right_keys)}, "
             f"{strings(compare)}, {strings(step.resolved['numeric'])}, {p['tolerance']!r}, {rel})"]
    if p["mode"] == "detail":
        lines.append(f"{target} <- .db_d")
    elif p["mode"] == "mismatches":
        lines.append(f"{target} <- .db_d %>% filter(!`_match`)")
    else:
        _helper(state, "db_summary")
        lines.append(".db_f <- .db_d %>% mutate(`__in_right` = `_status` != \"left_only\", "
                     "`__in_left` = `_status` != \"right_only\")")
        parts = [f"db_summary(.db_f, character(0), {_r_list(RECONCILE_KEY_PLANS)})"]
        if compare:
            parts.append(f"db_summary(.db_d %>% filter(`_status` == \"both\"), character(0), {_r_list(value_plans(step))})")
        lines.append(f"{target} <- bind_rows({', '.join(parts)})")
    return [RStatement("\n".join(lines))]


def context(state: EmitState):
    helpers = []
    for name in state.helpers:
        if name in R_HELPERS:
            helpers.append(R_HELPERS[name])
        elif name in R_OP_HELPERS:
            helpers.append(R_OP_HELPERS[name])
    if any(h in state.helpers for h in ("db_parse_iso",)):
        state.library("lubridate")
    # Packages called with pkg:: to read named datasets (not attached: arrow would mask dplyr names)
    file_types = {(source or {}).get("file_type") for source in (state.datasets or {}).values()}
    readers = [pkg for kind, pkg in (("parquet", "arrow"), ("excel", "readxl")) if kind in file_types]
    return {"r_helpers": helpers, "reader_packages": readers}


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def assemble(pieces: List[Tuple[Step, Any]], state: EmitState) -> str:
    """Sequential statements; consecutive verbs on df are chained with %>%."""
    lines: List[str] = []
    chain: List[str] = []

    def flush():
        if chain:
            lines.append("df <- df %>%\n  " + " %>%\n  ".join(chain))
            chain.clear()

    for step, piece in pieces:
        if isinstance(piece, Unsupported):
            flush()
            lines.append(f"stop({string(f'databroom: step {step.index} ({step.origin or step.function}) has no faithful R translation: {piece.reason}')})")
            break
        if piece is None:
            continue
        if isinstance(piece, list) and all(isinstance(x, RStatement) for x in piece):
            flush()
            lines.extend(x.code for x in piece)
            continue
        if isinstance(piece, list):
            if step.output:
                flush()
                verbs = [p for p in piece if not isinstance(p, RStatement)]
                for p in piece:
                    if isinstance(p, RStatement):
                        lines.append(p.code)
                lines.append(f"datasets[[{string(step.output)}]] <- df %>%\n  " + " %>%\n  ".join(verbs))
                continue
            for p in piece:
                if isinstance(p, RStatement):
                    flush()
                    lines.append(p.code)
                else:
                    chain.append(p)
            continue
        if isinstance(piece, RStatement):
            flush()
            lines.append(piece.code)
            continue
        if step.output:
            flush()
            lines.append(f"datasets[[{string(step.output)}]] <- df %>%\n  {piece}")
            continue
        chain.append(piece)
    flush()
    return "\n\n".join(lines)


class RStatement:
    """A full R statement (not a verb chained on df)."""

    def __init__(self, code: str):
        self.code = code
