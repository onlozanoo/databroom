"""CLI: --step, --dataset, pipelines v1/v2, code languages, list and catalog."""

import json

import pandas as pd
import pytest
from typer.testing import CliRunner

from databroom.cli.main import app

runner = CliRunner()


@pytest.fixture
def files(tmp_path):
    loans = tmp_path / "loans.csv"
    pd.DataFrame({"loan": [1, 2, 3], "cid": ["a", "b", "z"], "amt": [10.0, None, 30.0]}).to_csv(loans, index=False)
    clients = tmp_path / "clients.csv"
    pd.DataFrame({"cid": ["a", "b"], "region": ["N", "S"]}).to_csv(clients, index=False)
    return tmp_path, loans, clients


def test_clean_with_steps_and_dataset(files):
    tmp, loans, clients = files
    out = tmp / "out.csv"
    pipe = tmp / "pipe.json"
    result = runner.invoke(app, [
        "clean", str(loans), "--dataset", f"clients={clients}",
        "--step", 'handle_missing={"strategy": "value", "columns": ["amt"], "value": 0}',
        "--step", 'join={"other": "clients", "on": ["cid"], "how": "left", "validate": "m:1"}',
        "--step", 'filter_rows={"where": "amt > 0"}',
        "-o", str(out), "--pipeline-file", str(pipe)])
    assert result.exit_code == 0, result.output
    df = pd.read_csv(out)
    assert df.columns.tolist() == ["loan", "cid", "amt", "region"] and len(df) == 2
    doc = json.loads(pipe.read_text(encoding="utf-8"))
    assert doc["version"] == 2 and doc["datasets"]["clients"]["path"] == str(clients)

    # run the saved pipeline (v2) on the same data, reloading the dataset from the pipeline
    out2 = tmp / "out2.csv"
    result = runner.invoke(app, ["run", str(loans), str(pipe), "-o", str(out2)])
    assert result.exit_code == 0, result.output
    pd.testing.assert_frame_equal(pd.read_csv(out2), df)


@pytest.mark.parametrize("lang,ext", [("py", "py"), ("pandas", "py"), ("polars", "py"), ("r", "R"), ("sql", "sql")])
def test_code_languages(files, lang, ext):
    tmp, loans, _ = files
    code = tmp / f"code.{ext}"
    result = runner.invoke(app, ["clean", str(loans), "--step", 'derive={"expressions": {"x": "amt * 2"}}',
                                 "-c", str(code), "--lang", lang])
    assert result.exit_code == 0, result.output
    assert code.exists() and code.read_text(encoding="utf-8")


def test_untranslatable_code_fails_unless_partial(files):
    tmp, loans, _ = files
    code = tmp / "code.sql"
    step = 'transform_text={"columns": ["cid"], "steps": ["remove_accents"]}'
    result = runner.invoke(app, ["clean", str(loans), "--step", step, "-c", str(code), "--lang", "sql"])
    assert result.exit_code == 1 and "Cannot generate code" in result.output
    result = runner.invoke(app, ["clean", str(loans), "--step", step, "-c", str(code), "--lang", "sql",
                                 "--allow-partial-code"])
    assert result.exit_code == 0, result.output
    assert "THROW" in code.read_text(encoding="utf-8")


def test_invalid_steps(files):
    _, loans, _ = files
    result = runner.invoke(app, ["clean", str(loans), "--step", "nope"])
    assert result.exit_code == 1 and "Unknown operation" in result.output
    result = runner.invoke(app, ["clean", str(loans), "--step", "filter_rows={bad json}"])
    assert result.exit_code == 1 and "Invalid JSON" in result.output
    result = runner.invoke(app, ["clean", str(loans), "--step", 'filter_rows={"where": "missing > 1"}'])
    assert result.exit_code == 1 and "Columns not found" in result.output


def test_pickle_needs_trust(tmp_path):
    path = tmp_path / "data.pkl"
    pd.DataFrame({"a": [1, 2]}).to_pickle(path)
    out = tmp_path / "out.csv"
    result = runner.invoke(app, ["clean", str(path), "--step", 'derive={"expressions": {"b": "a + 1"}}', "-o", str(out)])
    assert result.exit_code == 1 and "trust_pickle" in result.output
    result = runner.invoke(app, ["clean", str(path), "--trust-pickle", "--step", 'derive={"expressions": {"b": "a + 1"}}',
                                 "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert pd.read_csv(out)["b"].tolist() == [2, 3]


def test_list_and_catalog():
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0 and "filter_rows" in result.output and "reconcile" in result.output
    result = runner.invoke(app, ["list", "join"])
    assert result.exit_code == 0 and "max_rows" in result.output
    result = runner.invoke(app, ["list", "--category", "validation"])
    assert result.exit_code == 0 and "validate" in result.output
    result = runner.invoke(app, ["catalog"])
    assert result.exit_code == 0 and "44" in result.output
    result = runner.invoke(app, ["catalog", "--item", "33"])
    assert result.exit_code == 0 and "discount_cashflow" in result.output


def test_list_explains_and_demos_an_operation():
    result = runner.invoke(app, ["list", "handle_missing", "--demo"])
    assert result.exit_code == 0, result.output
    assert "Qué hace" in result.output and "Entrada" in result.output and "Resultado" in result.output
    assert "Columnas nuevas: balance_missing" in result.output
    result = runner.invoke(app, ["list", "cast_types", "--demo"])
    assert "Error: Cannot convert" in result.output   # the scenario that fails on purpose
