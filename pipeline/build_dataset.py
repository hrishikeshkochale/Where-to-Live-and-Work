"""Build the compact dataset the app ships with.

Inputs (all public, see pipeline/download.py for the exact URLs):
  oesm25ma.zip   BLS OEWS May 2025, metropolitan area estimates
  oesm25nat.zip  BLS OEWS May 2025, national estimates
  MARPP.zip      BEA Regional Price Parities by MSA, 2008 to 2024
  Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv   Zillow Home Value Index
  Metro_zori_uc_sfrcondomfr_sm_month.csv                  Zillow Observed Rent Index
  pipeline/cbsa_centroids.csv    Census 2024 Gazetteer CBSA internal points

Outputs (src/wheretolive/data/):
  metros.csv       one row per metro: names, state(s), BEA price parities,
                   Zillow rent and home value, centroid
  occupations.csv  one row per detailed occupation with national pay
  wages.parquet    metro by occupation pay percentiles, jobs, location quotient
  manifest.json    source vintages and file hashes

Usage:
  python pipeline/build_dataset.py --raw path/to/raw --out src/wheretolive/data
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ZHVI_FILE = "Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv"
ZORI_FILE = "Metro_zori_uc_sfrcondomfr_sm_month.csv"
RPP_YEAR = "2024"

# BLS title -> Zillow RegionName, for metros whose first principal city
# differs between the 2023 OMB delineation (BLS) and Zillow's naming.
ZILLOW_OVERRIDES = {
    "31140": "Louisville, KY",       # Louisville/Jefferson County, KY-IN
    "30500": "California, MD",       # Lexington Park, MD
    "48680": "The Villages, FL",     # Wildwood-The Villages, FL
}

PAY_COLS = {
    "A_PCT10": "p10",
    "A_PCT25": "p25",
    "A_MEDIAN": "p50",
    "A_PCT75": "p75",
    "A_PCT90": "p90",
    "A_MEAN": "mean",
}
TOP_CODE = 239_200  # OEWS shows '#' for some annual wages at or above this value


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_xlsx_from_zip(zip_path: Path, member_suffix: str) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.endswith(member_suffix))
        return pd.read_excel(io.BytesIO(z.read(name)), dtype=str)


def to_number(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Convert an OEWS column to numbers. Returns (values, top_coded flag)."""
    s = s.astype(str).str.strip().str.replace(",", "", regex=False)
    top = s.eq("#")
    v = pd.to_numeric(s.where(~top, str(TOP_CODE)), errors="coerce")
    return v, top


def name_key(title: str) -> tuple[str, str]:
    """'Dallas-Fort Worth-Arlington, TX' -> ('dallas', 'TX')."""
    t = title.split(" (")[0]
    city, _, states = t.rpartition(", ")
    return city.split("-")[0].split("/")[0].strip().lower(), states.split("-")[0].strip().upper()


