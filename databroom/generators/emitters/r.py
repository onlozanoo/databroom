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
