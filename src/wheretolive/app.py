"""Streamlit app: streamlit run src/wheretolive/app.py"""

from __future__ import annotations

import sys
import threading
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Hosted copies (for example Streamlit Community Cloud) run this file without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wheretolive import reload as _reload  # noqa: E402

if _reload.reload_if_changed():  # a deploy changed code under a running app
    st.cache_data.clear()

from wheretolive import assistant, compare, costs, design, forecast, jobs  # noqa: E402
from wheretolive import dataset as data  # noqa: E402
from wheretolive.taxes import params as tax_params  # noqa: E402

st.set_page_config(page_title="Where to live and work", page_icon=str(Path(__file__).parent / "static" / "shield.png"),
                   layout="wide")
st.html(design.CSS)

INK, INK_2, GRID = design.INK, design.INK_2, "#D7DFD8"
SORTS = {
    "Balanced score": "score",
    "Take home pay in U.S. average prices": "real_take_home",
    "Median pay": "p50",
    "Number of jobs": "jobs",
    "Job concentration (location quotient)": "lq",
    "Lowest rent share of median pay": "rent_to_income",
    "Lowest home price to median pay": "price_to_income",
    "Net migration (people moving in)": "net_migration_rate",
}


def signed_pct(x) -> str:
    """+1.2% style, with no negative zero."""
    if x is None or pd.isna(x):
        return "n/a"
    return f"{0.0 if abs(x) < 0.0005 else x:+.1%}"


def money(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"${x:,.0f}"


def short(name: str) -> str:
    return name.split(",")[0]


city = design.city_name


def thousands(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"${x / 1000:,.0f}k"


STATIC = Path(__file__).parent / "static"
AVATARS = {"user": str(STATIC / "avatar_you.png"), "assistant": str(STATIC / "avatar_answer.png")}


def answer_error(e: Exception, on_host: bool) -> str:
    """Plain words for a failed Ask Claude request: what went wrong and what to do."""
    status, text = getattr(e, "status_code", None), str(e).lower()
    whose = "This site's" if on_host else "Your"
    if status == 401:
        return f"{whose} Anthropic API key was not accepted. " + (
            "Add your own key above, or try again later." if on_host else "Check the key and paste it again.")
    if "credit balance" in text or status == 402:
        return f"{whose} Anthropic account is out of credit. " + (
            "Add your own key above, or try again later." if on_host else "Add credit in the Anthropic Console.")
    if status == 429:
        return "Too many questions at once. Wait a minute and ask again."
    if status is not None and status >= 500:
        return "Claude is busy right now. Ask again in a minute."
    return "Claude could not be reached just now. Check your connection and ask again."


def notice(text: str) -> None:
    st.html(design.notice(text))


def show_table(show: pd.DataFrame, table: pd.DataFrame, highlight: str | None,
               html_columns: tuple[str, ...] = ()) -> None:
    """A ranking with a state shield on every row; highlight names the column the ranking follows."""
    states = data.metros().loc[show["cbsa"], "state"].tolist()
    st.html(design.ranking_table(table, show["name"].tolist(), states, highlight, html_columns=html_columns))


def show_sign(row: pd.Series, amount: str, note: str) -> None:
    """The top row of a ranking on a smaller guide sign."""
    st.html(design.sign(short(row["name"]), amount, note, data.metros().at[row["cbsa"], "state"], small=True))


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
def remote(salary: float, origin: str, status: str, origin_state: str, local: bool, method: str,
           min_metro_jobs: int) -> pd.DataFrame:
    return compare.remote_table(salary, origin, status, origin_state, include_local=local, method=method,
                                min_metro_jobs=min_metro_jobs)


@st.cache_data
def job_market(soc: str, level: str, min_jobs: int, origin: str | None, salary: float | None, status: str,
               origin_state: str | None, local: bool, method: str, sort: str) -> pd.DataFrame:
    return jobs.market(soc, level, min_jobs, None, origin, salary, status, origin_state, local, method, sort)


@st.cache_data
def homes(soc: str, down_share: float, rate: float, min_jobs: int) -> pd.DataFrame:
    return compare.home_table(soc, down_share=down_share, rate=rate, min_jobs=min_jobs)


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


def us_map(df: pd.DataFrame, color: str, title: str, diverging: bool = False, size_col: str = "jobs",
           size_label: str = "Jobs", ratio: bool = False) -> go.Figure:
    size = df[size_col].astype(float).clip(lower=50) ** 0.5
    size = 6 + 30 * (size - size.min()) / max(size.max() - size.min(), 1)
    vals = df[color].astype(float)
    marker = dict(size=size, color=vals, line=dict(color="#ffffff", width=1), opacity=0.92,
                  colorbar=dict(title=dict(text=title, font=dict(color=INK_2)),
                                tickformat="+.0%" if diverging else ".1f" if ratio else "$,.0f"))
    if diverging:
        lim = float(vals.abs().quantile(0.95)) or 0.1
        marker.update(colorscale=design.DIVERGING, cmin=-lim, cmax=lim, cmid=0)
    else:
        marker.update(colorscale=[[i / (len(design.GREENS) - 1), c] for i, c in enumerate(design.GREENS)])
    shown = vals.map((lambda v: f"{v:+.0%}") if diverging else (lambda v: f"{v:.2f}") if ratio else money)
    hover = (df["name"] + "<br>" + title + ": " + shown + f"<br>{size_label}: "
             + df[size_col].map(lambda v: f"{int(v):,}"))
    fig = go.Figure(go.Scattergeo(lat=df["lat"], lon=df["lon"], mode="markers", marker=marker,
                                  text=hover, hoverinfo="text"))
    fig.update_geos(scope="usa", showland=True, landcolor=design.LAND, subunitcolor="#ffffff", subunitwidth=1.5,
                    countrycolor="#ffffff", showlakes=True, lakecolor="#CFE0E6", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=430, paper_bgcolor="rgba(0,0,0,0)")
    return fig


def pay_range_chart(row: pd.Series, needed: float, median_label: str) -> go.Figure:
    p10, p25, p50, p75, p90 = (float(row[c]) for c in ["p10", "p25", "p50", "p75", "p90"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[p10, p90], y=[0, 0], mode="lines", line=dict(color=design.GREENS[2], width=4),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[p25, p75], y=[0, 0], mode="lines", line=dict(color=design.GREEN, width=16),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[p50], y=[0], mode="markers", marker=dict(symbol="line-ns", size=26,
                             line=dict(width=3, color=INK)), name=median_label,
                             hovertemplate=f"{median_label}: %{{x:$,.0f}}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[needed], y=[0], mode="markers", marker=dict(symbol="diamond", size=16,
                             color=design.RED, line=dict(color="#ffffff", width=2)), name="Salary you need",
                             hovertemplate="Salary you need: %{x:$,.0f}<extra></extra>"))
    for x, label in [(p10, "10th"), (p25, "25th"), (p75, "75th"), (p90, "90th")]:
        fig.add_annotation(x=x, y=0, yshift=-24, text=label, showarrow=False, font=dict(color=INK_2, size=11))
    lo, hi = min(p10, needed) * 0.92, max(p90, needed) * 1.06
    fig.update_xaxes(range=[lo, hi], tickformat="$,.0f", showgrid=True, gridcolor=GRID, zeroline=False)
    fig.update_yaxes(visible=False, range=[-1, 1])
    fig.update_layout(height=170, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.25, x=0))
    return fig


