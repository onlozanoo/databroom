"""
Generic operation forms built from the operation registry.

Every catalog operation (base operations and presets) gets a form from its
``Param`` schema, so the GUI exposes exactly the same operations and
validation as the API, the CLI and saved pipelines. Complex parameters
(lists, mappings, conditions given as DSL) are edited as JSON; conditions
and expressions also accept plain expression text.
"""

import json
from typing import Any, Dict, List, Optional

from databroom.core import registry

OMIT = object()

JSON_KINDS = ("mapping", "list", "any")
TEXT_KINDS = ("str", "new_column", "expression")


# ---------------------------------------------------------------------------
# Pure helpers (tested without Streamlit)
# ---------------------------------------------------------------------------

def catalog_specs(category: Optional[str] = None) -> List[registry.OperationSpec]:
    """Catalog operations (base + presets) of a category; the original operations have their own forms."""
    return [s for s in registry.all_operations(category=category, include_legacy=False)]


def categories() -> Dict[str, str]:
    present = {s.category for s in catalog_specs()}
    return {key: label for key, label in registry.CATEGORIES.items() if key in present}


def initial_text(spec: registry.OperationSpec, param: registry.Param) -> str:
    """Initial content of a text / JSON widget: the example value, else the default."""
    example = (spec.example or {}).get(param.name, OMIT)
    value = example if example is not OMIT else (None if param.required else param.default)
    if value is None:
        return ""
    if param.kind in JSON_KINDS or (param.kind == "condition" and not isinstance(value, str)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def parse_raw(param: registry.Param, raw: Any) -> Any:
    """Widget value -> parameter value (OMIT when left empty)."""
    if raw is None:
        return OMIT
    if isinstance(raw, str):
        text = raw.strip()
        if text == "":
            return OMIT
        if param.kind in JSON_KINDS:
            try:
                return json.loads(text)
            except json.JSONDecodeError as exc:
                if param.kind == "any":
                    return text  # plain text value (e.g. a column name or a label)
                raise ValueError(f"'{param.name}' must be valid JSON: {exc.msg}") from None
        if param.kind == "condition" and text[:1] in "[{":
            try:
                return json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"'{param.name}' must be an expression or valid JSON: {exc.msg}") from None
        return text
    if isinstance(raw, (list, tuple)) and not raw and not param.required:
        return OMIT
    return raw


def build_params(spec: registry.OperationSpec, raw_values: Dict[str, Any]) -> Dict[str, Any]:
    """Collect the parameters to send; values equal to the default are omitted."""
    params = {}
    for param in spec.params:
        if param.name not in raw_values:
            continue
        value = parse_raw(param, raw_values[param.name])
        if value is OMIT:
            if param.required:
                raise ValueError(f"'{param.name}' is required")
            continue
        if not param.required and value == param.default:
            continue
        params[param.name] = value
    return params


def describe_step(name: str, params: Dict[str, Any]) -> str:
    text = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False, default=str)}" for k, v in params.items())
    return f"{name}({text})"


# ---------------------------------------------------------------------------
# Streamlit rendering
# ---------------------------------------------------------------------------

def _widget(st, spec, param, columns, datasets, key):
    label = param.name + ("" if param.required else " (opcional)")
    help_text = param.help or None
    kind = param.kind
    if kind == "column":
        options = ([""] if not param.required else []) + columns
        return st.selectbox(label, options, key=key, help=help_text) or None
    if kind == "columns":
        default = [c for c in (spec.example or {}).get(param.name, []) or [] if c in columns] \
            if isinstance((spec.example or {}).get(param.name), list) else []
        return st.multiselect(label, columns, default=default, key=key, help=help_text)
    if kind == "dataset":
        if not datasets:
            st.caption(f"'{param.name}': registra primero un dataset en el panel de datasets")
            return None
        return st.selectbox(label, datasets, key=key, help=help_text)
    if kind == "datasets":
        return st.multiselect(label, datasets, key=key, help=help_text)
    if kind == "bool":
        default = param.default if isinstance(param.default, bool) else False
        return st.checkbox(label, value=default, key=key, help=help_text)
    if kind == "choice":
        options = list(param.choices)
        if not param.required and param.default is None:
            options = [None] + options
        index = options.index(param.default) if param.default in options else 0
        return st.selectbox(label, options, index=index, key=key, help=help_text,
                            format_func=lambda v: "—" if v is None else str(v))
    if kind in ("int", "float") and (param.required or param.default is not None):
        default = param.default if param.default not in (None, registry.REQUIRED) else 0
        if kind == "int":
            return int(st.number_input(label, value=int(default), step=1, key=key, help=help_text))
        return float(st.number_input(label, value=float(default), format="%.6g", key=key, help=help_text))
    multiline = kind in JSON_KINDS or kind == "condition"
    text = initial_text(spec, param)
    if multiline:
        return st.text_area(label, value=text, key=key, help=(help_text or "") + " (JSON)", height=90)
    return st.text_input(label, value=text, key=key, help=help_text)


def render_catalog_operations():
    """Sidebar section with every catalog operation, grouped by category."""
    import streamlit as st

    from databroom.core.engine import columns as frame_columns
    from databroom.gui.utils.session import sync_history

    broom = st.session_state.broom
    with st.expander("📚 **Catálogo de operaciones**", expanded=False):
        st.caption("Operaciones base y configuraciones predefinidas (presets). Las mismas que la API, el CLI "
                   "y los pipelines guardados.")
        cats = categories()
        category = st.selectbox("Categoría", list(cats), format_func=lambda c: cats[c], key="catalog_category")
        specs = catalog_specs(category)
        names = [s.name for s in specs]
        name = st.selectbox("Operación", names, key=f"catalog_op_{category}",
                            format_func=lambda n: n + ("  · preset" if registry.get(n).is_preset else ""))
        spec = registry.get(name)
        st.caption(spec.summary)
        columns = [str(c) for c in frame_columns(broom.get_df())]
        datasets = list(broom.datasets)
        raw = {}
        for param in spec.params:
            raw[param.name] = _widget(st, spec, param, columns, datasets, key=f"catalog_{name}_{param.name}")
        if st.button("Aplicar", key=f"catalog_apply_{name}", type="primary", use_container_width=True):
            try:
                params = build_params(spec, raw)
                broom.apply(name, **params)
            except Exception as exc:  # validation errors are shown, nothing is applied
                st.error(f"❌ {exc}")
                return
            st.session_state.last_interaction = name
            sync_history()
            st.success(f"✅ {describe_step(name, params)}")
            st.rerun()
