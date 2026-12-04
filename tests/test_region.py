"""Census adapter tests use mocked responses and never call the network."""

import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from gymiq import region


HEADER = [
    "NAME", "B01003_001E", "B01003_001M", "B01002_001E", "B01002_001M",
    "B19013_001E", "B19013_001M", "zip code tabulation area",
]
ROW = ["ZCTA5 02108", "10000", "500", "35.4", "1.2", "80000", "4000", "02108"]


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.payload[:limit]


def response_patch(data):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    return patch.object(region, "urlopen", return_value=Response(body))


class RegionTests(unittest.TestCase):
    def test_success_preserves_leading_zero_and_never_exposes_key(self):
        secret = "private-test-key"
        with patch.dict("os.environ", {"CENSUS_API_KEY": secret}), response_patch([HEADER, ROW]) as mocked:
            result = region.fetch_zcta_context("02108")
        self.assertEqual(result["zcta"], "02108")
        self.assertEqual(result["year"], 2024)
        self.assertEqual(result["population"], 10000)
        self.assertEqual(result["population_moe"], 500)
        self.assertEqual(result["median_age"], 35.4)
        self.assertEqual(result["median_age_moe"], 1.2)
        self.assertEqual(result["median_household_income"], 80000)
        self.assertEqual(result["income_moe"], 4000)
        self.assertEqual(mocked.call_args.kwargs["timeout"], 8)
        sent = parse_qs(urlsplit(mocked.call_args.args[0].full_url).query)
        source = parse_qs(urlsplit(result["source_url"]).query)
        self.assertEqual(sent["key"], [secret])
        self.assertEqual(source["for"], ["zip code tabulation area:02108"])
        self.assertNotIn("key", source)
        self.assertNotIn(secret, json.dumps(result))
        self.assertTrue(any("market context only" in note for note in result["notes"]))
        self.assertTrue(any("2020–2024" in note for note in result["notes"]))

    def test_header_reordering_does_not_change_meanings(self):
        with response_patch([list(reversed(HEADER)), list(reversed(ROW))]):
            result = region.fetch_zcta_context("02108")
        self.assertEqual(result["population"], 10000)
        self.assertEqual(result["median_age"], 35.4)

    def test_missing_and_suppressed_values_are_never_fabricated(self):
        row = ROW.copy()
        row[1] = "0"
        row[2] = None
        row[3] = "-666666666"
        row[4] = ""
        row[5] = "-222222222"
        row[6] = "-555555555"
        with response_patch([HEADER, row]):
            result = region.fetch_zcta_context("02108")
        self.assertEqual(result["population"], 0)
        for key in ["population_moe", "median_age", "median_age_moe", "median_household_income", "income_moe"]:
            self.assertIsNone(result[key])
        self.assertEqual(len(result["notes"]), 9)

    def test_invalid_geography_never_calls_network(self):
        with patch.object(region, "urlopen") as mocked:
            for zcta in [None, 2108, "2108", "021080", " 02108", "02108 ", "０２１０８", "02a08", "../../x"]:
                with self.subTest(zcta=zcta), self.assertRaisesRegex(region.RegionLookupError, "five-digit"):
                    region.fetch_zcta_context(zcta)
            mocked.assert_not_called()

    def test_invalid_vintage_is_rejected(self):
        with patch.object(region, "urlopen") as mocked:
            for year in [2025, 2010, True, 2024.0, "2024", None]:
                with self.subTest(year=year), self.assertRaisesRegex(region.RegionLookupError, "vintage"):
                    region.fetch_zcta_context("02108", year)
            mocked.assert_not_called()

    def test_no_data_and_malformed_response_are_visible_failures(self):
        for payload in [b"", b" ", b"<html>request denied</html>", [], [HEADER], {}, [HEADER, ROW, ROW]]:
            with self.subTest(payload=payload), response_patch(payload), self.assertRaises(region.RegionLookupError):
                region.fetch_zcta_context("02108")

    def test_invalid_population_values_are_rejected(self):
        for value in ["nan", "inf", "abc", True, {}, "100.5"]:
            row = ROW.copy()
            row[1] = value
            with self.subTest(value=value), response_patch([HEADER, row]), self.assertRaises(region.RegionLookupError):
                region.fetch_zcta_context("02108")

    def test_mismatched_geography_is_rejected(self):
        row = ROW.copy()
        row[-1] = "90210"
        with response_patch([HEADER, row]), self.assertRaisesRegex(region.RegionLookupError, "different geography"):
            region.fetch_zcta_context("02108")

    def test_incomplete_and_duplicate_headers_are_rejected(self):
        with response_patch([HEADER[:-1], ROW[:-1]]), self.assertRaisesRegex(region.RegionLookupError, "incomplete"):
            region.fetch_zcta_context("02108")
        with response_patch([HEADER + ["NAME"], ROW + ["duplicate"]]), self.assertRaisesRegex(region.RegionLookupError, "incomplete"):
            region.fetch_zcta_context("02108")

    def test_http_failures_do_not_leak_api_key(self):
        secret = "private-test-key"
        for code in [403, 429, 404, 500]:
            def fail(request, timeout):
                raise HTTPError(request.full_url, code, secret, None, None)
            with self.subTest(code=code), patch.dict("os.environ", {"CENSUS_API_KEY": secret}), patch.object(region, "urlopen", side_effect=fail):
                with self.assertRaises(region.RegionLookupError) as caught:
                    region.fetch_zcta_context("02108")
            self.assertNotIn(secret, str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)

    def test_network_failures_have_clear_secret_free_errors(self):
        for error in [URLError("https://api.census.gov/?key=secret"), TimeoutError("secret")]:
            with self.subTest(error=type(error)), patch.object(region, "urlopen", side_effect=error):
                with self.assertRaisesRegex(region.RegionLookupError, "could not be reached") as caught:
                    region.fetch_zcta_context("02108")
            self.assertNotIn("secret", str(caught.exception))

    def test_oversized_response_is_rejected(self):
        with response_patch(b"x" * 64_001), self.assertRaisesRegex(region.RegionLookupError, "unexpectedly large"):
            region.fetch_zcta_context("02108")


if __name__ == "__main__":
    unittest.main()
