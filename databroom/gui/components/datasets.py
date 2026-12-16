"""Named datasets panel: additional sources for joins, concatenation, reconciliation and referential checks."""

import re
import warnings

import streamlit as st

from databroom.core import engine as eng
from databroom.core import file_io
from databroom.gui.utils.i18n import t

PICKLE_TYPES = ("pkl", "pickle")
UPLOAD_TYPES = ["csv", "tsv", "txt", "xlsx", "xls", "json", "ndjson", "jsonl", "parquet", "pkl", "pickle"]


def suggest_alias(file_name: str) -> str:
    stem = re.sub(r"\.[^.]+$", "", file_name or "dataset")
    alias = re.sub(r"[^A-Za-z0-9_]", "_", stem).strip("_") or "dataset"
    return alias if not alias[0].isdigit() else f"ds_{alias}"


def is_pickle(file_name: str) -> bool:
    return (file_name or "").lower().endswith(tuple(f".{t}" for t in PICKLE_TYPES))


def render_pickle_consent(key: str) -> bool:
    """Warning + explicit confirmation required before reading a pickle upload."""
    st.warning("⚠️ " + t(file_io.PICKLE_WARNING))
    return st.checkbox(t("I trust the source of this pickle file"), key=key)


def render_datasets_panel():
    broom = st.session_state.broom
    with st.expander("🗂️ **" + t("Additional datasets") + "**", expanded=False):
        st.caption(t("Register other tables by alias for joins, concatenations, reconciliations and "
                     "referential integrity checks."))
        uploaded = st.file_uploader(t("File"), type=UPLOAD_TYPES, key="extra_dataset_file")
        if uploaded is not None:
            alias = st.text_input("Alias", value=suggest_alias(uploaded.name), key="extra_dataset_alias")
            trusted = render_pickle_consent("extra_dataset_trust") if is_pickle(uploaded.name) else False
            disabled = is_pickle(uploaded.name) and not trusted
            if st.button(t("Register dataset"), key="extra_dataset_add", disabled=disabled, use_container_width=True):
                try:
                    uploaded.seek(0)
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", file_io.DatabroomFallbackWarning)
                        df, _ = file_io.read_file(uploaded, engine=broom.engine, trust_pickle=trusted)
                    broom.add_dataset(alias.strip(), df)
                    st.success("✅ " + t("Dataset '{alias}' registered ({rows} × {cols})", alias=alias,
                                         rows=f"{eng.shape(df)[0]:,}", cols=f"{eng.shape(df)[1]:,}"))
                except Exception as exc:
                    st.error(f"❌ {exc}")

        registered = broom.pipeline.datasets
        if len(registered):
            st.markdown("**" + t("Registered") + "**")
            for alias in registered.aliases():
                entry = registered.entry(alias)
                rows, cols = eng.shape(entry.df)
                origin = t("output of a step") if entry.derived else t("source")
                st.caption(f"`{alias}` · {rows:,} × {cols:,} · {origin}")
        else:
            st.caption(t("No datasets registered."))
