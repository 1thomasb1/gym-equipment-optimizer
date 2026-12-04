# Data sources and provenance

Sources checked **November 14, 2026**. Public context, product specifications, and synthetic model assumptions serve different purposes below.

## Included model inputs

| Input | Provenance and interpretation |
|---|---|
| Balanced, strength-focused, and cardio-focused demand | Synthetic demonstration profiles. They are not survey results or city-level estimates. |
| Acquisition costs and cost multiplier | Editable planning assumptions, not current commercial quotes. They exclude costs not explicitly represented in the catalog. |
| Generic equipment operational area and station capacity | Planning assumptions. Product-specific specifications do not automatically apply to a whole equipment category. |
| Default target utilization of 80% | Modeling assumption used to reserve capacity headroom. No claimed industry standard or promised wait time. |
| Minimum coverage per equipment type | Both apps default to 50%; the Python API defaults to zero (disabled). This is an illustrative allocation policy, separate from minimum counts, not a sourced standard. |
| User-uploaded regional demand | User-provided observations or assumptions. The uploader must identify which and retain sampling/provenance details. |
| Optional regional demographics | U.S. Census Bureau 2024 ACS five-year estimates, retrieved through the official API. Display the vintage and margins of error; unavailable data should remain unavailable. |

## Manufacturer evidence

**[Concept2 RowErg specifications](https://www.concept2.com/ergs/rowerg).** The machine measures 8 × 2 feet, while its recommended area with use clearance is 9 × 4 feet, or 36 square feet. The catalog's rower allocation uses that sourced 36-square-foot example; it does not establish the allowance for every rowing-machine model. The distinction illustrates why body footprint is not operational area.

**[Life Fitness OP-DAP Dual Adjustable Pulley 2:1](https://www.lifefitness.com/en-us/catalog/strength-training/cable-machines-functional-trainers/life-fitness-dual-adjustable-pulley-2-1).** Its body dimensions are 55 × 56 × 86.6 inches; its recommended live area is 109 × 184 × 102 inches. The live-area floor component is approximately 139.3 square feet. The catalog's generic 140-square-foot cable allowance remains a planning assumption. This source illustrates product-specific requirements; it does not validate every cable model or establish two simultaneous users.

## Regional context

**[Census ACS API guide](https://www.census.gov/programs-surveys/acs/data/data-via-api.html).** The adapter uses the `2024/acs/acs5` dataset. These are five-year survey estimates, not a real-time count of prospective gym customers.

| API variable | Estimate | Margin-of-error variable |
|---|---|---|
| [`B01003_001E`](https://api.census.gov/data/2024/acs/acs5/variables/B01003_001E.json) | Total population | `B01003_001M` |
| [`B01002_001E`](https://api.census.gov/data/2024/acs/acs5/variables/B01002_001E.json) | Median age | `B01002_001M` |
| [`B19013_001E`](https://api.census.gov/data/2024/acs/acs5/variables/B19013_001E.json) | Median household income, in 2024 inflation-adjusted dollars | `B19013_001M` |

**[Census ZIP/ZCTA explanation](https://www.census.gov/data/what-is-data-census-gov/guidance-for-data-users/frequently-asked-questions/how-can-i-find-data-for-zip-codes-on-data-census-gov.html).** ACS demographic data use ZIP Code Tabulation Areas, generalized geographic representations of postal ZIP codes. A ZCTA is not necessarily the gym's customer catchment area. These variables are displayed as context and do not automatically determine demand weights.

## Industry context, not demand calibration

**[HFA research, May 2026](https://www.healthandfitnessbusiness.org/may2026/research-hfa-survey).** HFA reports 34.4 million past-year treadmill users and 26.4 million dumbbell users in 2025, with 56.4% of dumbbell users engaging weekly. The underlying national study surveys approximately 18,000 residents annually. These findings motivate testing equipment mixes; annual participation is not local peak-hour use, categories overlap, and the figures are not inputs to the synthetic profiles.

**[HFA 2025 Consumer Report: Expanded Insights](https://www.healthandfitness.org/2025-u-s-health-fitness-consumer-report/).** The public description identifies equipment usage and demographic breakdowns in the full report. Download access is gated. GymIQ does not claim to incorporate its tables or redistribute that report. Any later incorporation should follow the source's access and reuse terms.

## Layout context

**[U.S. Access Board: sports facilities](https://www.access-board.gov/ada/guides/chapter-10-sports-facilities/).** The guide describes accessible routes and equipment clear-floor-space requirements. This supports keeping layout review distinct from adding equipment areas. The optimizer does not certify a layout or compute compliance from a single area percentage.

## Reproducibility

Keep the catalog, selected demand rows, constraint inputs, solver status, and exported recommendation together when comparing scenarios. Record the data vintage and geography for any Census response. Do not relabel an illustrative scenario as observed regional demand or redistribute third-party reports as project data.
