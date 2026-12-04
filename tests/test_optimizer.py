"""Numerical and behavioral checks, runnable with the standard library."""

from __future__ import annotations

import itertools
import random
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.optimize import OptimizeResult

from gymiq import InputError, InfeasiblePlan, Scenario, SolverError, evaluate_plan, optimize_plan


def example_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    catalog = pd.DataFrame(
        [
            ["rack", "Rack", "Strength", 80, 90, 1, 0, 3],
            ["bench", "Bench", "Strength", 55, 45, 1, 0, 2],
            ["cable", "Cable pair", "Strength", 35, 30, 2, 0, 4],
        ],
        columns=["equipment_id", "name", "category", "unit_cost_usd", "space_sqft", "stations_per_unit", "min_units", "max_units"],
    )
    demand = pd.DataFrame(
        [["rack", 2.4, 1.0], ["bench", 1.4, 1.7], ["cable", 1.8, 0.8]],
        columns=["equipment_id", "minutes_per_visit", "priority"],
    )
    return catalog, demand


def exhaustive_best(catalog: pd.DataFrame, demand: pd.DataFrame, scenario: Scenario) -> tuple[float, float]:
    """Independent finite search establishes both objective values on tiny cases."""
    demand_by_id = demand.set_index("equipment_id")
    best_score = -1.0
    cheapest = float("inf")
    ranges = [range(int(row.min_units), int(row.max_units) + 1) for row in catalog.itertuples()]
    for quantities in itertools.product(*ranges):
        cost = sum(count * row.unit_cost_usd * scenario.cost_multiplier for count, row in zip(quantities, catalog.itertuples()))
        area = sum(count * row.space_sqft for count, row in zip(quantities, catalog.itertuples()))
        if cost > scenario.budget_usd + 1e-9 or area > scenario.area_sqft + 1e-9:
            continue
        meets_floor = all(
            count * row.stations_per_unit * 60 * scenario.target_utilization + 1e-9
            >= scenario.minimum_coverage * scenario.peak_visits_per_hour * demand_by_id.loc[row.equipment_id].minutes_per_visit
            for count, row in zip(quantities, catalog.itertuples())
        )
        if not meets_floor:
            continue
        score = 0.0
        for count, row in zip(quantities, catalog.itertuples()):
            profile = demand_by_id.loc[row.equipment_id]
            requested = scenario.peak_visits_per_hour * profile.minutes_per_visit
            available = count * row.stations_per_unit * 60 * scenario.target_utilization
            score += profile.priority * min(requested, available)
        if score > best_score + 1e-9:
            best_score, cheapest = score, cost
        elif abs(score - best_score) <= 1e-9:
            cheapest = min(cheapest, cost)
    return best_score, cheapest


