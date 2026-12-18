# databroom/generators/emitters/pandas.py
"""Plain pandas code (no databroom dependency)."""

from typing import Any, Dict, List, Tuple

from databroom.core.backends import pandas_ops
from databroom.core.backends import _text
from databroom.core.backends.pandas import table as T
from databroom.core.expr import pandas_funcs
from databroom.core.expr.parser import parse_condition, parse_expression
from databroom.core.expr.printers import PandasPrinter, helper_sources
from databroom.generators.emitters import Emitter, EmitState, Step, Unsupported
from databroom.generators.emitters.inline import collect

TEMPLATE = "pandas_pipeline.py.j2"
SRC, DST = "$SRC", "$DST"

emitter = Emitter("pandas")


def _inline(state: EmitState, *functions) -> None:
    bucket = state.data.setdefault("functions", [])
    for func in functions:
        if func not in bucket:
            bucket.append(func)


def _dtypes(step: Step) -> Dict[str, str]:
    if step.columns_before is None or step.dtypes_before is None:
        return {}
    return dict(zip(step.columns_before, step.dtypes_before))


def _printer(step: Step, state: EmitState, frame: str, zero_division: str = "null") -> PandasPrinter:
    return PandasPrinter(_dtypes(step), zero_division, frame=frame)


def _use(state: EmitState, printer: PandasPrinter) -> None:
    for helper in printer.helpers:
        state.need(helper)


def _call(func_name: str, *args, **kwargs) -> str:
    parts = [repr(a) if not isinstance(a, _Raw) else a.code for a in args]
    parts += [f"{k}={v!r}" if not isinstance(v, _Raw) else f"{k}={v.code}" for k, v in kwargs.items()]
    return f"{func_name}({', '.join(parts)})"


class _Raw:
    def __init__(self, code: str):
        self.code = code


SRC_RAW = _Raw(SRC)


# ---------------------------------------------------------------------------
# Original operations
# ---------------------------------------------------------------------------

@emitter.handles("remove_empty_cols")
def _remove_empty_cols(step, state):
    return [f"{DST} = {SRC}.dropna(axis=1, thresh=int({step.params['threshold']!r} * len({SRC})))"]


@emitter.handles("remove_empty_rows")
def _remove_empty_rows(step, state):
    t = step.params["threshold"]
    return [f"{DST} = {SRC}.dropna(axis=0, thresh=int({t!r} * {SRC}.shape[1])).reset_index(drop=True)"]


@emitter.handles("_transform_column_names")
def _transform_names(step, state):
    _inline(state, _text.transform_column_names)
    p = step.params
    return [f"{DST} = {SRC}.set_axis(transform_column_names({SRC}.columns, "
            f"{p['remove_accents']!r}, {p['snake_case']!r}), axis=1)"]


@emitter.handles("_clean_text_values")
def _clean_text(step, state):
    _inline(state, _text.clean_text_value)
    p = step.params
    fn = f"lambda v: clean_text_value(v, remove_accents={p['remove_accents']!r}, snakecase={p['snakecase']!r})"
    if p.get("columns"):
        cols = list(p["columns"])
        return [f"_t = {SRC}.copy()", f"_t[{cols!r}] = _t[{cols!r}].map({fn})", f"{DST} = _t"]
    return [f"{DST} = {SRC}.map({fn})"]


@emitter.handles("rename_column")
def _rename_column(step, state):
    return [f"{DST} = {SRC}.rename(columns={{{step.params['old']!r}: {step.params['new']!r}}})"]


def _cols(value) -> List[str]:
    if isinstance(value, str):
        return [c.strip() for c in value.split(",") if c.strip()]
    return [str(c) for c in value]


@emitter.handles("reorder_columns")
def _reorder(step, state):
    cols = _cols(step.params["columns"])
    return [f"{DST} = {SRC}[{cols!r} + [c for c in {SRC}.columns if c not in {cols!r}]]"]


@emitter.handles("drop_columns")
def _drop(step, state):
    return [f"{DST} = {SRC}.drop(columns={_cols(step.params['columns'])!r})"]


@emitter.handles("keep_columns")
def _keep(step, state):
    return [f"{DST} = {SRC}[{_cols(step.params['columns'])!r}]"]


@emitter.handles("promote_headers")
def _promote(step, state):
    _inline(state, pandas_ops.promote_headers)
    p = step.params
    return [f"{DST} = promote_headers({SRC}, row_index={p['row_index']!r}, drop_promoted_row={p['drop_promoted_row']!r})"]


@emitter.handles("remove_n_rows")
def _remove_n(step, state):
    n = int(step.params["n"])
    if n == 0:
        return [f"{DST} = {SRC}.copy()"]
    return [f"{DST} = {SRC}.iloc[:-{n}]" if step.params["last"] else f"{DST} = {SRC}.iloc[{n}:]"]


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
        return [f"{DST} = {SRC}[{cols!r}]"]
    return [f"{DST} = {SRC}.drop(columns={cols!r})"]


