"""
Main Databroom GUI Application - Modularized Version
"""

import streamlit as st

# Development path setup (only when run directly)
if __name__ == "__main__" and __package__ is None:
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from databroom.core.debug_logger import debug_log

# Import modular components
from databroom.gui.utils.styles import setup_page_config, apply_custom_styles
from databroom.gui.utils.session import initialize_session_state, is_data_loaded
from databroom.gui.utils.i18n import render_language_selector, t
from databroom.gui.components.file_upload import render_file_upload
from databroom.gui.components.operations import render_operations
from databroom.gui.components.controls import render_controls
from databroom.gui.components.tabs import render_data_tabs
from databroom.gui.components.datasets import render_datasets_panel

def _relaunch_with_streamlit():
    """Started as a plain script (e.g. the databroom_gui entry point): start a Streamlit server."""
    import subprocess
    from databroom.gui.launcher import streamlit_command
    subprocess.run(streamlit_command())

def main():
    """Main application entry point."""
    from streamlit import runtime
    if not runtime.exists():
        _relaunch_with_streamlit()
        return

    debug_log("Starting Databroom application", "GUI")
    
    # Setup page configuration
    setup_page_config()
    debug_log("Streamlit page config set", "GUI")
    
    # Apply custom styles
    apply_custom_styles()
    
    # Initialize session state
    initialize_session_state()

    # Sidebar for the language, file upload and operations (the language goes first: it sets every label)
    with st.sidebar:
        render_language_selector()
        render_file_upload()
        
        # Show operations if file is loaded
        if is_data_loaded():
            render_datasets_panel()
            render_operations()
            
            st.markdown("---")
            render_controls()
    
    # Page header
    st.title("🧹 Databroom")
    st.markdown("*" + t("DataFrame cleaning assistant with one-click code export") + "*")

    # Main content area
    if is_data_loaded():
        render_data_tabs()
    else:
        _render_welcome_screen()

def _render_welcome_screen():
    """Render the welcome screen when no data is loaded."""
    from databroom.gui.components.playground import render_playground

    welcome, learn = st.tabs(["👋 " + t("Home"), "🎓 " + t("Learn")])
    with learn:
        render_playground()
    with welcome:
        _render_welcome_text()


WELCOME_TEXT = """
## Welcome to Databroom! 🧹

Upload a data file using the sidebar to get started with cleaning your DataFrame.

### Supported Operations:
- **Structure Operations** - Fix data format issues (promote headers, etc.)
- **Column Operations** - Clean column names and remove empty columns
- **Row Operations** - Clean row data and remove empty rows
- **Complete Cleaning** - Apply all operations with one click
- **Operation catalog** - Selection, cleaning, joins, aggregation, time series, transformations and validation

### Supported File Types:
- CSV and delimited text files (`.csv`, `.tsv`, `.txt`) - comma, semicolon, tab, pipe or a custom separator
- Excel files (`.xlsx`, `.xls`)
- JSON files (`.json`)
- Parquet files (`.parquet`)
- Pickle files (`.pkl`) - only after confirming you trust the file

### Features:
- **Interactive GUI** - Visual data cleaning with live preview
- **Code Generation** - Export reproducible Databroom, pandas, polars, R and SQL Server code
- **History Tracking** - Undo operations and track cleaning steps
- **One-click Export** - Download cleaned data and generated scripts
- **Automatic engine** - pandas for small files, polars for large ones (≥ 50 MB)
- **Parquet conversion** - Convert any file to Parquet for much faster future loads
"""


def _render_welcome_text():
    st.info("🎓 " + t("First time here? In the **Learn** tab you can try every operation on sample data, "
                     "without loading any file."))
    st.markdown(t(WELCOME_TEXT))

if __name__ == "__main__":
    main()