"""
Registry, pipeline execution, named datasets and the pipeline JSON format
(v2 documents and backward compatibility with v1 lists).
"""

import json
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.core import registry
from databroom.core.pipeline_io import (
    FORMAT_NAME,
    PipelineFormatError,
    load_pipeline,
    load_pipeline_document,
    migrate,
)

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "pipelines"

LEGACY_IDS = [
    "remove_empty_cols", "remove_empty_rows", "clean_columns", "clean_rows", "rename_column",
    "reorder_columns", "drop_columns", "keep_columns", "promote_headers", "remove_n_rows",
    "clean_all", "standardize_column_names", "normalize_column_names", "normalize_values",
    "standardize_values",
]


@pytest.fixture
def dirty():
    return pd.DataFrame({
        "Column Name": [1.0, 2.0, None, 4.0, 5.0],
        "Empty Col": [None, None, None, None, None],
        "Messy Strings": [" UPPER case ", "MiXeD CaSe", "  whitespace  ", "normal", "x  y"],
    })


class TestRegistry:
    def test_legacy_identifiers_are_registered_unchanged(self):
        for name in LEGACY_IDS:
            spec = registry.get(name)
            assert spec.legacy
            assert spec.category in registry.CATEGORIES

    def test_unknown_operation(self):
        with pytest.raises(ValueError, match="not available"):
            registry.get("does_not_exist")

    def test_every_spec_is_describable_and_serializable(self):
        for spec in registry.all_operations():
            json.dumps(spec.describe(), default=str)

    def test_by_category_groups_everything(self):
        grouped = registry.by_category()
        assert sum(len(v) for v in grouped.values()) == len(registry.names())

    def test_legacy_params_derived_from_signature(self):
        params = {p.name: p for p in registry.get("remove_empty_cols").params}
        assert params["threshold"].default == 0.9
        assert registry.get("drop_columns").params[0].kind == "columns"


