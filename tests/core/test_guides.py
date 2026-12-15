"""Interactive guides: every operation has one and every scenario runs (or fails on purpose) on both engines."""

import json

import pandas as pd
import pytest

from databroom.core import guides, registry
from databroom.generators.base import CodeGenerator
from tests.codegen_support import bools_as_numbers, normalize

SCENARIOS = [(g.name, i) for g in guides.GUIDES_LIST for i in range(len(g.scenarios))]


def _scenario(name, index):
    guide = guides.get_guide(name)
    return guide, guide.scenarios[index]


def test_every_operation_has_a_guide():
    assert set(guides.GUIDES) == set(registry.names())


@pytest.mark.parametrize("guide", guides.GUIDES_LIST, ids=lambda g: g.name)
def test_guide_content(guide):
    assert guide.title and guide.what and guide.when and guide.scenarios
    assert guide.data in guides.DATA
    labels = [s.label for s in guide.scenarios]
    assert len(labels) == len(set(labels))
    assert not guide.replacement or registry.exists(guide.replacement)
    assert all(a in guides.extra_datasets() for a in guide.datasets)
    # every parameter is explained in the reference table
    for row in guides.param_table(guide.spec):
        assert row["descripción"], f"{guide.name}.{row['parámetro']} has no help"


@pytest.mark.parametrize("name,index", SCENARIOS, ids=[f"{n}-{i}" for n, i in SCENARIOS])
def test_scenario_runs_on_both_engines(name, index):
    guide, scenario = _scenario(name, index)
    results = {engine: guides.run(name, scenario.params, engine=engine) for engine in ("pandas", "polars")}
    for engine, res in results.items():
        assert (res.error is not None) == scenario.fails, f"{engine}: {res.error}"
    if scenario.fails:
        return
    pandas_table = bools_as_numbers(normalize(results["pandas"].result))
    polars_table = bools_as_numbers(normalize(results["polars"].result))
    assert pandas_table == polars_table
    # the step is recorded and the Broom code always reproduces it
    broom = results["pandas"].broom
    assert broom.get_history()[-1]["function"] == name
    gen = CodeGenerator("broom")
    gen.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
    assert f"{name}(" in gen.generate_code()


def test_output_scenarios_keep_the_data():
    res = guides.run("validate", _scenario("validate", 2)[1].params)
    assert res.output == "quality_report"
    pd.testing.assert_frame_equal(res.after, res.before)
    assert "passed" in res.result.columns


def test_run_on_custom_data_and_datasets():
    data = pd.DataFrame({"k": ["a", "b"], "x": [1.0, None]})
    res = guides.run("join", {"other": "ref", "on": ["k"], "how": "anti"}, data=data,
                     datasets={"ref": pd.DataFrame({"k": ["a"]})})
    assert res.error is None and res.result["k"].tolist() == ["b"]
    res = guides.run("filter_rows", {"where": "missing_column > 1"}, data=data)
    assert "missing_column" in res.error


# ---------------------------------------------------------------------------
# compare_frames
# ---------------------------------------------------------------------------

BASE = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", None]})


def test_diff_new_columns_and_changed_cells():
    after = BASE.assign(b=["x", "Y", None], c=[0, 0, 1])
    diff = guides.compare_frames(BASE, after)
    assert diff.new_columns == ["c"] and diff.changed_cells == 1
    assert diff.changed["b"].tolist() == [False, True, False]   # missing == missing is not a change
    assert any("Columnas nuevas" in line for line in diff.summary(BASE, after))


def test_diff_type_change_is_a_change():
    diff = guides.compare_frames(BASE, BASE.assign(a=["1", "2", "3"]))
    assert diff.changed_cells == 3


def test_diff_removed_and_added_rows():
    diff = guides.compare_frames(BASE, BASE.iloc[[0, 2]])
    assert diff.removed_rows == [False, True, False] and not any(diff.added_rows)
    more = pd.concat([BASE, pd.DataFrame({"a": [9], "b": ["z"]})], ignore_index=True)
    diff = guides.compare_frames(BASE, more)
    assert diff.added_rows == [False, False, False, True]


def test_diff_reorder_rename_and_move():
    assert guides.compare_frames(BASE, BASE.iloc[::-1]).reordered
    renamed = guides.compare_frames(BASE, BASE.rename(columns={"a": "id"}))
    assert renamed.renamed == {"a": "id"} and not renamed.new_columns and renamed.changed_cells == 0
    assert guides.compare_frames(BASE, BASE[["b", "a"]]).columns_moved


def test_diff_mixed_and_reshaped():
    mixed = guides.compare_frames(BASE, pd.DataFrame({"a": [10, 20], "b": ["x", "y"]}))
    assert mixed.mixed and mixed.removed_rows is None
    agg = guides.compare_frames(BASE, pd.DataFrame({"b": ["x"], "n": [1]}))
    assert agg.reshaped
    assert guides.compare_frames(BASE, BASE, reshaped=True).reshaped
    assert guides.compare_frames(BASE, BASE.copy()).summary(BASE, BASE) == ["Sin cambios en los datos."]


def test_diff_works_with_polars():
    pl = pytest.importorskip("polars")
    diff = guides.compare_frames(pl.from_pandas(BASE), pl.from_pandas(BASE.assign(c=1)))
    assert diff.new_columns == ["c"]


# ---------------------------------------------------------------------------
# Snippets and helpers
# ---------------------------------------------------------------------------

def test_snippets():
    params = {"other": "clients", "on": ["client_id"], "how": "inner"}
    used = guides.datasets_used("join", params)
    assert used == ["clients"]
    api = guides.api_snippet("join", params, used)
    assert 'broom.add_dataset("clients", "clients.csv")' in api and "broom.join(other='clients'" in api
    cli = guides.cli_snippet("join", params, used)
    assert "--dataset clients=clients.csv" in cli and "--step 'join={" in cli
    step = json.loads(guides.json_snippet("join", params))
    assert step == {"function": "join", "args": [], "kwargs": params}
    assert guides.datasets_used("validate", {"checks": [{"type": "referential", "columns": ["k"],
                                                         "other": "clients"}]}) == ["clients"]
    assert "resultado = broom.get_dataset" in guides.api_snippet("aggregate", {"aggs": [], "output": "r"}, [])


def test_generated_code_reports_untranslatable_languages():
    res = guides.run("transform_text", {"columns": ["client_id"], "steps": ["remove_accents"]})
    code = guides.generated_code(res.broom)
    assert set(code) == {"broom", "pandas", "polars", "r", "tsql"}
    assert code["pandas"]["code"] and code["pandas"]["problem"] is None
    assert code["tsql"]["problem"]   # SQL Server cannot remove accents


def test_helpers():
    assert any(item.startswith("5. ") for item in guides.catalog_items_for("handle_missing"))
    steps = guides.expansion("ratio", {"numerator": "a", "denominator": "b", "alias": "r"})
    assert [s["function"] for s in steps] == ["derive"]
    assert guides.expansion("derive", {"expressions": {"x": "1"}}) == []
    assert guides.param_help(registry.get("aggregate").param("output")).startswith("Guardar")