def offer_chart(row: pd.Series, low: float, high: float, floor: float | None) -> go.Figure:
    """Local pay from the 10th to 90th percentile, the range to ask for, and the salary that keeps your life."""
    p10, p25, p50, p75, p90 = (float(row[c]) for c in ["p10", "p25", "p50", "p75", "p90"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[p10, p90], y=[0, 0], mode="lines", line=dict(color=design.GREENS[2], width=4),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[low, high], y=[0, 0], mode="lines", line=dict(color=design.IBLUE, width=18),
                             name="Range to ask for",
                             hovertemplate="Range to ask for: %{x:$,.0f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[p50], y=[0], mode="markers", marker=dict(symbol="line-ns", size=26,
                             line=dict(width=3, color=INK)), name="Local median",
                             hovertemplate="Local median: %{x:$,.0f}<extra></extra>"))
    if floor is not None:
        fig.add_trace(go.Scatter(x=[floor], y=[0], mode="markers", marker=dict(symbol="diamond", size=16,
                                 color=design.RED, line=dict(color="#ffffff", width=2)),
                                 name="Keeps your current life",
                                 hovertemplate="Keeps your current life: %{x:$,.0f}<extra></extra>"))
    for x, label in [(p10, "10th"), (p25, "25th"), (p75, "75th"), (p90, "90th")]:
        fig.add_annotation(x=x, y=0, yshift=-26, text=label, showarrow=False, font=dict(color=INK_2, size=11))
    xs = [p10, p90, low, high] + ([floor] if floor is not None else [])
    fig.update_xaxes(range=[min(xs) * 0.92, max(xs) * 1.06], tickformat="$,.0f", showgrid=True, gridcolor=GRID,
                     zeroline=False)
    fig.update_yaxes(visible=False, range=[-1, 1])
    fig.update_layout(height=180, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.28, x=0))
    return fig


