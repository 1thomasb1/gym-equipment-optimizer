"""Optional Census market context, independent of equipment demand.

ACS population, age, and income estimates describe a ZCTA. They do not measure
gym membership, equipment preference, or a gym's geographic catchment. Nothing
in this module changes an optimizer input or substitutes invented demographics
when a request fails.

Official API documentation:
https://www.census.gov/programs-surveys/acs/data/data-via-api.html
"""

from __future__ import annotations

import json
import math
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class RegionLookupError(ValueError):
    """Regional context is unavailable or the request/response is invalid."""


_VARIABLES = (
    "NAME",
    "B01003_001E",
    "B01003_001M",
    "B01002_001E",
    "B01002_001M",
    "B19013_001E",
    "B19013_001M",
)
_GEOGRAPHY = "zip code tabulation area"
_TIMEOUT_SECONDS = 8
_MAX_RESPONSE_BYTES = 64_000


def _number(value: object, label: str, notes: list[str], *, integer: bool) -> int | float | None:
    """Parse an ACS value without treating sentinel values as observations."""
    if value is None or (isinstance(value, str) and value.strip().lower() in {"", "null"}):
        notes.append(f"{label} is missing in the Census response; no value was substituted.")
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise RegionLookupError(f"Census returned an invalid numeric value for {label}.")
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise RegionLookupError(f"Census returned an invalid numeric value for {label}.") from None
    if not math.isfinite(number):
        raise RegionLookupError(f"Census returned a non-finite numeric value for {label}.")
    # ACS uses negative numeric sentinels for unavailable or suppressed values.
    if number < 0:
        notes.append(f"{label} is unavailable or suppressed by Census; no value was substituted.")
        return None
    if integer:
        if not number.is_integer():
            raise RegionLookupError(f"Census returned a non-integer value for {label}.")
        return int(number)
    return number


def fetch_zcta_context(zcta: str, year: int = 2024) -> dict:
    """Fetch ACS five-year estimates and margins of error for one U.S. ZCTA.

    ``zcta`` must be five ASCII digits; leading zeros are preserved. ``year`` is
    a dataset vintage from 2011 through 2024, not a claim of a current-year
    point estimate. Income is expressed in that vintage's inflation-adjusted
    dollars. An optional ``CENSUS_API_KEY`` environment variable is sent only
    in the request, never in the returned source URL or exception text.

    This is an explicitly requested, read-only network lookup with an
    eight-second timeout. Offline use of the optimizer is unaffected. Missing
    or suppressed estimates return ``None`` with notes; failures raise
    ``RegionLookupError`` and never produce synthetic demographic values.
    """
    if not isinstance(zcta, str) or re.fullmatch(r"[0-9]{5}", zcta) is None:
        raise RegionLookupError("Enter a five-digit U.S. ZIP/ZCTA as text, preserving any leading zero.")
    if isinstance(year, bool) or not isinstance(year, int) or not 2011 <= year <= 2024:
        raise RegionLookupError("Choose an ACS five-year dataset vintage from 2011 through 2024.")

    endpoint = f"https://api.census.gov/data/{year}/acs/acs5"
    params = {"get": ",".join(_VARIABLES), "for": f"{_GEOGRAPHY}:{zcta}"}
    source_url = endpoint + "?" + urlencode(params)
    request_params = dict(params)
    api_key = os.environ.get("CENSUS_API_KEY", "").strip()
    if api_key:
        request_params["key"] = api_key
    request = Request(
        endpoint + "?" + urlencode(request_params),
        headers={"Accept": "application/json", "User-Agent": "GymIQ-regional-context/1.0"},
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            payload = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        if exc.code in {401, 403, 429}:
            raise RegionLookupError(
                "Census regional data is unavailable because the API denied or limited this request. "
                "Try again later or configure a valid CENSUS_API_KEY. The optimizer still works without this context."
            ) from None
        if exc.code in {400, 404}:
            raise RegionLookupError(
                "Census has no available result for this ZIP/ZCTA and dataset vintage. "
                "Check the geography code; postal ZIP codes do not always have matching ZCTAs."
            ) from None
        raise RegionLookupError("Census regional data is temporarily unavailable. Try again later.") from None
    except (URLError, TimeoutError, OSError):
        # Never forward exceptions containing the request URL and optional key.
        raise RegionLookupError(
            "Census regional data could not be reached. Check connectivity or try again later; "
            "the optimizer still works without this context."
        ) from None

    if not payload or not payload.strip():
        raise RegionLookupError("Census returned no data for this ZIP/ZCTA and dataset vintage.")
    if len(payload) > _MAX_RESPONSE_BYTES:
        raise RegionLookupError("Census returned an unexpectedly large regional response.")
    try:
        data = json.loads(payload)
    except (ValueError, UnicodeDecodeError):
        raise RegionLookupError("Census returned an unreadable regional response. Try again later.") from None
    if not isinstance(data, list) or len(data) < 2:
        raise RegionLookupError("Census returned no usable data for this ZIP/ZCTA and dataset vintage.")
    if len(data) != 2 or not all(isinstance(row, list) for row in data):
        raise RegionLookupError("Census returned an unexpected regional response format.")
    header, values = data
    if (
        not all(isinstance(field, str) for field in header)
        or len(set(header)) != len(header)
        or len(header) != len(values)
        or not set((*_VARIABLES, _GEOGRAPHY)).issubset(header)
    ):
        raise RegionLookupError("Census returned an incomplete regional response.")
    record = dict(zip(header, values))
    if record[_GEOGRAPHY] != zcta:
        raise RegionLookupError("Census returned a different geography than the requested ZIP/ZCTA.")
    if not isinstance(record["NAME"], str) or not record["NAME"].strip():
        raise RegionLookupError("Census returned an invalid geography name.")

    notes = [
        f"ACS {year - 4}–{year} five-year estimates; these are survey estimates, not a current population census.",
        f"Median household income is reported in {year} inflation-adjusted dollars.",
        "ZCTAs approximate postal ZIP geography and do not define a gym's actual catchment area.",
        "Population, age, and income are market context only; they do not set equipment preferences or optimizer demand.",
    ]
    output = {"zcta": zcta, "year": year, "name": record["NAME"].strip()}
    fields = (
        ("population", "B01003_001E", "Population", True),
        ("population_moe", "B01003_001M", "Population margin of error", True),
        ("median_age", "B01002_001E", "Median age", False),
        ("median_age_moe", "B01002_001M", "Median age margin of error", False),
        ("median_household_income", "B19013_001E", "Median household income", True),
        ("income_moe", "B19013_001M", "Income margin of error", True),
    )
    for key, variable, label, integer in fields:
        output[key] = _number(record[variable], label, notes, integer=integer)
    output["source_url"] = source_url
    output["notes"] = notes
    return output