class TestPipelineFormat:
    def test_v1_fixture_runs_and_matches_direct_calls(self, dirty):
        broom = Broom(dirty.copy())
        broom.run_pipeline(path=str(FIXTURES / "v1_legacy.json"))
        expected = (
            Broom(dirty.copy())
            .remove_empty_cols(threshold=0.9)
            .clean_columns(remove_empty=False)
            .drop_columns("messy_strings")
            .rename_column(old="column_name", new="value")
            .remove_n_rows(1, last=True)
            .get_df()
        )
        pd.testing.assert_frame_equal(broom.get_df(), expected)
        assert len(broom.get_history()) == 5

    def test_v1_list_is_migrated(self):
        doc = migrate([{"function": "clean_all", "kwargs": {}}])
        assert doc["format"] == FORMAT_NAME and doc["version"] == 1
        assert doc["steps"] == [{"function": "clean_all", "args": [], "kwargs": {}}]

    def test_save_writes_v2_and_roundtrips(self, dirty, tmp_path):
        path = tmp_path / "p.json"
        broom = Broom(dirty.copy()).remove_empty_cols(threshold=0.5).clean_columns()
        broom.save_pipeline(str(path))
        raw = json.loads(path.read_text(encoding="utf-8"))
        assert raw["format"] == FORMAT_NAME and raw["version"] == 2
        assert raw["steps"][0] == {"function": "remove_empty_cols", "args": [], "kwargs": {"threshold": 0.5}}
        assert "timestamp" not in raw["steps"][0] and "columns_before" not in raw["steps"][0]
        assert load_pipeline(str(path)) == raw["steps"]

        replay = Broom(dirty.copy())
        replay.run_pipeline(path=str(path))
        pd.testing.assert_frame_equal(replay.get_df(), broom.get_df())

    def test_run_pipeline_with_loaded_steps(self, dirty, tmp_path):
        path = tmp_path / "p.json"
        Broom(dirty.copy()).clean_all().save_pipeline(str(path))
        broom = Broom(dirty.copy())
        broom.run_pipeline(broom.load_pipeline(str(path)))  # positional loaded_history (fixed order)
        assert [h["function"] for h in broom.get_history()] == ["clean_all"]

    def test_run_pipeline_does_not_duplicate_history(self, dirty, tmp_path):
        path = tmp_path / "p.json"
        Broom(dirty.copy()).clean_all().save_pipeline(str(path))
        broom = Broom(dirty.copy()).remove_empty_cols()
        broom.run_pipeline(path=str(path))
        assert [h["function"] for h in broom.get_history()] == ["clean_all"]

    def test_invalid_json_raises_clear_error(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with pytest.raises(PipelineFormatError, match="Invalid pipeline JSON"):
            load_pipeline_document(str(path))

    def test_not_a_pipeline(self, tmp_path):
        path = tmp_path / "other.json"
        path.write_text(json.dumps({"hello": 1}), encoding="utf-8")
        with pytest.raises(PipelineFormatError, match="Not a databroom pipeline"):
            load_pipeline_document(str(path))

    def test_future_version_rejected(self):
        with pytest.raises(PipelineFormatError, match="not supported"):
            migrate({"format": FORMAT_NAME, "version": 99, "steps": []})

    def test_invalid_step(self):
        with pytest.raises(PipelineFormatError, match="Step 1"):
            migrate([{"kwargs": {}}])

    def test_history_records_schema(self, dirty):
        record = Broom(dirty.copy()).remove_empty_cols().get_history()[0]
        assert record["columns_before"] == list(dirty.columns)
        assert record["columns_after"] == ["Column Name", "Messy Strings"]
        assert len(record["dtypes_after"]) == 2


class TestDatasets:
    def test_add_dataset_from_dataframe_and_path(self, dirty, tmp_path):
        csv = tmp_path / "other.csv"
        pd.DataFrame({"k": [1, 2]}).to_csv(csv, index=False)
        broom = Broom(dirty.copy()).add_dataset("lookup", dirty).add_dataset("other", str(csv))
        assert set(broom.datasets) == {"lookup", "other"}
        assert broom.pipeline.datasets.sources()["other"]["path"] == str(csv)

    def test_invalid_alias(self, dirty):
        with pytest.raises(ValueError, match="not a valid dataset alias"):
            Broom(dirty).add_dataset("bad alias", dirty)

    def test_dataset_converted_to_main_engine(self, dirty):
        broom = Broom(pl.from_pandas(dirty)).add_dataset("other", dirty)
        assert isinstance(broom.pipeline.datasets.get("other", engine="polars"), pl.DataFrame)

    def test_pipeline_with_missing_dataset_names_it(self, dirty, tmp_path):
        path = tmp_path / "p.json"
        path.write_text(json.dumps({
            "format": FORMAT_NAME, "version": 2,
            "datasets": {"clients": {}}, "steps": [],
        }), encoding="utf-8")
        with pytest.raises(ValueError, match="'clients'"):
            Broom(dirty).run_pipeline(path=str(path))

    def test_pipeline_reloads_dataset_relative_to_pipeline_file(self, dirty, tmp_path):
        pd.DataFrame({"k": [1]}).to_csv(tmp_path / "lookup.csv", index=False)
        path = tmp_path / "p.json"
        path.write_text(json.dumps({
            "format": FORMAT_NAME, "version": 2,
            "datasets": {"lookup": {"path": "lookup.csv", "file_type": "csv"}}, "steps": [],
        }), encoding="utf-8")
        broom = Broom(dirty)
        broom.run_pipeline(path=str(path))
        assert "lookup" in broom.datasets


class TestBroomApi:
    def test_apply_runs_any_operation(self, dirty):
        broom = Broom(dirty.copy()).apply("drop_columns", columns=["Empty Col"])
        assert "Empty Col" not in broom.get_df().columns

    def test_apply_unknown_operation(self, dirty):
        with pytest.raises(ValueError, match="not available"):
            Broom(dirty).apply("nope")

    def test_every_operation_has_a_broom_method(self):
        for name in registry.names():
            assert callable(getattr(Broom, name)), name
