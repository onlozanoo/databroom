"""CORE-090-002: which script lines each step wrote (``step_spans``) and the script as a Jupyter notebook
(``render_notebook``): valid nbformat 4, and running its cells in order gives what the script gives."""

import json
import os
import re
import subprocess
import sys

import pandas as pd
import pytest

from databroom import Broom
from databroom.generators.base import CodeGenerator
from tests.generators.test_read_options import RSCRIPT

LANGUAGES = ["python", "pandas", "polars", "r", "sql"]
PYTHON_LANGUAGES = ["python", "pandas", "polars"]

DATA = pd.DataFrame({
    "Ciudad Nombre": ["Bogota", "Lima", "Quito", "Cusco", "Cali"],
    "Importe": [10.5, 2.0, 7.0, 3.5, 12.0],
    "Vacia": [None, None, None, None, None],
})


def _r_ready():
    if not RSCRIPT:
        return False
    done = subprocess.run([RSCRIPT, "-e", "quit(status = if (requireNamespace('tidyverse', quietly = TRUE)) 0 else 1)"],
                          capture_output=True)
    return done.returncode == 0


R_READY = _r_ready()


@pytest.fixture
def data_file(tmp_path):
    path = tmp_path / "ventas.csv"
    DATA.to_csv(path, index=False)
    return path


def _history(path):
    """Five steps every language translates (SQL Server included): R chains them all."""
    broom = Broom.from_csv(str(path), engine="pandas")
    broom.apply("remove_empty_cols")
    broom.apply("clean_columns", remove_empty=False, snake_case=True, remove_accents=False)
    broom.apply("filter_rows", where="importe > 3")
    broom.apply("sort_rows", by=["importe"], descending=True)
    broom.apply("rename_columns", mapping={"ciudad_nombre": "ciudad"})
    return broom.get_history()


def _generator(language, history):
    gen = CodeGenerator(language)
    gen.load_history(history)
    return gen


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_step_has_its_own_lines(data_file, language):
    gen = _generator(language, _history(data_file))
    script = gen.render_script(data_filename=data_file.as_posix())
    lines = script.split("\n")
    spans = gen.step_spans

    assert [step for step, _, _ in spans] == [1, 2, 3, 4, 5]
    for (_, first, last), (_, following, _) in zip(spans, spans[1:]):
        assert first <= last < following  # in order, no overlap
    assert 1 <= spans[0][1] and spans[-1][2] <= len(lines)
    # every line of the steps belongs to a step, and no span starts or ends on a blank line
    covered = {n for _, first, last in spans for n in range(first, last + 1)}
    body = range(spans[0][1], spans[-1][2] + 1)
    assert all(n in covered for n in body if lines[n - 1].strip())
    assert all(lines[first - 1].strip() and lines[last - 1].strip() for _, first, last in spans)
    texts = {step: "\n".join(lines[first - 1:last]) for step, first, last in spans}
    if language in ("pandas", "polars", "sql"):
        comment = "--" if language == "sql" else "#"
        for step, text in texts.items():
            assert text.startswith(f"{comment} Step {step}: ")
            assert f"Step {step + 1}:" not in text
    if language == "python":
        assert texts[1].startswith("df = df.remove_empty_cols()")
        assert texts[3].strip().startswith(".filter_rows(") and texts[5].strip().startswith(".rename_columns(")
    if language == "r":
        assert texts[1].startswith("df <- df %>%")
        assert "filter(" in texts[3] and "arrange(" not in texts[3]
        assert "arrange(" in texts[4] and "rename(" in texts[5]


@pytest.mark.parametrize("language", ["pandas", "r"])
def test_a_lowered_step_has_one_span_with_all_its_operations(data_file, language):
    broom = Broom.from_csv(str(data_file), engine="pandas")
    broom.apply("clean_columns", remove_empty=True, snake_case=True, remove_accents=False)
    broom.apply("sort_rows", by=["importe"])
    gen = _generator(language, broom.get_history())
    lines = gen.render_script(data_filename="ventas.csv").split("\n")
    assert [step for step, _, _ in gen.step_spans] == [1, 2]
    (_, first, last), (_, second, _) = gen.step_spans
    text = "\n".join(lines[first - 1:last])
    if language == "pandas":
        assert text.count("# Step 1: clean_columns") == 2  # remove_empty_cols + _transform_column_names
    else:
        assert "select(" in text and "rename_with(" in text and "arrange(" not in text
        assert "arrange(" in lines[second - 1]


def test_the_script_is_the_same_with_spans(data_file):
    gen = _generator("r", _history(data_file))
    script = gen.render_script(data_filename="ventas.csv")
    body = gen.generate_code()
    assert "\x00" not in script
    assert script.count(body) == 1
    first = gen.step_spans[0][1]
    assert script.split("\n")[first - 1] == body.split("\n")[0]


def test_spans_stop_at_an_untranslatable_step():
    broom = Broom(pd.DataFrame({"Nombre": ["Ánbar ", "Óscar"], "n": [1, 2]}))
    broom.apply("sort_rows", by=["n"])
    broom.apply("normalize_values")  # accents: no SQL Server translation
    broom.apply("sort_rows", by=["n"], descending=True)
    gen = _generator("sql", broom.get_history())
    lines = gen.render_script(data_filename="t.csv", strict=False).split("\n")
    assert [step for step, _, _ in gen.step_spans] == [1, 2]
    _, first, last = gen.step_spans[1]
    assert any(line.startswith("THROW") for line in lines[first - 1:last])


