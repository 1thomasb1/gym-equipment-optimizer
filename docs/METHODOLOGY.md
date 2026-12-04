# Methodology

GymIQ recommends integer equipment counts for a specified budget, usable area, and demand scenario. Its recommendation is conditional on those inputs. The included profiles demonstrate the model; they are not measurements of member preferences in a particular city.

## 1. What the model chooses

For each of the 13 catalog equipment types, the optimizer chooses a whole-number quantity. Each unit has an acquisition cost, an operational area allocation, a simultaneous-user capacity, and minimum and maximum permitted counts.

`stations_per_unit` describes concurrent usable stations, not the number of attachments or weight stacks. Defaults use one station, including the dual cable unit: some movements require both sides. A different capacity should be supported by the intended equipment configuration and observed usage.

The catalog is a planning example. Costs and area allowances are assumptions unless a specific field is attributed to a manufacturer in [Data sources](DATA_SOURCES.md). A generic category is not a supplier quote.

## 2. Turn visits into equipment demand

`peak_visits_per_hour` means arrivals during a representative, approximately steady busy period. It does not mean total members, daily attendance, or the number of people inside at one instant.

For equipment type $i$:

$$
d_i = \lambda m_i
$$

Here, $\lambda$ is gym arrivals per hour, $m_i$ is average equipment-minutes **per entering gym visitor**, and $d_i$ is requested equipment-minutes per hour. The average includes visitors who never use that type.

For example, if 40% of visitors request a bench for 15 minutes, the unconditional input is $0.40\times15=6$ bench-minutes per visitor. At 60 arrivals per hour, demand is 360 bench-minutes per hour. Entering 15 would overstate this demand.

A visitor can request several equipment types; the inputs are not mutually exclusive population shares and do not need to sum to 100%. They describe requested use, including rest periods during which the station remains occupied. Walking, changing, and activities outside the modeled catalog should not be allocated to machines.

Balanced, strength-focused, and cardio-focused profiles are synthetic scenarios. Selecting one changes assumptions, not an empirical estimate of regional preferences.

## 3. Capacity and constraints

Let $q_i$ be units, $n_i$ stations per unit, $a_i$ operational square feet per unit, $c_i$ cost per unit, and $u$ the target utilization fraction. The default $u=0.80$ is a planning assumption, not an industry standard or a waiting-time guarantee.

The model allocates served demand $s_i$. Let $h$ be `minimum_coverage`, a user-selected fraction from zero to one:

$$
hd_i\le s_i\le d_i,\qquad s_i\le60u n_iq_i.
$$

The second constraint leaves capacity headroom. At the default, one single-user unit supplies 48 planned equipment-minutes per hour.

The coverage floor requires each equipment type with demand to receive at least fraction $h$ of its requested minutes. Both app interfaces default to **50%**, an illustrative design policy, not a sourced standard. The Python `Scenario` default is zero, which disables the floor. Zero-demand types impose no coverage requirement. This policy prevents the optimizer from sacrificing expensive types solely to maximize total served minutes. It is separate from minimum equipment counts for variety. Each type needs at least:

$$
q_i\ge\left\lceil\frac{hd_i}{60un_i}\right\rceil.
$$

An infeasible floor requires lowering it, increasing resources, or adjusting maximum counts.

Additional constraints are:

$$
\sum_i c_i k q_i\le B,\qquad
\sum_i a_iq_i\le A_{total}f,\qquad
q_i\in\mathbb Z_{\ge0},\quad q_i^{min}\le q_i\le q_i^{max}.
$$

$B$ is the equipment budget, $k$ the scenario cost multiplier, and $f$ the user-selected equipment-area fraction. Total gym area multiplied by that fraction produces the net equipment-area budget. The remaining area is reserved for circulation, amenities, and other uses. The operational allocations include local equipment use space, so machine body dimensions alone are insufficient.

This is an area-budget model, not a geometric floor plan. It does not verify doors, columns, routes, ceiling heights, power, structural loads, or a manufacturer's complete installation requirements. An area-feasible mix still needs a site-specific layout.

## 4. Optimization objective

The first solve maximizes priority-weighted served equipment-minutes:

