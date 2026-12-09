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


def rank_phrase(p: float) -> str:
    """'at the 63rd percentile', or the tail wording when outside the published range."""
    if p < 10:
        return "below the 10th percentile"
    if p > 90:
        return "above the 90th percentile"
    return f"at the {ordinal(p)} percentile"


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


def _pay_points(row: pd.Series) -> np.ndarray | None:
    pts = [row.get(f"p{p}") for p in PERCENTILES]
    if any(v is None or pd.isna(v) for v in pts):
        return None
    return np.array(pts, dtype=float)


@dataclass(frozen=True)
class RankMatch:
    """Your pay rank in one metro carried to another."""

    percentile: float  # 5 means below the 10th, 95 means above the 90th
    salary: float      # pay at the same rank in the destination
    outside_published_range: bool


def rank_matched_salary(salary: float, origin_row: pd.Series, destination_row: pd.Series) -> RankMatch | None:
    """Pay at the same percentile of the destination's distribution for the occupation.

    Inside the published 10th to 90th percentiles both conversions interpolate
    linearly. Outside that range the salary is scaled by the ratio of the two
    metros' 10th (or 90th) percentiles, since BLS publishes no tail values.
    """
    o, d = _pay_points(origin_row), _pay_points(destination_row)
    if o is None or d is None:
        return None
    if salary < o[0]:
        return RankMatch(5.0, salary * d[0] / o[0], True)
    if salary > o[-1]:
        return RankMatch(95.0, salary * d[-1] / o[-1], True)
    p = float(np.interp(salary, o, PERCENTILES))
    return RankMatch(p, float(np.interp(p, PERCENTILES, d)), False)


@dataclass(frozen=True)
class RankOffer:
    match: RankMatch
    tax: TaxBreakdown
    real_take_home: float
    vs_today: float  # change in spending power versus today at the matched salary


def rank_offer(c: Comparison, soc: str, status: str = "single", include_local: bool = True,
               method: str = "current") -> RankOffer | None:
    """What a job at your current pay rank would be worth after moving."""
    w = data.wages_for(soc)
    if c.origin.cbsa not in w.index or c.destination.cbsa not in w.index:
        return None
    match = rank_matched_salary(c.origin.salary, w.loc[c.origin.cbsa], w.loc[c.destination.cbsa])
    if match is None:
        return None
    t = _taxes_in(match.salary, c.destination.cbsa, c.destination.state, status, include_local)
    real = t.take_home / (c.destination.price_index / 100.0)
    return RankOffer(match, t, real, real / c.origin.real_take_home - 1.0)


def metro_table(soc: str, status: str = "single", include_local: bool = True,
                method: str = "current", min_jobs: int = 0) -> pd.DataFrame:
    """One row per metro with pay, jobs, taxes, prices and housing for an occupation."""
    m = data.metros()
    w = data.wages_for(soc)
    idx = costs.price_index(method)
    df = m[["cbsa", "name", "state", "states", "lat", "lon", "rent", "home_value", "net_migration_rate"]].join(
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
                   include_local: bool = True, method: str = "current", min_jobs: int = 200,
                   sort: str = "rank") -> pd.DataFrame:
    """For every metro: the salary that matches your current life, and how local pay compares to it.

    ``rank_offer`` is local pay at your current pay rank, so ``rank_offer_vs_needed``
    estimates how much better or worse off a like-for-like job would leave you.
    ``sort='rank'`` orders by that; ``sort='median'`` by the local median instead.
    """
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

    w = data.wages_for(soc)
    origin_row = w.loc[origin] if origin in w.index else None
    offers = [rank_matched_salary(salary, origin_row, r) if origin_row is not None else None
              for _, r in df.iterrows()]
    df["rank_offer"] = [o.salary if o else np.nan for o in offers]
    df["rank_offer_vs_needed"] = df["rank_offer"] / df["needed_salary"] - 1.0
    df.attrs["origin_percentile"] = pay_percentile(salary, origin_row) if origin_row is not None else None

    key = "rank_offer_vs_needed" if sort == "rank" and origin_row is not None else "median_vs_needed"
    df = df.sort_values(key, ascending=False, na_position="last").reset_index(drop=True)
    df.index = df.index + 1
    return df


