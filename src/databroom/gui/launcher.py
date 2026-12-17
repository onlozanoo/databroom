# databroom/gui/launcher.py
"""
Builds the `streamlit run` command for the Databroom GUI.

Streamlit limits uploads to 200 MB by default (server.maxUploadSize). That limit
can only be changed when the server starts, so every way of launching the GUI
goes through here. With polars handling large files, the practical limit is the
machine's RAM: Streamlit keeps uploaded files in memory.
"""

import os
import sys
from pathlib import Path
from typing import List, Optional

DEFAULT_MAX_UPLOAD_MB = 10240  # 10 GB
MAX_UPLOAD_ENV_VAR = "DATABROOM_MAX_UPLOAD_MB"
DEFAULT_PORT = 8501

APP_PATH = Path(__file__).parent / "app.py"


def get_max_upload_mb(max_upload_mb: Optional[int] = None) -> int:
    """Resolve the upload limit: explicit value > env var > default (10 GB)."""
    if max_upload_mb is not None:
        value = int(max_upload_mb)
    else:
        try:
            value = int(os.environ.get(MAX_UPLOAD_ENV_VAR, DEFAULT_MAX_UPLOAD_MB))
        except ValueError:
            value = DEFAULT_MAX_UPLOAD_MB
    if value < 1:
        raise ValueError("The upload limit must be at least 1 MB")
    return value


def streamlit_command(
    port: Optional[int] = None,
    headless: bool = False,
    max_upload_mb: Optional[int] = None,
) -> List[str]:
    """Return the argv that starts the Databroom GUI."""
    return [
        sys.executable, "-m", "streamlit", "run", str(APP_PATH),
        "--server.port", str(port or DEFAULT_PORT),
        "--server.headless", str(headless).lower(),
        "--server.runOnSave", "true",
        "--server.maxUploadSize", str(get_max_upload_mb(max_upload_mb)),
        "--browser.gatherUsageStats", "false",
    ]
