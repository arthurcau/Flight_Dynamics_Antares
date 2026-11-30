"""Exportações reais de figuras offline, sem interpretar fixtures como meteorologia."""
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from antares_fd.config.project import sha256
from antares_fd.reporting.postprocess import postprocess_campaign, postprocess_scenarios, reprocess
from antares_fd.simulation.execute import execute_run, verify_run


def _assert_gallery(directory, minimum):
    record = json.loads((directory / "manifest.json").read_text())
    assert record["status"] == "COMPLETE"
    available = [row for row in record["figures"] if row["status"] == "AVAILABLE"]
    assert len(available) >= minimum
    for row in available:
        files = row["files"]
        assert (directory / files["png"]).read_bytes().startswith(b"\x89PNG")
        assert (directory / files["pdf"]).read_bytes().startswith(b"%PDF")
        svg = (directory / files["svg"]).read_text()
        assert "<svg" in svg and "SIMULAÇÃO" in svg
    assert (directory / "LEGENDAS.md").is_file()
    return record


def test_real_flight_auto_plots_no_report_and_offline_redraw(engineering_workspace, monkeypatch):
    root = engineering_workspace
    output = execute_run(root, "reference", report=False)
    _assert_gallery(output / "plots", 12)
    assert not (output / "relatorio.pdf").exists()
    assert verify_run(output)["valid"]
    metrics = json.loads((output / "master_metrics.json").read_text())
    archived = json.loads((output / "plots/flight_data.json").read_text())["metrics"]
    assert archived["apogee_agl"] == metrics["apogee_agl"]
    events = pd.read_csv(output / "plots/eventos.csv").set_index("event")
    assert events.loc["apogee", "time_s"] == pytest.approx(metrics["apogee_time"], abs=1e-12)
    assert events.loc["rail_exit", "time_s"] == pytest.approx(metrics["rail_exit_time"], abs=1e-12)
    inputs_before = {path: sha256(path) for path in output.rglob("*") if path.is_file()}
    def forbidden(*args, **kwargs):
        pytest.fail("Redesenho não pode executar física nem buscar atmosfera")
    monkeypatch.setattr("antares_fd.simulation.orchestrator.execute_scenario", forbidden)
    monkeypatch.setattr("antares_fd.builders.environment.build_environment", forbidden)
    redrawn = reprocess(output, root / "redrawn")
    _assert_gallery(redrawn, 12)
    assert json.loads((redrawn / "flight_data.json").read_text())["metrics"] == archived
    assert all(sha256(path) == expected for path, expected in inputs_before.items())
    assert verify_run(output)["valid"]
    assert plt.get_fignums() == []


def test_mc_figures_with_real_statistical_pipeline_and_shuffled_pairs(tmp_path):
    """População artificial explícita para exercitar análise/exportação, não validação do voo."""
    from antares_fd.analysis.uq import landing_dispersion
    for scenario, delta in (("nominal", 0), ("ballistic", -10)):
        directory = tmp_path / "scenarios" / scenario
        directory.mkdir(parents=True)
        frame = pd.DataFrame({"case_id": np.arange(6), "apogee_agl": np.arange(6)*20. + 1000 + delta,
                              "max_mach": np.arange(6)*.02 + .5,
                              "landing_east": [0., 10, -20, 30, -10, 2],
                              "landing_north": [1., -10, 20, 30, -20, 4]})
        if scenario == "ballistic":
            frame = frame.iloc[::-1]
        frame.to_parquet(directory / "outputs.parquet")
        landing = landing_dispersion(frame)
        pd.DataFrame([{"probability": float(level), "center_east": landing["mean_east"], "center_north": landing["mean_north"],
                       "major_semi_axis": ellipse["major_axis"], "minor_semi_axis": ellipse["minor_axis"],
                       "orientation_deg": ellipse["orientation_deg"]} for level, ellipse in landing["ellipses"].items()]).to_parquet(directory / "ellipses.parquet")
        postprocess_campaign(directory)
        _assert_gallery(directory / "plots", 5)
    gallery = postprocess_scenarios(tmp_path)
    _assert_gallery(gallery, 2)
    differences = pd.read_csv(gallery / "diferencas_emparelhadas.csv")
    assert differences.loc[differences["metric"] == "apogee_agl", "difference"].eq(-10).all()
    assert plt.get_fignums() == []


def test_apogee_only_run_does_not_claim_impact_or_recovery(engineering_workspace):
    root = engineering_workspace
    (root / "Projetos/reference/config/simulation.yaml").write_text("simulation:\n  terminate_on_apogee: true\n")
    output = execute_run(root, "reference", report=False)
    record = _assert_gallery(output / "plots", 10)
    events = pd.read_csv(output / "plots/eventos.csv")
    assert "touchdown" not in events["event"].values
    assert any("acima do solo" in note for note in record["notes"])
    assert next(row for row in record["figures"] if row["id"] == "08_descida")["status"] == "NOT_AVAILABLE"
    assert verify_run(output)["valid"]
