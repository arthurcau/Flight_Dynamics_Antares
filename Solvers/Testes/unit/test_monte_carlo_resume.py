"""Tests for the explicit zero-based RocketPy resume contract."""

import json
from types import SimpleNamespace

import pytest

from antares_fd.simulation.monte_carlo import _failure_records
from antares_fd.simulation.monte_carlo_resume import restore_jsonl_case_logs


def _write_pair(tmp_path, output_records, input_records, *, blank_lines=False):
    outputs = tmp_path / "mc_sim.outputs.txt"
    inputs = tmp_path / "mc_sim.inputs.txt"
    prefix = "\n" if blank_lines else ""
    outputs.write_text(prefix + "".join(json.dumps(row) + "\n" for row in output_records), encoding="utf-8")
    inputs.write_text(prefix + "".join(json.dumps(row) + "\n" for row in input_records), encoding="utf-8")
    return outputs, inputs


def test_nominal_resume_restores_complete_logs_and_counts_objects_not_lines(tmp_path):
    outputs, inputs = _write_pair(
        tmp_path,
        [{"index": 0, "apogee": 10}, {"index": 1, "apogee": 20}, {"index": 2, "apogee": 30}],
        [{"index": 0, "mass": 1}, {"index": 1, "mass": 2}, {"index": 2, "mass": 3}],
        blank_lines=True,
    )
    mc = SimpleNamespace(outputs_log=[], inputs_log=[], num_of_loaded_sims=99)

    completed = restore_jsonl_case_logs(mc, outputs, inputs, allowed_case_ids={0, 1, 2})

    assert completed == 3
    assert mc.num_of_loaded_sims == 3
    assert [row["case_id"] for row in mc.outputs_log] == [0, 1, 2]
    assert [row["case_id"] for row in mc.inputs_log] == [0, 1, 2]


def test_nominal_resume_restores_partial_prefix_for_append(tmp_path):
    outputs, inputs = _write_pair(
        tmp_path,
        [{"index": 0, "apogee": 10}, {"index": 1, "apogee": 20}],
        [{"index": 0, "mass": 1}, {"index": 1, "mass": 2}],
    )
    mc = SimpleNamespace(outputs_log=[], inputs_log=[], num_of_loaded_sims=0)

    assert restore_jsonl_case_logs(mc, outputs, inputs, allowed_case_ids={0, 1, 2}) == 2
    assert mc.num_of_loaded_sims == 2


@pytest.mark.parametrize(
    "output_records,input_records,error",
    [
        ([{"index": 0}, {"index": 0}], [{"index": 0}, {"index": 0}], "duplicate case ID"),
        ([{"index": 0}, {"index": 2}], [{"index": 0}, {"index": 2}], "non-prefix case IDs"),
        ([{"index": 0}], [{"index": 1}], "same case IDs"),
    ],
)
def test_nominal_resume_rejects_duplicate_gapped_and_unpaired_logs(
    tmp_path, output_records, input_records, error,
):
    outputs, inputs = _write_pair(tmp_path, output_records, input_records)
    mc = SimpleNamespace(outputs_log=[], inputs_log=[], num_of_loaded_sims=0)

    with pytest.raises(ValueError, match=error):
        restore_jsonl_case_logs(mc, outputs, inputs, allowed_case_ids={0, 1, 2})


def test_terminal_failure_classification_keeps_sparse_successes_and_reports_gap():
    mc = SimpleNamespace(outputs_log=[{"index": 0}, {"index": 2}])

    assert [row["case_id"] for row in _failure_records(mc, None, 3)] == [1]

