import sys
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from wheretolive import dataset as data

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import build_migration as bm  # noqa: E402

# Autauga County, AL rows from the IRS 2022 to 2023 county files
INFLOW = """y2_statefips,y2_countyfips,y1_statefips,y1_countyfips,y1_state,y1_countyname,n1,n2,agi
01,001,96,000,AL,Autauga County Total Migration-US and Foreign,2148,4413,138794
01,001,97,000,AL,Autauga County Total Migration-US,2120,4345,135795
01,001,97,001,AL,Autauga County Total Migration-Same State,1357,2588,77614
01,001,98,000,AL,Autauga County Total Migration-Foreign,28,68,2998
01,001,01,001,AL,Autauga County Non-migrants,20045,43150,1531683
01,001,01,051,AL,Elmore County,443,842,25847
"""
OUTFLOW = """y1_statefips,y1_countyfips,y2_statefips,y2_countyfips,y2_state,y2_countyname,n1,n2,agi
01,001,96,000,AL,Autauga County Total Migration-US and Foreign,1920,3869,118308
01,001,97,000,AL,Autauga County Total Migration-US,1888,3759,115092
01,001,98,000,AL,Autauga County Total Migration-Foreign,32,110,3216
01,001,01,001,AL,Autauga County Non-migrants,20045,43150,1531683
01,001,01,051,AL,Elmore County,438,847,24777
"""


def test_irs_summary_reads_us_totals_and_stayers(tmp_path):
    for y in bm.YEARS:
        with zipfile.ZipFile(tmp_path / f"{y}migrationdata.zip", "w") as z:
            z.writestr(f"{y}migrationdata/countyinflow{y}.csv", INFLOW)
            z.writestr(f"{y}migrationdata/countyoutflow{y}.csv", OUTFLOW)
    s = bm.irs_summary(tmp_path)
    assert len(s) == 2
    row = s.iloc[0]
    assert row["fips"] == "01001"
    assert (row["stay"], row["in_n"], row["in_ret"], row["in_agi"]) == (43150, 4345, 2120, 135795)
    assert (row["out_n"], row["out_ret"], row["out_agi"]) == (3759, 1888, 115092)
    shipped = pd.read_csv(Path(__file__).parents[1] / "analysis/migration/data/irs_county_migration_summary.csv",
                          dtype={"year": str, "fips": str})
    ref = shipped[(shipped["year"] == "2223") & (shipped["fips"] == "01001")].iloc[0]
    assert ref[bm.FLOWS].tolist() == row[bm.FLOWS].tolist()


def test_moves_within_a_metro_cancel():
    summary = pd.DataFrame({
        "year": ["2223"] * 3,
        "fips": ["00001", "00002", "00003"],
        "stay": [900, 1000, 500],
        "in_n": [0, 100, 50],
        "in_ret": [0, 50, 25],
        "in_agi": [0, 5000, 2500],
        "out_n": [100, 0, 0],
        "out_ret": [50, 0, 0],
        "out_agi": [5000, 0, 0],
    })
    xwalk = pd.DataFrame({"fips": ["00001", "00002", "00003"], "cbsa": ["10000", "10000", "20000"]})
    r = bm.metro_rates(summary, xwalk).set_index("cbsa")
    assert r.at["10000", "net_migrants"] == 0
    assert r.at["10000", "net_migration_rate"] == 0
    assert r.at["20000", "net_migration_rate"] == pytest.approx(50 / 500)


def test_delineation_skips_titles_and_notes(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Table with row headers in column A and column headers in row 3"])
    ws.append(["List 1. CORE BASED STATISTICAL AREAS (CBSAs), JULY 2023"])
    ws.append(["CBSA Code", "Metropolitan Division Code", "CSA Code", "CBSA Title",
               "Metropolitan/Micropolitan Statistical Area", "Metropolitan Division Title", "CSA Title",
               "County/County Equivalent", "State Name", "FIPS State Code", "FIPS County Code",
               "Central/Outlying County"])
    ws.append(["10100", None, None, "Aberdeen, SD", "Micropolitan Statistical Area", None, None,
               "Brown County", "South Dakota", "46", "013", "Central"])
    ws.append(["12420", None, "", "Austin-Round Rock-San Marcos, TX", "Metropolitan Statistical Area", None, None,
               "Travis County", "Texas", "48", "453", "Central"])
    ws.append([None])
    ws.append(["Note: The Office of Management and Budget's 2020 Standards"])
    path = tmp_path / "list1_2023.xlsx"
    wb.save(path)
    out = bm.delineation(tmp_path)
    assert out["fips"].tolist() == ["46013", "48453"]
    assert out["kind"].tolist() == ["micro", "metro"]


def test_shipped_migration_rates():
    m = data.metros()
    assert m["net_migration_rate"].notna().all()
    assert m["net_migration_rate"].between(-0.05, 0.05).all()
    ocala, nyc = data.find_metro("Ocala"), data.find_metro("New York")
    assert m.at[ocala, "net_migration_rate"] > 0.03
    assert m.at[nyc, "net_migration_rate"] < 0
