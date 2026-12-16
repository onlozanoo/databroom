"""
File upload component for Databroom GUI with Import Preview.
"""
import warnings
from pathlib import Path

import pandas as pd
import streamlit as st

from databroom.core import engine as eng
from databroom.core import file_io
from databroom.core.broom import Broom
from databroom.core.debug_logger import debug_log
from databroom.gui.utils.i18n import t
from databroom.gui.utils.session import sync_history

ENGINE_OPTIONS = {
    eng.AUTO: "Auto (by file size)",
    eng.PANDAS: "pandas",
    eng.POLARS: "polars",
}
PARQUET_SOURCES = {"original": "Original file", "current": "Current (cleaned) data"}
PREVIEW_ROWS = 50
UPLOAD_TYPES = ['csv', 'tsv', 'txt', 'xlsx', 'xls', 'json', 'parquet', 'pkl', 'pickle']
CUSTOM_SEPARATOR = "custom"
SEPARATOR_OPTIONS = {
    ",": "Comma (,)",
    ";": "Semicolon (;)",
    "\t": "Tab",
    "|": "Pipe (|)",
    " ": "Space",
    CUSTOM_SEPARATOR: "Custom...",
}
ENCODINGS = ['utf-8', 'latin-1', 'cp1252']
SEPARATOR_ESCAPES = {"\\t": "\t"}


def render_file_upload():
    """Render the file upload section in the sidebar with preview logic."""
    st.header("📁 " + t("Data Upload"))

    # 1. File Uploader Widget
    uploaded_file = st.file_uploader(
        t("Choose a file"),
        type=UPLOAD_TYPES,
        help=t("Upload CSV / TXT / TSV, Excel, JSON, Parquet or pickle files (pickle only after confirming you "
               "trust it). Text files are read as delimited data and their separator is detected. "
               "Files of 50 MB or more are processed with polars automatically. Uploads are held in memory; "
               "start the GUI with `databroom gui --max-upload-mb N` to change the size limit.")
    )

    # 2. Handle File State
    if uploaded_file is not None:
        # Check for new file
        if _is_new_file(uploaded_file):
            _initialize_import_state(uploaded_file)

        # 3. Render Preview/Config OR Success State
        if st.session_state.get('show_preview', False):
            _render_preview_screen(uploaded_file)
        else:
            # File loaded and accepted
            if st.session_state.broom:
                df = st.session_state.broom.get_df()
                st.success("✅ " + t("Loaded: {name}", name=uploaded_file.name))
                st.info(t("{rows} rows × {cols} cols", rows=f"{df.shape[0]:,}", cols=f"{df.shape[1]:,}"))
                _render_engine_badge()
                _render_fallback_notice(uploaded_file.name)

                # Option to reload config
                if st.button("🔄 " + t("Re-configure Import")):
                    st.session_state['show_preview'] = True
                    st.rerun()

                _render_parquet_conversion(uploaded_file.name)

def _is_new_file(uploaded_file):
    """Check if the uploaded file is different from the current one."""
    current = st.session_state.get('uploaded_file_name')
    return current != uploaded_file.name

def _initialize_import_state(uploaded_file):
    """Initialize session state for specific file type."""
    debug_log(f"Initializing import state for {uploaded_file.name}", "GUI")
    st.session_state['uploaded_file_name'] = uploaded_file.name
    st.session_state['show_preview'] = True

    # Reset broom to avoid carrying over old data
    st.session_state.broom = None
    st.session_state['parquet_export'] = None

    # Default params based on extension
    params = {}
    if file_io.is_delimited(uploaded_file.name):
        # .tsv -> tab; .csv / .txt -> detected from the first lines (the user can change it)
        sep = file_io.default_separator(uploaded_file) or file_io.sniff_separator(uploaded_file)
        params = {'sep': sep, 'encoding': 'utf-8', 'header': 0}
        # Widgets are initialized through session_state (not default args) so a new file resets them
        _init_csv_widgets(params, overwrite=True)
    elif uploaded_file.name.lower().endswith(('.xlsx', '.xls')):
        params = {'header': 0}

    st.session_state['import_params'] = params
    st.session_state['import_engine'] = eng.AUTO