def outlook_chart(hist: pd.DataFrame | None, proj: forecast.Projection, place: str) -> go.Figure:
    fig = go.Figure()
    if hist is not None:
        fig.add_trace(go.Scatter(x=hist.index, y=hist["us"], mode="lines+markers", name="U.S. median",
                                 line=dict(color=INK_2, width=2, dash="dot"), marker=dict(size=7),
                                 hovertemplate="U.S., May %{x}: %{y:$,.0f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=hist.index, y=hist["metro"], mode="lines+markers", name=f"{place} median",
                                 line=dict(color=design.GREEN, width=3), marker=dict(size=8),
                                 hovertemplate=f"{place}, May %{{x}}: %{{y:$,.0f}}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[proj.base_year, proj.year], y=[proj.base, proj.median], mode="lines",
                             line=dict(color=design.GREEN, width=2, dash="dash"), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(
        x=[proj.year], y=[proj.median], mode="markers", name=f"May {proj.year} projection",
        marker=dict(color=design.GREEN, size=11, symbol="diamond", line=dict(color="#ffffff", width=2)),
        error_y=dict(type="data", symmetric=False, array=[proj.high - proj.median],
                     arrayminus=[proj.median - proj.low], color=design.GREENS[4], thickness=2, width=10),
        hovertemplate=(f"May {proj.year}: %{{y:$,.0f}}<br>likely range {money(proj.low)} to {money(proj.high)}"
                       "<extra></extra>")))
    fig.update_xaxes(dtick=1, showgrid=False, tickformat="d")
    fig.update_yaxes(tickformat="$,.0f", gridcolor=GRID, zeroline=False)
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.12, x=0),
                      hovermode="closest")
    return fig


def hosted_assistant() -> dict | None:
    """Settings for answering with the host's key, from Streamlit secrets, or None when no key is set."""
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
        if not key:
            return None
        return {"key": key,
                "model": st.secrets.get("ASSISTANT_MODEL", assistant.HOSTED_MODEL),
                "per_visit": int(st.secrets.get("ASSISTANT_QUESTIONS_PER_VISIT", 10)),
                "per_day": int(st.secrets.get("ASSISTANT_QUESTIONS_PER_DAY", 100))}
    except Exception:  # no secrets file
        return None


@st.cache_resource
def daily_usage() -> dict:
    """Questions answered with the host's key today, shared by every visitor of this server process."""
    return {"lock": threading.Lock(), "day": None, "count": 0}


def take_hosted_question(per_day: int) -> bool:
    u = daily_usage()
    with u["lock"]:
        today = date.today().isoformat()
        if u["day"] != today:
            u["day"], u["count"] = today, 0
        if u["count"] >= per_day:
            return False
        u["count"] += 1
        return True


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
                          format_func=lambda m: f"BEA {costs.rpp_year()}, rents updated with Zillow"
                          if m == "current" else f"BEA {costs.rpp_year()} as published")
man = data.manifest()
st.sidebar.caption(f"Pay: BLS OEWS {man['oews']['release']}. Prices: BEA RPP {man['rpp']['year']}. "
                   f"Rents and home values: Zillow, {man['zillow']['rent']['month'][:7]}. Taxes: 2026 rules.")

st.html(design.masthead(title, len(data.metros())))

