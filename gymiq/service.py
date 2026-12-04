"""Shared JSON interface for the local dashboard, exports, and examples."""

from __future__ import annotations

from dataclasses import asdict, fields
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
from threading import Lock

import pandas as pd

from .data import CATALOG_COLUMNS, InputError, load_catalog, load_demand, validate_demand
from .optimizer import InfeasiblePlan, PlanResult, Scenario, evaluate_plan, optimize_plan

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOLVE_LOCK = Lock()
MODEL_VERSION = "1.0.0"


def records(frame: pd.DataFrame) -> list[dict]:
    """Convert numpy values and empty provenance fields to strict JSON values."""
    return json.loads(frame.to_json(orient="records"))


def get_config() -> dict:
    catalog = load_catalog(DATA / "equipment_catalog.csv")
    raw = pd.read_csv(DATA / "demand_profiles.csv", dtype={"region": str})
    profiles = {
        name: records(load_demand(DATA / "demand_profiles.csv", region=name))
        for name in raw["region"].drop_duplicates()
    }
    baseline = pd.read_csv(DATA / "baseline_inventory.csv", dtype={"equipment_id": str})
    return {
        "model_version": MODEL_VERSION,
        "catalog": records(catalog),
        "profiles": profiles,
        "baseline": dict(zip(baseline["equipment_id"], baseline["quantity"].map(int))),
        "scenario": asdict(Scenario(minimum_coverage=0.50)),
        "defaults": {"gross_area_sqft": 6000, "equipment_share_pct": 70},
        "sources": [
            {"label": "Industry context: Health & Fitness Association", "url": "https://www.healthandfitnessbusiness.org/may2026/research-hfa-survey"},
            {"label": "Regional context: Census ACS API", "url": "https://www.census.gov/programs-surveys/acs/data/data-via-api.html"},
            {"label": "RowErg operating clearance: Concept2", "url": "https://www.concept2.com/ergs/rowerg"},
            {"label": "Integer solver: SciPy MILP", "url": "https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html"},
        ],
    }


def serialize_plan(plan: PlanResult) -> dict:
    value = {field.name: getattr(plan, field.name) for field in fields(plan) if field.name != "table"}
    value["table"] = records(plan.table)
    value["equipment_units"] = int(plan.table["quantity"].sum())
    value["shortfall_minutes"] = max(0, plan.total_demand_minutes - plan.total_served_minutes)
    return value


def _inputs(payload: dict) -> tuple[pd.DataFrame, pd.DataFrame, Scenario, dict]:
    if not isinstance(payload, dict):
        raise InputError("The scenario must be a JSON object.")
    catalog_rows, demand_rows = payload.get("catalog"), payload.get("demand")
    if not isinstance(catalog_rows, list) or not isinstance(demand_rows, list):
        raise InputError("Include catalog and demand as lists of equipment rows.")
    if not 1 <= len(catalog_rows) <= 100 or not 1 <= len(demand_rows) <= 100:
        raise InputError("Use between 1 and 100 equipment rows.")
    if not all(isinstance(row, dict) for row in catalog_rows + demand_rows):
        raise InputError("Each catalog and demand row must be an object.")
    scenario_values = payload.get("scenario", {})
    if not isinstance(scenario_values, dict):
        raise InputError("Scenario settings must be an object.")
    allowed = {field.name for field in fields(Scenario)}
    if set(scenario_values) - allowed:
        raise InputError("Unknown scenario fields: " + ", ".join(sorted(set(scenario_values) - allowed)))
    scenario = Scenario(**scenario_values)
    baseline = payload.get("baseline", {})
    if not isinstance(baseline, dict):
        raise InputError("Baseline inventory must map equipment IDs to whole-number quantities.")
    return pd.DataFrame(catalog_rows), pd.DataFrame(demand_rows), scenario, baseline


def run_scenario(payload: dict) -> dict:
    catalog, demand, scenario, quantities = _inputs(payload)
    # Evaluate first so a malformed baseline fails before an expensive solve.
    baseline = evaluate_plan(catalog, demand, scenario, quantities)
    with SOLVE_LOCK:
        recommended = optimize_plan(catalog, demand, scenario)
    return {
        "model_version": MODEL_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scenario": asdict(scenario),
        "recommended": serialize_plan(recommended),
        "baseline": serialize_plan(baseline),
        "inputs": payload,
        "interpretation": "Coverage is the share of requested equipment-minutes served at the planning utilization ceiling; it is not a percentage of members or a wait-time forecast.",
    }


def run_sensitivity(payload: dict) -> dict:
    """Solve four nested budget scenarios; hold every other input fixed."""
    catalog, demand, scenario, _ = _inputs(payload)
    results = []
    for factor in (0.75, 1.0, 1.25, 1.5):
        candidate = Scenario(**(asdict(scenario) | {"budget_usd": scenario.budget_usd * factor}))
        try:
            with SOLVE_LOCK:
                plan = optimize_plan(catalog, demand, candidate)
            results.append({
                "budget_usd": candidate.budget_usd,
                "spent_usd": plan.total_cost_usd,
                "coverage_pct": plan.coverage_pct,
                "weighted_coverage_pct": plan.weighted_coverage_pct,
                "status": plan.status,
                "optimality_gap": plan.optimality_gap,
            })
        except InfeasiblePlan as error:
            results.append({"budget_usd": candidate.budget_usd, "status": "infeasible", "message": str(error)})
    return {"results": results, "held_fixed": "Demand, local cost factor, floor area, utilization, and equipment constraints."}


def parse_uploaded_demand(csv_text: str) -> dict:
    """Read a regional or single-site demand CSV, preserving region codes."""
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise InputError("Choose a nonempty CSV file.")
    if len(csv_text.encode("utf-8")) > 500_000:
        raise InputError("The demand CSV must be smaller than 500 KB.")
    try:
        frame = pd.read_csv(StringIO(csv_text), dtype={"region": str, "equipment_id": str})
    except (ValueError, pd.errors.ParserError) as error:
        raise InputError("The CSV could not be read. Use the supplied demand template.") from error
    if len(frame) > 10_000:
        raise InputError("The demand CSV has too many rows; use no more than 10,000.")
    if "region" in frame.columns:
        if frame["region"].isna().any():
            raise InputError("Every regional demand row needs a region identifier.")
        regions = frame["region"].str.strip().drop_duplicates().tolist()
        if len(regions) > 50:
            raise InputError("Upload no more than 50 regional profiles at once.")
    else:
        regions = [None]
    catalog = load_catalog(DATA / "equipment_catalog.csv")
    profiles = {}
    for region in regions:
        selected = load_demand(StringIO(csv_text), region=region)
        selected = validate_demand(selected, catalog)
        profiles[region if region is not None else "Uploaded local demand"] = records(selected)
    return {"profiles": profiles, "source": "User-supplied CSV; measurement quality is not verified by GymIQ."}


def default_payload(profile: str = "Demo: strength focus") -> dict:
    config = get_config()
    if profile not in config["profiles"]:
        raise InputError(f"Unknown demo profile: {profile}")
    return {
        "market_label": "Austin, TX (example label)",
        "profile_label": profile,
        "data_source": "Synthetic demonstration; not measured local demand.",
        "scenario": config["scenario"],
        "catalog": [{column: row[column] for column in CATALOG_COLUMNS} for row in config["catalog"]],
        "demand": config["profiles"][profile],
        "baseline": config["baseline"],
        "space_inputs": config["defaults"],
    }