@emitter.handles("filter_rows")
def _filter(step, state):
    printer = _printer(step, state, "_t")
    mask = printer.print(parse_condition(step.params["where"]))
    _use(state, printer)
    state.need("db_bool")
    neg = "" if step.params["keep"] else "~"
    return [f"_t = {SRC}", f"{DST} = _t[{neg}db_bool({mask})].reset_index(drop=True)"]


@emitter.handles("derive")
def _derive(step, state):
    lines = [f"_t = {SRC}.copy()"]
    for alias, text in step.params["expressions"].items():
        printer = _printer(step, state, "_t", step.params["zero_division"])
        code = printer.print(parse_expression(text))
        _use(state, printer)
        lines.append(f"_t[{alias!r}] = {code}")
    lines.append(f"{DST} = _t")
    return lines


@emitter.handles("handle_missing")
def _missing(step, state):
    from databroom.core.ops._common import value_category
    p = step.params
    columns = list(p["columns"]) if p["columns"] else step.schema_before()
    if p["group_by"]:
        columns = [c for c in columns if c not in p["group_by"]]
    value = p["value"]
    value_code = repr(value)
    if p["strategy"] == "value" and value_category(value) == "text" and \
            any(str(step.dtype_before(c) or "").startswith("datetime") for c in columns):
        value_code = f"pd.Timestamp({value!r})"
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
    return [f"{DST} = {SRC}.rename(columns={step.params['mapping']!r})"]


@emitter.handles("sort_rows")
def _sort(step, state):
    from databroom.core.ops.structure import _descending
    p = step.params
    by = list(p["by"])
    asc = [not d for d in _descending(by, p["descending"])]
    na = "last" if p["nulls_last"] else "first"
    return [f"{DST} = {SRC}.sort_values({by!r}, ascending={asc!r}, na_position={na!r}, "
            f"kind='mergesort').reset_index(drop=True)"]


@emitter.handles("add_row_index")
def _row_index(step, state):
    _inline(state, T.add_row_index)
    return [f"{DST} = add_row_index({SRC}, {step.params['name']!r}, {step.params['offset']!r})"]


@emitter.handles("one_hot")
def _one_hot(step, state):
    if not step.resolved:
        raise Unsupported("the categories were not recorded (re-run the pipeline)")
    columns = list(step.params["columns"])
    if any(str(step.dtype_before(c) or "").startswith("datetime") for c in columns):
        raise Unsupported("one_hot on date columns is not exported")
    _inline(state, T.one_hot)
    return [f"{DST} = one_hot({SRC}, {columns!r}, {step.resolved['categories']!r}, "
            f"{step.resolved['names']!r}, {step.params['dtype']!r})"]


def edits_literal(edits) -> str:
    """Python literal of edit_cells edits, one edit per line."""
    if len(edits) == 1:
        return repr(list(edits))
    return "[\n" + "".join(f"    {e!r},\n" for e in edits) + "]"


@emitter.handles("edit_cells")
def _edit_cells(step, state):
    _inline(state, T.edit_cells)
    return [f"{DST} = edit_cells({SRC}, {edits_literal(step.params['edits'])})"]


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def assemble(pieces: List[Tuple[Step, Any]], state: EmitState) -> str:
    blocks = []
    for step, piece in pieces:
        label = step.origin or step.function
        title = f"# Step {step.index}: {label}" + (f" ({step.function})" if step.origin else "")
        if isinstance(piece, Unsupported):
            blocks.append(f"{title}\nraise NotImplementedError({f'databroom: {label} cannot be exported: {piece.reason}'!r})")
            break
        dst = f"datasets[{step.output!r}]" if step.output else "df"
        lines = [line.replace(SRC, "df").replace(DST, dst) for line in piece]
        blocks.append(title + "\n" + "\n".join(lines))
    return "\n\n".join(blocks)


def prelude(state: EmitState) -> str:
    parts = []
    if state.helpers:
        parts.append(helper_sources(pandas_funcs, state.helpers))
    functions = state.data.get("functions") or []
    if functions:
        parts.append(collect(functions))
    return "\n\n\n".join(parts)


def context(state: EmitState) -> Dict[str, Any]:
    return {"prelude": prelude(state)}


# ---------------------------------------------------------------------------
# Integration (shared by the pandas and polars emitters)
# ---------------------------------------------------------------------------

