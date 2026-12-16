"""
Data display tabs component for Databroom GUI.
"""

import streamlit as st
import pandas as pd
from datetime import datetime
from jinja2 import Environment, FileSystemLoader
from pathlib import Path
import streamlit.components.v1 as components

try:
    from ydata_profiling import ProfileReport
except ImportError:
    ProfileReport = None

from databroom.core import engine as eng
from databroom.core import file_io
from databroom.core.debug_logger import debug_log
from databroom.generators.base import CodeGenerator

DISPLAY_ROWS = 1000
PROFILING_MAX_ROWS = 100_000
# Above this in-memory size, download files are built on request instead of on every rerun
EAGER_DOWNLOAD_MAX_BYTES = 50 * 1024 ** 2

def _format_operation_summary(operation) -> str:
    """Format a history operation entry into a human-readable summary.
    
    Args:
        operation: Dictionary containing operation metadata or string (legacy format)
        
    Returns:
        Formatted string summary of the operation
    """
    # Handle legacy string format
    if isinstance(operation, str):
        return f"✓ {operation}"
    
    # Handle dictionary format
    if not isinstance(operation, dict):
        return f"✓ {str(operation)}"
    
    func_name = operation.get('function', 'Unknown')
    timestamp = operation.get('timestamp', '')
    time_only = timestamp.split(' ')[-1] if timestamp else ''
    
    # Format function name to be more readable
    readable_name = func_name.replace('_', ' ').title()
    
    # Build parameter string
    params = []
    if operation.get('args'):
        for arg in operation['args']:
            params.append(str(arg))
    
    if operation.get('kwargs'):
        for key, value in operation['kwargs'].items():
            if isinstance(value, bool):
                if value:
                    params.append(key)
            elif isinstance(value, (int, float)):
                params.append(f"{key}: {value}")
            elif isinstance(value, str):
                params.append(f"'{value}'")
            elif isinstance(value, list):
                if len(value) <= 3:
                    params.append(f"{key}: {value}")
                else:
                    params.append(f"{key}: [{len(value)} items]")
            elif isinstance(value, dict):
                text = ", ".join(f"{k}: {v}" for k, v in value.items())
                params.append(f"{key}: {{{text if len(text) <= 60 else str(len(value)) + ' items'}}}")
    
    param_str = f" ({', '.join(params)})" if params else ""
    
    # Format shape change
    shape_change = operation.get('shape_change', {})
    before = shape_change.get('before')
    after = shape_change.get('after')
    
    if before and after:
        shape_str = f" - {before[0]}×{before[1]} → {after[0]}×{after[1]}"
    else:
        shape_str = ""
    
    # Build final summary
    summary = f"✓ {readable_name}{param_str}{shape_str}"
    if time_only:
        summary += f" - {time_only}"
    
    return summary

def render_data_tabs():
    """Render all data display tabs."""
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["📊 Current Data", "📝 History & Pipeline", "🔍 Data Info",
                                                  "💾 Export Code", "✅ Validation & Datasets", "🎓 Aprende"])
    
    # Track tab interactions
    if st.session_state.get('current_tab') != tab1:
        st.session_state.last_interaction = 'tab_change'
    
    with tab1:
        _render_current_data_tab()
    
    with tab2:
        _render_history_tab()
    
    with tab3:
        _render_data_info_tab()
    
    with tab4:
        _render_export_code_tab()

    with tab5:
        _render_results_tab()

    with tab6:
        from databroom.gui.components.playground import render_playground
        render_playground()