tab_compare, tab_jobs, tab_rank, tab_stretch, tab_remote, tab_home, tab_ask, tab_method = st.tabs(
    ["Compare", "Job hunt", "Rank", "Where pay goes furthest", "Remote work", "Buy a home", "Ask Claude", "Method"])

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
    change = c.salary_change
    tab = "Same pay" if abs(change) < 0.0005 else f"{abs(change):.1%} {'more' if change > 0 else 'less'}"
    st.html(design.sign(short(b.name), money(b.salary),
                        f"buys the life {money(a.salary)} buys in {city(a.name)}, after taxes and local prices.",
                        b.state, tab=tab))

    def local_tax(side) -> str:
        return money(side.tax.local) + (f" ({side.local_place})" if side.local_place else " (none)")

    st.html(design.route_table(
        (city(a.name), a.state), (city(b.name), b.state),
        [("Cost of living, U.S. = 100", f"{a.price_index:.1f}", f"{b.price_index:.1f}"),
         ("Gross salary", money(a.salary), money(b.salary)),
         ("Federal income tax", money(a.tax.federal), money(b.tax.federal)),
         ("Social Security and Medicare", money(a.tax.fica), money(b.tax.fica)),
         ("State income tax", f"{money(a.tax.state)} ({a.state})", f"{money(b.tax.state)} ({b.state})"),
         ("City and county income tax", local_tax(a), local_tax(b)),
         ("Take home pay", money(a.tax.take_home), money(b.tax.take_home))],
        total=("Take home in U.S. prices", money(a.real_take_home), money(b.real_take_home))))

    st.subheader(f"How that salary compares with local pay for {title.lower()}")
    if dest in w.index:
        row = w.loc[dest]
        pctile = compare.pay_percentile(b.salary, row)
        lead = (f"The salary you need sits near the **{compare.ordinal(pctile)} percentile** of local pay. "
                if pctile else "")
        st.write(lead + f"Median pay there is **{money(row['p50'])}** across **{int(row['jobs']):,} jobs**.")
        st.plotly_chart(pay_range_chart(row, b.salary, "Local median"), width="stretch")
        if row["topcoded"]:
            st.caption("BLS reports some wages here only as $239,200 or more, so the top of this range may be higher.")
        offer = compare.rank_offer(c, soc, status, local, method)
        if offer is not None:
            st.markdown(
                f"**If you keep your pay rank.** Your salary sits {compare.rank_phrase(offer.match.percentile)} "
                f"for {title.lower()} in {a.name.split(',')[0]}. The same rank in {b.name.split(',')[0]} pays "
                f"about **{money(offer.match.salary)}**, which would change your spending power by "
                f"**{offer.vs_today:+.1%}**.")
            if offer.match.outside_published_range:
                st.caption("Your salary is outside the published 10th to 90th percentile range, so this scales "
                           "it by the ratio of the two metros' nearest published percentile.")
    else:
        notice(f"BLS publishes no pay estimate for {title} in {b.name}.")

    proj = forecast.project(dest, soc)
    if proj is not None:
        place = b.name.split(",")[0]
        st.subheader(f"Pay outlook for {title.lower()} in {place}")
        hist = forecast.history(dest, soc)
        st.plotly_chart(outlook_chart(hist, proj, place), width="stretch")
        st.write(f"If pay grows at the recent national pace for a typical job ({proj.pace:.1%} a year, May 2023 to "
                 f"May 2025), the median here would be about **{money(proj.median)}** by May {proj.year}, "
                 f"likely between {money(proj.low)} and {money(proj.high)}.")
        notes = ["Local pay trends are left out on purpose: in backtests on 2021 to 2025 data they made forecasts "
                 "worse. The range covers 80% of outcomes for metro and occupation pairs with "
                 f"{proj.size_label}, assuming the national pace holds."]
        if hist is None:
            notes.append("Year by year history covers the 40 largest occupations and the five featured ones.")
        elif hist["boundary_changed"].any():
            notes.append("BLS redrew this metro in 2024, so figures before 2024 cover a somewhat different area.")
        st.caption(" ".join(notes))
    outlook = forecast.job_outlook(soc)
    total = forecast.job_outlook("00-0000")
    if outlook is not None and total is not None:
        st.write(f"**Jobs nationally.** BLS projects U.S. employment of {title.lower()} to change by "
                 f"**{outlook['growth_pct']:+.1f}%** from 2025 to 2035 ({total['growth_pct']:+.1f}% for all "
                 f"occupations), with about {int(outlook['openings_per_year']):,} openings a year from growth and "
                 f"people leaving the occupation.")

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
    home_b = compare.home_cost(dest)
    if home_b is not None:
        rate_note = f"{home_b.rate:.2%} 30-year rate as of {data.housing()['as_of']}"
        st.caption(f"Buying the typical home in {b.name.split(',')[0]} with 20% down at the {rate_note}: about "
                   f"{money(home_b.monthly)} a month for mortgage and property tax, "
                   f"{home_b.monthly * 12 / b.salary:.0%} of the salary you need. See the Buy a home tab.")
    mig_a, mig_b = m.at[origin, "net_migration_rate"], m.at[dest, "net_migration_rate"]
    if pd.notna(mig_a) and pd.notna(mig_b):
        st.caption(f"Net domestic migration, tax years 2022 to 2024 (IRS): {b.name.split(',')[0]} "
                   f"{signed_pct(mig_b)} of residents a year, {a.name.split(',')[0]} {signed_pct(mig_a)}.")

