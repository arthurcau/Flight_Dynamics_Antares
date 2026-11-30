"""Public flight and campaign entry points.

Project scripts use this package surface; implementation details stay in
their own modules, and the campaign runner is imported lazily.
"""

from .runner import run_flight
from .results import print_flight_summary
from .orchestrator import execute_scenario
from .uq_campaign import MonteCarloCampaign
from .scenarios import (
    ScenarioDefinition,
    SCENARIOS,
    REQUIRED_SCENARIOS,
    apply_scenario,
    get_scenario,
    scenario_ids,
)

__all__ = [
    "run_flight", "print_flight_summary", "execute_scenario",
    "MonteCarloCampaign", "ScenarioDefinition", "SCENARIOS", "REQUIRED_SCENARIOS",
    "apply_scenario", "get_scenario", "scenario_ids",
]
