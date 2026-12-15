"""
"Aprende" tab: an interactive example for every operation.

The user picks an operation, switches between ready-made scenarios or edits
the parameters, and immediately sees the input, the result with the changes
highlighted, and the same step as API call, pipeline JSON, CLI and generated
pandas / polars / R / SQL Server code. It runs on demo data (or on a preview
of the user's data) and never modifies the user's data.
"""

import json
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from databroom.core import engine as eng
from databroom.core import guides, registry
from databroom.gui.components.op_forms import OMIT, _widget, build_params, widget_state

PREVIEW_ROWS = 30
STACK_ABOVE_COLUMNS = 6

GREEN = "background-color: rgba(46, 160, 67, 0.25)"
YELLOW = "background-color: rgba(210, 153, 34, 0.35)"
RED = "background-color: rgba(248, 81, 73, 0.22); text-decoration: line-through"

LANGUAGE_TABS = [("pandas", "pandas", "python"), ("polars", "polars", "python"), ("r", "R", "r"),
                 ("tsql", "SQL Server", "sql")]


# ---------------------------------------------------------------------------
# Helpers (pure)
# ---------------------------------------------------------------------------

def kind_label(spec: registry.OperationSpec) -> str:
    guide = guides.get_guide(spec.name)
    if guide and guide.replacement:
        return "obsoleta"
    if spec.legacy:
        return "original"
    return "preset" if spec.is_preset else "operación base"


def ordered_names(category: str) -> List[str]:
    """Base operations, then presets, then the original operations of a category."""
    rank = {"operación base": 0, "preset": 1, "original": 2, "obsoleta": 3}
    specs = registry.all_operations(category=category)
    return [s.name for s in sorted(specs, key=lambda s: (rank[kind_label(s)], s.name))]


def option_label(name: str) -> str:
    guide = guides.get_guide(name)
    title = guide.title if guide else name
    return f"{title}  ·  {name}  ·  {kind_label(registry.get(name))}"


