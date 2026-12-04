"""Check the boundary between editable inputs, model results, and JSON."""

import copy
import json
import unittest

import pandas as pd

from gymiq import InputError
from gymiq.service import default_payload, get_config, parse_uploaded_demand, run_scenario, run_sensitivity


class ServiceTests(unittest.TestCase):
    def test_default_solve_remains_feasible_and_strict_json_serializable(self):
        config = get_config()
        payload = default_payload()
        payload["catalog"] = config["catalog"]  # Include null provenance fields.
        original = copy.deepcopy(payload)
        result = run_scenario(payload)
        self.assertIn(None, [row["source_url"] for row in payload["catalog"]])
        json.dumps(config, allow_nan=False)
        json.dumps(result, allow_nan=False)
        self.assertEqual(payload, original)
        self.assertTrue(result["recommended"]["within_budget"])
        self.assertTrue(result["recommended"]["within_space"])
        self.assertGreaterEqual(result["recommended"]["coverage_pct"], result["baseline"]["coverage_pct"])
        self.assertIn("Synthetic", result["inputs"]["data_source"])

    def test_profile_selection_changes_demand_and_recommendations(self):
        strength = run_scenario(default_payload("Demo: strength focus"))
        cardio = run_scenario(default_payload("Demo: cardio focus"))
        counts = lambda result: sum(row["quantity"] for row in result["recommended"]["table"] if row["category"] == "Cardio")
        self.assertGreater(counts(cardio), counts(strength))
        with self.assertRaisesRegex(InputError, "Unknown demo profile"):
            default_payload("Unknown city")

    def test_uploaded_regional_profiles_preserve_leading_zero_codes(self):
        demand = pd.DataFrame(default_payload()["demand"])
        demand["region"] = "02108"
        other = demand.copy()
        other["region"] = "2108"
        other["minutes_per_visit"] *= 2
        uploaded = parse_uploaded_demand(pd.concat([demand, other]).to_csv(index=False))
        self.assertEqual(set(uploaded["profiles"]), {"02108", "2108"})
        self.assertEqual(uploaded["profiles"]["2108"][0]["minutes_per_visit"], 2 * uploaded["profiles"]["02108"][0]["minutes_per_visit"])
        with self.assertRaisesRegex(InputError, "duplicate column names"):
            parse_uploaded_demand("equipment_id,minutes_per_visit,priority,priority\nrack,1,1,2\n")

    def test_invalid_service_inputs_raise_clear_input_errors(self):
        for bad in [None, [], {}, {"catalog": [1], "demand": [{}]}, {"catalog": [], "demand": []}]:
            with self.subTest(payload=bad), self.assertRaises(InputError):
                run_scenario(bad)
        payload = default_payload()
        payload["scenario"]["invented_field"] = 1
        with self.assertRaisesRegex(InputError, "Unknown scenario fields"):
            run_scenario(payload)
        for bad_csv in [None, "", "x" * 500_001]:
            with self.assertRaises(InputError):
                parse_uploaded_demand(bad_csv)

    def test_sensitivity_keeps_infeasible_points_visible(self):
        payload = default_payload()
        # Isolate the catalog-minimum budget boundary from optional fairness.
        payload["scenario"]["minimum_coverage"] = 0
        payload["scenario"]["budget_usd"] = sum(row["unit_cost_usd"] * row["min_units"] for row in payload["catalog"])
        result = run_sensitivity(payload)
        self.assertEqual(result["results"][0]["status"], "infeasible")
        valid = result["results"][1:]
        self.assertTrue(all(row["status"] == "optimal" for row in valid))
        self.assertEqual(sorted(row["weighted_coverage_pct"] for row in valid), [row["weighted_coverage_pct"] for row in valid])
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