def join_lines(step: Step, state: EmitState, module) -> List[str]:
    """Guards (cardinality, size) + call of the backend join, as in the engine."""
    from databroom.core.ops.integration import output_plan
    p = step.params
    if not step.resolved:
        raise Unsupported("the other dataset's schema was not recorded (re-run the pipeline)")
    how = p["how"]
    if how == "cross":
        left_keys, right_keys = [], []
    elif p["on"]:
        left_keys, right_keys = list(p["on"]), list(p["on"])
    else:
        left_keys, right_keys = list(p["left_on"]), list(p["right_on"])
    mapping, coalesce = output_plan(step.schema_before(), step.resolved["other"]["columns"], right_keys,
                                    p["on"], how, p["suffix"], p["indicator"])
    _inline(state, module.join, module.duplicated_keys, module.estimate_rows)
    lines = [f"_other = datasets[{p['other']!r}]"]
    if p["validate"] in ("1:1", "1:m") and left_keys:
        lines.append(f"if duplicated_keys({SRC}, {left_keys!r}):\n"
                     f"    raise ValueError(\"Join validation '{p['validate']}' failed: the current data has duplicated keys\")")
    if p["validate"] in ("1:1", "m:1") and right_keys:
        lines.append(f"if duplicated_keys(_other, {right_keys!r}):\n"
                     f"    raise ValueError(\"Join validation '{p['validate']}' failed: the other dataset has duplicated keys\")")
    if p["max_rows"] is not None:
        lines.append(f"if estimate_rows({SRC}, _other, {left_keys!r}, {right_keys!r}, {how!r}) > {p['max_rows']!r}:\n"
                     f"    raise ValueError('The join would produce more than max_rows={p['max_rows']} rows')")
    lines.append(f"{DST} = join({SRC}, _other, {left_keys!r}, {right_keys!r}, {how!r}, {mapping!r}, "
                 f"{coalesce!r}, {p['indicator']!r})")
    return lines


def concat_lines(step: Step, state: EmitState, module) -> List[str]:
    p = step.params
    if not step.resolved:
        raise Unsupported("the datasets' schema was not recorded (re-run the pipeline)")
    columns, casts = step.resolved["plan"]
    _inline(state, module.concat)
    frames = "[" + ", ".join([SRC] + [f"datasets[{a!r}]" for a in p["others"]]) + "]"
    labels = ["main"] + list(p["others"])
    return [f"{DST} = concat({frames}, {labels!r}, {p['how']!r}, {list(columns)!r}, "
            f"{p['source_column']!r}, {dict(casts)!r})"]


@emitter.handles("join")
def _join(step, state):
    from databroom.core.backends.pandas import multi
    return join_lines(step, state, multi)


@emitter.handles("concat")
def _concat(step, state):
    from databroom.core.backends.pandas import multi
    return concat_lines(step, state, multi)


# ---------------------------------------------------------------------------
# Aggregation and windows (shared by the pandas and polars emitters)
# ---------------------------------------------------------------------------

def _normalized_aggs(step: Step):
    """Aggregations with default aliases filled (same rules as the engine)."""
    from databroom.core.ops.aggregation import NO_COLUMN_AGGS
    out = []
    for a in step.params["aggs"]:
        func, column = a["func"], a.get("column")
        alias = a.get("alias") or (func if func in NO_COLUMN_AGGS else f"{column}_{func}")
        out.append({"column": column, "func": func, "alias": alias, "weight": a.get("weight")})
    return out


def window_params(step: Step):
    p = step.params
    func = p["func"]
    min_periods = p["min_periods"] or (p["size"] if func.startswith("rolling_") else 1)
    alias = p["alias"] or f"{p['column']}_{func}"
    return func, min_periods, alias


def aggregate_lines(step: Step, state: EmitState, module) -> List[str]:
    p = step.params
    _inline(state, module.aggregate)
    return [f"{DST} = aggregate({SRC}, {p['group_by']!r}, {_normalized_aggs(step)!r}, "
            f"{p['sort_by']!r}, {p['descending']!r})"]


def window_lines(step: Step, state: EmitState, module) -> List[str]:
    p = step.params
    func, min_periods, alias = window_params(step)
    _inline(state, module.window)
    return [f"{DST} = window({SRC}, {p['column']!r}, {func!r}, {alias!r}, {p['group_by']!r}, "
            f"{p['order_by']!r}, {p['descending']!r}, {p['periods']!r}, {p['size']!r}, {min_periods!r}, "
            f"{p['direction']!r}, {p['rank_method']!r}, {p['weight']!r})"]


@emitter.handles("aggregate")
def _aggregate(step, state):
    from databroom.core.backends.pandas import groups
    return aggregate_lines(step, state, groups)


@emitter.handles("window")
def _window(step, state):
    from databroom.core.backends.pandas import groups
    return window_lines(step, state, groups)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _summary_plans(plans):
    keys = ("name", "type", "columns", "flag", "magnitude", "max_failed_pct")
    return [{k: p.get(k) for k in keys} for p in plans]


