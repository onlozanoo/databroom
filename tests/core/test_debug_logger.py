"""The debug log is opt-in: importing or using databroom writes nothing unless DATABROOM_DEBUG is set."""

import os
import subprocess
import sys

SCRIPT = (
    "import pandas as pd\n"
    "from databroom.core.broom import Broom\n"
    "from databroom.core.debug_logger import get_current_log_file\n"
    "Broom(pd.DataFrame({'A b': [1, None]})).apply('standardize_column_names')\n"
    "print(get_current_log_file())\n"
)


def _run(cwd, **env):
    environment = {k: v for k, v in os.environ.items() if k not in ("DATABROOM_DEBUG", "DATABROOM_LOG_DIR")}
    environment.update(env)
    result = subprocess.run([sys.executable, "-c", SCRIPT], cwd=cwd, env=environment,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_no_log_folder_by_default(tmp_path):
    assert _run(tmp_path) == "None"
    assert list(tmp_path.iterdir()) == []


def test_debug_log_when_enabled(tmp_path):
    log_dir = tmp_path / "debug"
    path = _run(tmp_path, DATABROOM_DEBUG="1", DATABROOM_LOG_DIR=str(log_dir))
    files = list(log_dir.iterdir())
    assert [str(f) for f in files] == [path]
    assert "[BROOM]" in files[0].read_text(encoding="utf-8")
    assert not (tmp_path / "logs").exists()
