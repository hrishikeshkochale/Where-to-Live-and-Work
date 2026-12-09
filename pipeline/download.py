"""Download the public source files into a raw folder.

  python pipeline/download.py --out data/raw

BLS asks automated clients to identify themselves, so pass --contact with an
email address. If a site still refuses the request, open the URL in a browser
and save the file into the same folder; build_dataset.py only needs the files.
"""

from __future__ import annotations

import argparse
import csv
import io
import urllib.request
import zipfile
from pathlib import Path

SOURCES = {
    "oesm25ma.zip": "https://www.bls.gov/oes/special-requests/oesm25ma.zip",
    "oesm25nat.zip": "https://www.bls.gov/oes/special-requests/oesm25nat.zip",
    "MARPP.zip": "https://apps.bea.gov/regional/zip/MARPP.zip",
    "Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv":
        "https://files.zillowstatic.com/research/public_csvs/zhvi/Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv",
    "Metro_zori_uc_sfrcondomfr_sm_month.csv":
        "https://files.zillowstatic.com/research/public_csvs/zori/Metro_zori_uc_sfrcondomfr_sm_month.csv",
}
GAZETTEER = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cbsa_national.zip"


def fetch(url: str, contact: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": f"wheretolive data refresh ({contact})"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def centroids(contact: str, out: Path) -> None:
    """Rebuild pipeline/cbsa_centroids.csv from the Census Gazetteer."""
    raw = fetch(GAZETTEER, contact)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if n.endswith(".txt"))
        text = z.read(name).decode("latin-1")
    rows = list(csv.reader(io.StringIO(text), delimiter="\t"))
    head = [h.strip() for h in rows[0]]
    i, la, lo = head.index("GEOID"), head.index("INTPTLAT"), head.index("INTPTLONG")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cbsa", "lat", "lon"])
        for r in sorted(rows[1:], key=lambda r: r[i]):
            w.writerow([r[i].strip(), f"{float(r[la]):.4f}", f"{float(r[lo]):.4f}"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/raw"))
    ap.add_argument("--contact", required=True, help="email address sent in the User-Agent header")
    ap.add_argument("--centroids", action="store_true", help="also rebuild pipeline/cbsa_centroids.csv")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        path = args.out / name
        print(f"downloading {url}")
        path.write_bytes(fetch(url, args.contact))
    if args.centroids:
        centroids(args.contact, Path(__file__).with_name("cbsa_centroids.csv"))


if __name__ == "__main__":
    main()
