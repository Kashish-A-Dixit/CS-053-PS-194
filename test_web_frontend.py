import unittest
from pathlib import Path

from rte_engine.web import (
    _SIMULATION_LOCK,
    _SIMULATIONS,
    advance_simulation,
    create_simulation,
    simulation_snapshot,
)


class WebFrontendTests(unittest.TestCase):
    def test_sample_session_advances_and_serializes_rounds(self):
        session_id, simulation = create_simulation("browser-test")
        try:
            initial = simulation_snapshot(session_id, simulation)
            self.assertEqual(1, initial["current_round"])
            self.assertTrue(initial["pending"])
            self.assertEqual(3, len(initial["seat_matrices"]))

            advance_simulation(simulation, use_sample_events=True)
            second = simulation_snapshot(session_id, simulation)
            self.assertEqual(2, second["current_round"])
            self.assertIn("2", second["rounds"])

            advance_simulation(simulation, use_sample_events=True)
            advance_simulation(simulation, use_sample_events=True)
            closed = simulation_snapshot(session_id, simulation)
            self.assertTrue(closed["closed"])
            self.assertEqual(3, closed["current_round"])
        finally:
            with _SIMULATION_LOCK:
                _SIMULATIONS.pop(session_id, None)

    def test_invalid_reporting_outcome_is_rejected(self):
        session_id, simulation = create_simulation("validation-test")
        try:
            with self.assertRaises(ValueError):
                advance_simulation(
                    simulation,
                    events=[
                        {
                            "applicant_id": "APP-001",
                            "school_id": "SCH-A",
                            "outcome": "UNEXPECTED",
                        }
                    ],
                )
        finally:
            with _SIMULATION_LOCK:
                _SIMULATIONS.pop(session_id, None)

    def test_custom_applicants_do_not_inherit_unrelated_sample_reports(self):
        applicants_csv = Path(__file__).with_name("applicants.csv").read_text(
            encoding="utf-8"
        )
        session_id, simulation = create_simulation(
            "custom-data-test",
            applicants_csv=applicants_csv,
        )
        try:
            snapshot = simulation_snapshot(session_id, simulation)
            self.assertFalse(snapshot["has_reporting_data"])
            self.assertFalse(snapshot["use_sample_reporting"])
        finally:
            with _SIMULATION_LOCK:
                _SIMULATIONS.pop(session_id, None)


if __name__ == "__main__":
    unittest.main()
