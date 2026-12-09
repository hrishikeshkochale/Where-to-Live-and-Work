"""Compare this project's tax engine with PolicyEngine US on a grid of cases.

PolicyEngine US is an open source microsimulation model of federal and state
tax law. Run in its own environment (it is a large dependency):

  python -m venv .venv-pe && .venv-pe/bin/pip install policyengine-us pandas
  .venv-pe/bin/pip install -e .
  .venv-pe/bin/python validation/policyengine_check.py

Writes validation/policyengine_results.csv and validation/summary.md.
"""

from __future__ import annotations

import importlib.metadata as md
from pathlib import Path

import numpy as np
import pandas as pd
from policyengine_us import Simulation

from wheretolive.taxes import params, taxes

YEAR = 2026
WAGES = np.arange(30_000, 400_001, 10_000)
OUT = Path(__file__).parent

# Local taxes PolicyEngine models, with the household inputs that switch them on.
LOCAL_CASES = {
    "35620": ("NY", {"in_nyc": True}, "nyc_income_tax"),
    "37980": ("PA", {}, "pa_philadelphia_wage_tax"),
    "12580": ("MD", {"county_str": "BALTIMORE_CITY_MD"}, "md_local_income_tax_before_credits"),
    "26900": ("IN", {"county_str": "MARION_COUNTY_IN"}, "in_county_tax"),
}


def situation(state: str, status: str, extra: dict | None = None, philadelphia: bool = False) -> dict:
    people = {"you": {"age": {YEAR: 35}}}
    axis = [{"name": "employment_income", "count": len(WAGES), "min": int(WAGES[0]), "max": int(WAGES[-1]),
             "period": YEAR}]
    if philadelphia:  # PolicyEngine takes Philadelphia wage tax inputs explicitly
        people["you"]["pa_philadelphia_wage_tax_resident"] = {YEAR: True}
        axis.append({**axis[0], "name": "pa_philadelphia_wage_tax_taxable_wages"})
    members = ["you"]
    if status == "mfj":
        people["spouse"] = {"age": {YEAR: 35}, "employment_income": {YEAR: 0}}
        members.append("spouse")
    household = {"members": members, "state_code": {YEAR: state}}
    for k, v in (extra or {}).items():
        household[k] = {YEAR: v}
    return {
        "people": people,
        "tax_units": {"tu": {"members": members}},
        "families": {"f": {"members": members}},
        "spm_units": {"s": {"members": members}},
        "marital_units": {"m": {"members": members}},
        "households": {"h": household},
        "axes": [axis],
    }


def tax_unit_values(sim: Simulation, var: str) -> np.ndarray:
    return np.asarray(sim.calculate(var, YEAR, map_to="tax_unit"), dtype=float)


def run_states() -> pd.DataFrame:
    rows = []
    for state in sorted(params()["states"]):
        for status in ("single", "mfj"):
            sim = Simulation(situation=situation(state, status))
            fed = tax_unit_values(sim, "income_tax")
            st = tax_unit_values(sim, "state_income_tax")
            pay = sum(tax_unit_values(sim, v) for v in
                      ("employee_social_security_tax", "employee_medicare_tax", "additional_medicare_tax"))
            for i, w in enumerate(WAGES):
                ours = taxes(float(w), state, status)
                rows.append({
                    "kind": "state", "jurisdiction": state, "status": status, "wages": float(w),
                    "federal_ours": ours.federal, "federal_pe": fed[i],
                    "fica_ours": ours.fica, "fica_pe": pay[i],
                    "state_ours": ours.state, "state_pe": st[i],
                })
    return pd.DataFrame(rows)


def run_locals() -> pd.DataFrame:
    rows = []
    for cbsa, (state, extra, var) in LOCAL_CASES.items():
        for status in ("single", "mfj"):
            sim = Simulation(situation=situation(state, status, extra, philadelphia=cbsa == "37980"))
            loc = tax_unit_values(sim, var)
            for i, w in enumerate(WAGES):
                ours = taxes(float(w), state, status, cbsa=cbsa, local_state=state)
                rows.append({"kind": "local", "jurisdiction": params()["local"][cbsa]["place"], "status": status,
                             "wages": float(w), "local_ours": ours.local, "local_pe": loc[i]})
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame, version: str) -> str:
    s = df[df["kind"].eq("state")]
    loc = df[df["kind"].eq("local")]

    def line(frame: pd.DataFrame, k: str) -> str:
        d = frame[f"{k}_diff"].abs()
        return (f"| {k.capitalize()} | {len(d):,} | ${d.mean():,.0f} | ${d.median():,.0f} | ${d.quantile(0.95):,.0f} "
                f"| {(d <= 25).mean():.0%} | {(d <= 100).mean():.0%} |")

    by_state = (s.assign(ad=s["state_diff"].abs())
                .groupby("jurisdiction")
                .agg(mean_abs=("ad", "mean"), max_abs=("ad", "max"), mean_diff=("state_diff", "mean"))
                .sort_values("mean_abs", ascending=False))
    worst = "\n".join(f"| {st} | ${r.mean_abs:,.0f} | ${r.max_abs:,.0f} | ${r.mean_diff:+,.0f} |"
                      for st, r in by_state.head(10).iterrows())
    locs = (loc.assign(ad=loc["local_diff"].abs()).groupby("jurisdiction")
            .agg(mean_abs=("ad", "mean"), max_abs=("ad", "max")))
    loc_rows = "\n".join(f"| {j} | ${r.mean_abs:,.0f} | ${r.max_abs:,.0f} |" for j, r in locs.iterrows())
    return f"""# Tax engine check against PolicyEngine US

Generated by `validation/policyengine_check.py` with policyengine-us {version}. Every state and DC, single
and married filing jointly with one earner, wages from $30,000 to $400,000 in $10,000 steps, tax year 2026.
Differences are this project minus PolicyEngine; full results are in `policyengine_results.csv`.

| Tax | Cases | Mean abs. difference | Median | 95th percentile | Within $25 | Within $100 |
|---|---|---|---|---|---|---|
{line(s, "federal")}
{line(s, "fica").replace("| Fica |", "| Social Security and Medicare |")}
{line(s, "state")}
{line(loc, "local")}

{(by_state["max_abs"] <= 25).sum()} of 51 state tax systems agree within $25 in every case.

## Largest remaining state differences

| State | Mean abs. | Max abs. | Mean signed |
|---|---|---|---|
{worst}

## Local income taxes

| Place | Mean abs. | Max abs. |
|---|---|---|
{loc_rows}
"""


def main() -> None:
    states = run_states()
    locals_ = run_locals()
    df = pd.concat([states, locals_], ignore_index=True)
    for k in ("federal", "fica", "state", "local"):
        df[f"{k}_diff"] = df[f"{k}_ours"] - df[f"{k}_pe"]
    df.to_csv(OUT / "policyengine_results.csv", index=False, float_format="%.2f")
    version = md.version("policyengine-us")
    (OUT / "summary.md").write_text(summarize(df, version))
    print(f"policyengine-us {version}, {len(df)} cases")


if __name__ == "__main__":
    main()
