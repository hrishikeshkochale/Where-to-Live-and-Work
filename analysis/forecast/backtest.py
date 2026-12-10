"""Can recent pay trends forecast a metro's pay three years out?

  python analysis/forecast/backtest.py

Uses the app's pay history (BLS OEWS, May 2021 to May 2025) for all occupations
combined and 41 occupations: the 40 largest and the five featured ones. Each method makes
forecasts from the data available at the time and is scored against what BLS
later published. Writes results.md and methods.png here, and
src/wheretolive/data/forecast.json with the national pace and the ranges the
app shows around its projection.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from wheretolive import dataset as data  # noqa: E402

HERE = Path(__file__).parent
APP_DATA = Path(data.__file__).parent / "data"
ALL = "00-0000"
SIZE_EDGES = (1_000, 10_000)
SIZE_LABELS = ("under 1,000 jobs", "1,000 to 9,999 jobs", "10,000 jobs or more")
WINDOWS = [  # (first year of history, forecast origin, target year)
    (2021, 2023, 2024), (2022, 2024, 2025), (2021, 2023, 2025), (2021, 2022, 2025),
]
METHODS = {
    "No change": "Today's median, unchanged",
    "National pace, all jobs": "Today's median grown at the growth of the U.S. median for all occupations",
    "National pace, typical job": "Today's median grown at the average growth of U.S. occupation medians",
    "National pace, this occupation": "Today's median grown at the national growth of this occupation",
    "Local trend, this occupation": "Today's median grown at its own recent growth in this metro",
    "Occupation pace plus local wage trend": "Occupation's national growth plus the metro's lead over U.S. growth",
}


def typical_growth(start: int, end: int) -> float:
    """Average yearly growth of U.S. occupation medians, weighted by jobs at the start."""
    n = data.national_history()
    n = n[n["soc"] != ALL]
    med = n.pivot_table(index="soc", columns="year", values="median")
    jobs = n.pivot_table(index="soc", columns="year", values="jobs")
    g = np.log(med[end] / med[start]) / (end - start)
    ok = g.notna() & jobs[start].notna()
    return float(np.average(g[ok], weights=jobs[start][ok]))


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    hist = data.pay_history()
    # comparisons across the 2024 delineation change only for metros with unchanged codes
    hist = hist[~hist["boundary_changed"]]
    med = hist.pivot_table(index=["cbsa", "soc"], columns="year", values="median")
    jobs = hist.pivot_table(index=["cbsa", "soc"], columns="year", values="jobs")
    nat = data.national_history().pivot_table(index="soc", columns="year", values="median")
    metro_all = med.xs(ALL, level="soc")
    return med, jobs, nat, metro_all


def forecasts(med, nat, metro_all, start: int, origin: int, target: int) -> tuple[pd.DataFrame, dict]:
    d = med[[start, origin, target]].dropna()
    d = d[d.index.get_level_values("soc") != ALL]
    socs, cbsas = d.index.get_level_values("soc"), d.index.get_level_values("cbsa")
    yrs, h = origin - start, target - origin
    g_all = np.log(nat.at[ALL, origin] / nat.at[ALL, start]) / yrs
    g_occ = (np.log(nat[origin] / nat[start]) / yrs).reindex(socs).to_numpy()
    g_own = (np.log(d[origin] / d[start]) / yrs).to_numpy()
    g_metro = (np.log(metro_all[origin] / metro_all[start]) / yrs).reindex(cbsas).to_numpy() - g_all
    growth = {
        "No change": 0.0,
        "National pace, all jobs": g_all,
        "National pace, typical job": typical_growth(start, origin),
        "National pace, this occupation": g_occ,
        "Local trend, this occupation": g_own,
        "Occupation pace plus local wage trend": g_occ + g_metro,
    }
    out = pd.DataFrame({k: d[origin].to_numpy() * np.exp(h * g) for k, g in growth.items()}, index=d.index)
    out["actual"] = d[target].to_numpy()
    return out, {"h": h, "start": start, "origin": origin, "target": target}


def score(fc: pd.DataFrame, weights: np.ndarray) -> pd.DataFrame:
    socs = fc.index.get_level_values("soc")
    rows = {}
    for k in METHODS:
        e = np.log(fc[k] / fc["actual"]).to_numpy()
        # error in where the metro lands relative to other metros for the same occupation
        centre = pd.Series(e * weights).groupby(socs).transform("sum") / pd.Series(weights).groupby(socs).transform(
            "sum")
        rows[k] = {"level": 100 * np.average(np.abs(e), weights=weights),
                   "relative": 100 * np.average(np.abs(e - centre.to_numpy()), weights=weights),
                   "bias": 100 * np.average(e, weights=weights)}
    return pd.DataFrame(rows).T


def size_class(jobs: pd.Series) -> pd.Series:
    return pd.cut(jobs, [-np.inf, *SIZE_EDGES, np.inf], right=False, labels=SIZE_LABELS)


def ranges(med, jobs, nat) -> dict:
    """10th and 90th percentile outcomes of the chosen method, given the national pace that actually happened."""
    out = {}
    years = sorted(med.columns)
    for h in (1, 2, 3):
        errs = []
        for origin in years:
            target = origin + h
            if target not in med.columns:
                continue
            d = med[[origin, target]].dropna()
            d = d[d.index.get_level_values("soc") != ALL]
            pace = np.exp(typical_growth(origin, target) * h)
            e = np.log(d[target] / (d[origin] * pace))
            errs.append(pd.DataFrame({"e": e, "size": size_class(jobs[origin].reindex(d.index))}))
        e = pd.concat(errs)
        out[str(h)] = {lab: [round(float(np.expm1(g["e"].quantile(q))), 4) for q in (0.1, 0.9)] + [int(len(g))]
                       for lab, g in e.groupby("size", observed=True)}
    return out


def persistence(nat: pd.DataFrame) -> float:
    """Rank correlation of U.S. median growth by occupation, 2021 to 2023 against 2023 to 2025."""
    a = np.log(nat[2023] / nat[2021])
    b = np.log(nat[2025] / nat[2023])
    ok = a.notna() & b.notna() & (nat.index != ALL)
    return float(a[ok].corr(b[ok], method="spearman"))


SHOWN = {
    "National pace, typical job": "Today's pay, grown at a national pace",
    "Local trend, this occupation": "Local trend for the occupation",
    "Occupation pace plus local wage trend": "Occupation's pace plus the metro's wage trend",
}


def chart(results: list[pd.DataFrame], path: Path) -> None:
    by_h = {}
    for r in results:
        h = int(r["h"].iloc[0])
        by_h.setdefault(h, []).append(r["relative"])
    rel = pd.DataFrame({h: pd.concat(v, axis=1).mean(axis=1) for h, v in sorted(by_h.items())})
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=150)
    colors = ["#2370cd", "#ec4647", "#f39c34"]
    width = 0.26
    x = np.arange(rel.shape[1])
    for i, (k, label) in enumerate(SHOWN.items()):
        vals = rel.loc[k].to_numpy()
        bars = ax.bar(x + (i - 1) * (width + 0.02), vals, width, color=colors[i], label=label)
        for b, v in zip(bars, vals, strict=True):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.2, f"{v:.1f}%", ha="center", fontsize=8, color="#191919")
    ax.set_xticks(x, [f"{h} year{'s' if h > 1 else ''} ahead" for h in rel.columns])
    ax.set_ylabel("Mean absolute error relative to\nother metros, % (weighted by jobs)", color="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("Recent local pay trends make forecasts of a metro's pay worse, not better", loc="left",
                 fontsize=12, color="#191919")
    fig.text(0.01, 0.01, "Backtests on BLS OEWS May 2021 to May 2025: 41 occupations across 360 metros. Each "
             "occupation's average error is removed first.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    med, jobs, nat, metro_all = load()
    results = []
    for start, origin, target in WINDOWS:
        fc, meta = forecasts(med, nat, metro_all, start, origin, target)
        w = jobs[origin].reindex(fc.index).fillna(0).to_numpy()
        s = score(fc, w)
        s["window"] = f"history {start} to {origin}, forecast {target} ({meta['h']} year{'s' if meta['h'] > 1 else ''})"
        s["pairs"] = len(fc)
        s["h"] = meta["h"]
        results.append(s)
    chart(results, HERE / "methods.png")

    g_all = float(np.log(nat.at[ALL, 2025] / nat.at[ALL, 2021]) / 4)
    g_typ = typical_growth(2023, 2025)  # the backtests use the last two years, as the app does
    rng = ranges(med, jobs, nat)
    rho = persistence(nat)
    (APP_DATA / "forecast.json").write_text(json.dumps({
        "base_year": 2025,
        "national_growth": round(float(np.expm1(g_typ)), 5),
        "growth_period": "2023-2025",
        "size_edges": list(SIZE_EDGES),
        "size_labels": list(SIZE_LABELS),
        "ranges": rng,
        "note": "ranges are 10th and 90th percentile outcomes around the national pace, by metro jobs in the "
                "occupation; written by analysis/forecast/backtest.py",
    }, indent=2) + "\n")

    lines = ["# Results", "", "Mean absolute error of each method in percent, weighted by jobs. *Level* compares the "
             "forecast with the published median. *Relative* first removes each occupation's average error, so it "
             "measures how well a method places a metro against other metros for the same job. Metros whose "
             "boundaries changed in 2024 are left out.", ""]
    for r in results:
        lines += [f"## {r['window'].iloc[0]}, {r['pairs'].iloc[0]:,} metro and occupation pairs", "",
                  "| Method | Level | Relative | Bias |", "|---|---|---|---|"]
        lines += [f"| {k} | {row['level']:.1f} | {row['relative']:.1f} | {row['bias']:+.1f} |"
                  for k, row in r.iterrows()]
        lines.append("")
    lines += ["## Range around the national pace", "",
              "10th to 90th percentile of published medians around today's median grown at the typical job's pace "
              "that actually happened, all year pairs from 2021 to 2025.", "",
              "| Years ahead | " + " | ".join(SIZE_LABELS) + " |", "|---|---|---|---|"]
    for h, by in rng.items():
        cells = [f"{by[lab][0]:+.1%} to {by[lab][1]:+.1%} ({by[lab][2]:,})" for lab in SIZE_LABELS]
        lines.append(f"| {h} | " + " | ".join(cells) + " |")
    g_typ_4 = typical_growth(2021, 2025)
    lines += ["", f"The U.S. median for a typical occupation (job-weighted average across occupations) grew "
              f"{np.expm1(g_typ_4):.2%} a year from May 2021 to May 2025 and {np.expm1(g_typ):.2%} a year from May "
              f"2023 to May 2025, the pace the app projects forward. The median of all workers grew "
              f"{np.expm1(g_all):.2%} a year from 2021 to 2025, held down by a shift of jobs toward lower paid "
              "occupations.", "",
              f"Rank correlation of national median growth by occupation, 2021 to 2023 against 2023 to 2025: "
              f"{rho:+.2f} across {int(nat.index.size - 1)} occupations.", ""]
    (HERE / "results.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