@emitter.handles("validate")
def _validate(step, state):
    from databroom.core.backends.pandas import validation as V
    if not step.resolved:
        raise Unsupported("the validation plan was not recorded (re-run the pipeline)")
    p = step.params
    plans = step.resolved["plans"]
    lines = [f"_t = {SRC}.copy()"]
    for plan in plans:
        special = plan.get("special")
        if special is None:
            printer = _printer(step, state, SRC)
            code = printer.print(parse_expression(plan["expr"]))
            _use(state, printer)
            state.need("db_bool")
            lines.append(f"_t[{plan['flag']!r}] = db_bool({code})")
        elif special["kind"] == "unique":
            _inline(state, V.unique_flag)
            lines.append(f"_t[{plan['flag']!r}] = unique_flag({SRC}, {special['columns']!r}).to_numpy()")
        elif special["kind"] == "monotonic":
            _inline(state, V.monotonic_flag)
            lines.append(f"_t[{plan['flag']!r}] = monotonic_flag({SRC}, {special['column']!r}, "
                         f"{special['group_by']!r}, {special['order_by']!r}, {special['strict']!r}, "
                         f"{special['decreasing']!r}).to_numpy()")
        else:
            _inline(state, V.referential_flag)
            lines.append(f"_t[{plan['flag']!r}] = referential_flag({SRC}, {special['columns']!r}, "
                         f"datasets[{special['other']!r}], {special['other_columns']!r}).to_numpy()")
        if plan.get("magnitude_expr"):
            printer = _printer(step, state, SRC)
            code = printer.print(parse_expression(plan["magnitude_expr"]))
            _use(state, printer)
            lines.append(f"_t[{plan['magnitude']!r}] = {code}")
    flags = [plan["flag"] for plan in plans]
    if p["mode"] == "flag":
        lines.append(f"{DST} = _t")
    elif p["mode"] == "failures":
        lines.append(f"{DST} = _t[~_t[{flags!r}].all(axis=1)].reset_index(drop=True)")
    else:
        _inline(state, V.summary)
        lines.append(f"{DST} = summary(_t, {p['group_by']!r}, {_summary_plans(plans)!r})")
    return lines


RECONCILE_KEY_PLANS = [
    {"name": "keys_in_right", "type": "reconcile_keys", "columns": "_status", "flag": "__in_right",
     "magnitude": None, "max_failed_pct": 0.0},
    {"name": "keys_in_left", "type": "reconcile_keys", "columns": "_status", "flag": "__in_left",
     "magnitude": None, "max_failed_pct": 0.0},
]


def reconcile_keys(step: Step):
    p = step.params
    keys = list(p["keys"])
    right_keys = list(p["right_keys"]) if p["right_keys"] else keys
    return keys, right_keys


def value_plans(step: Step):
    return [{"name": f"match_{c}", "type": "reconcile_values", "columns": c, "flag": f"{c}_match",
             "magnitude": f"{c}_diff" if c in step.resolved["numeric"] else None, "max_failed_pct": 0.0}
            for c in step.resolved["compare"]]


@emitter.handles("reconcile")
def _reconcile(step, state):
    from databroom.core.backends.pandas import multi
    from databroom.core.backends.pandas import validation as V
    if not step.resolved:
        raise Unsupported("the reconciliation plan was not recorded (re-run the pipeline)")
    p = step.params
    keys, right_keys = reconcile_keys(step)
    compare = step.resolved["compare"]
    _inline(state, V.reconcile, multi.duplicated_keys)
    lines = [f"_other = datasets[{p['other']!r}]",
             f"if duplicated_keys({SRC}, {keys!r}) or duplicated_keys(_other, {right_keys!r}):\n"
             f"    raise ValueError('reconcile needs unique keys on both sides')",
             f"_d = reconcile({SRC}, _other, {keys!r}, {right_keys!r}, {compare!r}, {p['tolerance']!r}, "
             f"{p['relative']!r})"]
    if p["mode"] == "detail":
        lines.append(f"{DST} = _d")
    elif p["mode"] == "mismatches":
        lines.append(f"{DST} = _d[~_d['_match'].astype(bool)].reset_index(drop=True)")
    else:
        _inline(state, V.summary)
        lines += ["_f = _d.copy()",
                  "_f['__in_right'] = _f['_status'] != 'left_only'",
                  "_f['__in_left'] = _f['_status'] != 'right_only'",
                  f"_parts = [summary(_f, None, {RECONCILE_KEY_PLANS!r})]"]
        if compare:
            lines += ["_both = _d[_d['_status'] == 'both'].reset_index(drop=True)",
                      f"_parts.append(summary(_both, None, {value_plans(step)!r}))"]
        lines.append(f"{DST} = pd.concat(_parts, ignore_index=True)")
    return lines
