"""Read and validate the small, explicit input tables used by GymIQ.

Validation returns copies; callers' DataFrames are never changed in place.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import IO

import numpy as np
import pandas as pd


class InputError(ValueError):
    """An input cannot be interpreted safely by the planning model."""


CATALOG_COLUMNS = (
    "equipment_id",
    "name",
    "category",
    "unit_cost_usd",
    "space_sqft",
    "stations_per_unit",
    "min_units",
    "max_units",
)
DEMAND_COLUMNS = ("equipment_id", "minutes_per_visit", "priority")


def _table(frame: pd.DataFrame, required: tuple[str, ...], label: str) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise InputError(f"{label} must be a pandas DataFrame.")
    if frame.columns.duplicated().any():
        raise InputError(f"{label} has duplicate column names.")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise InputError(f"{label} is missing columns: {', '.join(missing)}.")
    if frame.empty:
        raise InputError(f"{label} must contain at least one equipment row.")
    return frame.copy().reset_index(drop=True)


def _strings(frame: pd.DataFrame, columns: tuple[str, ...], label: str) -> None:
    for column in columns:
        values = frame[column]
        if not values.map(lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise InputError(f"{label}.{column} must contain nonempty text values.")
        frame[column] = values.str.strip()


def _numeric(
    frame: pd.DataFrame,
    column: str,
    label: str,
    *,
    strictly_positive: bool = False,
    integer: bool = False,
) -> None:
    original = frame[column]
    if original.map(lambda value: isinstance(value, (bool, np.bool_))).any():
        raise InputError(f"{label}.{column} must contain numbers, not booleans.")
    try:
        numeric = pd.to_numeric(original, errors="raise")
        if np.iscomplexobj(numeric):
            raise ValueError("complex values are not supported")
        values = numeric.to_numpy(dtype=float)
    except (TypeError, ValueError, OverflowError) as error:
        raise InputError(f"{label}.{column} must contain numeric values.") from error
    if not np.isfinite(values).all():
        raise InputError(f"{label}.{column} must contain finite values; blanks, NaN, and infinity are invalid.")
    if strictly_positive and (values <= 0).any():
        raise InputError(f"{label}.{column} must be greater than zero.")
    if not strictly_positive and (values < 0).any():
        raise InputError(f"{label}.{column} must be nonnegative.")
    if integer:
        if (values != np.floor(values)).any() or (values > np.iinfo(np.int64).max // 2).any():
            raise InputError(f"{label}.{column} must contain nonnegative whole numbers within range.")
        frame[column] = values.astype(np.int64)
    else:
        frame[column] = values


def validate_catalog(catalog: pd.DataFrame) -> pd.DataFrame:
    """Return a normalized equipment catalog or raise :class:`InputError`.

    Costs may be zero, but each unit needs positive space and at least one
    usable station. Counts are integers, and minimums cannot exceed maximums.
    Extra columns (such as provenance notes) are preserved.
    """
    clean = _table(catalog, CATALOG_COLUMNS, "Catalog")
    _strings(clean, ("equipment_id", "name", "category"), "Catalog")
    if clean["equipment_id"].duplicated().any():
        duplicate = clean.loc[clean["equipment_id"].duplicated(), "equipment_id"].iloc[0]
        raise InputError(f"Catalog contains duplicate equipment_id '{duplicate}'.")
    _numeric(clean, "unit_cost_usd", "Catalog")
    _numeric(clean, "space_sqft", "Catalog", strictly_positive=True)
    _numeric(clean, "stations_per_unit", "Catalog", strictly_positive=True, integer=True)
    for column in ("min_units", "max_units"):
        _numeric(clean, column, "Catalog", integer=True)
    invalid = clean["min_units"] > clean["max_units"]
    if invalid.any():
        equipment_id = clean.loc[invalid, "equipment_id"].iloc[0]
        raise InputError(f"Catalog minimum exceeds maximum for '{equipment_id}'.")
    return clean


def validate_demand(demand: pd.DataFrame, catalog: pd.DataFrame | None = None) -> pd.DataFrame:
    """Validate per-visit minutes and positive policy priorities.

    With a catalog, require exactly one demand row per catalog ID and return
    rows in catalog order. Zero demand must be recorded explicitly as zero.
    """
    clean = _table(demand, DEMAND_COLUMNS, "Demand")
    _strings(clean, ("equipment_id",), "Demand")
    if clean["equipment_id"].duplicated().any():
        duplicate = clean.loc[clean["equipment_id"].duplicated(), "equipment_id"].iloc[0]
        raise InputError(f"Demand contains duplicate equipment_id '{duplicate}'.")
    _numeric(clean, "minutes_per_visit", "Demand")
    _numeric(clean, "priority", "Demand", strictly_positive=True)
    if catalog is not None:
        clean_catalog = validate_catalog(catalog)
        expected = set(clean_catalog["equipment_id"])
        found = set(clean["equipment_id"])
        missing = sorted(expected - found)
        unknown = sorted(found - expected)
        errors = []
        if missing:
            errors.append(f"missing equipment IDs: {', '.join(missing)}")
        if unknown:
            errors.append(f"unknown equipment IDs: {', '.join(unknown)}")
        if errors:
            raise InputError("Demand must match the catalog; " + "; ".join(errors) + ".")
        clean = clean.set_index("equipment_id").loc[clean_catalog["equipment_id"]].reset_index()
    return clean


def _read_csv(path: str | Path | IO[str] | IO[bytes], label: str) -> pd.DataFrame:
    try:
        if isinstance(path, (str, Path)):
            content = Path(path).read_text(encoding="utf-8-sig")
        else:
            content = path.read()
            if isinstance(content, bytes):
                content = content.decode("utf-8-sig")
            else:
                content = content.removeprefix("\ufeff")
        # Check raw headers before pandas can silently turn duplicates into
        # names such as "priority.1", which could conceal ambiguous inputs.
        header = next((row for row in csv.reader(io.StringIO(content)) if any(cell.strip() for cell in row)), [])
        if len(header) != len(set(header)):
            raise InputError(f"{label.capitalize()} CSV has duplicate column names.")
        return pd.read_csv(io.StringIO(content), dtype={"equipment_id": str, "region": str})
    except (OSError, ValueError, UnicodeError, csv.Error, pd.errors.ParserError) as error:
        if isinstance(error, InputError):
            raise
        raise InputError(f"Could not read {label} CSV: {error}") from error


def load_catalog(path: str | Path | IO[str] | IO[bytes]) -> pd.DataFrame:
    """Read an equipment CSV from a path or uploaded file-like object."""
    return validate_catalog(_read_csv(path, "catalog"))


def load_demand(
    path: str | Path | IO[str] | IO[bytes], region: str | None = None
) -> pd.DataFrame:
    """Read a demand CSV, selecting an explicit region when several are present.

    A CSV without a region column is a single-site demand profile. A provided
    region must exist in a regional file; geography never silently falls back
    to a different site's demand.
    """
    frame = _read_csv(path, "demand")
    if "region" not in frame.columns:
        if region is not None:
            raise InputError("A region was selected, but the demand CSV has no 'region' column.")
        return validate_demand(frame)
    if frame.empty:
        raise InputError("Demand CSV contains no rows.")
    _strings(frame, ("region",), "Demand")
    regions = frame["region"].unique().tolist()
    if region is None:
        if len(regions) != 1:
            raise InputError("Demand CSV has several regions. Select one explicitly: " + ", ".join(regions) + ".")
        region = regions[0]
    if not isinstance(region, str) or region.strip() not in regions:
        raise InputError(f"Region '{region}' was not found in the demand CSV.")
    return validate_demand(frame.loc[frame["region"] == region.strip()].reset_index(drop=True))
