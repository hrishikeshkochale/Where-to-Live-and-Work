"""Equivalent salary between metros, and metro rankings for an occupation.

"Same life" means the same after-tax income measured in local prices: take
home pay in metro A, divided by A's price index, must equal take home pay in
metro B divided by B's price index. The gross salary in B that delivers that
take home pay is found by inverting B's tax schedule.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import costs
from . import dataset as data
from .taxes import TaxBreakdown, gross_for_take_home, local_rule, taxes

PERCENTILES = (10, 25, 50, 75, 90)
DEFAULT_SCORE_WEIGHTS = {"pay": 0.5, "jobs": 0.25, "rent": 0.25}


def residence_state(cbsa: str, state: str | None = None) -> str:
    """The state you live in within a metro: the principal city's state unless you pick another."""
    m = data.metros().loc[cbsa]
    if state is None:
        return m["state"]
    state = state.upper()
    if state not in m["state_list"]:
        raise ValueError(f"{m['name']} does not include {state}; choose from {m['state_list']}")
    return state


def _taxes_in(wages: float, cbsa: str, state: str, status: str, include_local: bool) -> TaxBreakdown:
    principal = data.metros().at[cbsa, "state"]
    return taxes(wages, state, status, cbsa=cbsa, include_local=include_local, local_state=principal)


@dataclass(frozen=True)
class Side:
    cbsa: str
    name: str
    state: str
    price_index: float
    salary: float
    tax: TaxBreakdown
    local_place: str | None

    @property
    def real_take_home(self) -> float:
        return self.tax.take_home / (self.price_index / 100.0)


@dataclass(frozen=True)
class Comparison:
    origin: Side
    destination: Side

    @property
    def salary_change(self) -> float:
        return self.destination.salary / self.origin.salary - 1.0


def _side(cbsa: str, state: str, salary: float, status: str, include_local: bool, idx: pd.Series) -> Side:
    m = data.metros().loc[cbsa]
    t = _taxes_in(salary, cbsa, state, status, include_local)
    rule = local_rule(cbsa)
    place = rule["place"] if (rule and include_local and state == m["state"]) else None
    return Side(cbsa, m["name"], state, float(idx[cbsa]), salary, t, place)


def equivalent_salary(salary: float, origin: str, destination: str, status: str = "single",
                      origin_state: str | None = None, destination_state: str | None = None,
                      include_local: bool = True, method: str = "current") -> Comparison:
    """Gross salary in ``destination`` that buys the same life as ``salary`` in ``origin``."""
    if salary <= 0:
        raise ValueError("salary must be positive")
    idx = costs.price_index(method)
    sa = residence_state(origin, origin_state)
    sb = residence_state(destination, destination_state)
    a = _side(origin, sa, salary, status, include_local, idx)
    target = a.tax.take_home * idx[destination] / idx[origin]
    principal_b = data.metros().at[destination, "state"]
    gross_b = gross_for_take_home(target, sb, status, cbsa=destination, include_local=include_local,
                                  local_state=principal_b)
    b = _side(destination, sb, gross_b, status, include_local, idx)
    return Comparison(a, b)


def ordinal(n: float) -> str:
    """12 -> '12th', 63 -> '63rd'."""
    k = int(round(n))
    suffix = "th" if 10 <= k % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suffix}"


def pay_percentile(salary: float, row: pd.Series) -> float | None:
    """Approximate percentile of ``salary`` within a metro's pay distribution for an occupation.

    Interpolates linearly between the published 10th, 25th, 50th, 75th and 90th
    percentiles. Returns 5 below the 10th and 95 above the 90th, since BLS does
    not publish the tails.
    """
    pts = [row.get(f"p{p}") for p in PERCENTILES]
    if any(v is None or pd.isna(v) for v in pts):
        return None
    xs = np.array(pts, dtype=float)
    if salary < xs[0]:
        return 5.0
    if salary > xs[-1]:
        return 95.0
    return float(np.interp(salary, xs, PERCENTILES))


