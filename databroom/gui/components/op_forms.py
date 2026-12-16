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

from databroom.core import guides, registry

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
    """{category: English label} of the categories with catalog operations (labels go through i18n)."""
    present = {s.category for s in catalog_specs()}
    return {key: label for key, label in registry.CATEGORIES.items() if key in present}


def initial_text(spec: registry.OperationSpec, param: registry.Param,
                 values: Optional[Dict[str, Any]] = None) -> str:
    """Initial content of a text / JSON widget: the given (or example) value, else the default."""
    values = spec.example if values is None else values
    example = (values or {}).get(param.name, OMIT)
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

def initial_value(spec: registry.OperationSpec, param: registry.Param, values: Optional[Dict[str, Any]] = None):
    """Initial value of a non-text widget: the given (or example) value, else the default."""
    values = spec.example if values is None else values
    value = (values or {}).get(param.name, OMIT)
    if value is OMIT:
        return None if param.required else param.default
    return value


def widget_state(spec: registry.OperationSpec, param: registry.Param, value: Any, columns: List[str],
                 datasets: List[str], partial: bool = False) -> Any:
    """
    The session-state value that makes the widget of ``param`` show ``value``
    (OMIT when the widget cannot show it, e.g. a column the data does not have).
    ``partial`` keeps the valid part of column / dataset lists instead.
    """
    kind = param.kind
    if kind in ("column", "dataset"):
        return value if value in (columns if kind == "column" else datasets) else OMIT
    if kind in ("columns", "datasets"):
        pool = columns if kind == "columns" else datasets
        items = [value] if isinstance(value, str) else list(value or [])
        valid = [c for c in items if c in pool]
        return valid if partial or len(valid) == len(items) else OMIT
    if kind == "bool":
        return bool(value)
    if kind == "choice":
        if value is None:
            return None if not param.required and param.default is None else OMIT
        return value if value in param.choices else OMIT
    if kind in ("int", "float") and (param.required or param.default is not None):
        if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
            return OMIT
        return (int if kind == "int" else float)(value)
    return initial_text(spec, param, {param.name: value})


def _options(param, columns, datasets):
    kind = param.kind
    if kind == "column":
        return ([""] if not param.required else []) + columns
    if kind in ("columns", "datasets"):
        return columns if kind == "columns" else datasets
    if kind == "dataset":
        return datasets
    if kind == "choice":
        return ([None] if not param.required and param.default is None else []) + list(param.choices)
    return None


def _prepare_state(st, spec, param, columns, datasets, key, values):
    """
    Initialize the widget through the session state (never through a default argument, so the widget
    keeps its identity across reruns) and drop stored values the current options no longer allow.
    """
    options = _options(param, columns, datasets)
    if key in st.session_state and options is not None:
        current = st.session_state[key]
        items = current if isinstance(current, list) else [current]
        if any(item not in options for item in items):
            del st.session_state[key]
    if key not in st.session_state:
        value = widget_state(spec, param, initial_value(spec, param, values), columns, datasets, partial=True)
        if value is not OMIT:
            st.session_state[key] = value


def _widget(st, spec, param, columns, datasets, key, values=None):
    from databroom.gui.utils.i18n import lang, t

    label = param.name + ("" if param.required else f" ({t('optional')})")
    help_text = guides.param_help(param, lang()) or None
    kind = param.kind
    if kind == "dataset" and not datasets:
        st.caption(t("'{param}': register a dataset in the datasets panel first", param=param.name))
        return None
    _prepare_state(st, spec, param, columns, datasets, key, values)
    options = _options(param, columns, datasets)
    if kind == "column":
        return st.selectbox(label, options, key=key, help=help_text) or None
    if kind in ("columns", "datasets"):
        return st.multiselect(label, options, key=key, help=help_text)
    if kind == "dataset":
        return st.selectbox(label, options, key=key, help=help_text)
    if kind == "bool":
        return st.checkbox(label, key=key, help=help_text)
    if kind == "choice":
        return st.selectbox(label, options, key=key, help=help_text,
                            format_func=lambda v: "—" if v is None else str(v))
    if kind in ("int", "float") and (param.required or param.default is not None):
        if kind == "int":
            return int(st.number_input(label, step=1, key=key, help=help_text))
        return float(st.number_input(label, format="%.6g", key=key, help=help_text))
    if kind in JSON_KINDS or kind == "condition":
        return st.text_area(label, key=key, help=(help_text or "") + " (JSON)", height=90)
    return st.text_input(label, key=key, help=help_text)


def open_guide(category: str, name: str):
    """Select the operation in the "Learn" tab (callback: runs before the next rerun)."""
    import streamlit as st

    st.session_state["guide_category"] = category
    st.session_state[f"guide_op_{category}"] = name
    st.session_state["guide_notice"] = name


def render_catalog_operations():
    """Sidebar section with every catalog operation, grouped by category."""
    import streamlit as st

    from databroom import i18n
    from databroom.core.engine import columns as frame_columns
    from databroom.gui.utils.i18n import lang, t
    from databroom.gui.utils.session import sync_history

    broom = st.session_state.broom
    with st.expander("📚 **" + t("Operation catalog") + "**", expanded=False):
        st.caption(t("Base operations and predefined configurations (presets). The same ones as the API, the "
                     "CLI and saved pipelines."))
        # Labels are computed now: format_func may be called outside the script run
        labels = {c: i18n.category_label(c, lang()) for c in categories()}
        category = st.selectbox(t("Category"), list(labels), format_func=labels.get, key="catalog_category")
        specs = catalog_specs(category)
        names = [s.name for s in specs]
        name = st.selectbox(t("Operation"), names, key=f"catalog_op_{category}",
                            format_func=lambda n: n + ("  · preset" if registry.get(n).is_preset else ""))
        spec = registry.get(name)
        guide = guides.get_guide(name, lang())
        if guide:
            st.markdown(f"**{guide.title}.** {guide.what}")
            st.button("🎓 " + t("See interactive example"), key=f"catalog_guide_{name}", on_click=open_guide,
                      args=(spec.category, name), use_container_width=True)
        else:
            st.caption(spec.summary)
        columns = [str(c) for c in frame_columns(broom.get_df())]
        datasets = list(broom.datasets)
        raw = {}
        for param in spec.params:
            raw[param.name] = _widget(st, spec, param, columns, datasets, key=f"catalog_{name}_{param.name}")
        if st.button(t("Apply"), key=f"catalog_apply_{name}", type="primary", use_container_width=True):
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
