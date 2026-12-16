"""Load the bundled dataset and look up metros and occupations by name."""

from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from importlib import resources

import pandas as pd

# The five professions featured in the app and README (SOC 2018 codes).
FEATURED = {
    "15-1252": "Software Developers",
    "29-1141": "Registered Nurses",
    "13-2011": "Accountants and Auditors",
    "15-2051": "Data Scientists",
    "13-1111": "Management Analysts",
}


def _path(name: str):
    return resources.files("wheretolive.data").joinpath(name)


@lru_cache(maxsize=1)
def metros() -> pd.DataFrame:
    df = pd.read_csv(_path("metros.csv"), dtype={"cbsa": str})
    df["state_list"] = df["states"].str.split("-")
    tax = pd.read_csv(_path("property_tax.csv"), dtype={"cbsa": str})
    tax["property_tax_rate"] = tax["median_property_tax"] / tax["median_owner_home_value"]
    df = df.merge(tax[["cbsa", "property_tax_rate", "property_tax_topcoded"]], on="cbsa", how="left")
    mig = pd.read_csv(_path("migration.csv"), dtype={"cbsa": str})
    df = df.merge(mig[["cbsa", "net_migration_rate", "net_migrants"]], on="cbsa", how="left")
    return df.set_index("cbsa", drop=False)


@lru_cache(maxsize=1)
def housing() -> dict:
    """Current 30-year mortgage rate and the sources of the housing figures."""
    return json.loads(_path("housing.json").read_text())


@lru_cache(maxsize=1)
def occupations() -> pd.DataFrame:
    return pd.read_csv(_path("occupations.csv"), dtype={"soc": str}).set_index("soc", drop=False)


@lru_cache(maxsize=1)
def wages() -> pd.DataFrame:
    df = pd.read_parquet(_path("wages.parquet"))
    df["cbsa"] = df["cbsa"].astype(str)
    df["soc"] = df["soc"].astype(str)
    return df


@lru_cache(maxsize=1)
def pay_history() -> pd.DataFrame:
    """Metro median pay and jobs, May 2021 to May 2025, for all occupations combined and 41 occupations."""
    with resources.as_file(_path("pay_history.parquet")) as p:
        return pd.read_parquet(p)


@lru_cache(maxsize=1)
def national_history() -> pd.DataFrame:
    """U.S. median pay and jobs by occupation, May 2021 to May 2025."""
    return pd.read_csv(_path("national_history.csv"), dtype={"soc": str})


@lru_cache(maxsize=1)
def projections() -> pd.DataFrame:
    """BLS Employment Projections 2025 to 2035 by occupation."""
    return pd.read_csv(_path("projections.csv"), dtype={"soc": str}).set_index("soc", drop=False)


@lru_cache(maxsize=1)
def forecast_params() -> dict:
    return json.loads(_path("forecast.json").read_text())


@lru_cache(maxsize=1)
def manifest() -> dict:
    return json.loads(_path("manifest.json").read_text())


def wages_for(soc: str) -> pd.DataFrame:
    """Pay and jobs for one occupation, indexed by metro code."""
    w = wages()
    return w[w["soc"].eq(soc)].set_index("cbsa")


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s.lower())).strip()


# Everyday names for metros, mapped to a principal city the lookup already knows
METRO_NICKNAMES = {
    "nyc": "New York", "new york city": "New York", "manhattan": "New York", "brooklyn": "New York",
    "la": "Los Angeles", "l a": "Los Angeles", "sf": "San Francisco", "bay area": "San Francisco",
    "silicon valley": "San Jose", "dc": "Washington", "d c": "Washington", "washington dc": "Washington",
    "washington d c": "Washington", "dmv": "Washington", "twin cities": "Minneapolis", "philly": "Philadelphia",
    "saint louis": "St. Louis", "saint paul": "Minneapolis", "st paul": "Minneapolis", "vegas": "Las Vegas",
    "nola": "New Orleans", "dfw": "Dallas", "atl": "Atlanta", "chi": "Chicago", "slc": "Salt Lake City",
    "okc": "Oklahoma City", "kc": "Kansas City", "socal": "Los Angeles", "research triangle": "Raleigh",
}
STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY",
    "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH",
    "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
}


def find_metro(query: str) -> str:
    """Resolve a metro code, a name such as 'Austin, TX', or a principal city such as 'austin'."""
    m = metros()
    q = query.strip()
    if q in m.index:
        return q
    if _normalize(q) in METRO_NICKNAMES:
        q = METRO_NICKNAMES[_normalize(q)]
    words = q.replace(",", " ").split()
    if "," not in q and len(words) > 1 and words[-1].upper().replace(".", "") in STATE_CODES:
        q = f"{' '.join(words[:-1])}, {words[-1].replace('.', '')}"  # "Portland OR" -> "Portland, OR"
    nq = _normalize(q)
    names = {cbsa: _normalize(name) for cbsa, name in m["name"].items()}
    exact = [c for c, n in names.items() if n == nq]
    if exact:
        return exact[0]
    # match on the first principal city plus optional state, largest metro first
    parts = [p.strip() for p in q.split(",")]
    city = _normalize(parts[0])
    state = parts[1].strip().upper()[:2] if len(parts) > 1 else None
    hits = []
    for cbsa, name in m["name"].items():
        cities = [_normalize(c) for c in name.rpartition(", ")[0].replace("/", "-").split("-")]
        if city in cities and (state is None or state in m.at[cbsa, "state_list"]):
            hits.append(cbsa)
    if hits:
        return max(hits, key=lambda c: m.at[c, "total_jobs"])
    if len(nq) < 4:  # too short to match inside names safely ("la" is in "dallas")
        raise KeyError(f"no metro matches {query!r}")
    contains = [c for c, n in names.items() if re.search(rf"\b{re.escape(nq)}\b", n)]
    if contains:
        return max(contains, key=lambda c: m.at[c, "total_jobs"])
    if nq.endswith(" city"):  # "Austin City"
        try:
            return find_metro(q[: -len(" city")])
        except KeyError:
            pass
    close = difflib.get_close_matches(nq, list(names.values()), n=1, cutoff=0.6)
    if close:
        return next(c for c, n in names.items() if n == close[0])
    raise KeyError(f"no metro matches {query!r}")


def find_occupation(query: str) -> str:
    """Resolve a SOC code ('15-1252') or a title fragment ('software dev')."""
    o = occupations()
    q = query.strip()
    if q in o.index:
        return q
    nq = _normalize(q)
    titles = {soc: _normalize(t) for soc, t in o["title"].items()}
    exact = [s for s, t in titles.items() if t == nq]
    if exact:
        return exact[0]
    contains = [s for s, t in titles.items() if nq in t]
    if contains:
        return max(contains, key=lambda s: o.at[s, "us_jobs"])
    close = difflib.get_close_matches(nq, list(titles.values()), n=1, cutoff=0.5)
    if close:
        return next(s for s, t in titles.items() if t == close[0])
    raise KeyError(f"no occupation matches {query!r}")


def search_occupations(query: str, limit: int = 15) -> pd.DataFrame:
    o = occupations()
    nq = _normalize(query)
    mask = o["title"].map(_normalize).str.contains(nq, regex=False)
    return o[mask].sort_values("us_jobs", ascending=False).head(limit)
