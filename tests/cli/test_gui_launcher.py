"""The GUI launcher must lift Streamlit's 200 MB upload limit."""

import subprocess

import pytest
from typer.testing import CliRunner

from databroom.cli.main import app
from databroom.gui import launcher

runner = CliRunner()


def _option(args, name):
    return args[args.index(name) + 1]


def test_default_upload_limit_is_above_streamlit_default(monkeypatch):
    monkeypatch.delenv(launcher.MAX_UPLOAD_ENV_VAR, raising=False)
    args = launcher.streamlit_command()
    assert int(_option(args, "--server.maxUploadSize")) == launcher.DEFAULT_MAX_UPLOAD_MB > 200
    assert args[args.index("run") + 1].endswith("app.py")


def test_env_var_and_explicit_limit(monkeypatch):
    monkeypatch.setenv(launcher.MAX_UPLOAD_ENV_VAR, "4096")
    assert _option(launcher.streamlit_command(), "--server.maxUploadSize") == "4096"
    assert _option(launcher.streamlit_command(max_upload_mb=500), "--server.maxUploadSize") == "500"


def test_invalid_limit():
    with pytest.raises(ValueError):
        launcher.get_max_upload_mb(0)


@pytest.fixture
def captured_run(monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kwargs: calls.append(args))
    return calls


def test_gui_command_passes_upload_limit(captured_run, monkeypatch):
    monkeypatch.delenv(launcher.MAX_UPLOAD_ENV_VAR, raising=False)
    result = runner.invoke(app, ["gui", "--no-browser", "--max-upload-mb", "20480", "--port", "8599"])
    assert result.exit_code == 0, result.output
    args = captured_run[0]
    assert _option(args, "--server.maxUploadSize") == "20480"
    assert _option(args, "--server.port") == "8599"
    assert "20,480 MB" in result.output


def test_gui_command_rejects_bad_limit(captured_run):
    result = runner.invoke(app, ["gui", "--max-upload-mb", "0"])
    assert result.exit_code == 1
    assert captured_run == []


def test_entry_point_outside_streamlit_relaunches(captured_run):
    from databroom.gui import app as gui_app

    gui_app.main()  # no Streamlit runtime here -> must start a server through the launcher
    assert "--server.maxUploadSize" in captured_run[0]
