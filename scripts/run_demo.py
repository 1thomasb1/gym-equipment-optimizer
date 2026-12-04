"""Run a reproducible synthetic scenario and export its full evidence."""

import argparse
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gymiq import InputError, InfeasiblePlan, SolverError  # noqa: E402
from gymiq.service import default_payload, run_scenario  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Export a synthetic GymIQ equipment comparison.")
    parser.add_argument("--profile", default="Demo: strength focus", help="Exact demo profile name; quote names containing spaces.")
    parser.add_argument("--output", type=Path, default=Path("exports"), help="Destination directory (default: exports).")
    args = parser.parse_args()
    try:
        result = run_scenario(default_payload(args.profile))
    except (InputError, InfeasiblePlan, SolverError) as error:
        parser.error(str(error))
    recommended, baseline = result["recommended"], result["baseline"]
    existing = {row["equipment_id"]: row for row in baseline["table"]}
    comparison = []
    for row in recommended["table"]:
        old = existing[row["equipment_id"]]
        comparison.append({
            "equipment_id": row["equipment_id"], "name": row["name"], "category": row["category"],
            "baseline_quantity": old["quantity"], "recommended_quantity": row["quantity"],
            "change_units": row["quantity"] - old["quantity"],
            "demand_minutes": row["demand_minutes"],
            "baseline_coverage_pct": old["coverage_pct"], "recommended_coverage_pct": row["coverage_pct"],
            "recommended_cost_usd": row["total_cost_usd"], "recommended_space_sqft": row["total_space_sqft"],
        })
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "comparison.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(comparison[0]))
        writer.writeheader()
        writer.writerows(comparison)
    (args.output / "scenario.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("GymIQ | SYNTHETIC DEMONSTRATION — not measured local demand")
    print(f"Profile: {args.profile}; solver status: {recommended['status']}")
    print(f"Demand-minute coverage: {baseline['coverage_pct']:.1f}% existing → {recommended['coverage_pct']:.1f}% recommended")
    print(f"Estimated new-build capex: ${recommended['total_cost_usd']:,.0f}; equipment use area: {recommended['total_space_sqft']:,.0f} sq ft")
    print(f"Saved {args.output.resolve() / 'comparison.csv'}")
    print(f"Saved {args.output.resolve() / 'scenario.json'}")


if __name__ == "__main__":
    main()
