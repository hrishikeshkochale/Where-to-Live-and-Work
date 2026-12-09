"""2026 payroll and income taxes on wage income.

The model covers one wage earner (single, or married filing jointly with one
earner) with no deductions beyond the standard deduction or state and local
income tax. It computes:

* federal income tax with the 2026 brackets, taking the larger of the standard
  deduction and itemized state and local income tax (under the 2026 SALT cap)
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
import math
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


def salt_cap(agi: float) -> float:
    """2026 cap on the federal deduction for state and local taxes, after the high-income phase-down."""
    c = params()["federal"]["salt_cap"]
    reduced = c["cap"] - c["phase_down_rate"] * max(0.0, agi - c["phase_down_threshold"])
    return max(c["floor"], reduced)


def federal_income_tax(wages: float, status: str = "single", state_local_tax: float = 0.0) -> float:
    """Federal income tax. Itemizes when deductible state and local income tax beats the standard deduction."""
    _check_status(status)
    fed = params()["federal"]
    deduction = max(fed["standard_deduction"][status], min(state_local_tax, salt_cap(wages)))
    taxable = max(0.0, wages - deduction)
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


def _linear_share(agi: float, start: float, width: float) -> float:
    """1 below ``start``, falling linearly to 0 at ``start + width``."""
    return min(1.0, max(0.0, 1.0 - (agi - start) / width))


def _steps(agi: float, start: float, step: float) -> int:
    """Number of whole or partial ``step`` amounts by which ``agi`` exceeds ``start``."""
    return 0 if agi <= start else int(math.ceil((agi - start) / step))


def _table_lookup(agi: float, table: list[list[float]], below: float) -> float:
    """Value for the last [threshold, value] row whose threshold is below ``agi``."""
    value = below
    for threshold, v in table:
        if agi > threshold:
            value = v
    return value


def _arkansas_2026(taxable: float, schedule_tax: float) -> float:
    a = params()["rule_parameters"]["ar_2026"]
    middle = a["middle_rate"] * taxable - a["middle_reduction"]
    high = a["high_rate_low"] * a["high_band"] + a["high_rate"] * (taxable - a["high_band"])
    if taxable <= a["middle_low"]:
        return schedule_tax
    if taxable <= a["middle_high"]:
        return middle
    if taxable >= a["high_start"]:
        return high
    w = (taxable - a["middle_high"]) / (a["high_start"] - a["middle_high"])
    return middle + w * (high - middle)


def _connecticut_2026(tax: float, agi: float, status: str) -> float:
    c = params()["rule_parameters"]["ct_2026"]
    ab = c["add_back"][status]
    tax += min(ab["max"], _steps(agi, ab["start"], ab["step"]) * ab["amount"])
    for r in c["recapture"][status]:
        tax += min(r["max"], _steps(agi, r["start"], r["step"]) * r["amount"])
    credit_rate = _table_lookup(agi, c["personal_credit"][status], below=c["personal_credit"][status][0][1])
    return tax * (1.0 - credit_rate)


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
    earners = 1

    std = s.get("standard_deduction", {}).get(status, 0.0)
    if "al_standard_deduction_phaseout" in rules:
        std = _al_standard_deduction(agi, status, std)
    if "wi_standard_deduction_phaseout" in rules:
        std = _wi_standard_deduction(agi, status, std)
    if "sc_deduction_phaseout" in rules:
        std *= _linear_share(agi, *rp["sc_deduction_phaseout"][status])
    if "me_phaseouts" in rules:
        std *= _linear_share(agi, *rp["me_phaseouts"]["standard"][status])
    if "co_high_income_deduction_limit" in rules and agi >= rp["co_high_income_deduction_limit"]["agi_threshold"]:
        std = min(std, rp["co_high_income_deduction_limit"][status])
    if "mn_standard_deduction_reduction" in rules:
        m = rp["mn_standard_deduction_reduction"]
        cut = m["low_rate"] * max(0.0, min(agi, m["high"]) - m["low"]) + m["high_rate"] * max(0.0, agi - m["high"])
        std -= min(cut, m["max_share"] * std)

    exemption = s.get("exemption", {}).get(status, 0.0)
    if "ct_exemption_phaseout" in rules:
        exemption = max(0.0, exemption - max(0.0, agi - rp["ct_exemption_phaseout"][status]))
    if "md_exemption_phaseout" in rules:
        exemption *= _md_exemption_share(agi, status)
    if "il_exemption_income_limit" in rules and agi > rp["il_exemption_income_limit"][status]:
        exemption = 0.0
    if "me_phaseouts" in rules:
        exemption *= _linear_share(agi, *rp["me_phaseouts"]["exemption"][status])
    if "oh_2026" in rules:
        per_person = next((amount for limit, amount in rp["oh_2026"]["exemption_per_person"] if agi <= limit), 0.0)
        exemption = per_person * (2 if status == "mfj" else 1)
    if "ri_phaseout" in rules:
        r = rp["ri_phaseout"]
        share = max(0.0, 1.0 - r["share_per_step"] * _steps(agi, r["start"], r["step"]))
        std *= share
        exemption *= share

    taxable = agi - std - exemption
    if "deduct_federal_income_tax" in rules:
        fed = federal_income_tax(wages, status) if federal_tax is None else federal_tax
        taxable -= fed
    if "or_federal_tax_subtraction" in rules:
        fed = federal_income_tax(wages, status) if federal_tax is None else federal_tax
        cap = _table_lookup(agi, [[t, v] for t, v in rp["or_federal_tax_subtraction"][status][1:]],
                            below=rp["or_federal_tax_subtraction"][status][0][1])
        taxable -= min(fed, cap)
    if "ma_fica_deduction" in rules:
        f = p["fica"]
        employee = min(wages, f["social_security_wage_base"]) * f["social_security_rate"] + wages * f["medicare_rate"]
        taxable -= min(employee, rp["ma_fica_deduction"]["cap_per_earner"] * earners)
    taxable = max(0.0, taxable)

    tax = bracket_tax(taxable, s["brackets"][status])
    if "ny_benefit_recapture" in rules:
        tax = _ny_recapture(taxable, agi, s["brackets"][status], tax)
    if "ar_2026" in rules:
        tax = _arkansas_2026(taxable, tax)
    if "oh_2026" in rules and taxable <= rp["oh_2026"]["zero_tax_through"]:
        tax = 0.0
    if "ct_2026" in rules:
        tax = _connecticut_2026(tax, agi, status)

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
    tax -= s.get("refundable_credit", {}).get(status, 0.0)
    return StateResult(tax, taxable)


def local_rule(cbsa: str) -> dict | None:
    return params()["local"].get(cbsa)


def local_income_tax(wages: float, cbsa: str, status: str, state_taxable: float) -> float:
    rule = local_rule(cbsa)
    if rule is None:
        return 0.0
    base = wages if rule["base"] == "wages" else state_taxable
    tax = base * rule["rate"] if rule["kind"] == "flat" else bracket_tax(base, rule["brackets"][status])
    credits = rule.get("credits")
    if credits:  # New York City school tax credits
        rr = credits["rate_reduction"]
        if base <= rr["income_limit"]:
            threshold, low_rate, base_amount, excess_rate = rr[status]
            tax -= base * low_rate if base <= threshold else base_amount + excess_rate * (base - threshold)
        fixed = credits["fixed"]
        if wages <= fixed["income_limit"]:
            tax -= fixed[status]
    return tax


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
    apply_local = include_local and cbsa is not None and (local_state is None or local_state == state)

    def state_and_local(fed: float) -> tuple[float, float]:
        st = state_income_tax(wages, state, status, federal_tax=fed)
        loc = local_income_tax(wages, cbsa, status, st.taxable_income) if apply_local else 0.0
        return st.tax, loc

    # Federal tax depends on deductible state and local tax, and a few states deduct federal tax,
    # so iterate to a fixed point (two or three passes in practice).
    fed = federal_income_tax(wages, status)
    for _ in range(6):
        st_tax, loc = state_and_local(fed)
        new_fed = federal_income_tax(wages, status, state_local_tax=max(0.0, st_tax) + max(0.0, loc))
        if abs(new_fed - fed) < 0.01:
            fed = new_fed
            break
        fed = new_fed
    st_tax, loc = state_and_local(fed)
    return TaxBreakdown(wages=wages, federal=fed, fica=fica(wages, status), state=st_tax, local=loc)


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
