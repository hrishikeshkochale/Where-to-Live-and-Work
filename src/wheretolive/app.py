"""Streamlit app: streamlit run src/wheretolive/app.py"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from wheretolive import compare, costs
from wheretolive import dataset as data
from wheretolive.taxes import params as tax_params

st.set_page_config(page_title="Where to live and work", layout="wide")

BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DIVERGING = [[0.0, "#ec4647"], [0.5, "#efefef"], [1.0, "#1757ac"]]
INK, INK_2, GRID = "#191919", "#666666", "#e7e7e7"
SORTS = {
    "Balanced score": "score",
    "Take home pay in U.S. average prices": "real_take_home",
    "Median pay": "p50",
    "Number of jobs": "jobs",
    "Job concentration (location quotient)": "lq",
    "Lowest rent share of median pay": "rent_to_income",
    "Lowest home price to median pay": "price_to_income",
}


def money(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"${x:,.0f}"


@st.cache_data
def metro_options() -> pd.DataFrame:
    return data.metros().sort_values("total_jobs", ascending=False)[["cbsa", "name", "state_list"]]


@st.cache_data
def occupation_options() -> pd.DataFrame:
    return data.occupations()[["soc", "title", "us_median", "metros"]]


@st.cache_data
def ranked(soc: str, status: str, local: bool, method: str, min_jobs: int, weights: tuple) -> pd.DataFrame:
    return compare.rank_metros(soc, by="score", status=status, include_local=local, method=method,
                               min_jobs=min_jobs, weights=dict(weights))


@st.cache_data
def personal(salary: float, origin: str, soc: str, status: str, origin_state: str, local: bool,
             method: str, min_jobs: int) -> pd.DataFrame:
    return compare.personal_table(salary, origin, soc, status, origin_state, include_local=local,
                                  method=method, min_jobs=min_jobs)


def metro_picker(label: str, default: str, key: str) -> tuple[str, str]:
    opts = metro_options()
    names = opts["name"].tolist()
    name = st.selectbox(label, names, index=names.index(default), key=key)
    row = opts[opts["name"].eq(name)].iloc[0]
    states = list(row["state_list"])
    principal = data.metros().at[row["cbsa"], "state"]
    if len(states) == 1:
        return row["cbsa"], states[0]
    state = st.radio(f"Live in which part of {name.split(',')[0]}?", states,
                     index=states.index(principal), horizontal=True, key=f"{key}_state")
    return row["cbsa"], state


def us_map(df: pd.DataFrame, color: str, title: str, diverging: bool = False) -> go.Figure:
    size = df["jobs"].astype(float).clip(lower=50) ** 0.5
    size = 6 + 30 * (size - size.min()) / max(size.max() - size.min(), 1)
    vals = df[color].astype(float)
    marker = dict(size=size, color=vals, line=dict(color="#ffffff", width=1), opacity=0.9,
                  colorbar=dict(title=dict(text=title, font=dict(color=INK_2)),
                                tickformat="+.0%" if diverging else "$,.0f"))
    if diverging:
        lim = float(vals.abs().quantile(0.95)) or 0.1
        marker.update(colorscale=DIVERGING, cmin=-lim, cmax=lim, cmid=0)
    else:
        marker.update(colorscale=[[i / (len(BLUE) - 1), c] for i, c in enumerate(BLUE)])
    shown = vals.map((lambda v: f"{v:+.0%}") if diverging else money)
    hover = df["name"] + "<br>" + title + ": " + shown + "<br>Jobs: " + df["jobs"].map(lambda v: f"{int(v):,}")
    fig = go.Figure(go.Scattergeo(lat=df["lat"], lon=df["lon"], mode="markers", marker=marker,
                                  text=hover, hoverinfo="text"))
    fig.update_geos(scope="usa", showland=True, landcolor="#f9f9f9", subunitcolor="#c2c2c2",
                    showlakes=False, bgcolor="rgba(0,0,0,0)")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=430, paper_bgcolor="rgba(0,0,0,0)")
    return fig


def pay_range_chart(row: pd.Series, needed: float, median_label: str) -> go.Figure:
    p10, p25, p50, p75, p90 = (float(row[c]) for c in ["p10", "p25", "p50", "p75", "p90"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[p10, p90], y=[0, 0], mode="lines", line=dict(color=BLUE[2], width=4),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[p25, p75], y=[0, 0], mode="lines", line=dict(color=BLUE[4], width=16),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[p50], y=[0], mode="markers", marker=dict(symbol="line-ns", size=26,
                             line=dict(width=3, color=INK)), name=median_label,
                             hovertemplate=f"{median_label}: %{{x:$,.0f}}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[needed], y=[0], mode="markers", marker=dict(symbol="diamond", size=16,
                             color="#f47230", line=dict(color="#ffffff", width=2)), name="Salary you need",
                             hovertemplate="Salary you need: %{x:$,.0f}<extra></extra>"))
    for x, label in [(p10, "10th"), (p25, "25th"), (p75, "75th"), (p90, "90th")]:
        fig.add_annotation(x=x, y=0, yshift=-24, text=label, showarrow=False, font=dict(color=INK_2, size=11))
    lo, hi = min(p10, needed) * 0.92, max(p90, needed) * 1.06
    fig.update_xaxes(range=[lo, hi], tickformat="$,.0f", showgrid=True, gridcolor=GRID, zeroline=False)
    fig.update_yaxes(visible=False, range=[-1, 1])
    fig.update_layout(height=170, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.25, x=0))
    return fig


# Sidebar ---------------------------------------------------------------------------------------
st.sidebar.header("Your situation")
occ = occupation_options()
featured = list(data.FEATURED.items())
choice = st.sidebar.radio("Profession", [t for _, t in featured] + ["Any other occupation"], index=0)
if choice == "Any other occupation":
    titles = occ["title"].tolist()
    start = "Financial and Investment Analysts"
    picked = st.sidebar.selectbox("Search 800+ occupations", titles,
                                  index=titles.index(start) if start in titles else 0)
    soc = occ[occ["title"].eq(picked)].index[0]
else:
    soc = next(code for code, t in featured if t == choice)
title = occ.at[soc, "title"]

status = st.sidebar.radio("Tax filing", ["single", "mfj"], horizontal=True,
                          format_func=lambda s: "Single" if s == "single" else "Married, one earner")
local = st.sidebar.checkbox("Include city and county income taxes", value=True,
                            help="Applied when you live in the principal city or county of a metro that levies one.")
method = st.sidebar.radio("Cost of living", ["current", "bea"],
                          format_func=lambda m: "BEA 2024, rents updated with Zillow" if m == "current"
                          else "BEA 2024 as published")
man = data.manifest()
st.sidebar.caption(f"Pay: BLS OEWS {man['oews']['release']}. Prices: BEA RPP {man['rpp']['year']}. "
                   f"Rents and home values: Zillow, {man['zillow']['rent']['month'][:7]}. Taxes: 2026 rules.")

st.title("Where to live and work")
st.write(f"Pay, taxes and prices for **{title}** across {len(data.metros())} U.S. metros.")

tab_compare, tab_rank, tab_stretch, tab_method = st.tabs(
    ["Compare two metros", "Rank metros", "Where my salary goes furthest", "Method and sources"])

# Compare ---------------------------------------------------------------------------------------
with tab_compare:
    c1, c2 = st.columns(2)
    with c1:
        origin, origin_state = metro_picker("I live in", "Chicago-Naperville-Elgin, IL-IN", "origin")
    with c2:
        dest, dest_state = metro_picker("I am thinking about", "Austin-Round Rock-San Marcos, TX", "dest")
    w = data.wages_for(soc)
    default_salary = int(round(float(w.at[origin, "p50"]), -3)) if origin in w.index else 80000
    salary = st.number_input("My salary today", min_value=10000, max_value=2_000_000, step=1000,
                             value=default_salary, key=f"salary_{soc}_{origin}")
    c = compare.equivalent_salary(salary, origin, dest, status, origin_state, dest_state, local, method)
    a, b = c.origin, c.destination
    st.metric(f"Salary that matches your life in {b.name}", money(b.salary), f"{c.salary_change:+.1%} versus today",
              delta_color="off")

    rows = [
        ("Cost of living (U.S. = 100)", f"{a.price_index:.1f}", f"{b.price_index:.1f}"),
        ("Gross salary", money(a.salary), money(b.salary)),
        ("Federal income tax", money(a.tax.federal), money(b.tax.federal)),
        ("Social Security and Medicare", money(a.tax.fica), money(b.tax.fica)),
        ("State income tax", f"{money(a.tax.state)} ({a.state})", f"{money(b.tax.state)} ({b.state})"),
        ("Local income tax", money(a.tax.local) + (f" ({a.local_place})" if a.local_place else ""),
         money(b.tax.local) + (f" ({b.local_place})" if b.local_place else "")),
        ("Take home pay", money(a.tax.take_home), money(b.tax.take_home)),
        ("Take home in U.S. average prices", money(a.real_take_home), money(b.real_take_home)),
    ]
    st.dataframe(pd.DataFrame(rows, columns=["", a.name, b.name]).set_index(""), use_container_width=True)

    st.subheader(f"How that salary compares with local pay for {title.lower()}")
    if dest in w.index:
        row = w.loc[dest]
        pctile = compare.pay_percentile(b.salary, row)
        lead = (f"The salary you need sits near the **{compare.ordinal(pctile)} percentile** of local pay. "
                if pctile else "")
        st.write(lead + f"Median pay there is **{money(row['p50'])}** across **{int(row['jobs']):,} jobs**.")
        st.plotly_chart(pay_range_chart(row, b.salary, "Local median"), use_container_width=True)
        if row["topcoded"]:
            st.caption("BLS reports some wages here only as $239,200 or more, so the top of this range may be higher.")
    else:
        st.info(f"BLS publishes no pay estimate for {title} in {b.name}.")

    m = data.metros()
    h1, h2, h3 = st.columns(3)
    rent_b = m.at[dest, "rent"]
    h1.metric(f"Typical rent, {b.name.split(',')[0]}", money(rent_b) + "/mo" if pd.notna(rent_b) else "n/a",
              None if pd.isna(m.at[origin, "rent"]) or pd.isna(rent_b)
              else f"{rent_b / m.at[origin, 'rent'] - 1:+.0%} versus {a.name.split(',')[0]}", delta_color="inverse")
    h2.metric("Typical home value", money(m.at[dest, "home_value"]),
              None if pd.isna(m.at[origin, "home_value"]) or pd.isna(m.at[dest, "home_value"])
              else f"{m.at[dest, 'home_value'] / m.at[origin, 'home_value'] - 1:+.0%}", delta_color="inverse")
    h3.metric("Rent as share of the salary you need",
              "n/a" if pd.isna(rent_b) else f"{rent_b * 12 / b.salary:.0%}")

# Rank ------------------------------------------------------------------------------------------
with tab_rank:
    r1, r2, r3 = st.columns([2, 1, 1])
    sort_label = r1.selectbox("Rank by", list(SORTS), index=0)
    min_jobs = r2.slider("Minimum jobs in the metro", 0, 5000, 500, step=100)
    top_n = r3.slider("Show top", 10, 100, 25, step=5)
    all_states = sorted({s for ss in data.metros()["state_list"] for s in ss})
    states = st.multiselect("Only metros in these states", all_states)
    with st.expander("Balanced score weights"):
        wc = st.columns(3)
        wp = wc[0].slider("Take home pay in local prices", 0.0, 1.0, 0.5, 0.05)
        wj = wc[1].slider("Number of jobs", 0.0, 1.0, 0.25, 0.05)
        wr = wc[2].slider("Low rent share", 0.0, 1.0, 0.25, 0.05)
    df = ranked(soc, status, local, method, min_jobs, (("pay", wp), ("jobs", wj), ("rent", wr)))
    if states:
        df = df[df["states"].str.split("-").map(lambda ss: bool(set(states) & set(ss)))]
    key = SORTS[sort_label]
    df = df.sort_values(key, ascending=key in {"rent_to_income", "price_to_income"}, na_position="last")
    if df.empty:
        st.warning("No metros match. Lower the minimum jobs or clear the state filter.")
    else:
        st.plotly_chart(us_map(df, "real_take_home", "Take home in U.S. prices"), use_container_width=True)
        show = df.head(top_n)
        table = pd.DataFrame({
            "Metro": show["name"],
            "Median pay": show["p50"].map(money),
            "Take home": show["take_home"].map(money),
            "Cost index": show["price_index"].map(lambda v: f"{v:.1f}"),
            "Take home in U.S. prices": show["real_take_home"].map(money),
            "Jobs": show["jobs"].map(lambda v: f"{int(v):,}"),
            "Concentration": show["lq"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.2f}"),
            "Rent share": show["rent_to_income"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"),
            "Score": show["score"].map(lambda v: f"{v:.1f}"),
        })
        table.index = range(1, len(table) + 1)
        st.dataframe(table, use_container_width=True, height=35 * (len(table) + 1) + 3)
        st.download_button("Download all rows as CSV", df.drop(columns=["lat", "lon"]).to_csv(index=False),
                           file_name=f"metros_{soc}.csv", mime="text/csv")

# Stretch ---------------------------------------------------------------------------------------
with tab_stretch:
    s1, s2 = st.columns(2)
    with s1:
        home, home_state = metro_picker("I live in", "Chicago-Naperville-Elgin, IL-IN", "home")
    w = data.wages_for(soc)
    with s2:
        base = int(round(float(w.at[home, "p50"]), -3)) if home in w.index else 80000
        my_salary = st.number_input("My salary today", 10000, 2_000_000, base, 1000, key=f"my_{soc}_{home}")
    min_jobs2 = st.slider("Minimum jobs in the metro", 0, 5000, 500, step=100, key="mj2")
    p = personal(float(my_salary), home, soc, status, home_state, local, method, min_jobs2)
    st.write(f"For each metro: the salary that keeps your current life, and how far the local median for "
             f"{title.lower()} sits above or below it. Blue means typical local pay beats what you need.")
    st.plotly_chart(us_map(p, "median_vs_needed", "Median vs need", diverging=True),
                    use_container_width=True)
    show = p.head(30)
    table = pd.DataFrame({
        "Metro": show["name"],
        "Salary you need": show["needed_salary"].map(money),
        "Local median": show["p50"].map(money),
        "Median vs need": show["median_vs_needed"].map(lambda v: f"{v:+.0%}"),
        "Need sits at percentile": show["needed_percentile"].map(lambda v: "n/a" if v is None or pd.isna(v)
                                                                   else f"{v:.0f}"),
        "Jobs": show["jobs"].map(lambda v: f"{int(v):,}"),
    })
    table.index = range(1, len(table) + 1)
    st.dataframe(table, use_container_width=True, height=35 * (len(table) + 1) + 3)

# Method ----------------------------------------------------------------------------------------
with tab_method:
    w8 = costs.implied_weights()
    st.markdown(f"""
**Same life, different city.** Your take home pay today, divided by your metro's cost of living index,
is the spending power to match. The app finds the gross salary in the other metro whose take home pay,
divided by that metro's index, is the same. The tax schedule is inverted numerically (bisection), so differences in
state and local tax are part of the answer.

**Pay.** BLS Occupational Employment and Wage Statistics, {man['oews']['release']}: median and
percentile annual wages, employment and location quotients for {man['oews']['occupations']} occupations
in {man['oews']['metros']} metros. Where BLS reports a wage only as $239,200 or more, the app uses
$239,200 (or the next lower percentile, if that is higher) and flags it.

**Cost of living.** BEA Regional Price Parities for {man['rpp']['year']} (U.S. = 100). The default
moves BEA's housing component forward with Zillow's Observed Rent Index through
{man['zillow']['rent']['month'][:7]}, using each metro's rent growth relative to the U.S. and a housing
weight of {costs.HOUSING_WEIGHT:.2f}. Fitting BEA's all items index on its four components gives weights of
{w8['goods']:.2f} goods, {w8['housing']:.2f} housing, {w8['utilities']:.2f} utilities and {w8['other']:.2f}
other services. Relative rent growth is clipped to plus or minus 10%.

**Taxes.** 2026 federal brackets and standard deduction (IRS Rev. Proc. 2025-32), Social Security wage
base of $184,500, Medicare and the Additional Medicare Tax, each state's 2026 brackets, standard deduction
and exemptions, and income taxes of the principal city or county for {len(tax_params()['local'])} metros. One earner
who takes the standard deduction.

**Housing.** Zillow Home Value Index (typical home, middle tier) and Zillow Observed Rent Index, metro level.

**Not modeled.** Itemized deductions, credits for children, Connecticut's benefit recapture,
Missouri's and Oregon's partial deductions for federal tax paid, local income taxes outside the listed
cities and counties, and households with two earners.
""")
