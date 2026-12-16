"""Ask in plain English: Claude answers by calling this project's own functions.

Every number in an answer comes from a tool call into the same code the app
and CLI use, so the assistant explains results rather than inventing them.
It needs the user's own Anthropic API key and the `anthropic` package
(`pip install -e ".[assistant]"`).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from . import compare, forecast, jobs
from . import dataset as data

DEFAULT_MODEL = "claude-sonnet-5-5"
HOSTED_MODEL = "claude-haiku-5-5"  # when the app answers with its host's key, the cheapest model by default
MODELS = {
    "claude-sonnet-5-5": "Claude Sonnet 5.5 (balanced)",
    "claude-haiku-5-5": "Claude Haiku 5.5 (fastest, cheapest)",
    "claude-opus-5-5": "Claude Opus 5.5 (most capable)",
}
MAX_TOOL_ROUNDS = 8

SYSTEM = """You help people decide where to live and work in the United States. You answer with figures from the \
tools, which run the "Where to live and work" model: BLS OEWS May 2025 pay for 818 occupations in 387 metros, 2026 \
federal, state and local income taxes, BEA regional price levels with rents updated through Zillow, Zillow rents \
and home values, IRS migration for 2022 to 2024, a backtested pay outlook and BLS job projections for 2025 to 2035.

