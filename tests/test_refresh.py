import json
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

from build_dataset import RPP_YEAR, ZHVI_FILE, ZORI_FILE  # noqa: E402
from refresh_zillow import refresh  # noqa: E402


def fake_zillow(path: Path, value_in_rpp_year: float, latest: float) -> None:
    months = [f"{RPP_YEAR}-{m:02d}-28" for m in range(1, 13)] + ["2026-11-30"]
    rows = []
    for name, kind in [("United States", "country"), ("Austin, TX", "msa"), ("Chicago, IL", "msa")]:
        rows.append({"RegionID": 1, "SizeRank": 1, "RegionName": name, "RegionType": kind, "StateName": "",
                     **{m: value_in_rpp_year for m in months[:-1]}, months[-1]: latest})
    pd.DataFrame(rows).to_csv(path, index=False)


def test_refresh_updates_only_zillow_columns(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(ROOT / "src" / "wheretolive" / "data", data)
    raw = tmp_path / "raw"
    raw.mkdir()
    fake_zillow(raw / ZORI_FILE, 1_000, 1_100)
    fake_zillow(raw / ZHVI_FILE, 300_000, 330_000)
    before = pd.read_csv(data / "metros.csv", dtype={"cbsa": str}).set_index("cbsa")

    result = refresh(raw, data)

    after = pd.read_csv(data / "metros.csv", dtype={"cbsa": str}).set_index("cbsa")
    assert result["month"] == "2026-11-30"
    assert after.at["12420", "rent"] == 1_100 and after.at["12420", "home_value"] == 330_000
    assert after["rent"].notna().sum() == 2
    pd.testing.assert_series_equal(after["rpp_all"], before["rpp_all"])
    manifest = json.loads((data / "manifest.json").read_text())
    assert manifest["zillow"]["rent"]["month"] == "2026-11-30"
