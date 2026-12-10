"""Pay history for May 2021 to May 2025 and BLS employment projections.

  python pipeline/build_history.py --raw data/raw --contact you@example.com

Downloads any missing source into --raw and writes to src/wheretolive/data:

  pay_history.parquet     metro median pay and jobs by year for all occupations
                          combined, the featured occupations and the 40 largest
  national_history.csv    U.S. median pay and jobs by year for every occupation
  projections.csv         BLS Employment Projections 2025 to 2035, line items

OEWS moved to the July 2023 metro delineations with the May 2024 estimates.
Metros whose code changed (mostly in New England, where towns gave way to
counties) are mapped to the new code and flagged as boundary_changed: their
earlier figures cover a somewhat different area.
"""

from __future__ import annotations

import argparse
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from build_dataset import to_number  # noqa: E402
from download import fetch  # noqa: E402

YEARS = range(2021, 2026)
DATA = Path(__file__).parents[1] / "src" / "wheretolive" / "data"
PROJECTIONS_URL = "https://www.bls.gov/emp/ind-occ-matrix/occupation.xlsx"
FEATURED = ["15-1252", "29-1141", "13-2011", "15-2051", "13-1111"]
LARGEST = [  # the 40 largest occupations by May 2025 U.S. employment
    "31-1120", "41-2031", "35-3023", "11-1021", "29-1141", "41-2011", "53-7062", "53-7065", "43-4051", "43-9061",
    "35-3031", "37-2011", "53-3032", "43-6014", "15-1252", "49-9071", "13-2011", "31-1131", "43-1011", "25-9045",
    "35-2014", "51-2090", "25-2021", "43-3031", "33-9032", "41-3091", "41-4012", "35-1012", "41-1011", "47-2061",
    "13-1199", "13-1082", "25-2031", "53-3033", "43-6013", "37-3011", "13-1071", "43-4171", "13-1161", "13-1111",
]
HISTORY_OCCUPATIONS = sorted({"00-0000", *FEATURED, *LARGEST})
# old metro or NECTA code -> July 2023 CBSA code
RECODED = {
    "17460": "17410", "19380": "19430", "15680": "30500", "39140": "39150", "45540": "48680",
    "70750": "12620", "70900": "12700", "71650": "14460", "71950": "14860", "72400": "15540",
    "73450": "25540", "74650": "30340", "74950": "31700", "75700": "35300", "76450": "35980",
    "76600": "38340", "76750": "38860", "77200": "39300", "78100": "44140", "78700": "47930",
    "79600": "49340",
}


def read_oews(zip_path: Path, member: str) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if Path(n).name == member)  # skips Excel lock files like ~$MSA_...
        df = pd.read_excel(io.BytesIO(z.read(name)), dtype=str)
    df.columns = [c.upper() for c in df.columns]
    return df