# Job hunt --------------------------------------------------------------------------------------
with tab_jobs:
    st.write(f"Where the jobs for {title.lower()} are, and the pay to aim for at your level in each metro.")
    j1, j2, j3 = st.columns([1, 1, 1])
    level = j1.selectbox("Your level", list(jobs.LEVELS), index=2, format_func=lambda k: jobs.LEVELS[k][0],
                         help="BLS does not publish pay by experience, so levels use parts of the local pay range: "
                              "entry level 10th to 25th percentile, early career 25th to 50th, experienced 50th to "
                              "75th, senior 75th to 90th. Matching your current pay uses your own percentile.")
    job_sort = j2.selectbox("Find metros with", list(jobs.SORTS), format_func=jobs.SORTS.get)
    min_jobs4 = j3.slider("Minimum jobs in the metro", 0, 5000, 250, step=50, key="mj4")
    use_floor = st.toggle("Compare offers with what I need to keep my current life", value=True,
                          disabled=level == "match", key="job_floor")
    j_home, j_state, j_salary = None, None, None
    if use_floor or level == "match":
        f1, f2 = st.columns(2)
        with f1:
            j_home, j_state = metro_picker("I live in", "Chicago-Naperville-Elgin, IL-IN", "jobs_home")
        wj = data.wages_for(soc)
        base = int(round(float(wj.at[j_home, "p50"]), -3)) if j_home in wj.index else 80000
        j_salary = f2.number_input("My salary today", 10000, 2_000_000, base, 1000, key=f"jobs_salary_{soc}_{j_home}")
    try:
        jm = job_market(soc, level, min_jobs4, j_home, float(j_salary) if j_salary else None, status, j_state, local,
                        method, job_sort)
    except ValueError as e:
        jm = None
        notice(str(e).capitalize() + ".")
    if jm is not None and jm.empty:
        notice("No metros match. Lower the minimum jobs.")
    elif jm is not None:
        lo_p, hi_p = jm.attrs["band"]
        level_name = jobs.LEVELS[level][0].lower()
        top = jm.iloc[0]
        lead = {"jobs": f"{int(top['jobs']):,} jobs", "lq": f"{top['lq']:.1f} times",
                "jobs_per_1000": f"{top['jobs_per_1000']:.0f} per 1,000",
                "openings": f"{top['openings']:,.0f} a year" if pd.notna(top["openings"]) else "n/a",
                "real_target": money(top["real_target"])}[job_sort]
        what = {"jobs": f"{title.lower()} work here, the most of any metro",
                "lq": f"the U.S. share of jobs that are {title.lower()}, the highest concentration",
                "jobs_per_1000": f"jobs in the metro are {title.lower()}, the densest market",
                "openings": f"openings for {title.lower()}, estimated from BLS national projections",
                "real_target": "of take home pay at your target, in U.S. average prices"}[job_sort]
        note = f"{what}. Aim for {money(top['target_low'])} to {money(top['target_high'])}"
        note += (f" ({compare.ordinal(lo_p)} to {compare.ordinal(hi_p)} percentile)." if level != "match"
                 else " around your current pay rank.")
        if "needed" in jm:
            note += f" Keeping your current life there takes {money(top['needed'])}."
        show_sign(top, lead, note)
        st.plotly_chart(us_map(jm, "lq", "Concentration", ratio=True), width="stretch")
        st.caption("Bubble size is the number of jobs; color is the location quotient, the occupation's share of "
                   "local jobs divided by its share nationally (1.0 is the U.S. average).")
        show = jm.head(30)
        cols = {
            "Metro": show["name"],
            "Jobs": show["jobs"].map(lambda v: f"{int(v):,}"),
            "Per 1,000 jobs": show["jobs_per_1000"].map(lambda v: f"{v:.1f}"),
            "Concentration": show["lq"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.2f}"),
            "Openings a year": show["openings"].map(lambda v: "n/a" if pd.isna(v) else f"{v:,.0f}"),
            "Pay to target": [f"{thousands(a)} to {thousands(b)}" for a, b in zip(show["target_low"],
                                                                                  show["target_high"], strict=True)],
            "In U.S. prices": show["real_target"].map(thousands),
        }
        if "needed" in show:
            cols["Your floor"] = show["needed"].map(thousands)
            cols["Target vs floor"] = show["target_vs_needed"].map(lambda v: f"{v:+.0%}")
        links = []
        for _, r in show.iterrows():
            place = f"{city(r['name'])}, {r['state']}"
            links.append(" ".join(f'<a class="wl-link" href="{url}" target="_blank" rel="noopener">{name}</a>'
                                  for name, url in jobs.search_links(title, place).items()))
        cols["Search openings"] = links
        ranked_col = {"jobs": "Jobs", "lq": "Concentration", "jobs_per_1000": "Per 1,000 jobs",
                      "openings": "Openings a year", "real_target": "In U.S. prices"}[job_sort]
        show_table(show, pd.DataFrame(cols), ranked_col, html_columns=("Search openings",))
        st.caption("Openings a year are estimates: BLS projects openings for each occupation nationally, so each "
                   "metro gets that number in proportion to its share of the jobs. Pay to target is the "
                   f"{level_name} part of local pay, which describes all employers and specialties."
                   + (" Your floor is the salary that keeps your current life there, after taxes and local prices."
                      if "needed" in jm else ""))

        st.subheader("Plan your ask")
        names = jm["name"].tolist()
        pick = st.selectbox("Metro", names, index=0, key=f"jobs_pick_{soc}")
        r = jm[jm["name"].eq(pick)].iloc[0]
        floor = float(r["needed"]) if "needed" in jm else None
        st.plotly_chart(offer_chart(r, float(r["target_low"]), float(r["target_high"]), floor), width="stretch")
        ask = (f"In {city(pick)}, ask for **{money(r['target_low'])} to {money(r['target_high'])}**. "
               f"The local median is {money(r['p50'])} across {int(r['jobs']):,} jobs.")
        if floor is not None:
            if floor > r["target_high"]:
                ask += (f" Keeping your current life there takes **{money(floor)}**, above the whole range, so this "
                        "move would cost you spending power unless an offer beats the range.")
            elif floor > r["target_low"]:
                ask += (f" Keeping your current life there takes **{money(floor)}**, inside the range: treat it as "
                        "your floor and push for the upper end.")
            else:
                ask += (f" Keeping your current life there takes **{money(floor)}**, below the range, so a typical "
                        "offer at your level leaves you ahead.")
        st.markdown(ask)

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
        notice("No metros match. Lower the minimum jobs or clear the state filter.")
    else:
        first = df.iloc[0]
        amounts = {"score": f"{first['score']:.1f} of 100", "real_take_home": money(first["real_take_home"]),
                   "p50": money(first["p50"]), "jobs": f"{int(first['jobs']):,} jobs",
                   "lq": f"{first['lq']:.2f} times", "rent_to_income": f"{first['rent_to_income']:.0%}",
                   "price_to_income": f"{first['price_to_income']:.1f} times",
                   "net_migration_rate": f"{signed_pct(first['net_migration_rate'])} a year"}
        show_sign(first, amounts[key],
                  f"ranks first for {title.lower()} on {sort_label[0].lower() + sort_label[1:]}, among {len(df)} "
                  f"metros with at least {min_jobs:,} jobs in the occupation.")
        st.plotly_chart(us_map(df, "real_take_home", "Take home in U.S. prices"), width="stretch")
        show = df.head(top_n)
        table = pd.DataFrame({
            "Metro": show["name"],
            "Median pay": show["p50"].map(money),
            "Take home": show["take_home"].map(money),
            "Cost index": show["price_index"].map(lambda v: f"{v:.1f}"),
            "Real take home": show["real_take_home"].map(money),
            "Jobs": show["jobs"].map(lambda v: f"{int(v):,}"),
            "Concentration": show["lq"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.2f}"),
            "Rent share": show["rent_to_income"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"),
            "Net migration": show["net_migration_rate"].map(signed_pct),
            "Score": show["score"].map(lambda v: f"{v:.1f}"),
        })
        if key == "price_to_income":
            table["Home price to pay"] = show["price_to_income"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.1f}x")
        ranked_by = {"score": "Score", "real_take_home": "Real take home", "p50": "Median pay", "jobs": "Jobs",
                     "lq": "Concentration", "rent_to_income": "Rent share", "price_to_income": "Home price to pay",
                     "net_migration_rate": "Net migration"}
        show_table(show, table, ranked_by.get(key))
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
    have_rank = p["rank_offer"].notna().any()
    if have_rank:
        st.write(f"For each metro: the salary that keeps your current life, and what {title.lower()} there earn "
                 f"at your current pay rank ({compare.rank_phrase(p.attrs['origin_percentile'])} where you live). "
                 "Blue means a like-for-like job beats what you need.")
        if not p.empty and pd.notna(p.iloc[0]["rank_offer"]):
            top = p.iloc[0]
            show_sign(top, f"{top['rank_offer_vs_needed']:+.0%}",
                      f"A job at your pay rank there pays about {money(top['rank_offer'])}; keeping your life takes "
                      f"{money(top['needed_salary'])}.")
        st.plotly_chart(us_map(p, "rank_offer_vs_needed", "Pay at your rank vs need", diverging=True),
                        width="stretch")
    else:
        st.write(f"BLS has no pay data for {title.lower()} where you live, so this compares with each metro's "
                 "median instead. Blue means typical local pay beats what you need.")
        if not p.empty:
            top = p.iloc[0]
            show_sign(top, f"{top['median_vs_needed']:+.0%}",
                      f"Typical pay there is {money(top['p50'])}; keeping your life takes "
                      f"{money(top['needed_salary'])}.")
        st.plotly_chart(us_map(p, "median_vs_needed", "Median vs need", diverging=True), width="stretch")
    show = p.head(30)
    cols = {
        "Metro": show["name"],
        "Salary you need": show["needed_salary"].map(money),
    }
    if have_rank:
        cols["Pay at your rank"] = show["rank_offer"].map(money)
        cols["Rank pay vs need"] = show["rank_offer_vs_needed"].map(lambda v: "n/a" if pd.isna(v) else f"{v:+.0%}")
    cols.update({
        "Local median": show["p50"].map(money),
        "Median vs need": show["median_vs_needed"].map(lambda v: f"{v:+.0%}"),
        "Jobs": show["jobs"].map(lambda v: f"{int(v):,}"),
    })
    show_table(show, pd.DataFrame(cols), "Rank pay vs need" if have_rank else "Median vs need")

# Remote ----------------------------------------------------------------------------------------
with tab_remote:
    q1, q2 = st.columns(2)
    with q1:
        r_home, r_state = metro_picker("I live in", "San Francisco-Oakland-Fremont, CA", "remote")
    with q2:
        remote_wages = data.wages_for(soc)
        r_base = int(round(float(remote_wages.at[r_home, "p50"]), -3)) if r_home in remote_wages.index else 100000
        r_salary = st.number_input("Salary I keep when I move", 10000, 2_000_000, r_base, 1000,
                                   key=f"remote_{soc}_{r_home}")
    sizes = {"Any size": 0, "50,000+ jobs": 50_000, "100,000+ jobs": 100_000, "250,000+ jobs": 250_000,
             "500,000+ jobs": 500_000, "1,000,000+ jobs": 1_000_000}
    z1, z2 = st.columns([1, 2])
    size_label = z1.selectbox("Metro size", list(sizes), index=2)
    r_states = z2.multiselect("Only metros in these states", sorted({x for ss in data.metros()["state_list"]
                                                                   for x in ss}), key="remote_states")
    rt = remote(float(r_salary), r_home, status, r_state, local, method, sizes[size_label])
    if r_states:
        rt = rt[rt["states"].str.split("-").map(lambda ss: bool(set(r_states) & set(ss)))]
    st.write("Same paycheck, different home: spending power after state and local tax and local prices, compared "
             "with today. Taxes follow where you live; rules that tax remote work where the employer is, such as "
             "New York's, are not modeled.")
    if rt.empty:
        notice("No metros match. Pick a smaller size or clear the state filter.")
    else:
        top = rt.iloc[0]
        show_sign(top, f"{top['vs_today']:+.0%}",
                  f"{'more' if top['vs_today'] >= 0 else 'less'} spending power than today on the same "
                  f"{money(r_salary)} salary, after state and local tax and local prices.")
        st.plotly_chart(us_map(rt, "vs_today", "Spending power vs today", diverging=True, size_col="total_jobs",
                               size_label="Jobs in metro"), width="stretch")
        show = rt.head(30)
        table = pd.DataFrame({
            "Metro": show["name"],
            "State and local tax": (show["state_tax"] + show["local_tax"]).map(money),
            "Take home": show["take_home"].map(money),
            "Cost index": show["price_index"].map(lambda v: f"{v:.1f}"),
            "Spending power vs today": show["vs_today"].map(lambda v: f"{v:+.0%}"),
            "Rent share of salary": show["rent_share"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"),
            "Home price to salary": show["home_price_to_salary"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.1f}x"),
        })
        show_table(show, table, "Spending power vs today")

# Buy a home ------------------------------------------------------------------------------------
with tab_home:
    housing_info = data.housing()
    b1, b2, b3 = st.columns(3)
    down = b1.slider("Down payment", 3, 50, 20, step=1, format="%d%%") / 100
    rate_pct = b2.number_input("30-year mortgage rate (%)", 2.0, 12.0,
                               round(housing_info["mortgage_rate_30y"] * 100, 2), 0.05,
                               help=f"Freddie Mac weekly average as of {housing_info['as_of']}.")
    min_jobs3 = b3.slider("Minimum jobs in the metro", 0, 5000, 500, step=100, key="mj3")
    ht = homes(soc, down, rate_pct / 100, min_jobs3)
    st.write(f"Monthly mortgage and property tax on the typical home in each metro, the income that payment needs "
             f"under the common 28% guideline, and how the local median for {title.lower()} compares. Blue means "
             "a typical worker in this job could buy the typical home on one income.")
    if ht.empty:
        notice("No metros match. Lower the minimum jobs.")
    else:
        top = ht.iloc[0]
        show_sign(top, f"{money(top['monthly'])} a month",
                  f"buys the typical {money(top['home_value'])} home. Local median pay for {title.lower()} is "
                  f"{abs(top['median_vs_needed']):.0%} {'above' if top['median_vs_needed'] >= 0 else 'below'} the "
                  "income that payment needs.")
        st.plotly_chart(us_map(ht, "median_vs_needed", "Median pay vs income needed", diverging=True,
                               size_col="jobs"), width="stretch")
        show = ht.head(30)
        table = pd.DataFrame({
            "Metro": show["name"],
            "Typical home": show["home_value"].map(money),
            "Down payment": show["down_payment"].map(money),
            "Mortgage": show["principal_and_interest"].map(money),
            "Property tax": show["property_tax"].map(money),
            "Monthly total": show["monthly"].map(money),
            "Income needed": show["income_needed"].map(money),
            "Local median": show["p50"].map(money),
            "Median vs needed": show["median_vs_needed"].map(lambda v: f"{v:+.0%}"),
        })
        show_table(show, table, "Median vs needed")
        st.caption("Excludes homeowners insurance, HOA dues and mortgage insurance. Property tax uses each metro's "
                   "effective rate from the Census Bureau's 2020 to 2024 American Community Survey (median taxes "
                   "paid divided by median home value); ACS caps reported taxes at $10,000, which understates the "
                   "rate in a few very expensive metros.")

# Method ----------------------------------------------------------------------------------------
with tab_ask:
    st.write("Ask about pay, taxes, prices, homes or a move in plain English. Claude answers by running this app's "
             "own calculations, so the figures match the other tabs.")
    hosted = hosted_assistant()
    key_help = "Kept only for this browser session and sent only to Anthropic. Create one at console.anthropic.com."
    if hosted:
        own_key = None
        with st.expander("Use your own Anthropic API key instead (no question limit)"):
            k1, k2 = st.columns([2, 1])
            own_key = k1.text_input("Your Anthropic API key", type="password", help=key_help)
            own_model = k2.selectbox("Model", list(assistant.MODELS), format_func=assistant.MODELS.get)
        api_key = own_key or hosted["key"]
        model = own_model if own_key else hosted["model"]
        on_host = not own_key
    else:
        k1, k2 = st.columns([2, 1])
        api_key = k1.text_input("Your Anthropic API key", type="password", help=key_help)
        model = k2.selectbox("Model", list(assistant.MODELS), format_func=assistant.MODELS.get)
        on_host = False
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("chat_api", [])
    st.session_state.setdefault("hosted_asked", 0)
    for msg in st.session_state["chat"]:
        with st.chat_message(msg["role"], avatar=AVATARS[msg["role"]]):
            st.markdown(msg["text"].replace("$", "\\$"))
            if msg.get("tools"):
                with st.expander("How this was worked out"):
                    for name, args in msg["tools"]:
                        st.code(f"{name}({', '.join(f'{k}={v!r}' for k, v in args.items())})", language="python")
    question = st.chat_input("For example: I earn $120,000 as a nurse in Chicago. Where would that go furthest?",
                             disabled=not api_key)
    if not api_key:
        st.caption("Paste an API key above to start. Each question costs a few cents of your Anthropic credit.")
    elif on_host:
        left = max(hosted["per_visit"] - st.session_state["hosted_asked"], 0)
        st.caption(f"Free to try: {left} of {hosted['per_visit']} questions left this visit. Answers use "
                   f"{assistant.MODELS.get(model, model).split(' (')[0]}.")
    if question:
        st.session_state["chat"].append({"role": "user", "text": question})
        refusal = None
        if on_host and st.session_state["hosted_asked"] >= hosted["per_visit"]:
            refusal = (f"That is the {hosted['per_visit']} free questions for this visit. To keep going, add your own "
                       "Anthropic API key above.")
        elif on_host and not take_hosted_question(hosted["per_day"]):
            refusal = ("The free questions for today have run out. Try again tomorrow, or add your own Anthropic API "
                       "key above.")
        if refusal:
            st.session_state["chat"].append({"role": "assistant", "text": refusal})
            st.rerun()
        if on_host:
            st.session_state["hosted_asked"] += 1
        with st.spinner("Working it out"):
            try:
                ans = assistant.ask(question, api_key, history=st.session_state["chat_api"], model=model)
                st.session_state["chat_api"] = ans.messages
                st.session_state["chat"].append({"role": "assistant", "text": ans.text, "tools": ans.tool_calls})
            except Exception as e:  # bad key, no credit, network
                st.session_state["chat"].append({"role": "assistant", "text": answer_error(e, on_host)})
        st.rerun()
    if st.session_state["chat"] and st.button("Start over"):
        st.session_state["chat"], st.session_state["chat_api"] = [], []
        st.rerun()

with tab_method:
    w8 = costs.implied_weights()

    def wt(v: float) -> str:
        return f"{0.0 if abs(v) < 0.005 else v:.2f}"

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
{wt(w8['goods'])} goods, {wt(w8['housing'])} housing, {wt(w8['utilities'])} utilities and {wt(w8['other'])}
other services. Relative rent growth is clipped to plus or minus 10%.

**Taxes.** 2026 federal brackets (IRS Rev. Proc. 2025-32), taking the larger of the standard deduction and
state and local income tax under the 2026 SALT cap; Social Security up to the $184,500 wage base, Medicare and
the Additional Medicare Tax; each state's 2026 brackets, deductions, exemptions, credits and phase-outs, including
laws passed in 2026 (Georgia, South Carolina, Utah, Arkansas, West Virginia); and income taxes of the principal
city or county for {len(tax_params()['local'])} metros. One earner. Checked against PolicyEngine US on 4,180 cases:
state tax differs by $22 on average.

**Pay at your rank.** Your salary's percentile among local workers in your occupation, carried to the other
metro by interpolating BLS's published 10th, 25th, 50th, 75th and 90th percentiles.

**Remote mode.** The same gross salary everywhere; taxes follow where you live.

**Housing.** Zillow Home Value Index (typical home, middle tier) and Zillow Observed Rent Index, metro level.
Home buying uses Freddie Mac's weekly 30-year rate and each metro's effective property tax rate from the
Census Bureau's 2020 to 2024 American Community Survey (median real estate taxes paid over median home value).

**Who is moving.** IRS county to county migration for tax years 2022 to 2023 and 2023 to 2024, summed to
metros so moves within a metro cancel: people moving in from elsewhere in the U.S. minus people moving out, as
a share of residents, averaged over the two years. The repository's migration analysis tests whether people
move toward metros where pay goes further.

**Pay outlook.** Today's median grown at the recent national pace of pay for a typical job: the job-weighted
average growth of U.S. occupation medians from May 2023 to May 2025. The likely range is the 10th to 90th percentile
of outcomes in backtests on BLS data for May 2021 to May 2025. Those backtests found that extrapolating a metro's own
trend, for the occupation or for all jobs, made forecasts worse. National job growth comes from BLS Employment
Projections 2025 to 2035.

**Not modeled.** Mortgage interest and other itemized deductions, credits for children, Missouri's partial
deduction for federal tax, states that require itemizing on the state return when you itemize federally,
rules that tax remote workers where the employer is, local income taxes outside the listed cities and
counties, and households with two earners.
""")

st.html(design.footer("https://github.com/hrishikeshkochale/Where-to-Live-and-Work", "Hrishikesh Kochale"))
