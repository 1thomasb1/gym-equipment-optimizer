# GymIQ — Gym Equipment Mix Optimizer

**Created and led by Thomas Brito.**

**How should a gym allocate equipment spending and floor space to serve its members during the busiest part of the day?**

GymIQ turns that question into an explainable integer optimization model. Enter a gym's usable space, equipment budget, peak arrivals, local demand, and service requirements. The model recommends whole quantities of treadmills, cables, racks, benches, and strength machines, then compares the plan with an existing inventory.

Built with **Python, pandas, NumPy, SciPy/HiGHS, and an optional Streamlit interface**. Includes a custom local browser dashboard, regional demand CSV uploads, optional Census context, reproducible exports, and automated checks.

> **Data status:** the supplied equipment prices, baseline inventory, and demand profiles are illustrative. This is a working scenario model, not a measured study of a real gym. A market name does not automatically establish equipment preferences.

![Synthetic equipment allocation example](docs/demo_equipment_mix.png)

## The business problem

A busy bench area alongside idle cardio equipment suggests that a gym's inventory may not match its members' requests. But that observation does not imply every gym should remove treadmills. Operators need a way to compare equipment mixes under their own budget, floor-area, and demand constraints.

The [Health & Fitness Association's May 2026 research](https://www.healthandfitnessbusiness.org/may2026/research-hfa-survey) reports growing free-weight use while treadmills remain widely used. That national evidence motivates this project. It is not converted into local hourly demand estimates.

GymIQ makes the capital-allocation decision explicit: **which equipment units produce the most useful capacity, while retaining a minimum level of service for every requested equipment type?**

## What you can do

| Capability | What it answers |
|---|---|
| Integer equipment optimization | How many whole units of each type fit the assumptions? |
| Budget and area constraints | Does the mix fit the equipment spend and net area allowance? |
| Per-type coverage floor | Does each requested equipment type receive a minimum share of its demand? |
| Editable priorities and quantity bounds | How does the result change with explicit operator policies? |
| Existing-inventory comparison | Where does the proposed mix differ, and what demand remains uncovered? |
| Local demand uploads | What changes when the gym serves a different observed member mix? |
| Budget sensitivity in the local dashboard | Does more capital help, or has space become the limiting resource? |
| Optional Census ZIP/ZCTA context | What are the surrounding population's published demographic estimates? |
| CSV and complete JSON exports | Can someone reproduce the inputs, recommendation, and solver status? |

The two interfaces share the same Python optimization engine. The custom local dashboard includes four-budget sensitivity; the Streamlit interface supports convenient cloud deployment.

## A reproducible example

The included strength-focused demonstration uses **6,000 sq ft total area**, a **70% equipment allocation** (4,200 sq ft), a **$180,000 equipment budget**, **60 peak arrivals per hour**, an **80% station-capacity ceiling**, and a **50% minimum demand coverage requirement per equipment type**.

| Result | Illustrative baseline | Recommended mix |
|---|---:|---:|
| Requested equipment-minutes covered | 41.8% | **71.6%** |
| Full inventory purchase / replacement value | $177,000 | $179,000 |
| Equipment operating area | 2,967 sq ft | 3,711 sq ft |
| Equipment units | 37 | 41 |
| Lowest coverage for a demanded equipment type | 26.7% | 53.3% |

The recommended mix contains **2 treadmills, 4 dual cable units, 6 racks, and 10 bench workstations**, along with the other catalog equipment. Each bench includes an assumed allocation of weights. A dual cable unit is conservatively modeled as one simultaneous station.

These are **model outputs under synthetic assumptions**, not measured improvements in customer satisfaction, revenue, or waiting time. The baseline does not meet the new 50% coverage policy; its actual performance is retained and the violation is displayed. The $2,000 difference is a difference in full-mix purchase value, not the cost of renovating an existing gym.

At the same demand and service floor, increasing the budget to $225,000 raises modeled coverage to **82.7%**, with **$211,600 spent**. A $270,000 budget produces the same coverage because the available area limits further improvement. A $135,000 budget cannot meet the minimum service and inventory constraints.

Reproduce the example:

```bash
python scripts/run_demo.py --output exports
```

The checked-in [comparison CSV](samples/strength_focus/comparison.csv), [complete scenario JSON](samples/strength_focus/scenario.json), and [budget scenarios](samples/strength_focus/budget_sensitivity.json) contain the evidence behind these results. Alternative integer mixes can be equally optimal; objective values and constraint checks are the meaningful comparison.

## Run locally

Use Python **3.11 or 3.12**. From this project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-core.txt
python app.py
```

Open **http://127.0.0.1:8501** in your browser. Keep the terminal running and press Control+C when finished. On Windows, activate with `.venv\Scripts\activate` instead.

The local dashboard uses Python's standard-library HTTP server and has no external JavaScript dependencies. It binds only to the local computer. All optimization runs locally; optional Census lookup requires internet access.

For the Streamlit interface:

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Only run one interface on port 8501 at a time. The local dashboard can use another port with `python app.py --port 8502`.

See [START_HERE.md](START_HERE.md) for Mac setup, GitHub upload, and Streamlit deployment instructions.

## What the model does

For equipment type $i$, requested minutes per representative busy hour are:

$$d_i = \text{peak gym arrivals per hour}\times\text{average equipment minutes per entering visitor}.$$

If 25% of visitors want a bench for 20 minutes, the input is **5 bench-minutes per visitor**, not 20. Visitors who never use a bench remain in the denominator.

Capacity is:

$$\text{capacity}_i = q_i\times\text{stations per unit}_i\times60\times u.$$

Here, $q_i$ is a whole equipment count and $u$ is the chosen utilization ceiling. With one station and an 80% ceiling, one unit contributes 48 planning minutes per hour.

The optimizer maximizes **priority-weighted equipment-minutes served**, subject to cost, area, count bounds, and a minimum share of each type's demand. It then minimizes purchase cost while preserving the best service score within numerical tolerance. The headline coverage metric is unweighted.

The coverage floor addresses a useful modeling trade-off: maximizing aggregate minutes alone can under-serve expensive equipment. In this demonstration, disabling the floor produces **76.4% aggregate coverage** but only **13.3% cable coverage**. Requiring at least 50% per type lowers the aggregate optimum to 71.6% while improving the minimum level of access. The 50% policy is an adjustable example, not an industry standard.

[Full methodology](docs/METHODOLOGY.md) explains the equations, numerical tolerances, solver statuses, service floor, zero-demand convention, baseline comparison, and limitations.

## Regional data and provenance

Three demand profiles are included: strength-focused, balanced, and cardio-focused. All are synthetic. To make a local recommendation, upload actual gym observations or clearly identified local assumptions using [the regional CSV template](data/regional_demand_template.csv).

An uploaded file needs `equipment_id`, `minutes_per_visit`, and `priority`; an optional `region` column allows multiple markets in one file. Every profile must include every catalog equipment ID, with explicit zeroes where appropriate. Codes with leading zeros are preserved.

The optional Census adapter retrieves **2024 ACS five-year** population, median age, income, and margins of error for a ZIP Code Tabulation Area. Those are context. The model does not infer equipment preferences from age or income. API failures remain visible and do not produce substitute data. An optional `CENSUS_API_KEY` environment variable is supported without exporting its value.

[Data sources](docs/DATA_SOURCES.md) separates manufacturer specifications, public industry context, Census data, and assumptions. The rower example uses Concept2's 36 sq ft recommended use area; the generic costs and other area allowances remain editable planning assumptions.

## Project structure

| Path | Purpose |
|---|---|
| `app.py` + `web/index.html` | Custom local dashboard and JSON endpoints |
| `streamlit_app.py` | Optional Streamlit deployment interface |
| `gymiq/optimizer.py` | Integer optimization and baseline evaluation |
| `gymiq/data.py` | CSV input validation and ID alignment |
| `gymiq/service.py` | Shared scenario, serialization, and sensitivity functions |
| `gymiq/region.py` | Optional official Census context lookup |
| `data/` | Catalog, synthetic demand profiles, baseline, upload template |
| `tests/` | Core, data, API, Census, and optional Streamlit checks |
| `scripts/run_demo.py` | Reproducible example exporter |
| `samples/strength_focus/` | Example inputs and complete outputs |
| `docs/` | Methodology, sources, and validation record |

## Validation

```bash
python -m unittest discover -s tests -v
```

The core runs against independent exhaustive enumeration on small cases, including fractional priorities and a coverage floor. Other checks cover integrality, budget/area limits, invalid data, infeasible policies, time-limited solver reporting, region-code preservation, strict JSON, real local HTTP endpoints, and Census failure handling.

Initial verification: **50 tests passed; 3 optional Streamlit UI tests were skipped** because Streamlit could not be installed in the development environment. JavaScript syntax was checked. The included GitHub Actions workflow installs the full requirements and runs the suite on Python 3.11 and 3.12; no hosted CI run or cloud deployment has been claimed. See the [validation record](docs/VALIDATION.md) for the remaining limits.

## Next evidence to collect

The most valuable next step is a small real-gym study: record peak arrivals, inventory, occupied equipment time, and requests that could not be served over representative periods. Replace scenario demand with those observations and evaluate it on a separate period.

Future extensions could model an existing gym's purchase/retain/remove decisions, shared weights and accessory constraints, exercise substitution, queue behavior, and uncertainty across peak-demand scenarios. Each requires inputs beyond those in this first version.

## Authorship and AI assistance

Thomas Brito · [GitHub](https://github.com/1thomasb1)

GymIQ was created and led by me, with AI assistance. I directed the project's research and made the final decisions on its scope, methodology, assumptions, and design. AI tools supported the development process.

## License

Code and original demonstration data: [MIT License](LICENSE). Linked third-party sources retain their own terms.
