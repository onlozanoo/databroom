# databroom/generators/emitters/polars.py
"""Plain polars code (no databroom dependency)."""

from typing import Any, Dict, List, Tuple

from databroom.core.backends import _text
from databroom.core.backends import polars_ops
from databroom.core.backends.polars import table as T
from databroom.core.expr import polars_funcs
from databroom.core.expr.parser import parse_condition, parse_expression
from databroom.core.expr.printers import PolarsPrinter, helper_sources
from databroom.generators.emitters import Emitter, EmitState, Step, Unsupported
from databroom.generators.emitters.inline import collect
from databroom.generators.emitters.pandas import _cols

TEMPLATE = "polars_pipeline.py.j2"
SRC, DST = "$SRC", "$DST"

emitter = Emitter("polars")

_POLARS_DTYPES = {
    "float64": "Float64", "float32": "Float32", "int64": "Int64", "int32": "Int32", "object": "String",
    "bool": "Boolean",
}


def _inline(state: EmitState, *functions) -> None:
    bucket = state.data.setdefault("functions", [])
    for func in functions:
        if func not in bucket:
            bucket.append(func)


def _dtypes(step: Step) -> Dict[str, str]:
    if step.columns_before is None or step.dtypes_before is None:
        return {}
    return {c: _POLARS_DTYPES.get(str(t).lower(), str(t)) for c, t in zip(step.columns_before, step.dtypes_before)}


def _printer(step: Step, zero_division: str = "null") -> PolarsPrinter:
    return PolarsPrinter(_dtypes(step), zero_division)


def _use(state: EmitState, printer: PolarsPrinter) -> None:
    for helper in printer.helpers:
        state.need(helper)


# ---------------------------------------------------------------------------
# Original operations
# ---------------------------------------------------------------------------

@emitter.handles("remove_empty_cols")
def _remove_empty_cols(step, state):
    _inline(state, polars_ops.remove_empty_cols)
    return [f"{DST} = remove_empty_cols({SRC}, threshold={step.params['threshold']!r})"]


@emitter.handles("remove_empty_rows")
def _remove_empty_rows(step, state):
    _inline(state, polars_ops.remove_empty_rows)
    return [f"{DST} = remove_empty_rows({SRC}, threshold={step.params['threshold']!r})"]


@emitter.handles("_transform_column_names")
def _transform_names(step, state):
    _inline(state, _text.transform_column_names, polars_ops._check_unique)
    p = step.params
    return [f"_names = transform_column_names({SRC}.columns, {p['remove_accents']!r}, {p['snake_case']!r})",
            "_check_unique(_names, 'clean_columns')",
            f"{DST} = {SRC}.rename(dict(zip({SRC}.columns, _names)))"]


@emitter.handles("_clean_text_values")
def _clean_text(step, state):
    _inline(state, polars_ops.clean_rows)
    p = step.params
    call = f"remove_empty=False, clean_text=True, remove_accents={p['remove_accents']!r}, snakecase={p['snakecase']!r}"
    if p.get("columns"):
        cols = list(p["columns"])
        return [f"_sub = clean_rows({SRC}.select({cols!r}), {call})",
                f"{DST} = {SRC}.with_columns(_sub.get_columns())"]
    return [f"{DST} = clean_rows({SRC}, {call})"]


@emitter.handles("rename_column")
def _rename_column(step, state):
    return [f"{DST} = {SRC}.rename({{{step.params['old']!r}: {step.params['new']!r}}})"]


@emitter.handles("reorder_columns")
def _reorder(step, state):
    cols = _cols(step.params["columns"])
    return [f"{DST} = {SRC}.select({cols!r} + [c for c in {SRC}.columns if c not in {cols!r}])"]


@emitter.handles("drop_columns")
def _drop(step, state):
    return [f"{DST} = {SRC}.drop({_cols(step.params['columns'])!r})"]


@emitter.handles("keep_columns")
def _keep(step, state):
    return [f"{DST} = {SRC}.select({_cols(step.params['columns'])!r})"]


@emitter.handles("promote_headers")
def _promote(step, state):
    _inline(state, polars_ops.promote_headers)
    p = step.params
    return [f"{DST} = promote_headers({SRC}, row_index={p['row_index']!r}, drop_promoted_row={p['drop_promoted_row']!r})"]


@emitter.handles("remove_n_rows")
def _remove_n(step, state):
    n = int(step.params["n"])
    if n == 0:
        return [f"{DST} = {SRC}.clone()"]
    if step.params["last"]:
        return [f"{DST} = {SRC}.head(max({SRC}.height - {n}, 0))"]
    return [f"{DST} = {SRC}.slice({n})"]


# ---------------------------------------------------------------------------
# Catalog operations
# ---------------------------------------------------------------------------

@emitter.handles("select_columns")
def _select(step, state):
    if not step.resolved and step.params.get("columns") and not step.params.get("dtypes")             and step.params.get("pattern") is None:
        step.resolved = {"columns": list(step.params["columns"])}
    if not step.resolved:
        raise Unsupported("the resolved column selection was not recorded (re-run the pipeline)")
    cols = step.resolved["columns"]
    if step.params["mode"] == "keep":
        return [f"{DST} = {SRC}.select({cols!r})"]
    return [f"{DST} = {SRC}.drop({cols!r})"]


@emitter.handles("filter_rows")
def _filter(step, state):
    printer = _printer(step)
    mask = printer.print(parse_condition(step.params["where"]))
    _use(state, printer)
    state.need("db_bool")
    neg = "" if step.params["keep"] else "~"
    return [f"{DST} = {SRC}.filter({neg}db_bool({mask}))"]


