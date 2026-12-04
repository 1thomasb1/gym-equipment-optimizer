"""Schema, geographic selection, and alignment checks for external CSVs."""

from __future__ import annotations

import io
import unittest

import pandas as pd

from gymiq import InputError, load_catalog, load_demand, validate_catalog, validate_demand


CATALOG_CSV = """equipment_id,name,category,unit_cost_usd,space_sqft,stations_per_unit,min_units,max_units
rack,Squat rack,Strength,1000,90,1,0,6
bike,Exercise bike,Cardio,500,35,1,0,8
"""
DEMAND_CSV = """equipment_id,minutes_per_visit,priority
rack,5,1
bike,3,1.2
"""


class DataTests(unittest.TestCase):
    def test_valid_csv_round_trip_and_extra_provenance_columns(self) -> None:
        catalog = load_catalog(io.StringIO(CATALOG_CSV))
        catalog["source"] = "Illustrative"
        cleaned = validate_catalog(catalog)
        self.assertEqual(cleaned.source.tolist(), ["Illustrative", "Illustrative"])
        demand = load_demand(io.StringIO(DEMAND_CSV))
        aligned = validate_demand(demand.iloc[::-1], catalog)
        self.assertEqual(aligned.equipment_id.tolist(), ["rack", "bike"])
        self.assertEqual(aligned.minutes_per_visit.tolist(), [5, 3])

    def test_catalog_bad_values_are_rejected(self) -> None:
        for column, value in [
            ("unit_cost_usd", -1), ("space_sqft", 0), ("stations_per_unit", 1.5),
            ("stations_per_unit", 0), ("min_units", -1), ("max_units", 1.5),
            ("unit_cost_usd", float("nan")), ("space_sqft", float("inf")),
            ("unit_cost_usd", "not a number"), ("equipment_id", " "), ("name", None),
        ]:
            with self.subTest(column=column, value=value):
                catalog = load_catalog(io.StringIO(CATALOG_CSV)).astype(object)
                catalog.loc[0, column] = value
                with self.assertRaises(InputError):
                    validate_catalog(catalog)

    def test_duplicate_ids_and_impossible_bounds_are_rejected(self) -> None:
        catalog = load_catalog(io.StringIO(CATALOG_CSV))
        with self.assertRaisesRegex(InputError, "duplicate equipment_id"):
            validate_catalog(pd.concat([catalog, catalog.iloc[[0]]]))
        catalog.loc[0, "min_units"] = 7
        with self.assertRaisesRegex(InputError, "minimum exceeds maximum"):
            validate_catalog(catalog)

    def test_demand_must_cover_exact_catalog_ids(self) -> None:
        catalog = load_catalog(io.StringIO(CATALOG_CSV))
        demand = load_demand(io.StringIO(DEMAND_CSV))
        with self.assertRaisesRegex(InputError, "missing equipment IDs: bike"):
            validate_demand(demand.iloc[[0]], catalog)
        demand.loc[1, "equipment_id"] = "unknown"
        with self.assertRaisesRegex(InputError, "missing equipment IDs: bike; unknown equipment IDs: unknown"):
            validate_demand(demand, catalog)

    def test_demand_requires_positive_priority_and_nonnegative_minutes(self) -> None:
        for column, value in [("minutes_per_visit", -1), ("minutes_per_visit", float("inf")), ("priority", 0), ("priority", -1), ("priority", True)]:
            demand = load_demand(io.StringIO(DEMAND_CSV)).astype(object)
            demand.loc[0, column] = value
            with self.subTest(column=column, value=value), self.assertRaises(InputError):
                validate_demand(demand)

    def test_regional_file_requires_unambiguous_selection(self) -> None:
        csv = "region,equipment_id,minutes_per_visit,priority\nA,rack,5,1\nB,rack,2,1\n"
        with self.assertRaisesRegex(InputError, "Select one explicitly"):
            load_demand(io.StringIO(csv))
        selected = load_demand(io.StringIO(csv), region="B")
        self.assertEqual(selected.minutes_per_visit.tolist(), [2])
        with self.assertRaisesRegex(InputError, "was not found"):
            load_demand(io.StringIO(csv), region="C")

    def test_single_region_file_selects_automatically(self) -> None:
        csv = "region,equipment_id,minutes_per_visit,priority\nLocal gym,rack,5,1\n"
        self.assertEqual(load_demand(io.StringIO(csv)).region.tolist(), ["Local gym"])
        with self.assertRaisesRegex(InputError, "no 'region' column"):
            load_demand(io.StringIO(DEMAND_CSV), region="Local gym")

    def test_leading_zero_region_and_equipment_ids_survive_csv_loading(self) -> None:
        csv = "region,equipment_id,minutes_per_visit,priority\n02108,001,5,1\n2108,002,2,1\n"
        selected = load_demand(io.StringIO(csv), region="02108")
        self.assertEqual(selected.region.tolist(), ["02108"])
        self.assertEqual(selected.equipment_id.tolist(), ["001"])
        single = load_demand(io.BytesIO(b"equipment_id,minutes_per_visit,priority\n001,5,1\n"))
        self.assertEqual(single.equipment_id.tolist(), ["001"])
        catalog = load_catalog(io.StringIO(CATALOG_CSV.replace("rack,", "001,")))
        self.assertEqual(catalog.equipment_id.tolist(), ["001", "bike"])

    def test_duplicate_csv_headers_are_rejected_before_pandas_renames_them(self) -> None:
        csv = "equipment_id,minutes_per_visit,priority,priority\nrack,5,1,9\n"
        with self.assertRaisesRegex(InputError, "duplicate column names"):
            load_demand(io.StringIO(csv))

    def test_quoted_header_with_comma_and_utf8_bom_still_loads(self) -> None:
        csv = '\ufeffequipment_id,minutes_per_visit,priority,"source, note"\n001,5,1,"Illustrative, editable"\n'
        loaded = load_demand(io.BytesIO(csv.encode("utf-8")))
        self.assertEqual(loaded.equipment_id.tolist(), ["001"])
        self.assertEqual(loaded["source, note"].tolist(), ["Illustrative, editable"])

    def test_empty_nonframe_and_missing_column_inputs_are_clear(self) -> None:
        for bad in [[], pd.DataFrame(), pd.DataFrame({"equipment_id": ["rack"]})]:
            with self.subTest(bad=type(bad)), self.assertRaises(InputError):
                validate_catalog(bad)
        with self.assertRaises(InputError):
            load_demand(io.StringIO(""))


if __name__ == "__main__":
    unittest.main()
