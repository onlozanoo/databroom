"""Snapshots (core/snapshots.py) and named datasets given to run_steps (0.8)."""

import json
import os

import pandas as pd
import polars as pl
import pytest

from databroom.core.broom import Broom
from databroom.core.execution import (StepExecutionError, check_steps, preview_step, register_datasets,
                                      run_steps)
from databroom.core.registry import OperationError
from databroom.core.snapshots import (SnapshotError, SnapshotInfo, file_sha256, load_snapshot,
                                      verify_snapshot, write_snapshot)

ORDERS = pd.DataFrame({"order": [1, 2, 3, 4], "client": [10, 20, 10, 30], "amount": [5.0, 7.5, None, 2.0]})
CLIENTS = pd.DataFrame({
    "client": [10, 20, 30],
    "name": ["Ana", "Luis", None],
    "since": pd.to_datetime(["2024-01-31", "2023-05-01", "2022-12-24"]),
    "vip": [True, False, True],
})
JOIN = [{"function": "join", "args": [], "kwargs": {"other": "clients", "on": ["client"], "validate": "m:1"}}]


def _engine(df, engine):
    return pl.from_pandas(df) if engine == "polars" else df.copy()


def _pandas(df):
    out = df.to_pandas() if isinstance(df, pl.DataFrame) else df
    return out.reset_index(drop=True)


@pytest.fixture
def snap(tmp_path):
    return write_snapshot(CLIENTS, str(tmp_path / "clients.parquet"))


class TestWriteAndLoad:
    @pytest.mark.parametrize("engine", ["pandas", "polars"])
    def test_round_trip(self, tmp_path, engine):
        df = _engine(CLIENTS, engine)
        info = write_snapshot(df, str(tmp_path / "c.parquet"))
        assert isinstance(info, SnapshotInfo)
        assert (info.rows, info.columns, info.engine) == (3, 4, engine)
        assert [item["name"] for item in info.schema] == ["client", "name", "since", "vip"]
        assert info.sha256 == file_sha256(info.path) and len(info.sha256) == 64
        back = _pandas(load_snapshot(info.path, sha256=info.sha256, engine="pandas"))
        assert back["client"].tolist() == [10, 20, 30]
        assert back["name"].tolist()[:2] == ["Ana", "Luis"] and pd.isna(back["name"].iloc[2])
        assert back["since"].dt.strftime("%Y-%m-%d").tolist() == ["2024-01-31", "2023-05-01", "2022-12-24"]
        assert back["vip"].tolist() == [True, False, True]
        assert isinstance(load_snapshot(info.path, engine="polars"), pl.DataFrame)

    def test_no_temporary_file_is_left(self, tmp_path, snap):
        assert sorted(os.listdir(tmp_path)) == ["clients.parquet"]

    def test_replaces_an_existing_file(self, tmp_path, snap):
        info = write_snapshot(CLIENTS.head(1), snap.path)
        assert info.rows == 1 and info.sha256 != snap.sha256
        assert sorted(os.listdir(tmp_path)) == ["clients.parquet"]

    def test_only_parquet_into_an_existing_folder(self, tmp_path):
        with pytest.raises(SnapshotError, match="parquet"):
            write_snapshot(CLIENTS, str(tmp_path / "c.csv"))
        with pytest.raises(SnapshotError, match="folder does not exist"):
            write_snapshot(CLIENTS, str(tmp_path / "missing" / "c.parquet"))

    def test_a_changed_file_is_refused(self, tmp_path, snap):
        write_snapshot(CLIENTS.head(2), str(tmp_path / "other.parquet"))
        os.replace(tmp_path / "other.parquet", snap.path)
        with pytest.raises(SnapshotError, match="replaced or changed"):
            load_snapshot(snap.path, sha256=snap.sha256)
        with pytest.raises(SnapshotError, match="replaced or changed"):
            verify_snapshot(snap.path, snap.sha256)
        assert len(load_snapshot(snap.path)) == 2  # without a hash nothing is checked

    def test_missing_and_unreadable_files(self, tmp_path, snap):
        with pytest.raises(SnapshotError, match="not found"):
            load_snapshot(str(tmp_path / "nope.parquet"))
        with pytest.raises(SnapshotError, match="not found"):
            load_snapshot(str(tmp_path / "nope.parquet"), sha256=snap.sha256)
        bad = tmp_path / "bad.parquet"
        bad.write_text("not parquet")
        with pytest.raises(SnapshotError, match="Cannot read"):
            load_snapshot(str(bad))

    def test_source_for_a_pipeline(self, snap):
        assert snap.source() == {"path": snap.path, "file_type": "parquet", "read_options": {}, "sha256": snap.sha256}
        assert snap.source("snapshots/clients.parquet")["path"] == "snapshots/clients.parquet"
        assert json.loads(json.dumps(snap.to_dict()))["rows"] == 3


