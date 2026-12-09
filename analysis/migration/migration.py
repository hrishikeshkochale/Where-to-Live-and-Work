"""Do Americans move toward metros where pay goes further?

Joins IRS county-to-county migration (tax years 2022 to 2023 and 2023 to 2024)
to metros, then relates each metro's net domestic migration rate to what a
median worker takes home after 2026 taxes and local prices.

  python analysis/migration/migration.py

Inputs in analysis/migration/data (rebuild with pipeline/build_migration.py):
  irs_county_migration_summary.csv  county totals from the IRS SOI files
  cbsa_counties_2023.csv            OMB July 2023 county to metro delineation
  oews_all_occupations_2025.csv     BLS OEWS May 2025, all occupations, by metro
Outputs: results.md, metro_migration.csv and net_migration_vs_real_pay.png.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.formula.api as smf  # noqa: E402

sys.path.insert(0, str(Path(__file__).parents[2] / "pipeline"))
from build_migration import metro_rates  # noqa: E402

from wheretolive import costs  # noqa: E402
from wheretolive import dataset as data  # noqa: E402
from wheretolive.taxes import taxes  # noqa: E402

HERE = Path(__file__).parent

REGIONS = {
    "Northeast": "CT ME MA NH RI VT NJ NY PA",
    "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX",
    "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA",
}
REGION_OF = {st: r for r, states in REGIONS.items() for st in states.split()}


def metro_migration() -> pd.DataFrame:
    summary = pd.read_csv(HERE / "data" / "irs_county_migration_summary.csv", dtype={"year": str, "fips": str})
    xwalk = pd.read_csv(HERE / "data" / "cbsa_counties_2023.csv", dtype=str)
    return metro_rates(summary, xwalk).rename(columns={"residents": "population"})


def build_frame() -> pd.DataFrame:
    m = data.metros().reset_index(drop=True).drop(columns=["net_migration_rate", "net_migrants"])
    pay = pd.read_csv(HERE / "data" / "oews_all_occupations_2025.csv", dtype={"cbsa": str})
    df = m.merge(pay, on="cbsa").merge(metro_migration(), on="cbsa")
    df["price_index"] = costs.price_index("current").reindex(df["cbsa"]).to_numpy()
    df["take_home"] = [taxes(float(s), st, "single", cbsa=c, local_state=st).take_home
                       for s, st, c in zip(df["all_median"], df["state"], df["cbsa"], strict=True)]
    df["real_take_home"] = df["take_home"] / (df["price_index"] / 100)
    df["rent_share"] = df["rent"] * 12 / df["all_median"]
    df["region"] = df["state"].map(REGION_OF)
    df["net_pct"] = df["net_migration_rate"] * 100
    at_100k = [taxes(100_000.0, st, "single", cbsa=c, local_state=st) for st, c in zip(df["state"], df["cbsa"],
                                                                                      strict=True)]
    df["state_local_tax_pct"] = [(t.state + t.local) / 1_000 for t in at_100k]  # percent of a 100k salary
    df["log_price_to_income"] = np.log(df["home_value"] / df["all_median"])
    for c in ("real_take_home", "all_median", "price_index", "all_jobs", "population"):
        df[f"log_{c}"] = np.log(df[c])
    return df


MODELS = {
    "Real take-home pay only": "net_pct ~ log_real_take_home",
    "Nominal pay and prices separately": "net_pct ~ log_all_median + log_price_index",
    "State and local income tax only": "net_pct ~ state_local_tax_pct",
    "All together, with metro size and region": (
        "net_pct ~ log_real_take_home + state_local_tax_pct + log_price_to_income + log_all_jobs + C(region)"),
}
TERMS = {
    "log_real_take_home": ("Real take-home pay of the median worker", "per 10% higher", 0.1),
    "log_all_median": ("Nominal median pay", "per 10% higher", 0.1),
    "log_price_index": ("Price level", "per 10% higher", 0.1),
    "state_local_tax_pct": ("State and local income tax on $100,000", "per percentage point", 1.0),
    "log_price_to_income": ("Home price to median pay", "per 10% higher", 0.1),
    "C(region)[T.South]": ("South (versus Midwest)", "", 1.0),
}


def fit(df: pd.DataFrame) -> dict[str, object]:
    frame = df.dropna(subset=["log_price_to_income"])
    return {name: smf.ols(f, data=frame).fit(cov_type="HC1") for name, f in MODELS.items()}


def fmt(res, term: str, scale: float) -> str:
    if term not in res.params:
        return ""
    b, se, p = res.params[term] * scale, res.bse[term] * scale, res.pvalues[term]
    stars = "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.10 else ""
    return f"{b:+.2f}{stars} ({se:.2f})"


# Labeled metros and label offsets in points, left panel then right panel
LABELS = (
    {"New York": (22, -12), "Los Angeles": (8, -30), "Chicago": (-12, -18), "Dallas": (-14, 16),
     "Houston": (16, 12), "Miami": (-8, 16), "San Francisco": (12, -12), "Boston": (-10, -20),
     "Austin": (12, 14), "Seattle": (12, 10)},
    {"New York": (-12, -14), "Los Angeles": (-14, -16), "Chicago": (-14, -26), "Dallas": (14, 16),
     "Houston": (14, -2), "Miami": (14, -10), "San Francisco": (14, -20), "Boston": (-14, 14),
     "Austin": (14, 26), "Seattle": (14, -22)},
)


def chart(df: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.4), dpi=150, sharey=True)
    size = 8 + 220 * (df["population"] / df["population"].max()) ** 0.6
    colors = np.where(df["net_pct"] >= 0, "#2370cd", "#ec4647")
    panels = [("real_take_home", "Take-home pay of the median worker, U.S. average prices", True),
              ("state_local_tax_pct", "State and local income tax on a $100,000 salary, %", False)]
    for ax, (col, xlabel, log_fit), offsets in zip(axes, panels, LABELS, strict=True):
        ax.scatter(df[col], df["net_pct"], s=size, c=colors, alpha=0.5, edgecolors="white", linewidths=0.8)
        xs = np.linspace(df[col].min(), df[col].max(), 50)
        xv = np.log(df[col]) if log_fit else df[col]
        b = np.polyfit(xv, df["net_pct"], 1)
        ax.plot(xs, b[0] * (np.log(xs) if log_fit else xs) + b[1], color="#191919", linewidth=1.5)
        for name, (dx, dy) in offsets.items():
            r = df[df["name"].str.split(",").str[0].str.split("-").str[0] == name].iloc[0]
            ax.annotate(name, (r[col], r["net_pct"]), fontsize=7.5, color="#191919", xytext=(dx, dy),
                        textcoords="offset points", ha="left" if dx >= 0 else "right", va="center",
                        arrowprops={"arrowstyle": "-", "color": "#898989", "linewidth": 0.6})
        ax.axhline(0, color="#c2c2c2", linewidth=1)
        ax.set_xlabel(xlabel, color="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
        ax.set_axisbelow(True)
    axes[0].xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v / 1000:.0f}k"))
    axes[0].set_ylabel("Net domestic migration, % of residents per year", color="#666666")
    fig.suptitle("Metros gaining residents have lower income taxes, not higher real pay", x=0.01, ha="left",
                 fontsize=13, color="#191919")
    fig.text(0.01, 0.01, "387 metros. IRS migration data, tax years 2022 to 2024; BLS OEWS May 2025; BEA and Zillow "
             "prices; 2026 taxes. Bubble size: residents; blue: net inflow, red: net outflow.", fontsize=7.5,
             color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    df = build_frame()
    res = fit(df)
    chart(df, HERE / "net_migration_vs_real_pay.png")
    keep = ["cbsa", "name", "population", "net_migration_rate", "net_migrants", "in_agi_per_return",
            "out_agi_per_return", "all_median", "take_home", "price_index", "real_take_home",
            "state_local_tax_pct"]
    table = df[keep].rename(columns={"population": "irs_residents"}).sort_values("net_migration_rate",
                                                                                 ascending=False)
    for c in ("in_agi_per_return", "out_agi_per_return", "take_home", "real_take_home"):
        table[c] = table[c].round().astype("Int64")
    table = table.round({"net_migration_rate": 5, "price_index": 2, "state_local_tax_pct": 2})
    table.to_csv(HERE / "metro_migration.csv", index=False)
    names = list(res)
    header = "| | " + " | ".join(f"({i + 1})" for i in range(len(names))) + " |"
    lines = [
        "# Results",
        "",
        f"{len(df)} metros; the {len(df) - int(res[names[0]].nobs)} without a Zillow home value drop out of the "
        "models. Outcome: net domestic migration as a percent of population per year, averaged over tax "
        "years 2022 to 2023 and 2023 to 2024. Ordinary least squares with robust (HC1) standard errors in "
        "parentheses; * p < 0.10, ** p < 0.05, *** p < 0.01.",
        "",
        "Models: " + "; ".join(f"({i + 1}) {n.lower()}" for i, n in enumerate(names)) + ".",
        "",
        header,
        "|---" * (len(names) + 1) + "|",
    ]
    for term, (label, unit, scale) in TERMS.items():
        cells = " | ".join(fmt(res[n], term, scale) for n in names)
        lines.append(f"| {label}{', ' + unit if unit else ''} | {cells} |")
    lines.append("| R squared | " + " | ".join(f"{res[n].rsquared:.2f}" for n in names) + " |")
    lines.append("| Metros | " + " | ".join(f"{int(res[n].nobs)}" for n in names) + " |")
    rho = df[["net_pct", "real_take_home"]].corr(method="spearman").iloc[0, 1]
    rho_tax = df[["net_pct", "state_local_tax_pct"]].corr(method="spearman").iloc[0, 1]
    full = MODELS[names[-1]]
    frame = df.dropna(subset=["log_price_to_income"])
    checks = {
        "All metros (model 4)": smf.ols(full, data=frame).fit(cov_type="HC1"),
        "Without Florida": smf.ols(full, data=frame[frame["state"] != "FL"]).fit(cov_type="HC1"),
        "Without Florida, Arizona and South Carolina": smf.ols(
            full, data=frame[~frame["state"].isin(["FL", "AZ", "SC"])]).fit(cov_type="HC1"),
        "Metros with 250,000 or more residents": smf.ols(
            full, data=frame[frame["population"] >= 250_000]).fit(cov_type="HC1"),
        "Weighted by residents": smf.wls(full, data=frame, weights=frame["population"]).fit(cov_type="HC1"),
    }
    lines += [
        "",
        "## Robustness of model 4",
        "",
        "| Sample | Real take-home pay, per 10% | State and local tax, per point | Metros |",
        "|---|---|---|---|",
    ]
    lines += [f"| {k} | {fmt(r, 'log_real_take_home', 0.1)} | {fmt(r, 'state_local_tax_pct', 1.0)} | "
              f"{int(r.nobs)} |" for k, r in checks.items()]
    top = df.nlargest(8, "net_migration_rate")
    bottom = df.nsmallest(8, "net_migration_rate")
    lines += [
        "",
        f"Spearman rank correlation with net migration: real take-home pay {rho:+.2f}; state and local income tax "
        f"{rho_tax:+.2f}.",
        "",
        "Fastest growing by net domestic migration: " + "; ".join(
            f"{r['name']} ({r['net_pct']:+.1f}%)" for _, r in top.iterrows()) + ".",
        "",
        "Fastest shrinking: " + "; ".join(f"{r['name']} ({r['net_pct']:+.1f}%)" for _, r in bottom.iterrows()) + ".",
        "",
    ]
    (HERE / "results.md").write_text("\n".join(lines))
    print("\n".join(lines))



if __name__ == "__main__":
    main()
