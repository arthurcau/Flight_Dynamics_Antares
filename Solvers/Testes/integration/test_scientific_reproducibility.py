"""Equivalência de casos físicos reais, com isolamento de execução e ordem."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing

import numpy as np
import pytest

from casos import worker_case


@pytest.mark.scientific("NUM-REP-001")
def test_serial_parallel_and_resumed_cases_agree(verify):
    """Mesmos IDs/entradas preservam estados, inclusive ao completar um prefixo."""
    cases = [(i, v) for i, v in enumerate((10, 20, 30, 40))]
    serial = dict(map(worker_case, cases))
    with ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn")) as pool:
        parallel = dict(pool.map(worker_case, reversed(cases)))
    resumed = dict([worker_case(cases[0]), *map(worker_case, cases[1:])])
    assert serial.keys() == parallel.keys() == resumed.keys()
    for key in serial:
        for label, result in (("parallel", parallel), ("resumed", resumed)):
            verify(f"{label}_{key}_position", np.asarray(result[key])[:3], np.asarray(serial[key])[:3], "m")
            verify(f"{label}_{key}_velocity", np.asarray(result[key])[3:], np.asarray(serial[key])[3:], "m/s")