class TestRunStepsWithDatasets:
    @pytest.mark.parametrize("engine", ["pandas", "polars"])
    def test_join_with_a_snapshot(self, snap, engine):
        broom = run_steps(Broom(_engine(ORDERS, engine)), JOIN, datasets={"clients": snap})
        out = _pandas(broom.get_df())
        assert out["name"].tolist()[:3] == ["Ana", "Luis", "Ana"]
        assert broom.pipeline.datasets.sources()["clients"]["sha256"] == snap.sha256

    def test_engines_agree(self, snap):
        results = []
        for engine in ("pandas", "polars"):
            broom = run_steps(Broom(_engine(ORDERS, engine)), JOIN + [
                {"function": "sort_rows", "args": [], "kwargs": {"by": ["order"]}}], datasets={"clients": snap})
            out = _pandas(broom.get_df())
            out["since"] = out["since"].dt.strftime("%Y-%m-%d")
            results.append(out.astype(object).where(out.notna(), None).values.tolist())
        assert results[0] == results[1]

    @pytest.mark.parametrize("engine", ["pandas", "polars"])
    def test_concat_with_snapshots(self, tmp_path, engine):
        first = write_snapshot(ORDERS.head(2), str(tmp_path / "a.parquet"))
        second = write_snapshot(ORDERS.tail(1), str(tmp_path / "b.parquet"))
        steps = [{"function": "concat", "args": [], "kwargs": {"others": ["a", "b"]}}]
        broom = run_steps(Broom(_engine(ORDERS, engine)), steps, datasets={"a": first, "b": second.source()})
        assert _pandas(broom.get_df())["order"].tolist() == [1, 2, 3, 4, 1, 2, 4]

    def test_other_kinds_of_values(self, tmp_path, snap):
        csv = tmp_path / "clients.csv"
        CLIENTS.to_csv(csv, index=False)
        for value in (CLIENTS, str(csv), snap.path, {"path": snap.path}):
            broom = run_steps(Broom(ORDERS.copy()), JOIN, datasets={"clients": value})
            assert broom.get_df()["name"].tolist()[0] == "Ana"

    def test_a_changed_snapshot_stops_before_any_step(self, tmp_path, snap):
        write_snapshot(CLIENTS.head(1), snap.path)
        with pytest.raises(OperationError, match="Dataset 'clients'.*replaced or changed"):
            run_steps(Broom(ORDERS.copy()), JOIN, datasets={"clients": {"path": snap.path, "sha256": snap.sha256}})

    def test_invalid_values(self, snap):
        with pytest.raises(OperationError, match="needs a 'path'"):
            register_datasets(Broom(ORDERS.copy()), {"clients": {"sha256": snap.sha256}})
        with pytest.raises(OperationError, match="not a valid dataset alias"):
            register_datasets(Broom(ORDERS.copy()), {"bad alias": snap})

    def test_missing_dataset_is_a_step_error(self):
        with pytest.raises(StepExecutionError) as info:
            run_steps(Broom(ORDERS.copy()), JOIN)
        assert info.value.index == 0 and "clients" in info.value.message

    def test_registered_datasets_survive_rewinding(self, snap):
        broom = run_steps(Broom(ORDERS.copy()), JOIN, datasets={"clients": snap})
        broom.step_back()
        run_steps(broom, JOIN)  # still registered
        assert "name" in broom.get_df().columns

    def test_check_and_preview_see_registered_datasets(self, snap):
        broom = register_datasets(Broom(ORDERS.copy()), {"clients": snap})
        report = check_steps(broom, JOIN)
        assert report.ok and "name" in [column["name"] for column in report.steps[0].columns]
        preview = preview_step(broom, "join", kwargs=JOIN[0]["kwargs"], sample_rows=2)
        assert preview.df.shape == (2, 6)