def _render_current_data_tab():
    """Render the current DataFrame display tab."""
    broom = st.session_state.broom
    current_df = broom.get_df()
    n_rows, n_cols = eng.shape(current_df)

    title_col, engine_col = st.columns([4, 1])
    with title_col:
        st.subheader("Current DataFrame")
    with engine_col:
        st.markdown(f"⚙️ Engine: **{broom.engine}**")
    
    # Show basic stats
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Rows", f"{n_rows:,}")
    with col2:
        st.metric("Columns", n_cols)
    with col3:
        st.metric("Missing %", f"{eng.percent_missing(current_df):.1f}%")
    with col4:
        st.metric("Memory Usage", eng.format_size(eng.memory_bytes(current_df)))
    
    # Display DataFrame (capped so large data stays responsive)
    st.dataframe(eng.to_pandas(eng.head(current_df, DISPLAY_ROWS)), use_container_width=True, height=400)
    if n_rows > DISPLAY_ROWS:
        st.caption(f"Showing the first {DISPLAY_ROWS:,} of {n_rows:,} rows. Downloads include every row.")
    
    # Download cleaned data
    if len(st.session_state.cleaning_history) > 0:
        _render_cleaned_downloads(current_df)

def _render_cleaned_downloads(current_df):
    """CSV/Parquet downloads of the cleaned data.

    Small data: the buttons are ready immediately. Large data: serializing on every
    rerun would freeze the app, so the files are built only when asked for and
    cached until the data changes.
    """
    formats = {
        "CSV": (file_io.to_csv_bytes, "cleaned_data.csv", "text/csv"),
        "Parquet": (file_io.to_parquet_bytes, "cleaned_data.parquet", "application/octet-stream"),
    }
    eager = eng.memory_bytes(current_df) <= EAGER_DOWNLOAD_MAX_BYTES
    # Every operation / step back / reset produces a new DataFrame object
    version = (len(st.session_state.broom.get_history()), id(current_df))
    prepared = st.session_state.get('prepared_downloads') or {}

    columns = st.columns(len(formats))
    for column, (label, (serialize, file_name, mime)) in zip(columns, formats.items()):
        with column:
            cached = prepared.get(label)
            if eager:
                data = serialize(current_df)
            elif cached and cached[0] == version:
                data = cached[1]
            else:
                if st.button(f"⚙️ Prepare {label} download", use_container_width=True, key=f"prepare_{label}"):
                    with st.spinner(f"Building {label} file..."):
                        prepared[label] = (version, serialize(current_df))
                        st.session_state['prepared_downloads'] = prepared
                    st.rerun()
                continue
            st.download_button(
                label=f"📥 Download Cleaned {label}",
                data=data,
                file_name=file_name,
                mime=mime,
                use_container_width=True,
                key=f"download_cleaned_{label}",
            )
    if not eager:
        st.caption("Large dataset: download files are built on request.")

