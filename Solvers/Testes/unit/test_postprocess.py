"""Contratos de visualização; dados artificiais abaixo são somente casos de teste."""
import dataclasses
import json
from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from antares_fd.analysis.flight_metrics import EventRecord, EventRegistry
from antares_fd.reporting.postprocess import (
    Gallery, event_table, paired_differences, postprocess_campaign, reprocess,
)


def test_event_table_does_not_invent_missing_events_or_move_their_times():
    event = EventRecord("Apogee", 1.125, 7.0, 2.0, 3.0)
    metrics = SimpleNamespace(timeseries=SimpleNamespace(time=np.array([0., 2.])),
                              events=EventRegistry(apogee=event, burnout=dataclasses.replace(event, time=3.)))
    table = event_table(metrics)
    assert table["event"].tolist() == ["apogee"]
    assert table.iloc[0]["time_s"] == 1.125
    assert table.iloc[0]["altitude_agl_m"] == 7


def test_paired_differences_align_ids_and_keep_missing_pairs_absent():
    base = pd.DataFrame({"case_id": [9, 3, 1], "apogee_agl": [100., 200., 300.]})
    other = pd.DataFrame({"case_id": [3, 9, 7], "apogee_agl": [210., 125., 999.]})
    result = paired_differences({"nominal": base, "ballistic": other}, "nominal").set_index("case_id")
    assert result["difference"].to_dict() == {9: 25., 3: 10.}
    assert result["unit"].eq("m").all()
    with pytest.raises(ValueError, match="case_id único"):
        paired_differences({"nominal": pd.concat([base, base.iloc[:1]])}, "nominal")


def test_export_failure_is_visible_and_figures_are_closed(tmp_path):
    before = plt.get_fignums()
    gallery = Gallery(tmp_path, "Falha controlada")
    def fail(path):
        plt.figure()
        raise OSError("test disk failure")
    with pytest.raises(OSError, match="test disk"):
        gallery.add("broken", "Falha", "Teste de falha de exportação", fail)
    assert plt.get_fignums() == before
    record = json.loads((tmp_path / "manifest.json").read_text())
    assert record["status"] == "FAILED"
    assert record["figures"][0]["status"] == "FAILED"


def test_one_case_mc_discloses_sample_limit_and_does_not_invent_spatial_density(tmp_path):
    pd.DataFrame({"case_id": [0], "apogee_agl": [100.], "landing_east": [2.], "landing_north": [3.]}).to_parquet(tmp_path / "outputs.parquet")
    output = postprocess_campaign(tmp_path)
    record = json.loads((output / "manifest.json").read_text())
    assert any("menos de 3 casos" in note for note in record["notes"])
    assert next(row for row in record["figures"] if row["id"] == "04_densidade_3d")["status"] == "NOT_AVAILABLE"
    assert next(row for row in record["figures"] if row["id"] == "07_correlacoes")["status"] == "NOT_AVAILABLE"
    assert "Indisponível" in (output / "index.html").read_text()


def test_empty_mc_produces_honest_index_instead_of_fake_figures(tmp_path):
    pd.DataFrame().to_parquet(tmp_path / "outputs.parquet")
    output = postprocess_campaign(tmp_path)
    record = json.loads((output / "manifest.json").read_text())
    assert record["status"] == "COMPLETE"
    assert all(row["status"] == "NOT_AVAILABLE" for row in record["figures"])
    assert not list(output.glob("*.png"))


def test_reprocess_rejects_existing_output_and_missing_source(tmp_path):
    with pytest.raises(FileExistsError):
        reprocess(tmp_path / "source", tmp_path)
    with pytest.raises(ValueError, match="Sem dados"):
        reprocess(tmp_path / "source", tmp_path / "new")


def test_mc_non_numeric_metric_is_not_silently_discarded(tmp_path):
    pd.DataFrame({"case_id": [1], "apogee_agl": ["broken"]}).to_parquet(tmp_path / "outputs.parquet")
    with pytest.raises(ValueError):
        postprocess_campaign(tmp_path)


def test_execution_identifiers_are_not_physical_sensitivity_inputs():
    from antares_fd.analysis.uq import conditional_tail_analysis, spearman_sensitivity
    inputs = pd.DataFrame({"case_id": [0, 1, 2, 3], "seed": [4, 5, 6, 7],
                           "rocketpy_index": [0, 1, 2, 3], "rocketpy_seed": [20, 21, 22, 23],
                           "rocketpy_mass": [10., 11., 12., 13.]})
    outputs = pd.DataFrame({"case_id": [0, 1, 2, 3], "apogee_agl": [100., 110., 120., 130.]})
    sensitivity = spearman_sensitivity(inputs, outputs, ["apogee_agl"])
    tail = conditional_tail_analysis(inputs, outputs, "apogee_agl", quantile=.75)
    assert sensitivity["input"].tolist() == ["rocketpy_mass"]
    assert tail["input"].tolist() == ["rocketpy_mass"]
    assert sensitivity.iloc[0]["coefficient"] == pytest.approx(1.)


def test_cli_keeps_redrawn_figures_in_the_corresponding_project(tmp_path, monkeypatch):
    from antares_fd.cli import main
    source = tmp_path / "Projetos/reference/Resultados/original"
    source.mkdir(parents=True)
    calls = []
    def redraw(source, output):
        calls.append((source, output))
        return output / "plots"
    monkeypatch.setattr("antares_fd.reporting.postprocess.reprocess", redraw)
    for destination in (tmp_path / "loose_plots", tmp_path / "Projetos/other/Resultados/plots"):
        with pytest.raises(SystemExit) as exc:
            main(["--repo-root", str(tmp_path), "postprocess", str(source), "--output", str(destination)])
        assert exc.value.code == 2
        assert not destination.exists()
    destination = source.parent / "new_run"
    assert main(["--repo-root", str(tmp_path), "postprocess", str(source), "--output", str(destination)]) == 0
    assert calls == [(source, destination)]
