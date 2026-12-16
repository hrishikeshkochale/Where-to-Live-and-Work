"""Job hunt: where an occupation's jobs are, and what pay to target at your level.

BLS does not publish pay by experience, so levels stand in for it as ranges of
the local pay distribution: entry level is the 10th to 25th percentile, early
career the 25th to 50th, experienced the 50th to 75th and senior the 75th to
90th. "Match my current pay" carries your own percentile to each metro instead.

Openings are an estimate: BLS projects openings a year for each occupation only
nationally, so each metro gets the national figure in proportion to its share of
the occupation's jobs.
"""

from __future__ import annotations

from urllib.parse import quote_plus

import numpy as np
import pandas as pd

from . import compare, costs
from . import dataset as data
from .compare import PERCENTILES

LEVELS = {
    "entry": ("Entry level", 10, 25),
    "early": ("Early career", 25, 50),
    "experienced": ("Experienced", 50, 75),
    "senior": ("Senior", 75, 90),
    "match": ("Match my current pay", None, None),
}
SORTS = {
    "jobs": "Most jobs",
    "lq": "Highest concentration",
    "jobs_per_1000": "Most jobs per 1,000 workers",
    "openings": "Most openings a year",
    "real_target": "Highest target pay in U.S. prices",
}
MATCH_BAND = 10  # percentile points either side of your own rank


def salary_at(row: pd.Series, percentile: float) -> float:
    """Pay at a percentile of a metro's distribution, interpolating the published points."""
    pts = [float(row[f"p{p}"]) for p in PERCENTILES]
    return float(np.interp(percentile, PERCENTILES, pts))


def search_links(title: str, place: str) -> dict[str, str]:
    """Job board searches for an occupation in a place."""
    q, loc = quote_plus(title), quote_plus(place)
    return {"Indeed": f"https://www.indeed.com/jobs?q={q}&l={loc}",
            "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc}"}


def market(soc: str, level: str = "experienced", min_jobs: int = 100, states: list[str] | None = None,
           origin: str | None = None, salary: float | None = None, status: str = "single",
           origin_state: str | None = None, include_local: bool = True, method: str = "current",
           sort: str = "jobs") -> pd.DataFrame:
    """One row per metro: jobs, concentration, estimated openings, target pay at your level and, when you give
    where you live and your salary, the salary that keeps your current life there."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {list(LEVELS)}")
    if sort not in SORTS:
        raise ValueError(f"sort must be one of {list(SORTS)}")
    if level == "match" and (origin is None or salary is None):
        raise ValueError("matching your current pay needs where you live and your salary")

    m = data.metros()
    w = data.wages_for(soc)
    df = w.join(m[["name", "state", "states", "lat", "lon", "total_jobs"]], how="inner")
    df = df[df["p50"].notna() & (df["jobs"].fillna(0) >= min_jobs)].copy()
    if states:
        wanted = {s.upper() for s in states}
        df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
    df.index.name = "cbsa"
    df = df.reset_index()

    occ = data.occupations().loc[soc]
    proj = data.projections()
    us_jobs = float(occ["us_jobs"]) if pd.notna(occ["us_jobs"]) else np.nan
    df["share_of_us_jobs"] = df["jobs"].astype(float) / us_jobs
    openings_us = float(proj.at[soc, "openings_per_year"]) if soc in proj.index else np.nan
    df["openings"] = df["share_of_us_jobs"] * openings_us
    df["jobs_per_1000"] = df["jobs"].astype(float) / df["total_jobs"].astype(float) * 1000

    if level == "match":
        origin_row = w.loc[origin] if origin in w.index else None
        if origin_row is None:
            raise ValueError("BLS publishes no pay for this occupation where you live, so there is no rank to match")
        pct = compare.pay_percentile(float(salary), origin_row)
        lo_p, hi_p = max(pct - MATCH_BAND, 10), min(pct + MATCH_BAND, 90)
        mids = []
        for _, r in df.iterrows():
            match = compare.rank_matched_salary(float(salary), origin_row, r)
            mids.append(match.salary if match else np.nan)
        df["target_mid"] = mids
        df["target_low"] = [min(salary_at(r, lo_p), mid) for (_, r), mid in zip(df.iterrows(), mids, strict=True)]
        df["target_high"] = [max(salary_at(r, hi_p), mid) for (_, r), mid in zip(df.iterrows(), mids, strict=True)]
        df.attrs["percentile"] = pct
    else:
        _, lo_p, hi_p = LEVELS[level]
        df["target_low"] = df[f"p{lo_p}"].astype(float)
        df["target_high"] = df[f"p{hi_p}"].astype(float)
        df["target_mid"] = [salary_at(r, (lo_p + hi_p) / 2) for _, r in df.iterrows()]
    df.attrs["band"] = (lo_p, hi_p)

    idx = costs.price_index(method)
    real = []
    for _, r in df.iterrows():
        state = compare.residence_state(r["cbsa"])
        take_home = compare._taxes_in(float(r["target_mid"]), r["cbsa"], state, status, include_local).take_home
        real.append(take_home / (idx[r["cbsa"]] / 100))
    df["real_target"] = real

    if origin is not None and salary is not None:
        df["needed"] = [compare.equivalent_salary(float(salary), origin, c, status, origin_state, None, include_local,
                                                  method).destination.salary for c in df["cbsa"]]
        df["target_vs_needed"] = df["target_mid"] / df["needed"] - 1.0

    df = df.sort_values(sort, ascending=False, na_position="last").reset_index(drop=True)
    df.index = df.index + 1
    return df
