"""Command line interface.

Examples:
  wheretolive compare --from "Cleveland, OH" --to "Austin, TX" --salary 95000 --occupation "data scientists"
  wheretolive rank --occupation "registered nurses" --by score --top 15
  wheretolive rank --occupation 15-1252 --salary 120000 --from Chicago
  wheretolive remote --salary 120000 --from "San Francisco"
  wheretolive home --occupation "registered nurses" --down 10
  wheretolive jobs --occupation "data scientists" --level early --from Chicago --salary 95000
  wheretolive occupations nurse
  wheretolive ask "Where would a nurse's pay go furthest in Texas?"   (needs ANTHROPIC_API_KEY)
"""

from __future__ import annotations

import argparse
import sys

import pandas as pd

from . import assistant, compare, forecast, jobs
from . import dataset as data

SORT_CHOICES = ["real_take_home", "score", "p50", "jobs", "lq", "rent_to_income", "price_to_income", "price_index",
                "net_migration_rate"]


def money(x: float) -> str:
    return "n/a" if x is None or pd.isna(x) else f"${x:,.0f}"


def pct(x: float) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{0.0 if abs(x) < 0.0005 else x:+.1%}"


def cmd_compare(a: argparse.Namespace) -> None:
    origin = data.find_metro(a.origin)
    dest = data.find_metro(a.destination)
    c = compare.equivalent_salary(a.salary, origin, dest, a.status, a.from_state, a.to_state,
                                  include_local=not a.no_local, method=a.method)
    rows = []
    for label, getter in [
        ("Living in", lambda s: f"{s.name} ({s.state})"),
        ("Cost of living (U.S. = 100)", lambda s: f"{s.price_index:.1f}"),
        ("Gross salary", lambda s: money(s.salary)),
        ("Federal income tax", lambda s: money(s.tax.federal)),
        ("Social Security and Medicare", lambda s: money(s.tax.fica)),
        ("State income tax", lambda s: money(s.tax.state)),
        ("Local income tax", lambda s: money(s.tax.local) + (f" ({s.local_place})" if s.local_place else "")),
        ("Take home pay", lambda s: money(s.tax.take_home)),
        ("Take home in U.S. average prices", lambda s: money(s.real_take_home)),
    ]:
        rows.append([label, getter(c.origin), getter(c.destination)])
    print(pd.DataFrame(rows, columns=["", "Today", "Move"]).to_string(index=False))
    print(f"\nTo live the same way in {c.destination.name} you need {money(c.destination.salary)} "
          f"({pct(c.salary_change)} versus {money(c.origin.salary)}).")
    if a.occupation:
        soc = data.find_occupation(a.occupation)
        w = data.wages_for(soc)
        title = data.occupations().at[soc, "title"]
        if dest in w.index:
            row = w.loc[dest]
            p = compare.pay_percentile(c.destination.salary, row)
            print(f"{title} in {c.destination.name}: median {money(row['p50'])}, "
                  f"middle half {money(row['p25'])} to {money(row['p75'])}, {int(row['jobs']):,} jobs.")
            if p is not None:
                print(f"The salary you need sits near the {compare.ordinal(p)} percentile of local pay for this job.")
            offer = compare.rank_offer(c, soc, a.status, not a.no_local, a.method)
            if offer is not None:
                print(f"Your pay sits {compare.rank_phrase(offer.match.percentile)} for this job today. "
                      f"The same rank in "
                      f"{c.destination.name} pays about {money(offer.match.salary)}, "
                      f"{pct(offer.vs_today)} in spending power versus today.")
            proj = forecast.project(dest, soc)
            if proj is not None:
                print(f"Outlook: about {money(proj.median)} by May {proj.year} at the national pace of "
                      f"{proj.pace:.1%} a year (likely {money(proj.low)} to {money(proj.high)}).")
            jobs = forecast.job_outlook(soc)
            if jobs is not None:
                print(f"BLS projects U.S. jobs in this occupation to change {jobs['growth_pct']:+.1f}% from 2025 "
                      f"to 2035.")
        else:
            print(f"BLS publishes no pay estimate for {title} in {c.destination.name}.")