def metro_table(soc: str, status: str = "single", include_local: bool = True,
                method: str = "current", min_jobs: int = 0) -> pd.DataFrame:
    """One row per metro with pay, jobs, taxes, prices and housing for an occupation."""
    m = data.metros()
    w = data.wages_for(soc)
    idx = costs.price_index(method)
    df = m[["cbsa", "name", "state", "states", "lat", "lon", "rent", "home_value"]].join(
        w[["jobs", "jobs_per_1000", "lq", "p10", "p25", "p50", "p75", "p90", "mean", "topcoded"]], how="inner")
    df = df[df["jobs"].fillna(0) >= min_jobs].copy()
    df["price_index"] = idx.reindex(df.index)
    med = df["p50"].astype(float)
    tax = [_taxes_in(float(s), c, st, status, include_local)
           for s, c, st in zip(med, df["cbsa"], df["state"], strict=True)]
    df["take_home"] = [t.take_home for t in tax]
    df["effective_tax_rate"] = [t.effective_rate for t in tax]
    df["real_take_home"] = df["take_home"] / (df["price_index"] / 100.0)
    df["rent_to_income"] = df["rent"] * 12 / med
    df["price_to_income"] = df["home_value"] / med
    return df.reset_index(drop=True)


def add_score(df: pd.DataFrame, weights: dict[str, float] | None = None) -> pd.DataFrame:
    """Blend percentile ranks of real pay, job count and rent burden into a 0 to 100 score."""
    weights = DEFAULT_SCORE_WEIGHTS if weights is None else weights
    parts = {
        "pay": df["real_take_home"].rank(pct=True),
        "jobs": np.log1p(df["jobs"].astype(float)).rank(pct=True),
        "rent": (-df["rent_to_income"]).rank(pct=True),
    }
    total = sum(weights.values()) or 1.0
    score = sum(parts[k].fillna(parts[k].mean()) * v for k, v in weights.items()) / total
    out = df.copy()
    out["score"] = (score * 100).round(1)
    return out


def rank_metros(soc: str, by: str = "real_take_home", status: str = "single", include_local: bool = True,
                method: str = "current", min_jobs: int = 200, weights: dict[str, float] | None = None,
                states: list[str] | None = None) -> pd.DataFrame:
    df = add_score(metro_table(soc, status, include_local, method, min_jobs), weights)
    if states:
        wanted = {s.upper() for s in states}
        df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
    ascending = by in {"rent_to_income", "price_to_income", "price_index"}
    df = df.sort_values(by, ascending=ascending, na_position="last").reset_index(drop=True)
    df.index = df.index + 1
    return df


def personal_table(salary: float, origin: str, soc: str, status: str = "single", origin_state: str | None = None,
                   include_local: bool = True, method: str = "current", min_jobs: int = 200) -> pd.DataFrame:
    """For every metro: the salary that matches your current life, and how local pay compares to it."""
    idx = costs.price_index(method)
    sa = residence_state(origin, origin_state)
    a = _side(origin, sa, salary, status, include_local, idx)
    df = metro_table(soc, status, include_local, method, min_jobs)
    needed = []
    for cbsa, st, pi in zip(df["cbsa"], df["state"], df["price_index"], strict=True):
        target = a.tax.take_home * pi / idx[origin]
        needed.append(gross_for_take_home(target, st, status, cbsa=cbsa, include_local=include_local,
                                          local_state=st))
    df["needed_salary"] = needed
    df["median_vs_needed"] = df["p50"].astype(float) / df["needed_salary"] - 1.0
    df["needed_percentile"] = [pay_percentile(r["needed_salary"], r) for _, r in df.iterrows()]
    df = df.sort_values("median_vs_needed", ascending=False).reset_index(drop=True)
    df.index = df.index + 1
    return df
