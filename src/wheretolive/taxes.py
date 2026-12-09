"""2026 payroll and income taxes on wage income.

The model covers one wage earner (single, or married filing jointly with one
earner) who takes the standard deduction. It computes:

* federal income tax with the 2026 brackets and standard deduction
* Social Security, Medicare and the Additional Medicare Tax
* state income tax from each state's 2026 brackets, standard deduction,
  personal exemption or exemption credit, plus the phase-outs listed in
  ``rules``
* local income tax for the principal city or county of selected metros

Parameters live in ``data/taxes_2026.json`` so they can be reviewed and
updated without touching code.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from functools import lru_cache
from importlib import resources

FILING_STATUSES = ("single", "mfj")


@lru_cache(maxsize=1)
def params() -> dict:
    text = resources.files("wheretolive.data").joinpath("taxes_2026.json").read_text()
    return json.loads(text)


def bracket_tax(income: float, brackets: list[list[float]]) -> float:
    """Tax on ``income`` given [floor, rate] pairs sorted by floor."""
    if income <= 0:
        return 0.0
    tax = 0.0
    for i, (floor, rate) in enumerate(brackets):
        top = brackets[i + 1][0] if i + 1 < len(brackets) else float("inf")
        if income <= floor:
            break
        tax += (min(income, top) - floor) * rate
    return tax


def _check_status(status: str) -> None:
    if status not in FILING_STATUSES:
        raise ValueError(f"filing status must be one of {FILING_STATUSES}, got {status!r}")


def federal_income_tax(wages: float, status: str = "single") -> float:
    _check_status(status)
    fed = params()["federal"]
    taxable = max(0.0, wages - fed["standard_deduction"][status])
    return bracket_tax(taxable, fed["brackets"][status])


def fica(wages: float, status: str = "single") -> float:
    _check_status(status)
    f = params()["fica"]
    ss = min(wages, f["social_security_wage_base"]) * f["social_security_rate"]
    medicare = wages * f["medicare_rate"]
    extra = max(0.0, wages - f["additional_medicare_threshold"][status]) * f["additional_medicare_rate"]
    return ss + medicare + extra


def _al_standard_deduction(agi: float, status: str, base: float) -> float:
    p = params()["rule_parameters"]["al_standard_deduction_phaseout"][status]
    if agi <= p["start"]:
        return base
    steps = int((agi - p["start"] - 1) // p["step"]) + 1
    return max(p["floor"], base - steps * p["per_step"])


def _wi_standard_deduction(agi: float, status: str, base: float) -> float:
    start, end = params()["rule_parameters"]["wi_standard_deduction_phaseout"][status]
    if agi <= start:
        return base
    if agi >= end:
        return 0.0
    return base * (end - agi) / (end - start)


def _md_exemption_share(agi: float, status: str) -> float:
    for limit, share in params()["rule_parameters"]["md_exemption_phaseout"][status]:
        if agi <= limit:
            return share
    return 0.0


def _ny_recapture(taxable: float, agi: float, brackets: list[list[float]], schedule_tax: float) -> float:
    """New York tax benefit recapture (supplemental tax) for AGI above the start amount.

    Above the start amount, the benefit of the lower brackets is taken back
    over a 50,000 dollar AGI window, so high earners pay their marginal rate
    on all taxable income. Each higher bracket starts its own window at its
    floor. Returns the total state tax after recapture.
    """
    r = params()["rule_parameters"]["ny_benefit_recapture"]
    start, window = r["agi_start"], r["phase_in"]
    if agi <= start or taxable <= 0:
        return schedule_tax

    def bracket_index(x: float) -> int:
        return max(i for i, (floor, _) in enumerate(brackets) if x > floor or i == 0)

    first = bracket_index(max(0.0, taxable - (agi - start)))
    k = bracket_index(taxable)
    floor_k, rate_k = brackets[k]
    if k <= first:
        prev, phase_start = schedule_tax, start
    else:
        prev = brackets[k - 1][1] * floor_k + rate_k * (taxable - floor_k)
        phase_start = floor_k
    share = min(1.0, max(0.0, (agi - phase_start) / window))
    return prev + (rate_k * taxable - prev) * share


@dataclass(frozen=True)
class StateResult:
    tax: float
    taxable_income: float


def state_income_tax(wages: float, state: str, status: str = "single",
                     federal_tax: float | None = None) -> StateResult:
    """State income tax on wages for a full-year resident of ``state``."""
    _check_status(status)
    p = params()
    s = p["states"].get(state)
    if s is None:
        raise KeyError(f"no tax parameters for state {state!r}")
    if s.get("none"):
        return StateResult(0.0, 0.0)

    rules = set(s.get("rules", []))
    rp = p["rule_parameters"]
    agi = wages

    std = s.get("standard_deduction", {}).get(status, 0.0)
    if "al_standard_deduction_phaseout" in rules:
        std = _al_standard_deduction(agi, status, std)
    if "wi_standard_deduction_phaseout" in rules:
        std = _wi_standard_deduction(agi, status, std)

    exemption = s.get("exemption", {}).get(status, 0.0)
    if "ct_exemption_phaseout" in rules:
        exemption = max(0.0, exemption - max(0.0, agi - rp["ct_exemption_phaseout"][status]))
    if "md_exemption_phaseout" in rules:
        exemption *= _md_exemption_share(agi, status)
    if "il_exemption_income_limit" in rules and agi > rp["il_exemption_income_limit"][status]:
        exemption = 0.0

    taxable = agi - std - exemption
    if "deduct_federal_income_tax" in rules:
        fed = federal_income_tax(wages, status) if federal_tax is None else federal_tax
        taxable -= fed
    taxable = max(0.0, taxable)

    tax = bracket_tax(taxable, s["brackets"][status])
    if "ny_benefit_recapture" in rules:
        tax = _ny_recapture(taxable, agi, s["brackets"][status], tax)

    credit = s.get("credit", {}).get(status, 0.0)
    if "or_credit_income_limit" in rules and agi > rp["or_credit_income_limit"][status]:
        credit = 0.0
    if "ut_credit_phaseout" in rules:
        u = rp["ut_credit_phaseout"]
        credit = max(0.0, credit - u["rate"] * max(0.0, agi - u[status]))
    tax = max(0.0, tax - credit)

    if "vt_minimum_tax" in rules:
        v = rp["vt_minimum_tax"]
        if agi > v["threshold"]:
            tax = max(tax, v["rate"] * agi)
    return StateResult(tax, taxable)


def local_rule(cbsa: str) -> dict | None:
    return params()["local"].get(cbsa)


def local_income_tax(wages: float, cbsa: str, status: str, state_taxable: float) -> float:
    rule = local_rule(cbsa)
    if rule is None:
        return 0.0
    base = wages if rule["base"] == "wages" else state_taxable
    if rule["kind"] == "flat":
        return base * rule["rate"]
    return bracket_tax(base, rule["brackets"][status])


@dataclass(frozen=True)
class TaxBreakdown:
    wages: float
    federal: float
    fica: float
    state: float
    local: float

    @property
    def total(self) -> float:
        return self.federal + self.fica + self.state + self.local

    @property
    def take_home(self) -> float:
        return self.wages - self.total

    @property
    def effective_rate(self) -> float:
        return self.total / self.wages if self.wages else 0.0

    def as_dict(self) -> dict:
        d = asdict(self)
        d.update(total=self.total, take_home=self.take_home, effective_rate=self.effective_rate)
        return d


def taxes(wages: float, state: str, status: str = "single", cbsa: str | None = None,
          include_local: bool = True, local_state: str | None = None) -> TaxBreakdown:
    """All taxes on ``wages`` for a resident of ``state``.

    Local tax is applied when ``include_local`` is set, the metro has a local
    rule, and the resident state matches the state of the principal city
    (``local_state``), so a Portland metro resident who lives in Washington
    is not charged Oregon's local taxes.
    """
    fed = federal_income_tax(wages, status)
    st = state_income_tax(wages, state, status, federal_tax=fed)
    loc = 0.0
    if include_local and cbsa is not None and (local_state is None or local_state == state):
        loc = local_income_tax(wages, cbsa, status, st.taxable_income)
    return TaxBreakdown(wages=wages, federal=fed, fica=fica(wages, status), state=st.tax, local=loc)


def gross_for_take_home(target: float, state: str, status: str = "single", cbsa: str | None = None,
                        include_local: bool = True, local_state: str | None = None) -> float:
    """Smallest gross wage whose take-home pay reaches ``target`` (bisection)."""
    if target <= 0:
        return 0.0

    def net(w: float) -> float:
        return taxes(w, state, status, cbsa, include_local, local_state).take_home

    lo, hi = target, target * 2.0
    while net(hi) < target:
        hi *= 2.0
        if hi > 1e9:
            raise ValueError("take-home target is out of range")
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if net(mid) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 0.5:
            break
    return hi