@emitter.handles("derive")
def _derive(step, state):
    lines = [f"_t = {SRC}"]
    policy = step.params["zero_division"]
    for alias, text in step.params["expressions"].items():
        printer = _printer(step, policy)
        code = printer.print(parse_expression(text))
        _use(state, printer)
        if printer.prechecks:
            state.need("db_check_divisors")
            lines.append(f"db_check_divisors(_t, [{', '.join(printer.prechecks)}])")
        lines.append(f"_t = _t.with_columns(({code}).alias({alias!r}))")
    lines.append(f"{DST} = _t")
    return lines


@emitter.handles("handle_missing")
def _missing(step, state):
    import datetime as _dt
    from databroom.core.ops._common import value_category
    p = step.params
    columns = list(p["columns"]) if p["columns"] else step.schema_before()
    if p["group_by"]:
        columns = [c for c in columns if c not in p["group_by"]]
    value_code = repr(p["value"])
    if p["strategy"] == "value" and value_category(p["value"]) == "text" and \
            any(str(step.dtype_before(c) or "").lower().startswith(("datetime", "date")) for c in columns):
        value_code = f"datetime.datetime.fromisoformat({p['value']!r})"
    _inline(state, T.handle_missing)
    return [f"{DST} = handle_missing({SRC}, {columns!r}, {p['strategy']!r}, {value_code}, "
            f"{p['group_by']!r}, {p['order_by']!r}, {p['add_indicator']!r}, {p['indicator_suffix']!r})"]


@emitter.handles("drop_duplicates")
def _dups(step, state):
    _inline(state, T.drop_duplicates)
    p = step.params
    return [f"{DST} = drop_duplicates({SRC}, {p['subset']!r}, {p['keep']!r}, {p['order_by']!r})"]


@emitter.handles("transform_text")
def _text_op(step, state):
    from databroom.core.backends.common import normalize_text_steps
    _inline(state, T.transform_text)
    steps = normalize_text_steps(step.params["steps"])
    return [f"{DST} = transform_text({SRC}, {list(step.params['columns'])!r}, {steps!r})"]


@emitter.handles("replace_values")
def _replace(step, state):
    if not step.resolved:
        raise Unsupported("the resolved replacement pairs were not recorded (re-run the pipeline)")
    if step.resolved.get("has_dates"):
        raise Unsupported("replacing date values is not exported")
    _inline(state, T.replace_values)
    p = step.params
    pairs = {c: [tuple(pair) for pair in v] for c, v in step.resolved["pairs"].items()}
    return [f"{DST} = replace_values({SRC}, {pairs!r}, {p['match']!r}, {p['unmapped']!r}, {p['default']!r})"]


@emitter.handles("cast_types")
def _cast(step, state):
    _inline(state, T.cast_types)
    p = step.params
    return [f"{DST} = cast_types({SRC}, {p['types']!r}, {p['errors']!r}, {p['formats']!r})"]


@emitter.handles("rename_columns")
def _rename_many(step, state):
    return [f"{DST} = {SRC}.rename({step.params['mapping']!r})"]


@emitter.handles("sort_rows")
def _sort(step, state):
    from databroom.core.ops.structure import _descending
    _inline(state, T.sort_rows)
    p = step.params
    by = list(p["by"])
    return [f"{DST} = sort_rows({SRC}, {by!r}, {_descending(by, p['descending'])!r}, {p['nulls_last']!r})"]


@emitter.handles("add_row_index")
def _row_index(step, state):
    return [f"{DST} = {SRC}.with_row_index({step.params['name']!r}, offset={step.params['offset']!r})"
            f".with_columns(pl.col({step.params['name']!r}).cast(pl.Int64))"]


@emitter.handles("one_hot")
def _one_hot(step, state):
    if not step.resolved:
        raise Unsupported("the categories were not recorded (re-run the pipeline)")
    columns = list(step.params["columns"])
    if any(str(step.dtype_before(c) or "").lower().startswith(("datetime", "date")) for c in columns):
        raise Unsupported("one_hot on date columns is not exported")
    _inline(state, T.one_hot)
    return [f"{DST} = one_hot({SRC}, {columns!r}, {step.resolved['categories']!r}, "
            f"{step.resolved['names']!r}, {step.params['dtype']!r})"]


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def assemble(pieces: List[Tuple[Step, Any]], state: EmitState) -> str:
    from databroom.generators.emitters.pandas import assemble as _assemble
    return _assemble(pieces, state)


def prelude(state: EmitState) -> str:
    parts = []
    if state.helpers:
        parts.append(helper_sources(polars_funcs, state.helpers))
    functions = state.data.get("functions") or []
    if functions:
        parts.append(collect(functions))
    return "\n\n\n".join(parts)


def context(state: EmitState) -> Dict[str, Any]:
    return {"prelude": prelude(state)}


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

@emitter.handles("join")
def _join(step, state):
    from databroom.core.backends.polars import multi
    from databroom.generators.emitters.pandas import join_lines
    return join_lines(step, state, multi)


@emitter.handles("concat")
def _concat(step, state):
    from databroom.core.backends.polars import multi
    from databroom.generators.emitters.pandas import concat_lines
    return concat_lines(step, state, multi)


# ---------------------------------------------------------------------------
# Aggregation and windows
# ---------------------------------------------------------------------------

@emitter.handles("aggregate")
def _aggregate(step, state):
    from databroom.core.backends.polars import groups
    from databroom.generators.emitters.pandas import aggregate_lines
    return aggregate_lines(step, state, groups)


@emitter.handles("window")
def _window(step, state):
    from databroom.core.backends.polars import groups
    from databroom.generators.emitters.pandas import window_lines
    return window_lines(step, state, groups)