def cmd_rank(a: argparse.Namespace) -> None:
    soc = data.find_occupation(a.occupation)
    title = data.occupations().at[soc, "title"]
    if a.salary:
        origin = data.find_metro(a.origin)
        df = compare.personal_table(a.salary, origin, soc, a.status, a.from_state,
                                    include_local=not a.no_local, method=a.method, min_jobs=a.min_jobs)
        if a.state:
            wanted = {s.upper() for s in a.state}
            df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
        print(f"{title}: where a job at your pay rank beats what you need to match {money(a.salary)} "
              f"in {data.metros().at[origin, 'name']}\n")
        out = pd.DataFrame({
            "Metro": df["name"],
            "Need": df["needed_salary"].map(money),
            "Pay at your rank": df["rank_offer"].map(money),
            "Rank pay vs need": df["rank_offer_vs_needed"].map(pct),
            "Local median": df["p50"].map(money),
            "Jobs": df["jobs"].map(lambda v: f"{int(v):,}"),
        })
    else:
        df = compare.rank_metros(soc, by=a.by, status=a.status, include_local=not a.no_local, method=a.method,
                                 min_jobs=a.min_jobs, states=a.state)
        print(f"{title}: metros ranked by {a.by}, at least {a.min_jobs:,} jobs\n")
        out = pd.DataFrame({
            "Metro": df["name"],
            "Median pay": df["p50"].map(money),
            "Take home": df["take_home"].map(money),
            "Cost index": df["price_index"].map(lambda v: f"{v:.1f}"),
            "Real take home": df["real_take_home"].map(money),
            "Jobs": df["jobs"].map(lambda v: f"{int(v):,}"),
            "Rent share": df["rent_to_income"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"),
            "Net migration": df["net_migration_rate"].map(pct),
            "Score": df["score"],
        })
    out.index = range(1, len(out) + 1)
    print(out.head(a.top).to_string())


def cmd_remote(a: argparse.Namespace) -> None:
    origin = data.find_metro(a.origin)
    df = compare.remote_table(a.salary, origin, a.status, a.from_state, include_local=not a.no_local,
                              method=a.method, min_metro_jobs=a.min_metro_jobs)
    if a.state:
        wanted = {s.upper() for s in a.state}
        df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
    print(f"Keeping {money(a.salary)} and moving from {data.metros().at[origin, 'name']}: "
          f"spending power after taxes and prices, versus today\n")
    out = pd.DataFrame({
        "Metro": df["name"],
        "Take home": df["take_home"].map(money),
        "Cost index": df["price_index"].map(lambda v: f"{v:.1f}"),
        "Spending power vs today": df["vs_today"].map(pct),
        "Rent share": df["rent_share"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"),
    })
    out.index = range(1, len(out) + 1)
    print(out.head(a.top).to_string())


def cmd_home(a: argparse.Namespace) -> None:
    soc = data.find_occupation(a.occupation) if a.occupation else None
    rate = a.rate / 100 if a.rate else None
    df = compare.home_table(soc, down_share=a.down / 100, rate=rate, min_jobs=a.min_jobs)
    if a.state:
        wanted = {s.upper() for s in a.state}
        df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
    h = data.housing()
    used = rate if rate is not None else h["mortgage_rate_30y"]
    print(f"Typical home with {a.down:.0f}% down at a {used:.2%} 30-year rate; mortgage and property tax only\n")
    cols = {
        "Metro": df["name"],
        "Typical home": df["home_value"].map(money),
        "Monthly": df["monthly"].map(money),
        "Income needed": df["income_needed"].map(money),
    }
    if soc:
        cols["Local median"] = df["p50"].map(money)
        cols["Median vs needed"] = df["median_vs_needed"].map(pct)
    out = pd.DataFrame(cols)
    out.index = range(1, len(out) + 1)
    print(out.head(a.top).to_string())


def cmd_jobs(a: argparse.Namespace) -> None:
    soc = data.find_occupation(a.occupation)
    origin = data.find_metro(a.from_metro) if a.from_metro else None
    if (origin is None) != (a.salary is None):
        sys.exit("Give both --from and --salary to compare offers with your current life.")
    try:
        df = jobs.market(soc, a.level, a.min_jobs, a.state, origin, a.salary, a.status, a.from_state, not a.no_local,
                         a.method, a.by)
    except ValueError as e:
        sys.exit(str(e))
    title = data.occupations().at[soc, "title"]
    lo, hi = df.attrs["band"]
    level = jobs.LEVELS[a.level][0].lower()
    print(f"{title}: where the jobs are, and pay to target at {level} "
          f"({compare.ordinal(lo)} to {compare.ordinal(hi)} percentile of local pay)\n")
    cols = {
        "Metro": df["name"],
        "Jobs": df["jobs"].map(lambda v: f"{int(v):,}"),
        "Concentration": df["lq"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.2f}"),
        "Openings/yr": df["openings"].map(lambda v: "n/a" if pd.isna(v) else f"{v:,.0f}"),
        "Target low": df["target_low"].map(money),
        "Target high": df["target_high"].map(money),
        "Target, U.S. prices": df["real_target"].map(money),
    }
    if "needed" in df:
        cols["Your floor"] = df["needed"].map(money)
        cols["Target vs floor"] = df["target_vs_needed"].map(pct)
    print(pd.DataFrame(cols).head(a.top).to_string())
    print("\nOpenings are estimated from BLS national projections in proportion to each metro's jobs.")


def cmd_occupations(a: argparse.Namespace) -> None:
    df = data.search_occupations(a.query or "", limit=a.top)
    out = df[["soc", "title", "us_median", "us_jobs", "metros"]].copy()
    out["us_median"] = out["us_median"].map(money)
    out["us_jobs"] = out["us_jobs"].map(lambda v: f"{int(v):,}")
    growth = data.projections()["growth_pct"]
    out["jobs_2025_35"] = out["soc"].map(lambda s: "n/a" if s not in growth.index else f"{growth[s]:+.1f}%")
    print(out.to_string(index=False))


def cmd_ask(a: argparse.Namespace) -> None:
    import os

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("Set ANTHROPIC_API_KEY to your Anthropic API key to use ask.")
    ans = assistant.ask(" ".join(a.question), key, model=a.model)
    if a.show_tools:
        for name, args in ans.tool_calls:
            print(f"[{name}] {args}")
        print()
    print(ans.text)


def cmd_metros(a: argparse.Namespace) -> None:
    m = data.metros()
    q = (a.query or "").lower()
    df = m[m["name"].str.lower().str.contains(q, regex=False)].sort_values("total_jobs", ascending=False)
    print(df[["cbsa", "name", "total_jobs", "rpp_all", "rent", "home_value"]].head(a.top).to_string(index=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wheretolive", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--status", choices=["single", "mfj"], default="single",
                        help="filing status: single, or married filing jointly with one earner")
        sp.add_argument("--no-local", action="store_true", help="leave out city and county income taxes")
        sp.add_argument("--method", choices=["current", "bea"], default="current",
                        help="cost index: BEA price parities with rents updated by Zillow (current), or as published")

    c = sub.add_parser("compare", help="salary in one metro that matches your life in another")
    c.add_argument("--from", dest="origin", required=True)
    c.add_argument("--to", dest="destination", required=True)
    c.add_argument("--salary", type=float, required=True)
    c.add_argument("--occupation", help="optional: show where the needed salary sits in local pay")
    c.add_argument("--from-state", help="state you live in, for metros that span states")
    c.add_argument("--to-state", help="state you would live in, for metros that span states")
    common(c)
    c.set_defaults(func=cmd_compare)

    r = sub.add_parser("rank", help="rank metros for an occupation")
    r.add_argument("--occupation", required=True)
    r.add_argument("--by", choices=SORT_CHOICES, default="real_take_home")
    r.add_argument("--top", type=int, default=20)
    r.add_argument("--min-jobs", type=int, default=200)
    r.add_argument("--state", nargs="*", help="only metros that include these states")
    r.add_argument("--salary", type=float, help="your current salary, to rank by how far local pay beats it")
    r.add_argument("--from", dest="origin", help="your current metro, used with --salary")
    r.add_argument("--from-state")
    common(r)
    r.set_defaults(func=cmd_rank)

    rm = sub.add_parser("remote", help="keep your salary, live anywhere: where it buys the most")
    rm.add_argument("--salary", type=float, required=True)
    rm.add_argument("--from", dest="origin", required=True)
    rm.add_argument("--from-state")
    rm.add_argument("--top", type=int, default=20)
    rm.add_argument("--min-metro-jobs", type=int, default=100_000,
                    help="only metros with at least this many jobs in total (a size filter)")
    rm.add_argument("--state", nargs="*", help="only metros that include these states")
    common(rm)
    rm.set_defaults(func=cmd_remote)

    hm = sub.add_parser("home", help="monthly cost of the typical home and the income it needs")
    hm.add_argument("--occupation", help="compare with this occupation's local median pay")
    hm.add_argument("--down", type=float, default=20, help="down payment, percent of price (default 20)")
    hm.add_argument("--rate", type=float, help="30-year mortgage rate in percent (default: latest Freddie Mac)")
    hm.add_argument("--min-jobs", type=int, default=200)
    hm.add_argument("--state", nargs="*")
    hm.add_argument("--top", type=int, default=20)
    hm.set_defaults(func=cmd_home)

    jb = sub.add_parser("jobs", help="where an occupation's jobs are and the pay to target at your level")
    jb.add_argument("--occupation", required=True)
    jb.add_argument("--level", default="experienced", choices=list(jobs.LEVELS),
                    help="entry, early, experienced or senior; match carries your current pay rank (needs --from)")
    jb.add_argument("--by", default="jobs", choices=list(jobs.SORTS))
    jb.add_argument("--from", dest="from_metro", help="where you live now, to show the salary that keeps your life")
    jb.add_argument("--from-state")
    jb.add_argument("--salary", type=float)
    jb.add_argument("--min-jobs", type=int, default=250)
    jb.add_argument("--state", nargs="*")
    jb.add_argument("--top", type=int, default=20)
    common(jb)
    jb.set_defaults(func=cmd_jobs)

    o = sub.add_parser("occupations", help="search the occupation list")
    o.add_argument("query", nargs="?")
    o.add_argument("--top", type=int, default=25)
    o.set_defaults(func=cmd_occupations)

    m = sub.add_parser("metros", help="search the metro list")
    m.add_argument("query", nargs="?")
    m.add_argument("--top", type=int, default=25)
    m.set_defaults(func=cmd_metros)

    ak = sub.add_parser("ask", help="ask in plain English; Claude answers with this model's numbers")
    ak.add_argument("question", nargs="+")
    ak.add_argument("--model", default=assistant.DEFAULT_MODEL, choices=list(assistant.MODELS))
    ak.add_argument("--show-tools", action="store_true", help="print the calculations Claude ran")
    ak.set_defaults(func=cmd_ask)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "salary", None) and args.command == "rank" and not args.origin:
        print("--salary needs --from", file=sys.stderr)
        return 2
    try:
        args.func(args)
    except (KeyError, ValueError) as e:
        print(f"error: {e.args[0] if e.args else e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
