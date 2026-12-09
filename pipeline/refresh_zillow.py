"""Monthly refresh of Zillow rents and home values in the bundled dataset.

BLS pay and BEA prices change once a year; Zillow publishes every month. This
updates only the Zillow columns of metros.csv and the manifest, so the
monthly job needs no other source files.

  python pipeline/refresh_zillow.py                 # download the two Zillow files
  python pipeline/refresh_zillow.py --raw data/raw  # or use files already on disk
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from build_dataset import RPP_YEAR, ZHVI_FILE, ZORI_FILE, build_zillow, sha256  # noqa: E402
from download import SOURCES, fetch  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "src" / "wheretolive" / "data"
COLUMNS = ["zillow_name", "rent", f"rent_{RPP_YEAR}", "home_value", f"home_value_{RPP_YEAR}"]


def refresh(raw: Path, data_dir: Path = DATA) -> dict:
    metros = pd.read_csv(data_dir / "metros.csv", dtype={"cbsa": str})
    areas = pd.DataFrame({"cbsa": metros["cbsa"], "title": metros["name"]})
    z, meta = build_zillow(raw, areas)
    before = metros.set_index("cbsa")[["rent", "home_value"]].copy()

    metros = metros.drop(columns=COLUMNS).merge(z, on="cbsa", how="left")
    for c in COLUMNS[1:]:
        metros[c] = metros[c].round(0).astype("Int64")
    order = ["cbsa", "name", "state", "states", "lat", "lon", "total_jobs", "rpp_all", "rpp_goods", "rpp_housing",
             "rpp_utilities", "rpp_other", *COLUMNS]
    metros[order].to_csv(data_dir / "metros.csv", index=False)

    manifest = json.loads((data_dir / "manifest.json").read_text())
    manifest["zillow"] = {"publisher": "Zillow Research", **meta,
                          "metros_matched": int(metros["zillow_name"].notna().sum())}
    for name in (ZHVI_FILE, ZORI_FILE):
        manifest["inputs"][name] = sha256(raw / name)
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    after = metros.set_index("cbsa")[["rent", "home_value"]]
    changed = int((after.fillna(-1) != before.reindex(after.index).fillna(-1)).any(axis=1).sum())
    return {"month": meta["rent"]["month"], "metros_changed": changed,
            "us_rent": round(meta["rent"]["us_latest"]), "us_home_value": round(meta["home_value"]["us_latest"])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, help="folder that already holds the two Zillow files")
    ap.add_argument("--contact", default="github-actions", help="sent in the User-Agent header")
    args = ap.parse_args()
    if args.raw:
        print(json.dumps(refresh(args.raw)))
        return
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp)
        for name in (ZHVI_FILE, ZORI_FILE):
            (raw / name).write_bytes(fetch(SOURCES[name], args.contact))
        print(json.dumps(refresh(raw)))


if __name__ == "__main__":
    main()