def _render_history_tab():
    """Render the cleaning history tab."""
    st.subheader("Cleaning History")

    # Pipeline upload and run section
    st.markdown("---")
    st.subheader("Run Saved Pipeline")

    # File uploader for pipeline JSON
    pipeline_file = st.file_uploader(
        "Upload Pipeline JSON File",
        type=['json'],
        help="Upload a saved pipeline JSON file to run on current data",
        key="pipeline_uploader"
    )

    if pipeline_file is not None:
        # Store pipeline content in session state
        if 'uploaded_pipeline' not in st.session_state or st.session_state.uploaded_pipeline_name != pipeline_file.name:
            try:
                import json
                from databroom.core.pipeline_io import migrate
                pipeline_data = migrate(json.load(pipeline_file))
                st.session_state.uploaded_pipeline = pipeline_data
                st.session_state.uploaded_pipeline_name = pipeline_file.name
                st.success(f"✅ Pipeline loaded: {pipeline_file.name}")
                st.info(f"Contains {len(pipeline_data['steps'])} operations")
                needed = [a for a in pipeline_data.get('datasets', {}) if a not in st.session_state.broom.datasets]
                if needed:
                    st.warning("Register these datasets in the sidebar before running it: " + ", ".join(needed))
            except Exception as e:
                st.error(f"Error loading pipeline: {e}")
                st.session_state.uploaded_pipeline = None
                st.session_state.uploaded_pipeline_name = None

    # Run Pipeline button
    if st.session_state.get('uploaded_pipeline') and st.session_state.broom:
        if st.button(
            "🚀 Run Pipeline",
            help="Execute the loaded pipeline on current data",
            use_container_width=True,
            type="primary",
            key="run_pipeline_btn"
        ):
            try:
                # Execute pipeline
                loaded_history = st.session_state.uploaded_pipeline
                st.session_state.broom.pipeline.run_pipeline(None, loaded_history)

                # Sync session state
                from databroom.gui.utils.session import sync_history
                sync_history()

                st.success("✅ Pipeline executed successfully!")
                st.info(f"Applied {len(loaded_history['steps'])} operations")
                st.rerun()

            except Exception as e:
                st.error(f"Error executing pipeline: {e}")
    elif st.session_state.get('uploaded_pipeline') and not st.session_state.broom:
        st.warning("Load data first before running a pipeline")
    elif not st.session_state.get('uploaded_pipeline'):
        st.info("Upload a pipeline JSON file to run it")

    st.markdown("---")

    # Save Pipeline section
    st.markdown("---")
    st.subheader("💾 Save Current Pipeline")

    # Save pipeline button
    if st.session_state.broom and len(st.session_state.cleaning_history) > 0:
        col1, col2 = st.columns([3, 1])

        with col1:
            pipeline_filename = st.text_input(
                "Pipeline filename:",
                value="cleaning_pipeline.json",
                help="Name for the pipeline JSON file",
                key="pipeline_filename"
            )

        with col2:
            if st.button(
                "💾 Save Pipeline",
                help="Save the current cleaning operations as a reusable pipeline",
                use_container_width=True,
                type="secondary",
                key="save_pipeline_btn"
            ):
                try:
                    # Save the pipeline
                    success = st.session_state.broom.save_pipeline(pipeline_filename)

                    if success:
                        st.success(f"✅ Pipeline saved as: {pipeline_filename}")
                        st.info(f"Contains {len(st.session_state.cleaning_history)} operations")

                        # Provide download link
                        try:
                            with open(pipeline_filename, 'r') as f:
                                pipeline_content = f.read()
                            st.download_button(
                                label="📥 Download Pipeline File",
                                data=pipeline_content,
                                file_name=pipeline_filename,
                                mime="application/json",
                                help="Download the pipeline JSON file"
                            )
                        except Exception as e:
                            st.warning(f"Pipeline saved but download preparation failed: {e}")
                    else:
                        st.error(f"❌ Failed to save pipeline to: {pipeline_filename}")

                except Exception as e:
                    st.error(f"Error saving pipeline: {e}")
    elif not st.session_state.broom:
        st.info("Load data first before saving a pipeline")
    else:
        st.info("Perform some cleaning operations first to save a pipeline")

    st.markdown("---")
    st.markdown("---")

    # Current cleaning history
    st.subheader("Current Session History")
    if st.session_state.cleaning_history:
        # Display simplified summaries
        for operation in st.session_state.cleaning_history:
            summary = _format_operation_summary(operation)
            st.markdown(f"- {summary}")

        # Show technical history from broom
        with st.expander("Technical Details"):
            history = st.session_state.broom.get_history()
            for entry in history:
                st.code(entry, language="text")
    else:
        st.info("No cleaning operations performed yet.")

def _render_data_info_tab():
    """Render the data information tab."""
    st.subheader("Data Information")
    current_df = st.session_state.broom.get_df()
    
    if ProfileReport is None:
        st.warning("⚠️ `ydata-profiling` is not installed. Please install it to use automatic EDA features.")
        st.code("pip install ydata-profiling", language="bash")
        return

    # Check if report already exists in session
    if st.session_state.profiling_report:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.success("✅ EDA Report Generated")
        with col2:
            if st.button("🔄 Regenerate Report"):
                 st.session_state.profiling_report = None
                 st.rerun()
             
        components.html(st.session_state.profiling_report, height=1000, scrolling=True)
        
    else:

        col1, col2 = st.columns([1, 2])
        with col1:
            if st.button("Generate Data Info", type="primary"):
                with st.spinner("Generating... This may take a minute for large datasets."):
                    try:
                        profile_df = eng.to_pandas(current_df)
                        if len(profile_df) > PROFILING_MAX_ROWS:
                            st.warning(f"Large dataset: the report uses a random sample of {PROFILING_MAX_ROWS:,} rows.")
                            profile_df = profile_df.sample(PROFILING_MAX_ROWS, random_state=42)
                        pr = ProfileReport(profile_df, explorative=True,
                        )#minimal=True)
                        
                        pr.config.html.navbar_show=False
                        #pr.config.html.style.theme="flatly"
                        
                        st.session_state.profiling_report = pr.to_html()
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error generating report: {e}")
                        debug_log(f"Profiling error: {e}", "GUI")