Rules:
- Use tools for every figure. Never estimate pay, taxes, prices or rankings yourself.
- When the user names a city, pass it to the tools as written; they resolve it to a metro. Say which metro you used.
- Assume a single filer with one income unless the user says otherwise. City and county income taxes are always \
included: when a tool reports none for a metro, say the metro has no local income tax, never that it was left out.
- Be brief: lead with the answer, then two to four supporting numbers. Plain sentences, no tables unless asked.
- Say what the model leaves out when it matters (for example a second earner, itemized deductions, or that BLS \
medians describe all experience levels).
- For job seekers, job_market gives where the jobs are and the pay to target; say that openings are estimates.
- You give information, not financial advice."""

STATUS = {"type": "string", "enum": ["single", "mfj"],
          "description": "single, or mfj for married filing jointly with one earner"}
TOOLS: list[dict[str, Any]] = [
    {
        "name": "compare_metros",
        "description": "Salary needed in another metro to keep the same spending power after taxes and prices, "
                       "with every tax line. Optionally places that salary on local pay for an occupation.",
        "input_schema": {"type": "object", "properties": {
            "salary": {"type": "number", "description": "current gross annual salary in dollars"},
            "from_metro": {"type": "string"}, "to_metro": {"type": "string"},
            "occupation": {"type": "string", "description": "occupation title, keyword or SOC code (optional)"},
            "status": STATUS,
        }, "required": ["salary", "from_metro", "to_metro"]},
    },
    {
        "name": "rank_metros",
        "description": "Rank metros for an occupation by take-home pay in local prices (real_take_home), median "
                       "pay (p50), jobs, location quotient (lq), rent share (rent_to_income), home price to "
                       "income (price_to_income), net migration (net_migration_rate) or a balanced score.",
        "input_schema": {"type": "object", "properties": {
            "occupation": {"type": "string"},
            "by": {"type": "string", "enum": ["real_take_home", "score", "p50", "jobs", "lq", "rent_to_income",
                                              "price_to_income", "net_migration_rate"]},
            "min_jobs": {"type": "integer", "description": "minimum jobs in the occupation (default 500)"},
            "states": {"type": "array", "items": {"type": "string"}, "description": "two-letter state codes"},
            "top": {"type": "integer", "description": "rows to return, at most 25 (default 10)"},
            "status": STATUS,
        }, "required": ["occupation"]},
    },
    {
        "name": "remote_salary",
        "description": "Keep the same salary and live anywhere: spending power in each metro versus today.",
        "input_schema": {"type": "object", "properties": {
            "salary": {"type": "number"}, "from_metro": {"type": "string"},
            "min_metro_jobs": {"type": "integer", "description": "minimum total jobs in the metro (default 100000)"},
            "states": {"type": "array", "items": {"type": "string"}},
            "top": {"type": "integer", "description": "rows to return, at most 25 (default 10)"},
            "status": STATUS,
        }, "required": ["salary", "from_metro"]},
    },
    {
        "name": "metro_profile",
        "description": "One metro's prices, rent, home value, monthly cost of buying the typical home, net "
                       "migration, and taxes on a given salary. Optionally pay, pay outlook and job outlook for "
                       "an occupation.",
        "input_schema": {"type": "object", "properties": {
            "metro": {"type": "string"},
            "salary": {"type": "number", "description": "salary for the tax lines (default 100000)"},
            "occupation": {"type": "string"},
            "status": STATUS,
        }, "required": ["metro"]},
    },
    {
        "name": "job_market",
        "description": "For a job seeker: where an occupation's jobs are (count, concentration as a location "
                       "quotient, jobs per 1,000 workers, estimated openings a year) and the pay to target at a "
                       "level in each metro. With where they live and their salary, also the salary that keeps "
                       "their current life (their floor).",
        "input_schema": {"type": "object", "properties": {
            "occupation": {"type": "string"},
            "level": {"type": "string", "enum": list(jobs.LEVELS),
                      "description": "entry (10th to 25th percentile of local pay), early (25th to 50th), "
                                     "experienced (50th to 75th, default), senior (75th to 90th), or match to "
                                     "carry their current pay rank (needs from_metro and salary)"},
            "by": {"type": "string", "enum": list(jobs.SORTS), "description": "how to rank metros (default jobs)"},
            "from_metro": {"type": "string"}, "salary": {"type": "number"},
            "min_jobs": {"type": "integer", "description": "minimum jobs in the occupation (default 250)"},
            "states": {"type": "array", "items": {"type": "string"}},
            "top": {"type": "integer", "description": "rows to return, at most 25 (default 10)"},
            "status": STATUS,
        }, "required": ["occupation"]},
    },
    {
        "name": "find_occupations",
        "description": "Search the 818 occupations by keyword; returns SOC codes, titles, U.S. median pay, jobs "
                       "and projected job growth 2025 to 2035.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
]


def _clean(v: Any) -> Any:
    if isinstance(v, float | int) and not isinstance(v, bool):
        if isinstance(v, float) and math.isnan(v):
            return None
        if abs(v) < 10:
            return round(float(v), 4)
        return round(float(v), 1) if abs(v) < 1000 else int(round(float(v)))
    if hasattr(v, "item"):
        return _clean(v.item())
    if v is pd.NA or v is None:
        return None
    return v


def _rows(df: pd.DataFrame, cols: dict[str, str], top: int) -> list[dict]:
    top = max(1, min(int(top), 25))
    return [{label: _clean(r[c]) for c, label in cols.items()} for _, r in df.head(top).iterrows()]


def _local_tax_note(place: str | None, amount: float) -> str:
    if place:
        return f"included: {place} income tax of ${amount:,.0f}"
    return "included: no city or county income tax applies in this metro"


def _occupation(query: str | None) -> tuple[str, str] | None:
    if not query:
        return None
    soc = data.find_occupation(query)
    return soc, str(data.occupations().at[soc, "title"])


def compare_metros(salary: float, from_metro: str, to_metro: str, occupation: str | None = None,
                   status: str = "single") -> dict:
    origin, dest = data.find_metro(from_metro), data.find_metro(to_metro)
    c = compare.equivalent_salary(float(salary), origin, dest, status)

    def side(s: compare.Side) -> dict:
        return {"metro": s.name, "state": s.state, "gross_salary": _clean(s.salary),
                "cost_of_living_index": _clean(s.price_index), "federal_tax": _clean(s.tax.federal),
                "social_security_medicare": _clean(s.tax.fica), "state_tax": _clean(s.tax.state),
                "local_tax": _clean(s.tax.local), "local_tax_place": s.local_place,
                "local_tax_note": _local_tax_note(s.local_place, s.tax.local),
                "take_home": _clean(s.tax.take_home), "take_home_in_us_prices": _clean(s.real_take_home)}

    out = {"today": side(c.origin), "move": side(c.destination), "salary_change": _clean(c.salary_change)}
    occ = _occupation(occupation)
    if occ:
        soc, title = occ
        out["occupation"] = title
        w = data.wages_for(soc)
        if dest in w.index:
            row = w.loc[dest]
            out["local_pay"] = {k: _clean(row[k]) for k in ("p10", "p25", "p50", "p75", "p90", "jobs")}
            out["needed_salary_percentile"] = _clean(compare.pay_percentile(c.destination.salary, row))
            offer = compare.rank_offer(c, soc, status)
            if offer is not None:
                out["same_pay_rank"] = {"current_percentile": _clean(offer.match.percentile),
                                        "salary_at_same_rank": _clean(offer.match.salary),
                                        "spending_power_change": _clean(offer.vs_today)}
        else:
            out["local_pay"] = "BLS publishes no estimate for this occupation in this metro"
    return out


def rank_metros(occupation: str, by: str = "real_take_home", min_jobs: int = 500, states: list[str] | None = None,
                top: int = 10, status: str = "single") -> dict:
    soc, title = _occupation(occupation)
    df = compare.rank_metros(soc, by=by, status=status, min_jobs=int(min_jobs), states=states)
    cols = {"name": "metro", "p50": "median_pay", "take_home": "take_home", "price_index": "cost_of_living_index",
            "real_take_home": "take_home_in_us_prices", "jobs": "jobs", "lq": "location_quotient",
            "rent_to_income": "rent_share_of_median", "net_migration_rate": "net_migration_per_year",
            "score": "balanced_score"}
    return {"occupation": title, "ranked_by": by, "metros_matching": len(df), "rows": _rows(df, cols, top)}


def remote_salary(salary: float, from_metro: str, min_metro_jobs: int = 100_000, states: list[str] | None = None,
                  top: int = 10, status: str = "single") -> dict:
    origin = data.find_metro(from_metro)
    df = compare.remote_table(float(salary), origin, status, min_metro_jobs=int(min_metro_jobs))
    if states:
        wanted = {s.upper() for s in states}
        df = df[df["states"].str.split("-").map(lambda ss: bool(wanted & set(ss)))]
    cols = {"name": "metro", "take_home": "take_home", "price_index": "cost_of_living_index",
            "real_take_home": "take_home_in_us_prices", "vs_today": "spending_power_vs_today",
            "rent_share": "rent_share_of_salary"}
    return {"from": data.metros().at[origin, "name"], "salary": _clean(salary),
            "today_take_home_in_us_prices": _clean(df.attrs.get("today_real_take_home")),
            "rows": _rows(df, cols, top)}


def metro_profile(metro: str, salary: float = 100_000, occupation: str | None = None, status: str = "single") -> dict:
    cbsa = data.find_metro(metro)
    m = data.metros().loc[cbsa]
    same = compare.equivalent_salary(float(salary), cbsa, cbsa, status).origin
    out = {"metro": m["name"], "total_jobs": _clean(m["total_jobs"]),
           "cost_of_living_index": _clean(same.price_index), "typical_rent_per_month": _clean(m["rent"]),
           "typical_home_value": _clean(m["home_value"]),
           "net_migration_per_year_2022_2024": _clean(m["net_migration_rate"]),
           "taxes_on_salary": {"salary": _clean(salary), "federal": _clean(same.tax.federal),
                               "social_security_medicare": _clean(same.tax.fica), "state": _clean(same.tax.state),
                               "local": _clean(same.tax.local),
                               "local_tax_note": _local_tax_note(same.local_place, same.tax.local),
                               "take_home": _clean(same.tax.take_home)}}
    home = compare.home_cost(cbsa)
    if home is not None:
        out["buying_typical_home"] = {"rate": _clean(home.rate), "down_payment_share": 0.2,
                                      "monthly_mortgage_and_property_tax": _clean(home.monthly),
                                      "income_needed_at_28_percent": _clean(home.income_needed)}
    occ = _occupation(occupation)
    if occ:
        soc, title = occ
        w = data.wages_for(soc)
        out["occupation"] = title
        if cbsa in w.index:
            out["pay"] = {k: _clean(w.at[cbsa, k]) for k in ("p10", "p25", "p50", "p75", "p90", "jobs", "lq")}
        p = forecast.project(cbsa, soc)
        if p is not None:
            out["pay_outlook"] = {"year": p.year, "projected_median": _clean(p.median), "likely_low": _clean(p.low),
                                  "likely_high": _clean(p.high), "national_pace_per_year": _clean(p.pace)}
        j = forecast.job_outlook(soc)
        if j is not None:
            out["us_job_growth_2025_2035_percent"] = _clean(j["growth_pct"])
    return out


def job_market(occupation: str, level: str = "experienced", by: str = "jobs", from_metro: str | None = None,
               salary: float | None = None, min_jobs: int = 250, states: list[str] | None = None, top: int = 10,
               status: str = "single") -> dict:
    soc, title = _occupation(occupation)
    origin = data.find_metro(from_metro) if from_metro else None
    df = jobs.market(soc, level, int(min_jobs), states, origin, float(salary) if salary else None, status)
    cols = {"name": "metro", "jobs": "jobs", "lq": "location_quotient", "jobs_per_1000": "jobs_per_1000_workers",
            "openings": "estimated_openings_a_year", "target_low": "target_low", "target_high": "target_high",
            "p50": "local_median", "real_target": "target_take_home_in_us_prices"}
    if "needed" in df:
        cols.update({"needed": "floor_keeps_current_life", "target_vs_needed": "target_vs_floor"})
    lo, hi = df.attrs["band"]
    return {"occupation": title, "level": jobs.LEVELS[level][0], "target_percentiles": [round(lo), round(hi)],
            "ranked_by": jobs.SORTS[by] if by in jobs.SORTS else by, "metros_matching": len(df),
            "note": "openings are estimated from BLS national projections in proportion to each metro's jobs",
            "rows": _rows(df.sort_values(by, ascending=False, na_position="last"), cols, top)}


def find_occupations(query: str) -> dict:
    df = data.search_occupations(query, limit=10)
    growth = data.projections()["growth_pct"]
    return {"rows": [{"soc": r["soc"], "title": r["title"], "us_median": _clean(r["us_median"]),
                      "us_jobs": _clean(r["us_jobs"]), "job_growth_2025_2035_percent": _clean(growth.get(r["soc"]))}
                     for _, r in df.iterrows()]}


HANDLERS = {"compare_metros": compare_metros, "rank_metros": rank_metros, "remote_salary": remote_salary,
            "metro_profile": metro_profile, "job_market": job_market, "find_occupations": find_occupations}


def run_tool(name: str, args: dict) -> str:
    """Run one tool call and return JSON text; errors go back to the model as text it can recover from."""
    try:
        result = HANDLERS[name](**args)
    except (KeyError, ValueError, TypeError) as e:
        result = {"error": str(e.args[0]) if e.args else type(e).__name__}
    return json.dumps(result, default=str)


@dataclass
class Answer:
    text: str
    tool_calls: list[tuple[str, dict]] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)


def _get(block: Any, key: str) -> Any:
    return block[key] if isinstance(block, dict) else getattr(block, key)


def ask(question: str, api_key: str | None = None, history: list[dict] | None = None,
        model: str = DEFAULT_MODEL, client: Any = None, max_tokens: int = 1500) -> Answer:
    """Answer a question, calling tools as needed. history holds earlier messages of the same conversation."""
    if client is None:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
    messages = list(history or []) + [{"role": "user", "content": question}]
    calls: list[tuple[str, dict]] = []
    for _ in range(MAX_TOOL_ROUNDS):
        # the system prompt and tools repeat on every round, so mark them for prompt caching
        resp = client.messages.create(model=model, max_tokens=max_tokens, tools=TOOLS, messages=messages,
                                      system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}])
        content = _get(resp, "content")
        messages.append({"role": "assistant", "content": content})
        if _get(resp, "stop_reason") != "tool_use":
            text = "".join(_get(b, "text") for b in content if _get(b, "type") == "text").strip()
            return Answer(text, calls, messages)
        results = []
        for b in content:
            if _get(b, "type") == "tool_use":
                name, args = _get(b, "name"), dict(_get(b, "input"))
                calls.append((name, args))
                results.append({"type": "tool_result", "tool_use_id": _get(b, "id"), "content": run_tool(name, args)})
        messages.append({"role": "user", "content": results})
    return Answer("I stopped after several tool calls without a final answer. Try a narrower question.", calls,
                  messages)