class TestPipelinesWithSnapshots:
    def test_saved_pipeline_checks_the_snapshot(self, tmp_path, snap):
        broom = Broom(ORDERS.copy())
        broom.add_dataset("clients", snap.path, sha256=snap.sha256)
        broom.join("clients", on=["client"], validate="m:1")
        path = tmp_path / "pipeline.json"
        broom.save_pipeline(str(path))
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["datasets"]["clients"]["sha256"] == snap.sha256

        replay = Broom(ORDERS.copy())
        replay.run_pipeline(path=str(path))
        assert replay.get_df()["name"].tolist() == broom.get_df()["name"].tolist()

        write_snapshot(CLIENTS.head(1), snap.path)
        with pytest.raises(OperationError, match="replaced or changed"):
            Broom(ORDERS.copy()).run_pipeline(path=str(path))

    def test_relative_snapshot_path(self, tmp_path, snap):
        path = tmp_path / "pipeline.json"
        document = {"format": "databroom-pipeline", "version": 2,
                    "datasets": {"clients": snap.source("clients.parquet")}, "steps": JOIN}
        path.write_text(json.dumps(document), encoding="utf-8")
        replay = Broom(ORDERS.copy())
        replay.run_pipeline(path=str(path))
        assert replay.get_df()["name"].tolist()[0] == "Ana"

    def test_sources_without_hash_are_unchanged(self, tmp_path):
        csv = tmp_path / "clients.csv"
        CLIENTS.to_csv(csv, index=False)
        broom = Broom(ORDERS.copy())
        broom.add_dataset("clients", str(csv))
        assert "sha256" not in broom.pipeline.datasets.sources()["clients"]


class TestGeneratedCode:
    def _script(self, language, sources):
        from databroom.generators.base import CodeGenerator

        broom = Broom(ORDERS.copy())
        for alias, source in sources.items():
            broom.add_dataset(alias, source["path"], sha256=source.get("sha256"))
        broom.join("clients", on=["client"], validate="m:1")
        generator = CodeGenerator(language)
        generator.load_history(broom.get_history(), broom.pipeline.datasets.sources())
        return generator.render_script(data_filename="orders.csv")

    def test_snapshot_is_read_as_parquet(self, snap):
        path = snap.path.replace("\\", "/")
        sources = {"clients": snap.source(path)}
        assert "pd.read_parquet(path)" in self._script("pandas", sources)
        assert "pl.read_parquet(path)" in self._script("polars", sources)
        r_script = self._script("r", sources)
        assert f'datasets[["clients"]] <- arrow::read_parquet("{path}")' in r_script
        assert 'install.packages(c("tidyverse", "arrow"))' in r_script
        assert "library(arrow)" not in r_script

    def test_excel_dataset_in_r(self, tmp_path):
        path = (tmp_path / "clients.xlsx").as_posix()
        CLIENTS.to_excel(path, index=False)
        r_script = self._script("r", {"clients": {"path": path}})
        assert f'datasets[["clients"]] <- readxl::read_excel("{path}")' in r_script
        assert '"tidyverse", "readxl"' in r_script