def _render_export_code_tab():
    """Render the code export tab (Databroom, pandas, polars, R and SQL Server)."""
    from databroom.generators.base import LANGUAGE_LABELS

    st.subheader("Export Cleaned Code")
    broom = st.session_state.broom
    if not broom.get_history():
        st.info("Perform some cleaning operations first to generate exportable code.")
        return

    options = {label: key for key, label in LANGUAGE_LABELS.items()}
    label = st.selectbox("Select programming language:", list(options), index=0,
                         help="Choose the language for code generation",
                         on_change=lambda: setattr(st.session_state, 'last_interaction', 'language_select'))
    target = options[label]
    info = EXPORT_TARGETS[target]
    generator = CodeGenerator(target)
    generator.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
    problems = generator.untranslatable_steps()
    if problems:
        st.warning("Some steps cannot be translated faithfully to this language. The script stops at the first "
                   "of them instead of producing different results:")
        for index, op, reason in problems:
            st.markdown(f"- step {index} `{op}`: {reason}")

    filename = st.session_state.get('uploaded_file_name') or "your_data_file.csv"
    engine_choice = st.session_state.get('engine_choice', 'auto')
    try:
        script = generator.render_script(data_filename=filename,
                                         engine=engine_choice if engine_choice != 'auto' else None,
                                         strict=False)
    except Exception as e:
        debug_log(f"Error generating {label} code: {e}", "GUI")
        st.error(f"Error generating {label} code: {e}")
        return
    st.code(script, language=info["highlight"])
    st.download_button(label=f"📥 Download {label} script", data=script,
                       file_name=f"broom_cleaning_pipeline{info['extension']}", mime="text/plain")
    if st.button("🔄 Refresh Code", help="Regenerate the code preview"):
        st.session_state.last_interaction = 'refresh_code'
        st.rerun()


EXPORT_TARGETS = {
    "broom": {"extension": ".py", "highlight": "python"},
    "pandas": {"extension": ".py", "highlight": "python"},
    "polars": {"extension": ".py", "highlight": "python"},
    "r": {"extension": ".R", "highlight": "r"},
    "tsql": {"extension": ".sql", "highlight": "sql"},
}


def _render_results_tab():
    """Validation results and every named dataset (sources and step outputs)."""
    broom = st.session_state.broom
    st.subheader("Validation results and datasets")
    registered = broom.pipeline.datasets
    if not len(registered):
        st.info("No named datasets yet. Run a validation with an 'output' name (e.g. mode='summary', "
                "output='report') or register datasets in the sidebar.")
        return
    validation = set(broom.validation_results)
    for alias in registered.aliases():
        entry = registered.entry(alias)
        kind = "validation result" if alias in validation else ("step output" if entry.derived else "source")
        df = eng.to_pandas(entry.df)
        with st.expander(f"`{alias}` · {kind} · {df.shape[0]:,} × {df.shape[1]:,}", expanded=alias in validation):
            if alias in validation and "passed" in df.columns:
                failed = int((~df["passed"].astype(bool)).sum())
                st.metric("Checks failed", failed)
            st.dataframe(df.head(1000), use_container_width=True)
            st.download_button("📥 Download CSV", data=df.to_csv(index=False).encode("utf-8"),
                               file_name=f"{alias}.csv", mime="text/csv", key=f"download_ds_{alias}")
            st.caption("Copy to clipboard: select the table above or download the CSV "
                       "(the server's clipboard is not your clipboard).")