def build_wages(raw: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ma = read_xlsx_from_zip(raw / "oesm25ma.zip", "MSA_M2025_dl.xlsx")
    nat = read_xlsx_from_zip(raw / "oesm25nat.zip", "national_M2025_dl.xlsx")

    areas = ma[["AREA", "AREA_TITLE", "PRIM_STATE"]].drop_duplicates("AREA")
    areas = areas.rename(columns={"AREA": "cbsa", "AREA_TITLE": "title", "PRIM_STATE": "state"})

    det = ma[ma["O_GROUP"].eq("detailed")].copy()
    out = pd.DataFrame({"cbsa": det["AREA"].values, "soc": det["OCC_CODE"].values})
    top_any = np.zeros(len(det), dtype=bool)
    prev = None
    for src, dst in PAY_COLS.items():
        v, top = to_number(det[src])
        v, top = v.to_numpy(dtype=float), top.to_numpy()
        # '#' only says "at least TOP_CODE"; keep percentiles ordered when a lower one is published above it
        if prev is not None and dst != "mean":
            v = np.where(top, np.fmax(v, prev), v)
        out[dst] = v
        top_any |= top
        if dst != "mean":
            prev = v
    out["topcoded"] = top_any
    for src, dst in [("TOT_EMP", "jobs"), ("JOBS_1000", "jobs_per_1000"), ("LOC_QUOTIENT", "lq")]:
        out[dst] = to_number(det[src])[0].values
    out = out[out["p50"].notna()].reset_index(drop=True)

    for c in ["p10", "p25", "p50", "p75", "p90", "mean", "jobs"]:
        out[c] = out[c].astype("Int64")
    for c in ["jobs_per_1000", "lq"]:
        out[c] = out[c].astype("float32")

    n = nat[nat["O_GROUP"].eq("detailed")].copy()
    occ = pd.DataFrame({"soc": n["OCC_CODE"], "title": n["OCC_TITLE"].str.strip()})
    occ["us_median"], _ = to_number(n["A_MEDIAN"])
    occ["us_jobs"], _ = to_number(n["TOT_EMP"])
    occ["us_median"] = occ["us_median"].astype("Int64")
    occ["us_jobs"] = occ["us_jobs"].astype("Int64")
    return out, occ, areas


def build_rpp(raw: Path) -> pd.DataFrame:
    with zipfile.ZipFile(raw / "MARPP.zip") as z:
        name = next(n for n in z.namelist() if n.startswith("MARPP_MSA") and n.endswith(".csv"))
        r = pd.read_csv(io.BytesIO(z.read(name)), encoding="latin-1", dtype=str)
    r = r[r["LineCode"].notna()].copy()
    r["cbsa"] = r["GeoFIPS"].str.replace('"', "", regex=False).str.strip()
    wide = r.pivot(index="cbsa", columns="LineCode", values=RPP_YEAR).astype(float)
    wide = wide.rename(columns={"1": "rpp_all", "2": "rpp_goods", "3": "rpp_housing",
                                "4": "rpp_utilities", "5": "rpp_other"})
    keep = (wide.index.str.len() == 5) & ~wide.index.isin(["00000", "00999"])
    return wide[keep]


def latest_and_year_avg(df: pd.DataFrame, year: str) -> tuple[pd.Series, pd.Series, str]:
    months = [c for c in df.columns if c[:4].isdigit()]
    latest = months[-1]
    year_cols = [c for c in months if c.startswith(year)]
    return df[latest], df[year_cols].mean(axis=1), latest


def build_zillow(raw: Path, areas: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    zhvi = pd.read_csv(raw / ZHVI_FILE)
    zori = pd.read_csv(raw / ZORI_FILE)
    meta = {}
    frames = {}
    for label, df in [("home_value", zhvi), ("rent", zori)]:
        us = df[df["RegionType"].eq("country")]
        msa = df[df["RegionType"].eq("msa")].copy()
        latest, avg, month = latest_and_year_avg(msa, RPP_YEAR)
        us_latest, us_avg, _ = latest_and_year_avg(us, RPP_YEAR)
        frames[label] = pd.DataFrame({
            "RegionName": msa["RegionName"].values,
            label: latest.values,
            f"{label}_{RPP_YEAR}": avg.values,
        })
        meta[label] = {"month": month, "us_latest": float(us_latest.iloc[0]),
                       f"us_{RPP_YEAR}_avg": float(us_avg.iloc[0])}

    z = frames["home_value"].merge(frames["rent"], on="RegionName", how="outer")
    records = z.to_dict("records")
    by_name = {r["RegionName"]: r for r in records}
    by_key: dict[tuple[str, str], dict] = {}
    for r in records:
        by_key.setdefault(name_key(r["RegionName"]), r)

    value_cols = ["home_value", f"home_value_{RPP_YEAR}", "rent", f"rent_{RPP_YEAR}"]
    rows = []
    for cbsa, title in zip(areas["cbsa"], areas["title"], strict=True):
        rec = by_name.get(ZILLOW_OVERRIDES[cbsa]) if cbsa in ZILLOW_OVERRIDES else by_key.get(name_key(title))
        if rec is None:
            continue
        rows.append({"cbsa": cbsa, "zillow_name": rec["RegionName"], **{c: rec[c] for c in value_cols}})
    return pd.DataFrame(rows), meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("src/wheretolive/data"))
    args = ap.parse_args()
    raw, out = args.raw, args.out
    out.mkdir(parents=True, exist_ok=True)

    wages, occ, areas = build_wages(raw)
    rpp = build_rpp(raw)
    zil, zmeta = build_zillow(raw, areas)
    cent = pd.read_csv(Path(__file__).with_name("cbsa_centroids.csv"), dtype={"cbsa": str})

    metros = areas.copy()
    title = metros["title"].str.replace(r"\s*\(.*\)$", "", regex=True)
    metros["name"] = title
    metros["states"] = title.str.rpartition(", ")[2]
    metros = metros.merge(rpp, left_on="cbsa", right_index=True, how="left")
    metros = metros.merge(zil, on="cbsa", how="left")
    metros = metros.merge(cent, on="cbsa", how="left")
    metros["total_jobs"] = metros["cbsa"].map(wages.groupby("cbsa")["jobs"].sum()).astype("Int64")

    # Puerto Rico has no BEA price parity and its own tax system, so it is out of scope.
    keep = metros["rpp_all"].notna()
    dropped = metros.loc[~keep, "name"].tolist()
    metros = metros[keep].drop(columns=["title"]).sort_values("name").reset_index(drop=True)
    wages = wages[wages["cbsa"].isin(metros["cbsa"])].reset_index(drop=True)
    occ["metros"] = occ["soc"].map(wages.groupby("soc").size()).fillna(0).astype(int)
    occ = occ[occ["metros"] > 0].sort_values("us_jobs", ascending=False).reset_index(drop=True)

    cols = ["cbsa", "name", "state", "states", "lat", "lon", "total_jobs",
            "rpp_all", "rpp_goods", "rpp_housing", "rpp_utilities", "rpp_other",
            "zillow_name", "rent", f"rent_{RPP_YEAR}", "home_value", f"home_value_{RPP_YEAR}"]
    metros = metros[cols]
    for c in ["rent", f"rent_{RPP_YEAR}", "home_value", f"home_value_{RPP_YEAR}"]:
        metros[c] = metros[c].round(0).astype("Int64")

    metros.to_csv(out / "metros.csv", index=False)
    occ.to_csv(out / "occupations.csv", index=False)
    wages["cbsa"] = wages["cbsa"].astype("category")
    wages["soc"] = wages["soc"].astype("category")
    wages.to_parquet(out / "wages.parquet", index=False, compression="zstd")

    manifest = {
        "oews": {"release": "May 2025", "publisher": "U.S. Bureau of Labor Statistics",
                 "metros": int(metros.shape[0]), "occupations": int(occ.shape[0]),
                 "rows": int(wages.shape[0]), "top_code": TOP_CODE},
        "rpp": {"year": int(RPP_YEAR), "publisher": "U.S. Bureau of Economic Analysis"},
        "zillow": {"publisher": "Zillow Research", **zmeta,
                   "metros_matched": int(metros["zillow_name"].notna().sum())},
        "excluded_metros": dropped,
        "inputs": {p.name: sha256(p) for p in sorted(raw.iterdir())
                   if p.is_file() and p.suffix in {".zip", ".csv"}},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "inputs"}, indent=2))


if __name__ == "__main__":
    main()
