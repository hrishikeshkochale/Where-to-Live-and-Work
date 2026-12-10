"""Pay outlook: a projection of a metro's median pay and its recent history.

The projection grows today's median at the recent national pace of pay for a
typical occupation. Backtests on May 2021 to May 2025 data (analysis/forecast)
found that local trends, for the occupation or for the metro as a whole, made
forecasts worse, so none are used. The range around the projection is the
10th to 90th percentile of outcomes in those backtests for metro and
occupation pairs of similar size.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import dataset as data

ALL_OCCUPATIONS = "00-0000"


@dataclass(frozen=True)
class Projection:
    base_year: int
    base: float
    year: int
    median: float
    low: float
    high: float
    pace: float
    size_label: str


def size_label(jobs: float | None) -> str:
    p = data.forecast_params()
    small, large = p["size_edges"]
    labels = p["size_labels"]
    if jobs is None or pd.isna(jobs) or jobs < small:
        return labels[0]
    return labels[1] if jobs < large else labels[2]


def project_value(base: float, jobs: float | None, years: int = 3) -> Projection:
    if years not in (1, 2, 3):
        raise ValueError("projections cover 1 to 3 years")
    p = data.forecast_params()
    label = size_label(jobs)
    lo, hi = p["ranges"][str(years)][label][:2]
    median = base * (1 + p["national_growth"]) ** years
    return Projection(p["base_year"], base, p["base_year"] + years, median, median * (1 + lo), median * (1 + hi),
                      p["national_growth"], label)


def project(cbsa: str, soc: str, years: int = 3) -> Projection | None:
    """Projected median pay for an occupation in a metro, or None when BLS publishes no median there."""
    w = data.wages_for(soc)
    if cbsa not in w.index or pd.isna(w.at[cbsa, "p50"]):
        return None
    return project_value(float(w.at[cbsa, "p50"]), w.at[cbsa, "jobs"], years)


def history(cbsa: str, soc: str) -> pd.DataFrame | None:
    """Median pay by year in the metro and the U.S. for an occupation, when the history covers it."""
    h = data.pay_history()
    local = h[(h["cbsa"] == cbsa) & (h["soc"] == soc)]
    if local.empty:
        return None
    nat = data.national_history()
    us = nat[nat["soc"] == soc].set_index("year")["median"]
    out = local.set_index("year")[["median", "jobs", "boundary_changed"]].rename(columns={"median": "metro"})
    out["us"] = us.reindex(out.index).astype(float)
    return out.sort_index()


def job_outlook(soc: str) -> pd.Series | None:
    p = data.projections()
    return p.loc[soc] if soc in p.index else None