def assemble(metro: dict[int, pd.DataFrame], national: dict[int, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Stack yearly OEWS tables (columns AREA, OCC_CODE, TOT_EMP, A_MEDIAN; national also O_GROUP)."""
    rows = []
    for year, df in metro.items():
        t = df[df["OCC_CODE"].isin(HISTORY_OCCUPATIONS)]
        rows.append(pd.DataFrame({
            "cbsa": t["AREA"].map(lambda a: RECODED.get(a, a)).to_numpy(),
            "soc": t["OCC_CODE"].to_numpy(),
            "year": year,
            "median": to_number(t["A_MEDIAN"])[0].to_numpy(),
            "jobs": to_number(t["TOT_EMP"])[0].to_numpy(),
            "boundary_changed": t["AREA"].isin(RECODED).to_numpy(),
        }))
    hist = pd.concat(rows, ignore_index=True)
    changed = set(hist.loc[hist["boundary_changed"], "cbsa"])
    hist["boundary_changed"] = hist["cbsa"].isin(changed)
    hist = hist.dropna(subset=["median"]).drop_duplicates(["cbsa", "soc", "year"])
    hist["median"] = hist["median"].astype("int32")
    hist["jobs"] = hist["jobs"].astype("Int32")
    hist["year"] = hist["year"].astype("int16")
    hist = hist.sort_values(["soc", "cbsa", "year"]).reset_index(drop=True)

    nat = []
    for year, df in national.items():
        t = df[df["O_GROUP"].isin(["detailed", "total"])]
        nat.append(pd.DataFrame({"soc": t["OCC_CODE"].to_numpy(), "year": year,
                                 "median": to_number(t["A_MEDIAN"])[0].to_numpy(),
                                 "jobs": to_number(t["TOT_EMP"])[0].to_numpy()}))
    nat = pd.concat(nat, ignore_index=True).dropna(subset=["median"]).sort_values(["soc", "year"])
    nat[["median", "jobs"]] = nat[["median", "jobs"]].astype("Int64")
    return hist, nat.reset_index(drop=True)


def projections(table: pd.DataFrame, socs: list[str]) -> pd.DataFrame:
    """BLS Table 1.2 (header row already applied) to one row per occupation in socs, plus the total."""
    code = next(c for c in table.columns if c.endswith("Matrix code"))
    col = {k: next(c for c in table.columns if c.startswith(k)) for k in
           ("Occupation type", "Employment, 20", "Employment change, percent", "Occupational openings",
            "Typical education")}
    emp = [c for c in table.columns if c.startswith("Employment, 20")]
    t = table[(table[col["Occupation type"]].eq("Line item") & table[code].isin(socs)) | table[code].eq("00-0000")]
    out = pd.DataFrame({
        "soc": t[code],
        "jobs_start": (pd.to_numeric(t[emp[0]]) * 1000).round().astype(int),
        "jobs_end": (pd.to_numeric(t[emp[1]]) * 1000).round().astype(int),
        "growth_pct": pd.to_numeric(t[col["Employment change, percent"]]).round(1),
        "openings_per_year": (pd.to_numeric(t[col["Occupational openings"]]) * 1000).round().astype(int),
        "education": t[col["Typical education"]].str.strip().where(t[code].ne("00-0000"), ""),
    })
    out.attrs["period"] = f"{emp[0][-4:]}-{emp[1][-4:]}"
    return out.sort_values("soc").reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--contact", help="email address for the User-Agent header when downloading")
    args = ap.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    needed = {f"oesm{y % 100}{kind}.zip": f"https://www.bls.gov/oes/special-requests/oesm{y % 100}{kind}.zip"
              for y in YEARS for kind in ("ma", "nat")}
    needed["occupation.xlsx"] = PROJECTIONS_URL
    for name, url in needed.items():
        if not (args.raw / name).exists():
            if not args.contact:
                sys.exit(f"missing {name}; pass --contact to download it from {url}")
            (args.raw / name).write_bytes(fetch(url, args.contact))

    metro = {y: read_oews(args.raw / f"oesm{y % 100}ma.zip", f"MSA_M{y}_dl.xlsx") for y in YEARS}
    national = {y: read_oews(args.raw / f"oesm{y % 100}nat.zip", f"national_M{y}_dl.xlsx") for y in YEARS}
    hist, nat = assemble(metro, national)
    hist.to_parquet(DATA / "pay_history.parquet", index=False)
    nat.to_csv(DATA / "national_history.csv", index=False)

    socs = pd.read_csv(DATA / "occupations.csv", dtype={"soc": str})["soc"].tolist()
    table = pd.read_excel(args.raw / "occupation.xlsx", sheet_name="Table 1.2", header=1, dtype=str)
    proj = projections(table, socs)
    proj.to_csv(DATA / "projections.csv", index=False)
    print(f"history: {len(hist):,} metro rows, {len(nat):,} national rows; projections {proj.attrs['period']}: "
          f"{len(proj)} occupations")


if __name__ == "__main__":
    main()