def format_value(value: Any) -> str:
    if isinstance(value, (list, dict, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    try:
        if value is None or pd.isna(value):
            return "None"
    except (TypeError, ValueError):
        pass
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        return f"{value:.2f}" if abs(value) >= 1e6 else f"{value:.6g}"
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d") if value == value.normalize() else str(value)
    return str(value)


def styled(df: pd.DataFrame, new_columns=(), changed: Optional[pd.DataFrame] = None,
           rows: Optional[List[bool]] = None, row_css: str = ""):
    """pandas Styler with the changes highlighted (falls back to the plain frame)."""
    df = df.reset_index(drop=True)

    def css(_):
        out = pd.DataFrame("", index=df.index, columns=df.columns)
        for c in new_columns:
            if c in out.columns:
                out[c] = GREEN
        if changed is not None and changed.shape == df.shape:
            out = out.mask(changed.to_numpy() & (out == "").to_numpy(), YELLOW)
        if rows is not None and len(rows) == len(df):
            out.loc[pd.Series(rows, index=df.index), :] = row_css
        return out

    try:
        return df.style.apply(css, axis=None).format(format_value)
    except Exception:  # duplicated column names or exotic values: show it plain
        return df


# ---------------------------------------------------------------------------
# Running (cached for the demo data)
# ---------------------------------------------------------------------------

def _package(res: guides.RunResult) -> Dict[str, Any]:
    out = {"error": res.error, "before": eng.to_pandas(res.before), "output": res.output,
           "result": None, "kwargs": None, "code": None}
    if res.error is None:
        out["result"] = eng.to_pandas(res.result)
        out["kwargs"] = dict(res.broom.get_history()[-1].get("kwargs") or {})
        out["code"] = guides.generated_code(res.broom)
    return out


@st.cache_data(max_entries=128, show_spinner=False)
def _run_demo(name: str, params_json: str, engine: str) -> Dict[str, Any]:
    return _package(guides.run(name, json.loads(params_json), engine=engine))


def run_step(name: str, params: Dict[str, Any], engine: str, data=None, datasets=None) -> Dict[str, Any]:
    if data is None:
        return _run_demo(name, json.dumps(params, sort_keys=True, default=str), engine)
    return _package(guides.run(name, params, data=data, datasets=datasets, engine=engine))


# ---------------------------------------------------------------------------
# "Use it on my data": prefill the sidebar catalog form
# ---------------------------------------------------------------------------

def send_to_sidebar(name: str, params: Dict[str, Any], columns: List[str], datasets: List[str]):
    """Callback: select the operation in the sidebar form and copy the parameters that fit the data."""
    spec = registry.get(name)
    st.session_state["catalog_category"] = spec.category
    st.session_state[f"catalog_op_{spec.category}"] = name
    skipped = []
    for p in spec.params:
        if p.name in params:
            value = params[p.name]
        elif p.required:
            continue
        else:
            value = p.default
        state = widget_state(spec, p, value, columns, datasets)
        if state is OMIT:
            skipped.append(p.name)
            continue
        st.session_state[f"catalog_{name}_{p.name}"] = state
    st.session_state["guide_sent"] = {"name": name, "skipped": skipped}


def _reset(name: str):
    key = f"guide_version_{name}"
    st.session_state[key] = st.session_state.get(key, 0) + 1


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _user_broom():
    return st.session_state.get("broom")


def render_playground():
    st.subheader("🎓 Aprende: cada operación con un ejemplo interactivo")
    st.caption("Elige una operación, cambia de escenario o edita los parámetros: el resultado y el código se "
               "actualizan al instante. Aquí nada modifica tus datos.")
    notice = st.session_state.pop("guide_notice", None)
    if notice:
        st.info(f"Mostrando el ejemplo de `{notice}`.")

    cats = {k: v for k, v in registry.CATEGORIES.items() if registry.all_operations(category=k)}
    c1, c2 = st.columns([1, 2])
    category = c1.selectbox("Categoría", list(cats), format_func=lambda c: cats[c], key="guide_category")
    name = c2.selectbox("Operación", ordered_names(category), format_func=option_label,
                        key=f"guide_op_{category}")
    spec = registry.get(name)
    guide = guides.get_guide(name)
    if guide is None:  # an operation registered without a guide: still usable, with its own example
        st.markdown(f"### `{name}`")
        st.write(spec.summary)
        return
    _render_header(spec, guide)
    _render_lab(spec, guide)


def _render_header(spec, guide):
    st.markdown(f"### {guide.title}")
    st.caption(f"`{spec.name}` · {kind_label(spec)} · {registry.CATEGORIES.get(spec.category, spec.category)}")
    if guide.replacement:
        st.warning(f"Operación obsoleta: se conserva para que los pipelines antiguos sigan funcionando. "
                   f"Usa `{guide.replacement}`.")
    left, right = st.columns(2)
    left.markdown(f"**Qué hace**  \n{guide.what}")
    right.markdown(f"**Cuándo usarla**  \n{guide.when}")
    items = guides.catalog_items_for(spec.name)
    if items:
        st.caption("Cubre del catálogo: " + " · ".join(items))
    if guide.tips:
        with st.expander("💡 Consejos y detalles", expanded=False):
            for tip in guide.tips:
                st.markdown(f"- {tip}")


def _render_lab(spec, guide):
    name = spec.name
    labels = [s.label for s in guide.scenarios]
    index = st.radio("Escenario", list(range(len(labels))), format_func=lambda i: labels[i], horizontal=True,
                     key=f"guide_scenario_{name}")
    scenario = guide.scenarios[index]
    if scenario.note:
        st.info(scenario.note, icon="🔎")
    if scenario.fails:
        st.caption("⚠️ Este escenario muestra un error a propósito, para que veas cómo te protege la validación.")

    broom = _user_broom()
    sources = ["ejemplo"] + (["mis datos"] if broom is not None else [])
    if st.session_state.get("guide_source") not in sources:
        st.session_state["guide_source"] = "ejemplo"
    c1, c2 = st.columns(2)
    source = c1.radio("Datos", sources, horizontal=True, key="guide_source",
                      format_func=lambda s: f"Ejemplo: {guide.data_label()}" if s == "ejemplo"
                      else f"Mis datos (primeras {PREVIEW_ROWS} filas)")
    engine = c2.radio("Motor", ["pandas", "polars"], horizontal=True, key="guide_engine",
                      help="Ambos motores dan el mismo resultado.")

    datasets = guides.extra_datasets()
    data = None
    if source == "mis datos":
        data = eng.to_pandas(broom.get_df()).head(PREVIEW_ROWS)
        for alias in broom.datasets:
            datasets[alias] = broom.get_dataset(alias)
        st.caption("Los escenarios usan columnas de los datos de ejemplo: ajusta los parámetros a tus columnas.")
    frame = data if data is not None else guide.frame()
    columns = [str(c) for c in frame.columns]

    version = st.session_state.get(f"guide_version_{name}", 0)
    prefix = f"guide_{name}_{index}_{source}_{version}_"
    raw = _render_params(spec, scenario, columns, list(datasets), prefix)
    st.button("↺ Volver a los valores del escenario", key=f"guide_reset_{name}", on_click=_reset, args=(name,))

    try:
        params = build_params(spec, raw)
    except ValueError as exc:
        st.error(f"❌ {exc}")
        return
    result = run_step(name, params, engine, data=data, datasets=datasets if data is not None else None)
    _render_result(spec, guide, result, frame)
    if result["error"] is None:
        _render_code(spec, params, result)
    _render_reference(spec)
    _render_use_on_my_data(spec, params, broom)


def _render_params(spec, scenario, columns, datasets, prefix) -> Dict[str, Any]:
    if not spec.params:
        st.caption("Esta operación no tiene parámetros.")
        return {}
    main = [p for p in spec.params if p.name in scenario.params or p.required]
    extra = [p for p in spec.params if p not in main]
    raw: Dict[str, Any] = {}
    with st.container(border=True):
        st.markdown("**Parámetros**: cámbialos y observa el resultado.")
        grid = st.columns(2)
        for i, p in enumerate(main):
            with grid[i % 2]:
                raw[p.name] = _widget(st, spec, p, columns, datasets, key=prefix + p.name, values=scenario.params)
        if extra:
            with st.expander(f"Más parámetros opcionales ({len(extra)})"):
                grid = st.columns(2)
                for i, p in enumerate(extra):
                    with grid[i % 2]:
                        raw[p.name] = _widget(st, spec, p, columns, datasets, key=prefix + p.name,
                                              values=scenario.params)
    return raw


def _show(df, caption: str, **style):
    st.markdown(f"**{caption}** · {df.shape[0]} × {df.shape[1]}")
    st.dataframe(styled(df, **style), hide_index=True, use_container_width=True)


def _render_result(spec, guide, result, frame):
    before = result["before"]
    if result["error"] is not None:
        st.error(f"❌ {result['error']}")
        _show(before, "Entrada")
        return
    after = result["result"]
    diff = guides.compare_frames(before, after, reshaped=bool(result["output"]))
    m1, m2, m3 = st.columns(3)
    m1.metric("Filas", after.shape[0], delta=after.shape[0] - before.shape[0] or None)
    m2.metric("Columnas", after.shape[1], delta=after.shape[1] - before.shape[1] or None)
    m3.metric("Valores modificados", diff.changed_cells)
    if result["output"]:
        st.success(f"Tus datos no cambian: el resultado se guarda como dataset `{result['output']}`.")
    st.markdown("  \n".join(f"• {line}" for line in diff.summary(before, after)))

    stacked = before.shape[1] > STACK_ABOVE_COLUMNS or after.shape[1] > STACK_ABOVE_COLUMNS
    left, right = (st.container(), st.container()) if stacked else st.columns(2)
    with left:
        _show(before, "Entrada", rows=diff.removed_rows, row_css=RED)
    with right:
        _show(after, f"Resultado (dataset `{result['output']}`)" if result["output"] else "Resultado",
              new_columns=diff.new_columns, changed=diff.changed, rows=diff.added_rows, row_css=GREEN)
    st.caption("🟩 nuevo · 🟨 modificado · 🟥 eliminado · None = valor faltante")

    used = guides.datasets_used(spec.name, result["kwargs"] or {})
    if used:
        with st.expander("Otros datasets usados en el ejemplo: " + ", ".join(f"`{a}`" for a in used)):
            extras = guides.extra_datasets()
            for alias in used:
                if alias in extras:
                    st.markdown(f"`{alias}`: {guides.EXTRA_DESCRIPTIONS.get(alias, '')}")
                    st.dataframe(styled(eng.to_pandas(extras[alias])), hide_index=True, use_container_width=True)
    if registry.get(spec.name).is_preset:
        steps = guides.expansion(spec.name, result["kwargs"] or {})
        text = "\n".join(f"{s['function']}({', '.join(f'{k}={v!r}' for k, v in s['kwargs'].items())})"
                         for s in steps)
        st.markdown("**Por dentro**: este preset es un atajo que se ejecuta como:")
        st.code(text, language="python")


def _render_code(spec, params, result):
    st.markdown("#### El mismo paso en código")
    used = guides.datasets_used(spec.name, result["kwargs"] or {})
    tabs = st.tabs(["Python (Databroom)", "Pipeline JSON", "CLI"] + [label for _, label, _ in LANGUAGE_TABS])
    with tabs[0]:
        st.code(guides.api_snippet(spec.name, params, used), language="python")
    with tabs[1]:
        st.caption("Así queda el paso en un pipeline guardado (.json).")
        st.code(guides.json_snippet(spec.name, result["kwargs"] or {}), language="json")
    with tabs[2]:
        st.code(guides.cli_snippet(spec.name, params, used), language="bash")
    code = result["code"] or {}
    for tab, (lang, label, highlight) in zip(tabs[3:], LANGUAGE_TABS):
        with tab:
            entry = code.get(lang) or {}
            if entry.get("problem"):
                st.warning(f"No se traduce a {label} con la misma semántica: {entry['problem']}. El script "
                           f"exportado se detiene en este paso en vez de dar otro resultado.")
            elif entry.get("code"):
                st.code(entry["code"], language=highlight)


def _render_reference(spec):
    rows = guides.param_table(spec)
    if rows:
        with st.expander("📖 Referencia de parámetros"):
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def _render_use_on_my_data(spec, params, broom):
    sent = st.session_state.get("guide_sent")
    if broom is None:
        st.caption("Carga un archivo en la barra lateral para aplicar esta operación a tus datos.")
        return
    if spec.legacy:
        st.caption("Esta operación original está en la barra lateral, en su propia sección.")
        return
    columns = [str(c) for c in eng.columns(broom.get_df())]
    st.button("📋 Usar esta operación con mis datos", key=f"guide_send_{spec.name}", on_click=send_to_sidebar,
              args=(spec.name, params, columns, list(broom.datasets)),
              help="Carga la operación y estos parámetros en el formulario «📚 Catálogo de operaciones» de la "
                   "barra lateral, para revisarlos y aplicarlos a tus datos.")
    if sent and sent.get("name") == spec.name:
        msg = "Listo: abre «📚 Catálogo de operaciones» en la barra lateral, revisa los parámetros y pulsa Aplicar."
        if sent["skipped"]:
            msg += " Ajusta allí: " + ", ".join(f"`{p}`" for p in sent["skipped"]) + \
                   " (usaban columnas o datasets que tus datos no tienen)."
        st.success(msg)