def remote_table(salary: float, origin: str, status: str = "single", origin_state: str | None = None,
                 include_local: bool = True, method: str = "current", min_metro_jobs: int = 0) -> pd.DataFrame:
    """Keep the same salary and live anywhere: spending power in every metro versus today.

    Taxes follow where you live (the metro's principal state and, when
    switched on, its local income tax). Employer-state rules such as New
    York's convenience of the employer test are not modeled.
    """
    if salary <= 0:
        raise ValueError("salary must be positive")
    idx = costs.price_index(method)
    sa = residence_state(origin, origin_state)
    today = _side(origin, sa, salary, status, include_local, idx)
    m = data.metros()
    m = m[m["total_jobs"].fillna(0) >= min_metro_jobs]
    rows = []
    for cbsa, name, state, states, jobs, rent, home in zip(
            m["cbsa"], m["name"], m["state"], m["states"], m["total_jobs"], m["rent"], m["home_value"], strict=True):
        t = _taxes_in(salary, cbsa, state, status, include_local)
        real = t.take_home / (idx[cbsa] / 100.0)
        rows.append({"cbsa": cbsa, "name": name, "state": state, "states": states, "total_jobs": jobs,
                     "price_index": idx[cbsa], "state_tax": t.state, "local_tax": t.local,
                     "take_home": t.take_home, "real_take_home": real,
                     "vs_today": real / today.real_take_home - 1.0,
                     "rent_share": rent * 12 / salary if pd.notna(rent) else np.nan,
                     "home_price_to_salary": home / salary if pd.notna(home) else np.nan,
                     "lat": m.at[cbsa, "lat"], "lon": m.at[cbsa, "lon"]})
    out = pd.DataFrame(rows).sort_values("vs_today", ascending=False).reset_index(drop=True)
    out.index = out.index + 1
    out.attrs["today_real_take_home"] = today.real_take_home
    return out


FRONT_END_RATIO = 0.28  # common lender guideline: housing payment up to 28% of gross income


@dataclass(frozen=True)
class HomeCost:
    price: float
    down_payment: float
    loan: float
    rate: float
    principal_and_interest: float  # monthly
    property_tax: float            # monthly
    property_tax_rate: float

    @property
    def monthly(self) -> float:
        return self.principal_and_interest + self.property_tax

    @property
    def income_needed(self) -> float:
        """Gross income at which this payment is 28% of income."""
        return self.monthly * 12 / FRONT_END_RATIO


def monthly_payment(loan: float, rate: float, years: int = 30) -> float:
    n = years * 12
    r = rate / 12
    if loan <= 0:
        return 0.0
    if r == 0:
        return loan / n
    return loan * r / (1 - (1 + r) ** -n)


def home_cost(cbsa: str, price: float | None = None, down_share: float = 0.20, rate: float | None = None,
              years: int = 30) -> HomeCost | None:
    """Monthly mortgage and property tax on a home in ``cbsa`` (the typical Zillow home by default).

    Insurance, HOA dues and mortgage insurance are not included.
    """
    m = data.metros().loc[cbsa]
    price = float(m["home_value"]) if price is None and pd.notna(m["home_value"]) else price
    if price is None or pd.isna(m["property_tax_rate"]):
        return None
    rate = data.housing()["mortgage_rate_30y"] if rate is None else rate
    down = price * down_share
    loan = price - down
    tax_rate = float(m["property_tax_rate"])
    return HomeCost(price, down, loan, rate, monthly_payment(loan, rate, years), price * tax_rate / 12, tax_rate)


def home_table(soc: str | None = None, down_share: float = 0.20, rate: float | None = None,
               min_jobs: int = 0) -> pd.DataFrame:
    """For every metro: what the typical home costs each month and the income that payment calls for.

    With an occupation, also compares that income with the occupation's local median pay.
    """
    m = data.metros()
    rows = []
    for cbsa in m.index:
        h = home_cost(cbsa, down_share=down_share, rate=rate)
        if h is None:
            continue
        rows.append({"cbsa": cbsa, "name": m.at[cbsa, "name"], "states": m.at[cbsa, "states"],
                     "lat": m.at[cbsa, "lat"], "lon": m.at[cbsa, "lon"], "total_jobs": m.at[cbsa, "total_jobs"],
                     "home_value": h.price, "down_payment": h.down_payment,
                     "principal_and_interest": h.principal_and_interest, "property_tax": h.property_tax,
                     "property_tax_rate": h.property_tax_rate, "monthly": h.monthly,
                     "income_needed": h.income_needed,
                     "property_tax_topcoded": bool(m.at[cbsa, "property_tax_topcoded"])})
    df = pd.DataFrame(rows)
    if soc is not None:
        w = data.wages_for(soc)[["p50", "jobs"]]
        df = df.join(w, on="cbsa", how="inner")
        df = df[df["jobs"].fillna(0) >= min_jobs]
        df["median_share"] = df["monthly"] * 12 / df["p50"].astype(float)
        df["median_vs_needed"] = df["p50"].astype(float) / df["income_needed"] - 1.0
        df = df.sort_values("median_vs_needed", ascending=False)
    else:
        df = df.sort_values("income_needed")
    df = df.reset_index(drop=True)
    df.index = df.index + 1
    return df
