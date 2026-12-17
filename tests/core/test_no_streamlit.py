"""The engine must work without Streamlit (an optional dependency, the [gui] extra).

Each check runs in a fresh interpreter where ``import streamlit`` fails, so the
result does not depend on what the rest of the suite has already imported.
"""
import subprocess
import sys
import textwrap

BLOCK_STREAMLIT = textwrap.dedent(
    """
    import sys
    sys.modules["streamlit"] = None  # any `import streamlit` now raises ImportError
    """
)


def _run(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", BLOCK_STREAMLIT + textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_engine_imports_and_runs_without_streamlit():
    result = _run(
        """
        import pandas as pd
        import databroom
        from databroom import Broom, CodeGenerator
        from databroom.core import registry, pipeline_io
        from databroom.generators import emitters

        assert registry.all_operations()
        broom = Broom(pd.DataFrame({"A Col": [1, None], "B": ["x", "y"]}))
        broom.standardize_column_names()
        assert list(broom.get_df().columns) == ["a_col", "b"]
        assert "streamlit" not in {m.split(".")[0] for m in sys.modules if sys.modules[m] is not None}
        print("ok")
        """
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_cli_runs_without_streamlit():
    result = _run(
        """
        from typer.testing import CliRunner
        from databroom.cli.main import app

        out = CliRunner().invoke(app, ["list"])
        assert out.exit_code == 0, out.output
        print("ok")
        """
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_gui_command_explains_missing_extra():
    result = _run(
        """
        from typer.testing import CliRunner
        from databroom.cli.main import app

        out = CliRunner().invoke(app, ["gui", "--no-browser"])
        assert out.exit_code == 1, out.output
        assert "databroom[gui]" in out.output, out.output
        print("ok")
        """
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout
