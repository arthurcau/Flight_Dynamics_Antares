"""Entradas inválidas devem ser diagnosticadas antes de adquirir meteorologia."""
import pytest
import yaml

from antares_fd.config.check import validate_project


@pytest.mark.parametrize("section,field,value", [
    ("vehicle", "geometry", []), ("vehicle", "mass_properties", None),
    ("vehicle", "drag", "invalid"), ("launch", "site", []),
    ("vehicle", "mass_properties", {"method": []}),
    ("launch", "datetime", None), ("environment", "type", None)
])
def test_invalid_nested_data_becomes_diagnostic(engineering_workspace, section, field, value):
    path = engineering_workspace / "Projetos/reference/config" / (section + ".yaml")
    document = yaml.safe_load(path.read_text())
    document[section][field] = value
    path.write_text(yaml.safe_dump(document))
    result = validate_project(engineering_workspace, "reference")
    assert not result["valid"]
    assert any(row["severity"] == "error" for row in result["issues"])


def test_corrupt_thrust_curve_is_rejected_before_weather(engineering_workspace, monkeypatch):
    project = engineering_workspace / "Projetos/reference"
    motor = yaml.safe_load((project / "config/motor.yaml").read_text())["motor"]
    (project / motor["thrust_source"]).write_text("This is not a thrust curve")
    def no_weather(*args, **kwargs):
        """Falhe se a verificação consultar meteorologia."""
        pytest.fail("A verificação não deve consultar meteorologia")
    monkeypatch.setattr("antares_fd.builders.environment.build_environment", no_weather)
    result = validate_project(engineering_workspace, "reference")
    assert not result["valid"]
    assert any(row["path"] == "builders" for row in result["issues"])