def _render_preview_screen(uploaded_file):
    """Render the configuration options and data preview."""
    st.markdown("---")
    st.subheader("⚙️ " + t("Import Settings"))

    # render options based on file type
    params = st.session_state.get('import_params', {})

    from databroom.gui.components.datasets import is_pickle, render_pickle_consent
    if is_pickle(uploaded_file.name):
        if not render_pickle_consent("main_pickle_trust"):
            st.info(t("Confirm that you trust the file to read it."))
            return params
        params = {**params, 'trust_pickle': True}

    if file_io.is_delimited(uploaded_file.name):
        params = _render_csv_options(params)
        if params is None:  # invalid custom separator: the message is already shown
            return None
    elif uploaded_file.name.lower().endswith(('.xlsx', '.xls')):
        params = _render_excel_options(params, uploaded_file)

    st.session_state['import_params'] = params

    engine_choice = _render_engine_options(uploaded_file)

    # Preview Data
    st.markdown("### 👁️ " + t("Data Preview (First {n} rows)", n=PREVIEW_ROWS))
    try:
        # CRITICAL: Reset file pointer before reading
        uploaded_file.seek(0)

        # Only read the first rows for the preview. pandas streams just those rows from
        # CSV/Excel, while polars would copy the whole upload first (slow for GB files).
        # Parquet previews use polars, which reads only the first row group.
        # The chosen engine is applied when the data is loaded.
        preview_kwargs = params.copy()
        name = uploaded_file.name.lower()
        preview_engine = eng.POLARS if name.endswith('.parquet') else eng.PANDAS
        if not name.endswith('.json'):  # pandas can't limit rows of a JSON array
            preview_kwargs['nrows'] = PREVIEW_ROWS

        preview_broom = Broom.from_file(uploaded_file, engine=preview_engine, **preview_kwargs)
        st.dataframe(eng.to_pandas(eng.head(preview_broom.get_df(), PREVIEW_ROWS)))

        # Load Button
        if st.button("✅ " + t("Load Data"), type="primary", use_container_width=True):
            _finalize_load(uploaded_file, params, engine_choice)

    except Exception as e:
        st.error("❌ " + t("Error generating preview: {error}", error=e))
        st.caption(t("Tip: Try changing the Separator or Encoding options above."))

def _render_engine_options(uploaded_file):
    """Show the detected file size, the engine Auto would pick, and an override."""
    # Cache per upload: sizing a Parquet upload reads a sample of it
    cache_key = (uploaded_file.name, getattr(uploaded_file, 'size', None))
    cached = st.session_state.get('engine_estimate')
    if not cached or cached[0] != cache_key:
        cached = (cache_key, eng.select_engine(uploaded_file, eng.AUTO))
        st.session_state['engine_estimate'] = cached
    auto_engine, reason, size_bytes = cached[1]
    st.caption("📏 " + t("{size} → Auto picks **{engine}** ({reason})", size=eng.format_size(size_bytes),
                         engine=auto_engine, reason=reason))

    values = list(ENGINE_OPTIONS)
    labels = {value: t(label) for value, label in ENGINE_OPTIONS.items()}
    current = st.session_state.get('import_engine', eng.AUTO)
    engine = st.selectbox(
        t("Engine"),
        options=values,
        index=values.index(current) if current in values else 0,
        format_func=labels.get,
        help=t("pandas is used for small files and polars for large ones (≥ 50 MB). "
               "Override it here if you need a specific engine."),
        key='import_engine_select'
    )
    st.session_state['import_engine'] = engine
    return engine

def parse_custom_separator(text):
    """A custom separator is one character; ``\\t`` is accepted for tab. None when invalid."""
    value = SEPARATOR_ESCAPES.get(text, text or "")
    return value if len(value) == 1 else None

def _init_csv_widgets(params, overwrite=False):
    """Set the separator / encoding widget state from import params."""
    sep = params.get('sep', ',')
    known = sep in SEPARATOR_OPTIONS and sep != CUSTOM_SEPARATOR
    encoding = params.get('encoding', 'utf-8')
    values = {
        'csv_sep_choice': sep if known else CUSTOM_SEPARATOR,
        'csv_sep_custom': "" if known else ("\\t" if sep == "\t" else sep),
        'csv_encoding': encoding if encoding in ENCODINGS else 'utf-8',
    }
    for key, value in values.items():
        if overwrite or key not in st.session_state:
            st.session_state[key] = value

def _render_csv_options(params):
    """Render delimited text options (separator, encoding). None when the separator is invalid."""
    _init_csv_widgets(params)  # after "Re-configure Import" Streamlit may have dropped the widget state
    labels = {value: t(label) for value, label in SEPARATOR_OPTIONS.items()}

    col1, col2 = st.columns(2)
    with col1:
        choice = st.selectbox(
            t("Separator"),
            options=list(SEPARATOR_OPTIONS),
            format_func=labels.get,
            help=t("Character between the values of a row. It is detected from the first lines of the file."),
            key='csv_sep_choice'
        )
    with col2:
        encoding = st.selectbox(t("Encoding"), options=ENCODINGS, key='csv_encoding')

    sep = choice
    if choice == CUSTOM_SEPARATOR:
        text = st.text_input(
            t("Custom separator"),
            max_chars=2,
            placeholder="~",
            help=t("A single character, for example ~ or ^. Type \\t for tab."),
            key='csv_sep_custom'
        )
        sep = parse_custom_separator(text)
        if sep is None:
            st.warning(t("Type the separator: a single character (\\t for tab)."))
            return None

    params['sep'] = sep
    params['encoding'] = encoding
    return params

