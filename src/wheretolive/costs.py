"""Cost of living index for each metro (U.S. average = 100).

Two versions:

``bea``      BEA Regional Price Parities for the latest year, all items. Official, covers
             goods, rents, utilities and other services.

``current``  The BEA index with its housing part moved forward to the latest
             Zillow month. Each metro's BEA rent parity is scaled by how much
             its Zillow Observed Rent Index grew since that year's average,
             relative to U.S. rent growth over the same window, and the change
             enters the all items index with the housing weight below.

The housing weight (0.18) is the share that best reproduces BEA's all items
index from its four components across the 387 metros (least squares,
weights summing to one). Relative rent growth is clipped to plus or minus 10%
so a thin Zillow sample in a small metro cannot swing the index on its own.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import dataset as data

HOUSING_WEIGHT = 0.18
RELATIVE_GROWTH_CLIP = (0.90, 1.10)
METHODS = ("current", "bea")


def rpp_year() -> int:
    """The year of the BEA price parities in the data."""
    return int(data.manifest()["rpp"]["year"])


def relative_rent_growth(m: pd.DataFrame | None = None) -> pd.Series:
    """Metro rent growth since the BEA year's average divided by U.S. rent growth (1.0 = same as U.S.)."""
    m = data.metros() if m is None else m
    year = rpp_year()
    z = data.manifest()["zillow"]["rent"]
    us_growth = z["us_latest"] / z[f"us_{year}_avg"]
    rel = (m["rent"] / m[f"rent_{year}"]) / us_growth
    return rel.clip(*RELATIVE_GROWTH_CLIP)


def price_index(method: str = "current", m: pd.DataFrame | None = None) -> pd.Series:
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    m = data.metros() if m is None else m
    base = m["rpp_all"].astype(float)
    if method == "bea":
        return base
    rel = relative_rent_growth(m)
    housing_now = m["rpp_housing"] * rel
    adjusted = base + HOUSING_WEIGHT * (housing_now - m["rpp_housing"])
    return adjusted.where(rel.notna(), base).astype(float)


def implied_weights(m: pd.DataFrame | None = None) -> pd.Series:
    """Re-estimate the component weights behind BEA's all items index (used in tests and docs)."""
    m = data.metros() if m is None else m
    x = m[["rpp_goods", "rpp_housing", "rpp_utilities", "rpp_other"]].to_numpy(float)
    y = m["rpp_all"].to_numpy(float)
    xc = x[:, :3] - x[:, 3:4]
    yc = y - x[:, 3]
    b, *_ = np.linalg.lstsq(xc, yc, rcond=None)
    w = np.append(b, 1.0 - b.sum())
    return pd.Series(w, index=["goods", "housing", "utilities", "other"])