def test_a_history_with_no_code_has_no_spans():
    gen = CodeGenerator("pandas")
    with pytest.raises(ValueError):
        gen.render_script(data_filename="t.csv")
    assert gen.step_spans == []


# ---------------------------------------------------------------------------
# Notebooks
# ---------------------------------------------------------------------------

def _notebook(language, history, path, **kwargs):
    return json.loads(_generator(language, history).render_notebook(data_filename=path.as_posix(), **kwargs))


@pytest.mark.parametrize("language", ["python", "pandas", "polars", "r"])
def test_the_notebook_is_valid_nbformat_4(data_file, language):
    notebook = _notebook(language, _history(data_file), data_file, title="Ventas 2026")

    assert notebook["nbformat"] == 4 and notebook["nbformat_minor"] == 5
    kernel = notebook["metadata"]["kernelspec"]
    assert kernel["name"] == ("ir" if language == "r" else "python3")
    assert notebook["metadata"]["language_info"]["name"] == ("R" if language == "r" else "python")
    ids = [cell["id"] for cell in notebook["cells"]]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", cell_id) for cell_id in ids)
    for cell in notebook["cells"]:
        assert cell["cell_type"] in ("markdown", "code")
        assert cell["metadata"] == {}
        assert cell["source"] and all(isinstance(line, str) for line in cell["source"])
        assert all(line.endswith("\n") for line in cell["source"][:-1])
        assert not cell["source"][-1].endswith("\n")
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
        else:
            assert set(cell) == {"cell_type", "id", "metadata", "source"}
    texts = ["".join(cell["source"]) for cell in notebook["cells"]]
    assert texts[0].startswith("# Ventas 2026\n")
    headings = [text.split("\n")[0] for text in texts if text.startswith("## Step ")]
    assert headings == ["## Step 1: `remove_empty_cols`", "## Step 2: `clean_columns`", "## Step 3: `filter_rows`",
                        "## Step 4: `sort_rows`", "## Step 5: `rename_columns`"]
    # each heading is followed by the step's own code, without the "# Step" comment of the script
    for position, text in enumerate(texts):
        if text.startswith("## Step "):
            assert notebook["cells"][position + 1]["cell_type"] == "code"
            assert not texts[position + 1].startswith("# Step")
    assert not any(text.startswith("# ====") or text.endswith("=====") for text in texts)


def test_sql_server_scripts_have_no_notebook(data_file):
    with pytest.raises(ValueError, match="SQL Server"):
        _generator("sql", _history(data_file)).render_notebook(data_filename="ventas.csv")


def _cells_as_script(notebook):
    return "\n\n".join("".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code")


def _run_python(code, folder, name):
    out = folder / f"{name}.csv"
    script = folder / f"{name}.py"
    script.write_text(code + "\n_df = df_cleaned.to_pandas() if hasattr(df_cleaned, 'to_pandas') else df_cleaned\n"
                      f"_df.to_csv({out.as_posix()!r}, index=False)\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8",
                          cwd=folder, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=180)
    assert done.returncode == 0, done.stderr
    return pd.read_csv(out, dtype=str)


@pytest.mark.parametrize("language", PYTHON_LANGUAGES)
def test_running_the_notebook_cells_in_order_gives_the_script_result(data_file, tmp_path, language):
    history = _history(data_file)
    script = _generator(language, history).render_script(data_filename=data_file.as_posix())
    notebook = _notebook(language, history, data_file)

    from_script = _run_python(script, tmp_path, "script")
    from_notebook = _run_python(_cells_as_script(notebook), tmp_path, "notebook")
    pd.testing.assert_frame_equal(from_notebook, from_script)
    assert list(from_script.columns) == ["ciudad", "importe"]
    assert from_script["ciudad"].tolist() == ["Cali", "Bogota", "Quito", "Cusco"]


@pytest.mark.skipif(not R_READY, reason="Rscript with tidyverse not available")
def test_the_r_notebook_cells_in_order_give_the_script_result(data_file, tmp_path):
    history = _history(data_file)
    script = _generator("r", history).render_script(data_filename=data_file.as_posix())
    notebook = _notebook("r", history, data_file)
    results = {}
    for name, code in (("script", script), ("notebook", _cells_as_script(notebook))):
        out = (tmp_path / f"{name}.csv").as_posix()
        path = tmp_path / f"{name}.R"
        path.write_text(code + f"\nwrite_csv(df_cleaned, {json.dumps(out)})\n", encoding="utf-8")
        done = subprocess.run([RSCRIPT, str(path)], capture_output=True, text=True, encoding="utf-8", timeout=300)
        assert done.returncode == 0, done.stderr
        results[name] = pd.read_csv(out, dtype=str)
    pd.testing.assert_frame_equal(results["notebook"], results["script"])
    assert results["script"]["ciudad"].tolist() == ["Cali", "Bogota", "Quito", "Cusco"]