def _render_excel_options(params, uploaded_file):
    """Render Excel specific options."""
    try:
        uploaded_file.seek(0)
        xl = pd.ExcelFile(uploaded_file)
        sheet_names = xl.sheet_names

        sheet = st.selectbox(
            t("Sheet"),
            options=sheet_names,
            index=0,
            key='excel_sheet'
        )
        params['sheet_name'] = sheet
    except Exception:
        # Fallback if ExcelFile fails (though preview will likely fail too)
        pass

    return params

def _finalize_load(uploaded_file, params, engine_choice=eng.AUTO):
    """Finalize the data loading process."""
    try:
        debug_log(f"Finalizing data load (engine={engine_choice})...", "GUI")
        uploaded_file.seek(0)

        with warnings.catch_warnings():
            # The GUI shows its own notice for the Parquet bridge
            warnings.simplefilter("ignore", file_io.DatabroomFallbackWarning)
            broom = Broom.from_file(uploaded_file, engine=engine_choice, **params)

        st.session_state.broom = broom
        st.session_state.original_df = eng.copy_df(broom.get_df())
        st.session_state.engine_choice = engine_choice
        st.session_state.show_preview = False
        st.session_state['parquet_export'] = None
        st.session_state['prepared_downloads'] = None

        sync_history()
        st.session_state.cleaning_history = [] # Reset history on new load

        st.success(t("Data loaded successfully!"))
        st.rerun()

    except Exception as e:
        st.error(t("Error loading final data: {error}", error=e))

def _render_engine_badge():
    """Show the engine in use and why it was chosen."""
    broom = st.session_state.broom
    report = broom.load_report
    detail = f" · {report.size_label} · {report.reason}" if report else ""
    st.caption("⚙️ " + t("Engine: **{engine}**", engine=broom.engine) + detail)

@st.cache_data(show_spinner=False, max_entries=2)
def _read_file_bytes(path: str) -> bytes:
    return Path(path).read_bytes()

def _render_fallback_notice(file_name: str):
    """Explain the Parquet bridge and offer the temporary Parquet for download."""
    report = st.session_state.broom.load_report
    if report is None or not report.fallback_used:
        return

    st.warning(
        "⚠️ " + t("**Polars couldn't read this file directly**, so it was read with pandas and "
                 "converted to a temporary Parquet file. Processing continues on polars.") + "\n\n"
        + t("Reason: `{reason}`", reason=report.fallback_reason) + "\n\n"
        "💡 " + t("Save the Parquet below and upload it next time: it loads much faster.")
    )
    temp_path = report.temp_parquet_path
    if temp_path and Path(temp_path).exists():
        st.download_button(
            "💾 " + t("Save this Parquet"),
            data=_read_file_bytes(temp_path),
            file_name=f"{Path(file_name).stem}.parquet",
            mime="application/octet-stream",
            use_container_width=True,
            key="download_bridge_parquet",
        )

def _render_parquet_conversion(file_name: str):
    """Convert the original or the cleaned data to Parquet and offer it for download."""
    with st.expander("📦 " + t("Convert to Parquet"), expanded=False):
        st.caption(t("Parquet files are smaller and load much faster. Download one to reuse it next time."))
        sources = {value: t(label) for value, label in PARQUET_SOURCES.items()}
        choice = st.radio(
            t("Data to convert"),
            options=list(PARQUET_SOURCES),
            format_func=sources.get,
            key="parquet_source_choice",
            horizontal=True,
        )
        history_len = len(st.session_state.broom.get_history())
        export_key = (choice, history_len)

        if st.button("📦 " + t("Convert to Parquet"), use_container_width=True, key="convert_parquet_btn"):
            df = st.session_state.original_df if choice == "original" else st.session_state.broom.get_df()
            if df is None:
                df = st.session_state.broom.pipeline.df_original
            with st.spinner(t("Converting to Parquet...")):
                try:
                    data = file_io.to_parquet_bytes(df)
                    suffix = "" if choice == "original" else "_cleaned"
                    st.session_state['parquet_export'] = {
                        'key': export_key,
                        'data': data,
                        'name': f"{Path(file_name).stem}{suffix}.parquet",
                    }
                except Exception as e:
                    st.error(t("Error converting to Parquet: {error}", error=e))

        export = st.session_state.get('parquet_export')
        if export and export['key'] == export_key:
            st.caption(t("Ready: {name} ({size})", name=export['name'], size=eng.format_size(len(export['data']))))
            st.download_button(
                "📥 " + t("Download Parquet"),
                data=export['data'],
                file_name=export['name'],
                mime="application/octet-stream",
                use_container_width=True,
                key="download_converted_parquet",
            )
