"""Optional Community Cloud interface: streamlit run streamlit_app.py."""

from dataclasses import asdict
from io import BytesIO
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from gymiq.data import load_catalog, load_demand, validate_catalog, validate_demand
from gymiq.optimizer import Scenario, optimize_plan, evaluate_plan, InputError, InfeasiblePlan, SolverError
from gymiq.region import fetch_zcta_context, RegionLookupError


ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="GymIQ · Equipment planning", page_icon="🏋️", layout="wide")
st.markdown("""<style>
.stApp {background:#f7f8f3;color:#19251f;}
[data-testid="stSidebar"] {background:#eef1e8;}
[data-testid="stMetric"] {background:#fff;border:1px solid #dce2d6;border-radius:12px;padding:16px;}
h1,h2,h3 {letter-spacing:-.025em;}
</style>""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False, max_entries=32)
def calculate(catalog, demand, config):
    """Cache by all model inputs; changed inputs cannot show an old plan."""
    return optimize_plan(catalog, demand, Scenario(**config))


def records(frame):
    """JSON-ready rows, including null provenance fields rather than NaN."""
    return frame.astype(object).where(pd.notna(frame), None).to_dict("records")


try:
    starting_catalog = load_catalog(ROOT / "data/equipment_catalog.csv")
    profiles = pd.read_csv(ROOT / "data/demand_profiles.csv", dtype={"region": str, "equipment_id": str})
    starting_inventory = pd.read_csv(ROOT / "data/baseline_inventory.csv", dtype={"equipment_id": str})
except (InputError, OSError, ValueError) as exc:
    st.error(f"The project input files could not be loaded: {exc}")
    st.stop()

with st.sidebar:
    st.title("GymIQ")
    st.caption("Equipment planning, with assumptions you can inspect.")
    market = st.text_input("Market / gym label", "Austin, TX (example label)", key="market_label")
    selected_profile = st.selectbox("Illustrative member demand", profiles["region"].unique(), key="profile")
    gross_area = st.number_input("Total gym area (sq ft)", min_value=0, value=6000, step=500, key="gross_area")
    equipment_share = st.slider("Equipment allocation (%)", 10, 100, 70, key="equipment_share")
    budget = st.number_input("Equipment budget ($)", min_value=0, value=180000, step=5000, key="budget_usd")
    visits = st.number_input("Peak arrivals per hour", min_value=0, value=60, step=5, key="visits")
    utilization = st.slider("Capacity allowance (%)", 30, 100, 80, key="utilization")
    coverage_floor = st.slider(
        "Minimum coverage per type (%)", 0, 100, 50, key="minimum_coverage",
        help="Reserves a baseline share of service for every equipment type with demand. "
             "Higher minimums can make a limited-budget or limited-space scenario infeasible.",
    )
    multiplier = st.number_input("Local equipment cost multiplier", min_value=0.1, value=1.0, step=0.05, key="cost_multiplier")
    uploaded = st.file_uploader("Optional local demand CSV", type="csv", key="local_demand")
    st.button("Optimize equipment mix", type="primary", use_container_width=True)
    st.caption("The plan also updates automatically when an input changes.")

try:
    if uploaded is None:
        demand = load_demand(ROOT / "data/demand_profiles.csv", region=selected_profile)
        demand_origin = "Synthetic demonstration profile"
    else:
        raw_bytes = uploaded.getvalue()
        if len(raw_bytes) > 2_000_000:
            raise InputError("Use a demand CSV smaller than 2 MB.")
        demand = pd.read_csv(BytesIO(raw_bytes), dtype={"region": str, "equipment_id": str}, keep_default_na=False)
        if "region" in demand:
            if not demand["region"].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
                raise InputError("Every uploaded region must have a nonempty text identifier.")
            demand["region"] = demand["region"].str.strip()
            selected_profile = st.sidebar.selectbox("Region in uploaded data", demand["region"].unique(), key="uploaded_region")
            demand = load_demand(BytesIO(raw_bytes), region=selected_profile)
        else:
            selected_profile = "Uploaded single-site profile"
            demand = load_demand(BytesIO(raw_bytes))
        demand = validate_demand(demand, starting_catalog)
        demand_origin = "User-supplied local demand; accuracy has not been independently verified"
    scenario = Scenario(
        area_sqft=gross_area * equipment_share / 100, budget_usd=budget,
        peak_visits_per_hour=visits, target_utilization=utilization / 100,
        cost_multiplier=multiplier, minimum_coverage=coverage_floor / 100,
    )
except (InputError, ValueError, OSError) as exc:
    st.error(f"Check the demand inputs: {exc}")
    st.stop()

st.caption("GYMIQ / CAPACITY & CAPITAL PLANNING")
st.title("Build the equipment mix your members need.")
st.write(f"**{market}** · {selected_profile}")
st.info(f"{demand_origin}. Default equipment costs, demand, baseline inventory, and most space allowances are illustrative.")
st.caption(
    f"{scenario.area_sqft:,.0f} sq ft allocated to equipment use areas; the remaining area is reserved separately. "
    "Coverage measures equipment-minutes served under the model. It does not predict waiting time or financial returns."
)

with st.expander("Edit demand and equipment assumptions"):
    st.write("Minutes per visit are averages across **all entering visitors**, including people who never use that equipment. "
             "Priorities weight the objective; keep them at 1 for equal value per demand-minute.")
    demand_key = "demand_" + selected_profile + (str(hash(uploaded.getvalue())) if uploaded is not None else "")
    demand = st.data_editor(
        demand[["equipment_id", "minutes_per_visit", "priority"]], hide_index=True,
        disabled=["equipment_id"], use_container_width=True, key=demand_key,
        column_config={"minutes_per_visit": st.column_config.NumberColumn("Minutes / visit", min_value=0.0),
                       "priority": st.column_config.NumberColumn("Priority weight", min_value=0.01)},
    )
    st.write("A required minimum of one unit per type is the default policy. Change minimums, maximums, local quotes, "
             "and use-area allowances here. A bench workstation includes its allocated weights; a dual cable unit "
             "defaults to one simultaneous user.")
    catalog = st.data_editor(
        starting_catalog, hide_index=True, use_container_width=True, key="catalog_editor",
        disabled=["equipment_id", "name", "category", "cost_basis", "space_basis", "source_url"],
        column_order=["name", "unit_cost_usd", "space_sqft", "stations_per_unit", "min_units", "max_units"],
    )

plan_tab, baseline_tab, regional_tab, method_tab = st.tabs(["Recommended mix", "Current inventory", "Regional context", "Method"])
with baseline_tab:
    st.subheader("Compare with an existing equipment mix")
    st.caption("The included baseline is synthetic. Values below are estimated replacement cost, not incremental upgrade spending.")
    inventory = starting_inventory.merge(starting_catalog[["equipment_id", "name"]], on="equipment_id", validate="one_to_one")
    inventory = st.data_editor(
        inventory, hide_index=True, use_container_width=True, disabled=["equipment_id", "name"], key="inventory_editor",
        column_order=["name", "quantity"],
        column_config={"quantity": st.column_config.NumberColumn("Existing quantity", min_value=0, step=1)},
    )

plan = baseline = None
model_error = None
try:
    catalog = validate_catalog(catalog)
    demand = validate_demand(demand, catalog)
    with st.spinner("Finding the best equipment mix under your constraints…"):
        plan = calculate(catalog, demand, asdict(scenario))
except (InputError, InfeasiblePlan, SolverError) as exc:
    model_error = str(exc)

if plan is not None:
    try:
        baseline = evaluate_plan(catalog, demand, scenario, dict(zip(inventory["equipment_id"], inventory["quantity"])))
    except InputError as exc:
        with baseline_tab:
            st.error(f"Check the existing quantities: {exc}")

with plan_tab:
    if model_error:
        st.error(model_error)
    elif plan is not None:
        if plan.status != "optimal" or not plan.cost_optimal:
            st.warning(plan.message)
        else:
            st.caption(plan.message)
        cols = st.columns(4)
        delta = f"{plan.coverage_pct - baseline.coverage_pct:+.1f} pp vs current" if baseline else None
        cols[0].metric("Demand covered", f"{plan.coverage_pct:.1f}%", delta)
        cols[1].metric("Equipment capex", f"${plan.total_cost_usd:,.0f}")
        cols[2].metric("Equipment use area", f"{plan.total_space_sqft:,.0f} sq ft")
        cols[3].metric("Equipment units", int(plan.table["quantity"].sum()))
        if plan.total_demand_minutes == 0:
            st.info("No demand was entered. Coverage is 100% by convention for zero demand; "
                    "this is not evidence of real operating performance.")
        st.caption(f"Weighted coverage: {plan.weighted_coverage_pct:.1f}%. "
                   f"Budget remaining: ${scenario.budget_usd - plan.total_cost_usd:,.0f}. "
                   f"Allocated area remaining: {scenario.area_sqft - plan.total_space_sqft:,.0f} sq ft.")
        chart = plan.table.set_index("name")[["quantity"]].rename(columns={"quantity": "Recommended"})
        if baseline is not None:
            chart["Current"] = baseline.table.set_index("name")["quantity"]
        st.subheader("Equipment counts")
        st.bar_chart(chart, horizontal=True, stack=False, height=540, use_container_width=True)
        st.dataframe(plan.table[["name", "quantity", "coverage_pct", "shortfall_minutes", "total_cost_usd", "total_space_sqft"]],
                     hide_index=True, use_container_width=True)
        shortages = plan.table.loc[plan.table["shortfall_minutes"] > 1e-5, ["name", "shortfall_minutes", "coverage_pct"]]
        st.subheader("Where demand still exceeds modeled capacity")
        if shortages.empty:
            st.success("All entered demand fits the modeled capacity allowance.")
        else:
            st.dataframe(shortages.sort_values("shortfall_minutes", ascending=False), hide_index=True, use_container_width=True)
        st.caption("Shortfalls are equipment-minutes in a representative peak hour, not people or wait minutes.")
        payload = {
            "model": "GymIQ v1", "market_label": market, "demand_profile": selected_profile,
            "demand_origin": demand_origin, "gross_area_sqft": gross_area, "equipment_allocation_pct": equipment_share,
            "scenario": asdict(scenario), "catalog": records(catalog), "demand": records(demand),
            "baseline_inventory": records(inventory), "recommendation": records(plan.table),
            "solver_status": plan.status, "solver_message": plan.message,
            "coverage_pct": plan.coverage_pct, "weighted_coverage_pct": plan.weighted_coverage_pct,
            "limitations": "Conditional scenario model; default inputs illustrative; no wait-time, ROI, or architectural-fit prediction.",
        }
        left, right = st.columns(2)
        left.download_button("Download equipment plan CSV", plan.table.to_csv(index=False), "gymiq_equipment_plan.csv", "text/csv")
        right.download_button("Download reproducible scenario JSON", json.dumps(payload, indent=2, allow_nan=False), "gymiq_scenario.json", "application/json")

with baseline_tab:
    if baseline is not None:
        cols = st.columns(3)
        cols[0].metric("Current modeled coverage", f"{baseline.coverage_pct:.1f}%")
        cols[1].metric("Current replacement value", f"${baseline.total_cost_usd:,.0f}")
        cols[2].metric("Current equipment use area", f"{baseline.total_space_sqft:,.0f} sq ft")
        if not (baseline.within_budget and baseline.within_space and baseline.within_quantity_bounds
                and baseline.within_coverage_floor):
            st.warning(baseline.message)

with regional_tab:
    st.subheader("Use local evidence to make a local recommendation")
    st.write("Upload demand observations from a gym or catchment area using the sidebar. A region column lets you "
             "compare locations. Changing the market label alone does not change demand.")
    st.download_button("Download local-demand CSV template", (ROOT / "data/regional_demand_template.csv").read_bytes(),
                       "regional_demand_template.csv", "text/csv")
    with st.expander("Optional Census ZIP/ZCTA context"):
        zcta = st.text_input("Five-digit ZIP/ZCTA", "78705", key="zcta")
        if st.button("Load Census context"):
            st.session_state.pop("census_context", None)
            try:
                st.session_state["census_context"] = fetch_zcta_context(zcta)
            except RegionLookupError as exc:
                st.warning(str(exc))
        context = st.session_state.get("census_context")
        if context and context["zcta"] == zcta:
            st.write(f"**{context['name']} · ACS {context['year']} five-year estimates**")
            st.dataframe(pd.DataFrame([
                {"Measure": "Population", "Estimate": context["population"], "Margin of error": context["population_moe"]},
                {"Measure": "Median age", "Estimate": context["median_age"], "Margin of error": context["median_age_moe"]},
                {"Measure": "Median household income ($)", "Estimate": context["median_household_income"], "Margin of error": context["income_moe"]},
            ]), hide_index=True, use_container_width=True)
            for note in context["notes"]:
                st.caption(note)
            st.link_button("Census source query", context["source_url"])

with method_tab:
    st.subheader("What the model optimizes")
    st.write("The integer optimizer first maximizes weighted equipment-minutes served, subject to budget, floor area, "
             "equipment quantity limits, and a minimum coverage floor for every equipment type with demand. "
             "It then minimizes purchase cost among service-optimal plans within numerical tolerance.")
    st.code("Demand = peak arrivals per hour × average equipment-minutes per visit\n"
            "Capacity = equipment units × stations per unit × 60 × capacity allowance", language="text")
    st.write("The capacity allowance leaves a planning buffer; it is not a queueing model. Equipment types do not substitute "
             "for each other. The model does not price retaining, moving, selling, or replacing existing units. Floor-area "
             "feasibility is a scalar planning check, not a verified physical layout.")
    st.write("For local calibration, observe representative peak periods and record requests, abandoned attempts, and usage. "
             "Replace illustrative prices with gym-specific equipment quotes and operating areas with product-specific requirements.")
    st.caption("Full methodology and source notes are included in the project README and docs folder.")
