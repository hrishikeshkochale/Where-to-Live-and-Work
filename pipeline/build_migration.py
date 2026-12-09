"""Build the inputs for the migration analysis from IRS, Census and BLS files.

  python pipeline/build_migration.py --raw data/raw --contact you@example.com

Downloads any missing source into --raw, then writes three files to
analysis/migration/data:

  irs_county_migration_summary.csv  one row per county and tax year pair
  cbsa_counties_2023.csv            OMB July 2023 metro delineation by county
  oews_all_occupations_2025.csv     all occupation pay and jobs by metro

and the app's src/wheretolive/data/migration.csv: each metro's net domestic
migration as a share of residents, averaged over the two years. Counties are
summed to metros first, so a move between two counties of the same metro adds
to one county's inflow and the other's outflow and cancels in the net.

IRS columns: stay is people (n2) in the county both years; in_n, in_ret,
in_agi are people, returns and AGI in thousands of dollars that moved in from
elsewhere in the U.S. (the "Total Migration-US" row, code 97/000); out_* the
same for moves out. Foreign moves are left out.
"""

from __future__ import annotations

import argparse
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from build_dataset import read_xlsx_from_zip, to_number  # noqa: E402
from download import fetch  # noqa: E402

YEARS = ("2223", "2324")
SOURCES = {
    **{f"{y}migrationdata.zip": f"https://www.irs.gov/pub/irs-soi/{y}migrationdata.zip" for y in YEARS},
    "list1_2023.xlsx": "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/"
                       "delineation-files/list1_2023.xlsx",
}
OUT = Path(__file__).parents[1] / "analysis" / "migration" / "data"
APP_DATA = Path(__file__).parents[1] / "src" / "wheretolive" / "data"
FLOWS = ["stay", "in_n", "in_ret", "in_agi", "out_n", "out_ret", "out_agi"]


def county_flows(text: str, direction: str) -> pd.DataFrame:
    """Summarize one IRS county inflow or outflow CSV to a row per county."""
    df = pd.read_csv(io.StringIO(text), dtype=str, encoding_errors="replace")
    home = ("y2_statefips", "y2_countyfips") if direction == "in" else ("y1_statefips", "y1_countyfips")
    other = ("y1_statefips", "y1_countyfips") if direction == "in" else ("y2_statefips", "y2_countyfips")
    df["fips"] = df[home[0]].str.zfill(2) + df[home[1]].str.zfill(3)
    for c in ("n1", "n2", "agi"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    us = df[(df[other[0]] == "97") & (df[other[1]] == "000")].set_index("fips")
    stay = df[(df[other[0]] == df[home[0]]) & (df[other[1]] == df[home[1]])].set_index("fips")
    out = pd.DataFrame({f"{direction}_n": us["n2"], f"{direction}_ret": us["n1"], f"{direction}_agi": us["agi"]})
    out["stay"] = stay["n2"]
    return out


def read_member(zip_path: Path, pattern: str) -> str:
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if Path(n).name.lower() == pattern)
        return z.read(name).decode("latin-1")


def irs_summary(raw: Path) -> pd.DataFrame:
    frames = []
    for y in YEARS:
        zip_path = raw / f"{y}migrationdata.zip"
        inflow = county_flows(read_member(zip_path, f"countyinflow{y}.csv"), "in")
        outflow = county_flows(read_member(zip_path, f"countyoutflow{y}.csv"), "out").drop(columns="stay")
        t = inflow.join(outflow, how="inner").reset_index()
        t.insert(0, "year", y)
        frames.append(t)
    cols = ["year", "fips", "stay", "in_n", "in_ret", "in_agi", "out_n", "out_ret", "out_agi"]
    out = pd.concat(frames)[cols].dropna()
    out[cols[2:]] = out[cols[2:]].astype(int)
    return out.sort_values(["year", "fips"]).reset_index(drop=True)


def delineation(raw: Path) -> pd.DataFrame:
    df = pd.read_excel(raw / "list1_2023.xlsx", header=2, dtype=str)
    df = df[df["FIPS County Code"].notna() & df["CBSA Code"].str.fullmatch(r"\d{5}", na=False)]
    return pd.DataFrame({
        "cbsa": df["CBSA Code"],
        "kind": df["Metropolitan/Micropolitan Statistical Area"].str.split().str[0].str.lower().str[:5],
        "fips": df["FIPS State Code"].str.zfill(2) + df["FIPS County Code"].str.zfill(3),
        "county": df["County/County Equivalent"],
        "central": df["Central/Outlying County"],
    }).reset_index(drop=True)


def all_occupations(raw: Path) -> pd.DataFrame:
    ma = read_xlsx_from_zip(raw / "oesm25ma.zip", "MSA_M2025_dl.xlsx")
    t = ma[ma["OCC_CODE"].eq("00-0000")]
    return pd.DataFrame({
        "cbsa": t["AREA"].to_numpy(),
        "all_jobs": to_number(t["TOT_EMP"])[0].to_numpy(),
        "all_median": to_number(t["A_MEDIAN"])[0].to_numpy(),
        "all_mean": to_number(t["A_MEAN"])[0].to_numpy(),
    })


def metro_rates(summary: pd.DataFrame, xwalk: pd.DataFrame) -> pd.DataFrame:
    """Net domestic migration by metro from county flows and a county to metro crosswalk."""
    j = summary.merge(xwalk[["fips", "cbsa"]], on="fips", how="inner")
    g = j.groupby(["cbsa", "year"])[FLOWS].sum()
    g["residents"] = g["stay"] + g["out_n"]
    g["net"] = g["in_n"] - g["out_n"]
    g["rate"] = g["net"] / g["residents"]
    by = g.groupby(level="cbsa")
    sums = by[["in_agi", "in_ret", "out_agi", "out_ret"]].sum()
    return pd.DataFrame({
        "net_migration_rate": by["rate"].mean(),
        "net_migrants": by["net"].sum(),
        "residents": by["residents"].mean().round().astype(int),
        "in_agi_per_return": sums["in_agi"] * 1000 / sums["in_ret"],
        "out_agi_per_return": sums["out_agi"] * 1000 / sums["out_ret"],
    }).reset_index()


def write_app_file(summary: pd.DataFrame, xwalk: pd.DataFrame) -> pd.DataFrame:
    metros = pd.read_csv(APP_DATA / "metros.csv", dtype={"cbsa": str})[["cbsa"]]
    rates = metro_rates(summary, xwalk)
    out = metros.merge(rates[["cbsa", "net_migration_rate", "net_migrants"]], on="cbsa", how="left")
    out["net_migration_rate"] = out["net_migration_rate"].round(5)
    out.sort_values("cbsa").to_csv(APP_DATA / "migration.csv", index=False)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--contact", help="email address for the User-Agent header when downloading")
    args = ap.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (args.raw / name).exists():
            if not args.contact:
                sys.exit(f"missing {name}; pass --contact to download it from {url}")
            (args.raw / name).write_bytes(fetch(url, args.contact))
    OUT.mkdir(parents=True, exist_ok=True)
    summary, xwalk = irs_summary(args.raw), delineation(args.raw)
    summary.to_csv(OUT / "irs_county_migration_summary.csv", index=False)
    xwalk.to_csv(OUT / "cbsa_counties_2023.csv", index=False)
    all_occupations(args.raw).to_csv(OUT / "oews_all_occupations_2025.csv", index=False)
    app = write_app_file(summary, xwalk)
    print(f"wrote {OUT} and migration.csv ({app['net_migration_rate'].notna().sum()} metros)")


if __name__ == "__main__":
    main()