class OptimizerTests(unittest.TestCase):
    def test_coverage_floor_is_met_and_both_objectives_match_enumeration(self) -> None:
        catalog, demand = example_inputs()
        scenario = Scenario(area_sqft=350, budget_usd=350, peak_visits_per_hour=50, target_utilization=0.75, minimum_coverage=0.5)
        expected_score, expected_cost = exhaustive_best(catalog, demand, scenario)
        result = optimize_plan(catalog, demand, scenario)
        self.assertTrue(result.within_coverage_floor)
        self.assertTrue((result.table.coverage_pct >= 50 - 1e-6).all())
        self.assertAlmostEqual(result.weighted_served_minutes, expected_score, places=5)
        self.assertAlmostEqual(result.total_cost_usd, expected_cost, places=5)

    def test_coverage_floor_infeasibility_explains_maximums_budget_and_area(self) -> None:
        for resource in ("maximum", "budget", "area"):
            catalog, demand = example_inputs()
            values = {"area_sqft": 1000, "budget_usd": 1000, "peak_visits_per_hour": 50, "target_utilization": 0.75, "minimum_coverage": 0.5}
            if resource == "maximum":
                catalog.loc[0, "max_units"] = 1
            elif resource == "budget":
                values["budget_usd"] = 100
            else:
                values["area_sqft"] = 100
            with self.subTest(resource=resource), self.assertRaisesRegex(InfeasiblePlan, "50% per-equipment coverage floor.*Reduce the coverage floor"):
                optimize_plan(catalog, demand, Scenario(**values))

    def test_zero_demand_has_no_floor_purchase_requirement(self) -> None:
        catalog, demand = example_inputs()
        demand["minutes_per_visit"] = 0
        result = optimize_plan(catalog, demand, Scenario(minimum_coverage=1))
        self.assertEqual(result.table.quantity.tolist(), [0, 0, 0])
        self.assertTrue(result.within_coverage_floor)

    def test_existing_floor_violation_is_separate_from_quantity_policy(self) -> None:
        catalog, demand = example_inputs()
        result = evaluate_plan(catalog, demand, Scenario(minimum_coverage=0.5), {"rack": 0, "bench": 1, "cable": 1})
        self.assertTrue(result.within_quantity_bounds)
        self.assertFalse(result.within_coverage_floor)
        self.assertEqual(result.status, "over_limits")
        self.assertIn("50% demand-coverage floor", result.message)

    def test_fractional_priorities_match_seeded_exhaustive_search(self) -> None:
        random_generator = random.Random(20261114)
        for case in range(16):
            catalog, demand = example_inputs()
            catalog["unit_cost_usd"] = [random_generator.randint(10, 90) for _ in range(3)]
            catalog["space_sqft"] = [random_generator.randint(15, 75) for _ in range(3)]
            catalog["stations_per_unit"] = [random_generator.choice([1, 2]) for _ in range(3)]
            catalog["max_units"] = [random_generator.randint(1, 4) for _ in range(3)]
            demand["minutes_per_visit"] = [random_generator.randint(1, 40) / 10 for _ in range(3)]
            demand["priority"] = [random_generator.randint(1, 30) / 10 for _ in range(3)]
            scenario = Scenario(
                area_sqft=random_generator.randint(40, 250),
                budget_usd=random_generator.randint(40, 250),
                peak_visits_per_hour=random_generator.randint(20, 70),
                target_utilization=random_generator.choice([0.65, 0.8, 0.9]),
                cost_multiplier=random_generator.choice([0.85, 1.0, 1.15]),
            )
            with self.subTest(case=case):
                expected_score, expected_cost = exhaustive_best(catalog, demand, scenario)
                result = optimize_plan(catalog, demand, scenario)
                self.assertEqual(result.status, "optimal")
                self.assertAlmostEqual(result.weighted_served_minutes, expected_score, places=5)
                self.assertAlmostEqual(result.total_cost_usd, expected_cost, places=5)

    def test_milp_matches_exhaustive_search_in_both_objectives(self) -> None:
        catalog, demand = example_inputs()
        for budget, area, multiplier in [(250, 210, 1), (100, 110, 1), (0, 0, 1), (1000, 1000, 1.2)]:
            with self.subTest(budget=budget, area=area, multiplier=multiplier):
                scenario = Scenario(area_sqft=area, budget_usd=budget, peak_visits_per_hour=50, target_utilization=0.75, cost_multiplier=multiplier)
                expected_score, expected_cost = exhaustive_best(catalog, demand, scenario)
                result = optimize_plan(catalog, demand, scenario)
                self.assertEqual(result.status, "optimal")
                self.assertAlmostEqual(result.weighted_served_minutes, expected_score, places=5)
                self.assertAlmostEqual(result.total_cost_usd, expected_cost, places=5)
                self.assertTrue(result.within_space and result.within_budget)

    def test_equal_service_tie_chooses_lower_cost(self) -> None:
        catalog, demand = example_inputs()
        catalog = catalog.iloc[:2].copy()
        catalog["unit_cost_usd"] = [20, 10]
        catalog["space_sqft"] = 1
        catalog["max_units"] = 1
        demand = demand.iloc[:2].copy()
        demand["minutes_per_visit"] = 1
        demand["priority"] = 1
        result = optimize_plan(catalog, demand, Scenario(area_sqft=1, budget_usd=20, peak_visits_per_hour=60, target_utilization=1))
        self.assertEqual(result.table["quantity"].tolist(), [0, 1])
        self.assertEqual(result.total_cost_usd, 10)
        self.assertAlmostEqual(result.coverage_pct, 50)
        self.assertTrue(result.cost_optimal)

    def test_capacity_is_capped_at_demand_and_stations_are_counted(self) -> None:
        catalog, demand = example_inputs()
        result = optimize_plan(catalog, demand, Scenario(area_sqft=5000, budget_usd=5000, peak_visits_per_hour=50))
        self.assertAlmostEqual(result.coverage_pct, 100)
        table = result.table.set_index("equipment_id")
        self.assertEqual(table.loc["cable", "quantity"], 1)
        self.assertEqual(table.loc["cable", "capacity_minutes"], 96)
        self.assertEqual(table.loc["cable", "served_minutes"], 90)
        self.assertEqual(table.loc["rack", "quantity"], 3)
        self.assertTrue((result.table.served_minutes <= result.table.demand_minutes).all())

    def test_zero_demand_buys_only_required_minimums_even_for_free_equipment(self) -> None:
        catalog, demand = example_inputs()
        catalog["unit_cost_usd"] = 0
        demand["minutes_per_visit"] = 0
        catalog.loc[0, "min_units"] = 1
        result = optimize_plan(catalog, demand, Scenario())
        self.assertEqual(result.table["quantity"].tolist(), [1, 0, 0])
        self.assertEqual(result.coverage_pct, 100)
        self.assertEqual(result.total_served_minutes, 0)

    def test_ordered_ids_not_row_position_determine_demand(self) -> None:
        catalog, demand = example_inputs()
        scenario = Scenario(area_sqft=210, budget_usd=250, peak_visits_per_hour=50)
        ordered = optimize_plan(catalog, demand, scenario)
        shuffled = optimize_plan(catalog, demand.iloc[[2, 0, 1]], scenario)
        pd.testing.assert_frame_equal(ordered.table, shuffled.table)

    def test_impossible_minimums_explain_resource_constraints(self) -> None:
        catalog, demand = example_inputs()
        catalog["min_units"] = 1
        with self.assertRaisesRegex(InfeasiblePlan, "minimum equipment costs.*minimum equipment requires"):
            optimize_plan(catalog, demand, Scenario(area_sqft=10, budget_usd=10))

    def test_existing_mix_is_evaluated_despite_exceeding_limits(self) -> None:
        catalog, demand = example_inputs()
        scenario = Scenario(area_sqft=100, budget_usd=20, peak_visits_per_hour=50)
        result = evaluate_plan(catalog, demand, scenario, {"rack": 4, "cable": 1})
        self.assertEqual(result.status, "over_limits")
        self.assertFalse(result.within_budget)
        self.assertFalse(result.within_space)
        self.assertFalse(result.within_quantity_bounds)
        self.assertEqual(result.table.quantity.tolist(), [4, 0, 1])
        self.assertEqual(result.total_served_minutes, 210)
        self.assertGreater(result.coverage_pct, 0)

    def test_bad_baseline_quantities_are_rejected(self) -> None:
        catalog, demand = example_inputs()
        for quantities in [{"unknown": 1}, {"rack": -1}, {"rack": 1.5}, {"rack": True}, {"rack": float("inf")}]:
            with self.subTest(quantities=quantities), self.assertRaises(InputError):
                evaluate_plan(catalog, demand, Scenario(), quantities)

    def test_time_limited_primary_does_not_claim_optimality(self) -> None:
        catalog, demand = example_inputs()
        incumbent = OptimizeResult(status=1, message="Time limit", x=np.array([1, 1, 1, 0, 0, 0]), mip_gap=0.2)
        with patch("gymiq.optimizer.milp", return_value=incumbent) as solver:
            result = optimize_plan(catalog, demand, Scenario())
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.optimality_gap, 0.2)
        self.assertFalse(result.cost_optimal)
        self.assertEqual(solver.call_count, 1)

    def test_time_limit_without_incumbent_raises_explicit_error(self) -> None:
        catalog, demand = example_inputs()
        timeout = OptimizeResult(status=1, message="Time limit", x=None)
        with patch("gymiq.optimizer.milp", return_value=timeout), self.assertRaisesRegex(SolverError, "no verified feasible plan"):
            optimize_plan(catalog, demand, Scenario())

    def test_fractional_solver_output_is_never_silently_used(self) -> None:
        catalog, demand = example_inputs()
        fractional = OptimizeResult(status=1, message="Time limit", x=np.array([1.5, 1, 1, 0, 0, 0]))
        with patch("gymiq.optimizer.milp", return_value=fractional), self.assertRaises(SolverError):
            optimize_plan(catalog, demand, Scenario())

    def test_unfinished_tie_break_preserves_service_status(self) -> None:
        catalog, demand = example_inputs()
        primary = OptimizeResult(status=0, message="Optimal", x=np.array([3, 2, 2, 120, 70, 90]), mip_gap=0.0)
        secondary = OptimizeResult(status=1, message="Time limit", x=None)
        with patch("gymiq.optimizer.milp", side_effect=[primary, secondary]):
            result = optimize_plan(catalog, demand, Scenario(peak_visits_per_hour=50))
        self.assertEqual(result.status, "service_optimal")
        self.assertEqual(result.coverage_pct, 100)
        self.assertFalse(result.cost_optimal)

    def test_invalid_scenarios_are_rejected_before_solving(self) -> None:
        for values in [
            {"area_sqft": -1}, {"budget_usd": float("nan")}, {"peak_visits_per_hour": float("inf")},
            {"target_utilization": 0}, {"target_utilization": 1.1}, {"cost_multiplier": 0},
            {"area_sqft": True}, {"budget_usd": "1000"},
            {"minimum_coverage": -0.01}, {"minimum_coverage": 1.01}, {"minimum_coverage": float("nan")},
        ]:
            with self.subTest(values=values), self.assertRaises(InputError):
                Scenario(**values)


if __name__ == "__main__":
    unittest.main()
