"""Property tax rates by metro and the current 30-year mortgage rate.

  python pipeline/fetch_housing.py                # both
  python pipeline/fetch_housing.py --rate-only    # monthly refresh of the mortgage rate

Property tax comes from the Census Bureau's ACS 5-year table-based summary
files: B25103 (median real estate taxes paid) and B25077 (median value of
owner-occupied homes), metro rows only. The effective rate is their ratio.
ACS reports taxes of $10,000 or more as 10,001, so those metros are flagged.

The mortgage rate is Freddie Mac's weekly 30-year fixed average, read from
FRED series MORTGAGE30US.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from download import fetch  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "src" / "wheretolive" / "data"
ACS_YEAR = 2024
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF/data/5YRData/acsdt5y{y}-{t}.dat"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US"
TOP_CODE = 10001


def metro_column(table: str, column: str, contact: str) -> dict[str, int]:
    text = fetch(ACS.format(y=ACS_YEAR, t=table), contact).decode("utf-8")
    lines = text.splitlines()
    head = lines[0].split("|")
    gi, ci = head.index("GEO_ID"), head.index(column)
    out = {}
    for line in lines[1:]:
        if line.startswith("310M7"):  # metropolitan statistical areas
            cells = line.split("|")
            out[cells[gi][-5:]] = int(cells[ci])
    return out


def property_taxes(contact: str) -> None:
    tax = metro_column("b25103", "B25103_E001", contact)
    value = metro_column("b25077", "B25077_E001", contact)
    metros = [r["cbsa"] for r in csv.DictReader(open(DATA / "metros.csv"))]
    with open(DATA / "property_tax.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cbsa", "median_property_tax", "median_owner_home_value", "property_tax_topcoded"])
        for cbsa in sorted(metros):
            t, v = tax.get(cbsa), value.get(cbsa)
            w.writerow([cbsa, t, v, t is not None and t >= TOP_CODE])


def mortgage_rate(contact: str) -> None:
    rows = list(csv.DictReader(io.StringIO(fetch(FRED, contact).decode("utf-8"))))
    rows = [r for r in rows if r.get("MORTGAGE30US") not in (None, "", ".")]
    latest = rows[-1]
    date_key = next(k for k in latest if k != "MORTGAGE30US")
    path = DATA / "housing.json"
    housing = json.loads(path.read_text())
    housing.update(mortgage_rate_30y=round(float(latest["MORTGAGE30US"]) / 100, 4), as_of=latest[date_key])
    path.write_text(json.dumps(housing, indent=2) + "\n")
    print(json.dumps({"mortgage_rate_30y": housing["mortgage_rate_30y"], "as_of": housing["as_of"]}))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate-only", action="store_true")
    ap.add_argument("--contact", default="github-actions", help="sent in the User-Agent header")
    args = ap.parse_args()
    if not args.rate_only:
        property_taxes(args.contact)
    mortgage_rate(args.contact)


if __name__ == "__main__":
    main()
