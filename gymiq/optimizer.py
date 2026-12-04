"""Integer equipment planning under explicit space and capital constraints.

The objective covers weighted demand minutes, not people or predicted waits.
No equipment type substitutes for another in this first model.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Real

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from .data import InputError, validate_catalog, validate_demand


SOLVER_TIME_LIMIT_SECONDS = 8.0
FEASIBILITY_TOLERANCE = 1e-5


class InfeasiblePlan(ValueError):
    """The requested hard requirements cannot fit the available resources."""


class SolverError(RuntimeError):
    """The solver did not return a usable, verified plan."""


def _finite_real(value: object, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise InputError(f"{name} must be a number.")
    value = float(value)
    if not np.isfinite(value):
        raise InputError(f"{name} must be finite.")
    return value


@dataclass(frozen=True)
class Scenario:
    """Inputs for a representative busy window under steady-flow assumptions.

    ``area_sqft`` is the net floor allowance for the equipment use areas,
    after any separately reserved circulation and non-equipment areas.
    """

    area_sqft: float = 4200.0
    budget_usd: float = 180000.0
    peak_visits_per_hour: float = 60.0
    target_utilization: float = 0.8
    cost_multiplier: float = 1.0
    minimum_coverage: float = 0.0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            object.__setattr__(self, name, _finite_real(getattr(self, name), name))
        for name in ("area_sqft", "budget_usd", "peak_visits_per_hour"):
            if getattr(self, name) < 0:
                raise InputError(f"{name} must be nonnegative.")
        if not 0 < self.target_utilization <= 1:
            raise InputError("target_utilization must be greater than 0 and no greater than 1.")
        if self.cost_multiplier <= 0:
            raise InputError("cost_multiplier must be greater than zero.")
        if not 0 <= self.minimum_coverage <= 1:
            raise InputError("minimum_coverage must be between 0 and 1, inclusive.")


@dataclass(frozen=True)
class PlanResult:
    table: pd.DataFrame
    total_cost_usd: float
    total_space_sqft: float
    coverage_pct: float
    weighted_coverage_pct: float
    total_demand_minutes: float
    total_served_minutes: float
    status: str
    message: str
    optimality_gap: float | None
    within_budget: bool
    within_space: bool
    within_quantity_bounds: bool
    within_coverage_floor: bool
    weighted_served_minutes: float
    cost_optimal: bool = False
    secondary_optimality_gap: float | None = None


def _prepare(
    catalog: pd.DataFrame, demand: pd.DataFrame, scenario: Scenario
) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    if not isinstance(scenario, Scenario):
        raise InputError("scenario must be a Scenario instance.")
    clean_catalog = validate_catalog(catalog)
    clean_demand = validate_demand(demand, clean_catalog)
    with np.errstate(over="ignore", invalid="ignore"):
        costs = clean_catalog["unit_cost_usd"].to_numpy(float) * scenario.cost_multiplier
        minutes = clean_demand["minutes_per_visit"].to_numpy(float) * scenario.peak_visits_per_hour
        capacities = clean_catalog["stations_per_unit"].to_numpy(float) * 60 * scenario.target_utilization
        weighted = minutes * clean_demand["priority"].to_numpy(float)
    if not all(np.isfinite(array).all() for array in (costs, minutes, capacities, weighted)):
        raise InputError("Input magnitudes overflow the model. Use finite, realistically scaled values.")
    return clean_catalog, clean_demand, costs, minutes, capacities


def _report(
    catalog: pd.DataFrame,
    demand: pd.DataFrame,
    scenario: Scenario,
    quantities: np.ndarray,
    *,
    status: str,
    message: str,
    gap: float | None,
    cost_optimal: bool = False,
    secondary_gap: float | None = None,
) -> PlanResult:
    catalog, demand, costs, minutes, per_unit_capacity = _prepare(catalog, demand, scenario)
    table = catalog[["equipment_id", "name", "category"]].copy()
    table["quantity"] = quantities.astype(np.int64)
    table["unit_cost_usd"] = catalog["unit_cost_usd"].to_numpy(float)
    table["effective_unit_cost_usd"] = costs
    table["space_sqft"] = catalog["space_sqft"].to_numpy(float)
    table["stations_per_unit"] = catalog["stations_per_unit"].to_numpy(np.int64)
    table["demand_minutes"] = minutes
    table["capacity_minutes"] = quantities * per_unit_capacity
    table["served_minutes"] = np.minimum(minutes, table["capacity_minutes"].to_numpy(float))
    table["shortfall_minutes"] = np.maximum(0.0, minutes - table["served_minutes"].to_numpy(float))
    table["coverage_pct"] = np.divide(
        table["served_minutes"].to_numpy(float) * 100,
        minutes,
        out=np.full(len(table), 100.0),
        where=minutes > 0,
    )
    table["total_cost_usd"] = quantities * costs
    table["total_space_sqft"] = quantities * catalog["space_sqft"].to_numpy(float)
    weights = demand["priority"].to_numpy(float)
    total_demand = float(minutes.sum())
    total_served = float(table["served_minutes"].sum())
    weighted_demand = float(np.dot(weights, minutes))
    weighted_served = float(np.dot(weights, table["served_minutes"].to_numpy(float)))
    cost = float(table["total_cost_usd"].sum())
    area = float(table["total_space_sqft"].sum())
    return PlanResult(
        table=table,
        total_cost_usd=cost,
        total_space_sqft=area,
        coverage_pct=100.0 if total_demand == 0 else min(100.0, total_served / total_demand * 100),
        weighted_coverage_pct=100.0 if weighted_demand == 0 else min(100.0, weighted_served / weighted_demand * 100),
        total_demand_minutes=total_demand,
        total_served_minutes=total_served,
        status=status,
        message=message,
        optimality_gap=gap,
        within_budget=cost <= scenario.budget_usd + FEASIBILITY_TOLERANCE,
        within_space=area <= scenario.area_sqft + FEASIBILITY_TOLERANCE,
        within_quantity_bounds=bool(
            (quantities >= catalog["min_units"].to_numpy()).all()
            and (quantities <= catalog["max_units"].to_numpy()).all()
        ),
        within_coverage_floor=bool(
            (table["served_minutes"].to_numpy(float) + FEASIBILITY_TOLERANCE >= scenario.minimum_coverage * minutes).all()
        ),
        weighted_served_minutes=weighted_served,
        cost_optimal=cost_optimal,
        secondary_optimality_gap=secondary_gap,
    )


def _gap(result: object) -> float | None:
    value = getattr(result, "mip_gap", None)
    return float(value) if value is not None and np.isfinite(value) else None


def _verified_quantities(
    result: object,
    minimums: np.ndarray,
    maximums: np.ndarray,
    costs: np.ndarray,
    spaces: np.ndarray,
    scenario: Scenario,
) -> np.ndarray | None:
    values = getattr(result, "x", None)
    if values is None:
        return None
    values = np.asarray(values, dtype=float)
    n = len(minimums)
    if values.shape != (2 * n,) or not np.isfinite(values).all():
        return None
    quantities = np.rint(values[:n])
    if np.max(np.abs(quantities - values[:n])) > FEASIBILITY_TOLERANCE:
        return None
    if (quantities < minimums).any() or (quantities > maximums).any():
        return None
    if np.dot(costs, quantities) > scenario.budget_usd + FEASIBILITY_TOLERANCE:
        return None
    if np.dot(spaces, quantities) > scenario.area_sqft + FEASIBILITY_TOLERANCE:
        return None
    return quantities.astype(np.int64)


def optimize_plan(catalog: pd.DataFrame, demand: pd.DataFrame, scenario: Scenario) -> PlanResult:
    """Maximize weighted covered demand, then minimize capital at that optimum.

    Status ``optimal`` means both solves completed to the solver's optimality
    tolerance. ``service_optimal`` preserves a proven primary optimum but
    does not certify the cost tie-break. ``feasible`` exposes a time-limited
    incumbent without claiming mathematical optimality.
    """
    catalog, demand, costs, minutes, capacities = _prepare(catalog, demand, scenario)
    n = len(catalog)
    policy_minimums = catalog["min_units"].to_numpy(np.int64)
    maximums = catalog["max_units"].to_numpy(np.int64)
    spaces = catalog["space_sqft"].to_numpy(float)
    weights = demand["priority"].to_numpy(float)

    required_minutes = scenario.minimum_coverage * minutes
    # Explicit fairness is a hard policy, not a hidden objective weight.
    # A tiny unit tolerance avoids rounding an exact integer ratio upward.
    coverage_minimums = np.ceil(np.maximum(0.0, required_minutes / capacities - 1e-10))
    minimums = np.maximum(policy_minimums, coverage_minimums)
    violations = []
    for index in np.flatnonzero(minimums > maximums):
        violations.append(
            f"'{catalog.iloc[index]['equipment_id']}' requires at least {minimums[index]:.0f} units, "
            f"above its maximum of {maximums[index]}"
        )
    minimum_cost = float(np.dot(costs, minimums))
    minimum_area = float(np.dot(spaces, minimums))
    if minimum_cost > scenario.budget_usd + FEASIBILITY_TOLERANCE:
        violations.append(f"minimum equipment costs ${minimum_cost:,.2f}, above the ${scenario.budget_usd:,.2f} budget")
    if minimum_area > scenario.area_sqft + FEASIBILITY_TOLERANCE:
        violations.append(f"minimum equipment requires {minimum_area:,.1f} sq ft, above the {scenario.area_sqft:,.1f} sq ft allowance")
    if violations:
        if scenario.minimum_coverage > 0:
            raise InfeasiblePlan(
                f"No feasible plan with the {scenario.minimum_coverage:.0%} per-equipment coverage floor and minimum quantities: "
                + "; ".join(violations)
                + ". Reduce the coverage floor or minimum quantities, raise applicable maximum quantities, or increase resources."
            )
        raise InfeasiblePlan("No feasible plan: " + "; ".join(violations) + ". Reduce minimum quantities or increase resources.")

    # Extra units beyond full demand cannot help either objective. This bound
    # also avoids arbitrary free, unused units when catalog prices are zero.
    useful_maximums = np.minimum(maximums, np.maximum(minimums, np.ceil(minutes / capacities)))
    bounds = Bounds(np.r_[minimums, required_minutes], np.r_[useful_maximums, minutes])
    integrality = np.r_[np.ones(n, dtype=int), np.zeros(n, dtype=int)]
    matrix = np.zeros((n + 2, 2 * n), dtype=float)
    matrix[0, :n] = costs
    matrix[1, :n] = spaces
    matrix[2:, :n] = -np.diag(capacities)
    matrix[2:, n:] = np.eye(n)
    constraint_upper = np.r_[scenario.budget_usd, scenario.area_sqft, np.zeros(n)]
    constraints = LinearConstraint(matrix, np.full(n + 2, -np.inf), constraint_upper)
    options = {"time_limit": SOLVER_TIME_LIMIT_SECONDS, "mip_rel_gap": 0.0}
    primary = milp(
        c=np.r_[np.zeros(n), -weights],
        integrality=integrality,
        bounds=bounds,
        constraints=constraints,
        options=options,
    )
    if primary.status == 2:
        raise InfeasiblePlan("The solver found no feasible equipment plan for these hard requirements.")
    if primary.status not in (0, 1):
        raise SolverError(f"The optimization solver could not finish: {primary.message}")
    quantities = _verified_quantities(primary, minimums, maximums, costs, spaces, scenario)
    if quantities is None:
        raise SolverError("The solver returned no verified feasible plan within its time limit. Reduce the model size or try again.")
    if primary.status == 1:
        return _report(
            catalog, demand, scenario, quantities,
            status="feasible",
            message="Time limit reached. This plan satisfies the hard constraints, but optimality is not proven; no cost tie-break was attempted.",
            gap=_gap(primary),
        )

    primary_score = float(np.dot(weights, np.minimum(minutes, capacities * quantities)))
    score_tolerance = max(1e-7, abs(primary_score) * 1e-8)
    service_floor = primary_score - score_tolerance
    second_matrix = np.vstack([matrix, np.r_[np.zeros(n), weights]])
    second_constraints = LinearConstraint(
        second_matrix,
        np.r_[np.full(n + 2, -np.inf), service_floor],
        np.r_[constraint_upper, np.inf],
    )
    secondary = milp(
        c=np.r_[costs, np.zeros(n)],
        integrality=integrality,
        bounds=bounds,
        constraints=second_constraints,
        options=options,
    )
    secondary_quantities = _verified_quantities(secondary, minimums, maximums, costs, spaces, scenario)
    cost_optimal = False
    if secondary_quantities is not None and secondary.status in (0, 1):
        secondary_score = float(np.dot(weights, np.minimum(minutes, capacities * secondary_quantities)))
        if secondary_score >= service_floor - FEASIBILITY_TOLERANCE:
            if np.dot(costs, secondary_quantities) <= np.dot(costs, quantities) + FEASIBILITY_TOLERANCE:
                quantities = secondary_quantities
                cost_optimal = secondary.status == 0
    if cost_optimal:
        status = "optimal"
        message = (
            "Optimal for the modeled weighted demand, with minimum purchase cost among service-optimal plans "
            f"(service tolerance {score_tolerance:.3g} weighted minutes)."
        )
    else:
        status = "service_optimal"
        message = "The weighted-demand optimum is proven. The purchase-cost tie-break did not finish with a verified optimum."
    return _report(
        catalog, demand, scenario, quantities,
        status=status, message=message, gap=_gap(primary),
        cost_optimal=cost_optimal, secondary_gap=_gap(secondary),
    )


def evaluate_plan(
    catalog: pd.DataFrame,
    demand: pd.DataFrame,
    scenario: Scenario,
    quantities: Mapping[str, int],
) -> PlanResult:
    """Evaluate an existing mix without pretending it satisfies new limits.

    Missing equipment IDs mean zero units. Unknown IDs, negative counts, and
    fractional units are rejected. Exceeding a resource or catalog bound is
    reported so that a legacy gym can still be compared fairly.
    """
    catalog, demand, _, _, _ = _prepare(catalog, demand, scenario)
    if not isinstance(quantities, Mapping):
        raise InputError("Existing quantities must be a mapping from equipment_id to a whole-number count.")
    unknown = set(quantities) - set(catalog["equipment_id"])
    if unknown:
        raise InputError("Existing quantities contain unknown equipment IDs: " + ", ".join(sorted(map(str, unknown))) + ".")
    counts = []
    for equipment_id in catalog["equipment_id"]:
        value = _finite_real(quantities.get(equipment_id, 0), f"Quantity for '{equipment_id}'")
        if value < 0 or value != np.floor(value) or value > np.iinfo(np.int64).max // 2:
            raise InputError(f"Quantity for '{equipment_id}' must be a nonnegative whole number within range.")
        counts.append(int(value))
    result = _report(
        catalog, demand, scenario, np.asarray(counts, dtype=np.int64),
        status="evaluated", message="Existing mix evaluated using the same demand and capacity assumptions.", gap=None,
    )
    violations = []
    if not result.within_budget:
        violations.append("the equipment purchase-value estimate exceeds the scenario budget")
    if not result.within_space:
        violations.append("equipment use areas exceed the scenario floor allowance")
    if not result.within_quantity_bounds:
        violations.append("some counts lie outside the proposed minimum/maximum policy")
    if not result.within_coverage_floor:
        violations.append(f"some equipment falls below the {scenario.minimum_coverage:.0%} demand-coverage floor")
    if violations:
        from dataclasses import replace

        result = replace(
            result,
            status="over_limits",
            message="Existing mix evaluated, with constraint differences: " + "; ".join(violations) + ".",
        )
    return result