$$
Z^*=\max\sum_i p_i s_i.
$$

`priority` is an explicit user weighting. A higher value makes a minute of unmet demand more costly in the objective; it is not a measured satisfaction or revenue coefficient.

A second solve minimizes equipment acquisition cost while preserving the first solve's weighted score within `max(1e-7, primary_score * 1e-8)` weighted minutes. Numerical feasibility checks use a tolerance of `1e-5`. That tie-break avoids buying redundant units after their demand is covered. Because weights can differ, equally good weighted solutions need not have identical unweighted coverage.

Each solve has an eight-second limit and requests zero relative mixed-integer optimality gap. Status `optimal` means both service and cost stages were proved optimal; `service_optimal` means the primary optimum was proved but the cost stage was incomplete; `feasible` identifies a time-limited primary incumbent. A feasible result must not be presented as a proved optimum.

The tool can leave space or budget unused when additional purchases would not improve its objective. Default minimum counts retain one of each equipment type for variety; these are editable design choices. Minimums can retain equipment despite low modeled demand, and excessive minimums can make the problem infeasible.

## 5. Interpret the outputs

Demand coverage is **unweighted** served equipment-minutes divided by requested equipment-minutes:

$$
\text{coverage}=\frac{\sum_i s_i}{\sum_i d_i}.
$$

It is not the percentage of members served, a satisfaction score, or the probability of finding an available machine. If total demand is zero, the ratio has no meaningful denominator; the implementation reports 100% by convention to represent no unmet demand. Unserved minutes are a capacity shortfall proxy; they are not a predicted queue length or average wait.

An optional existing layout is evaluated under the same assumptions. Its cost is the catalog's **replacement value**, not renovation cash outlay: the model omits reuse, disposals, salvage, and installation. Status `over_limits` can reflect a coverage-floor shortfall even when budget and area fit. Comparisons identify such policy gaps separately from resource overages.

## 6. Use regional information honestly

The optional Census adapter displays 2024 ACS five-year ZCTA population, median age, median household income, and their margins of error. These estimates describe a geographic population, not the gym's actual membership or equipment preferences. The optimizer does not automatically map demographics to training preferences.

Regional demand can instead come from an uploaded CSV containing `equipment_id`, `minutes_per_visit`, and `priority`, plus optional `region`. Select the relevant region's observations. Record the sampling dates and gym type; a regional label alone does not establish representativeness. See [Data sources](DATA_SOURCES.md) for geography and provenance details.

## 7. Replace assumptions with gym evidence

Use anonymous aggregate observations across representative busy weekdays and weekends. Record entries, available and occupied units, occupied minutes, requests, queues or abandoned attempts, and equipment downtime. Observe complete visitor sessions where possible; otherwise account for people already exercising when the observation window begins or still exercising when it ends.

Estimate each `minutes_per_visit` using requested equipment-minutes divided by **all sampled gym visitors**, including nonusers of that type. Occupancy alone is censored by the existing layout: a perpetually busy cable machine cannot reveal everyone who gave up or substituted another exercise. Combine observations with brief aggregate preference surveys or attempted-use counts. Avoid double-counting both an abandoned request and its substitute as independent desired use without a stated interpretation.

Use a separate observation period to check whether demand estimates remain plausible. Compare with a feasible baseline, inspect type-level shortages, and vary arrivals, demand, budget, costs, utilization, and the coverage floor. Large changes reveal decisions dependent on uncertain inputs. No retention, revenue, or waiting-time improvement is claimed until a deployment measures it.

## 8. Scope and validation

The implementation should reject malformed inputs, invalid identifiers, negative values, and inconsistent count bounds. Mathematical checks cover budget/area feasibility, integer counts, priorities, coverage floors, infeasible minimums, and agreement with exhaustive enumeration on a small case. Test changes in demand and budget against the stated objective; individual equipment counts need not move monotonically.

The steady-period approximation omits within-hour arrival bursts, shared accessories, exercise substitution, workout sequences, seasonal shifts, and detailed queues. Adding those mechanisms requires more observations and an extended model. GymIQ is a transparent first planning model that makes those assumptions visible.
