# Validation record

Initial verification date: **November 14, 2026**.

## Executed checks

The Python suite discovered 53 tests: **50 passed and 3 optional Streamlit checks were skipped**. It ran with Python 3.12, NumPy 2.3.5, pandas 2.2.3, and SciPy 1.17.0.

- Independent exhaustive enumeration checks both the maximum weighted-service objective and the minimum-cost tie-break on small cases, including 16 seeded cases with fractional priorities and costs.
- Tests cover hard floor-area and budget limits, integer quantities, demand saturation, simultaneous stations, zero demand, minimum coverage, infeasible coverage floors, and original quantity policies.
- Incomplete and invalid solver responses are tested so the application does not call an unproven plan optimal.
- CSV validation covers missing and duplicate IDs, duplicate headers, malformed numbers, leading-zero region codes, byte uploads, and region selection.
- JSON/service checks exercise actual default optimization, sensitivity infeasibility, profile changes, strict serialization, and errors.
- HTTP tests start a real loopback server and exercise endpoints, uploads, readable failures, and error redaction.
- Census tests use controlled mocked responses for normal data, missing values, sentinels, timeouts, malformed responses, and API-key redaction.
- The reproducible example exporter ran successfully; output was used for the README's numeric results and chart.
- JavaScript passed the installed Node parser's syntax check. All Python source was checked for syntax.

Run the suite with:

```bash
python -m unittest discover -s tests -v
```

## Verification limits

The development environment could not retrieve Streamlit from the package index. Three `streamlit.testing.v1.AppTest` cases are included but were not executed here. The GitHub Actions workflow installs the full requirements and runs them when available.

The local browser dashboard's JavaScript syntax and backend were checked. A browser rendering attempt was blocked by the environment's Chromium socket restriction, so visual rendering and end-to-end browser interactions were not verified here. Do not describe this record as a passed browser UI test.

The optional live Census request was not verified against the network in this environment; its response handling was tested with mocks, and official API documentation was consulted. Failed requests remain visible and do not affect optimization.

No GitHub Actions run, public repository creation, Streamlit deployment, or real-gym performance validation was performed from this environment. Those outcomes require their actual receipts/results.

## Interpreting the example

The strength-focused sample is a numerical demonstration, with a user-policy floor of 50% per equipment type. It is not an observed gym outcome. The baseline violates that policy, while the recommended mix meets it.

Different solver versions may select different count vectors with the same optimal score and purchase cost. Compare service, cost, and constraint compliance before treating a tied count difference as a defect.

The model has not been validated as a queueing forecast, a retention/revenue model, a renovation-cost optimizer, or a geometric floor-plan tool.
