import pytest

from wheretolive.taxes import (
    bracket_tax,
    federal_income_tax,
    fica,
    gross_for_take_home,
    params,
    state_income_tax,
    taxes,
)


def test_bracket_tax_handles_edges():
    b = [[0, 0.1], [10_000, 0.2]]
    assert bracket_tax(0, b) == 0
    assert bracket_tax(-5, b) == 0
    assert bracket_tax(10_000, b) == pytest.approx(1_000)
    assert bracket_tax(15_000, b) == pytest.approx(2_000)


@pytest.mark.parametrize("wages,status,expected", [
    (100_000, "single", 13_170.0),   # taxable 83,900
    (200_000, "mfj", 26_340.0),      # taxable 167,800
    (16_100, "single", 0.0),
])
def test_federal_2026(wages, status, expected):
    assert federal_income_tax(wages, status) == pytest.approx(expected)


def test_fica_caps_social_security_and_adds_medicare_surtax():
    # 184,500 x 6.2% + 250,000 x 1.45% + 50,000 x 0.9%
    assert fica(250_000, "single") == pytest.approx(11_439 + 3_625 + 450)
    assert fica(100_000, "single") == pytest.approx(7_650)


def test_every_state_and_dc_has_parameters():
    states = params()["states"]
    assert len(states) == 51
    for code, s in states.items():
        assert s.get("none") or s["brackets"]["single"][0][0] == 0, code


@pytest.mark.parametrize("state", ["TX", "FL", "WA", "NV", "TN", "SD", "WY", "AK", "NH"])
def test_no_wage_tax_states(state):
    assert state_income_tax(150_000, state).tax == 0


def test_california_with_exemption_credit():
    # taxable 94,460 through six brackets, less the 153 dollar credit
    assert state_income_tax(100_000, "CA").tax == pytest.approx(5_223.42 - 153, abs=0.05)


def test_flat_states():
    assert state_income_tax(100_000, "PA").tax == pytest.approx(3_070)
    assert state_income_tax(100_000, "IL").tax == pytest.approx((100_000 - 2_925) * 0.0495)
    assert state_income_tax(300_000, "IL").tax == pytest.approx(300_000 * 0.0495)  # no exemption above 250k
    assert state_income_tax(100_000, "GA").tax == pytest.approx((100_000 - 15_000) * 0.0499)


def test_connecticut_exemption_phases_out():
    # exemption 15,000 less 10,000 above 30,000 of AGI, taxable 35,000
    assert state_income_tax(40_000, "CT").tax == pytest.approx(200 + 25_000 * 0.045)


def test_maryland_exemption_steps_down():
    # half exemption between 100k and 125k: taxable 110,000 - 3,350 - 1,600
    assert state_income_tax(110_000, "MD").tax == pytest.approx(20 + 30 + 40 + 97_000 * 0.0475 + 5_050 * 0.05)


def test_alabama_deducts_federal_tax_and_phases_standard_deduction():
    fed = federal_income_tax(80_000)
    taxable = 80_000 - 2_500 - 1_500 - fed
    assert state_income_tax(80_000, "AL").tax == pytest.approx(10 + 100 + (taxable - 3_000) * 0.05)


def test_utah_credit_phases_out():
    expected = 50_000 * 0.045 - (966 - 0.013 * (50_000 - 17_652))
    assert state_income_tax(50_000, "UT").tax == pytest.approx(expected)


def test_new_york_recapture_reaches_flat_rate():
    r = state_income_tax(300_000, "NY")
    assert r.tax == pytest.approx(0.0685 * r.taxable_income)
    below = state_income_tax(100_000, "NY")
    assert below.tax < 0.059 * below.taxable_income


def test_nyc_single_100k_matches_published_example():
    # Published 2026 example: about 4,861 state tax and 3,441 city tax at 100,000
    t = taxes(100_000, "NY", "single", cbsa="35620", local_state="NY")
    assert t.state == pytest.approx(4_861, abs=2)
    assert t.local == pytest.approx(3_441, abs=2)


def test_local_tax_needs_matching_state():
    lived_in_oregon = taxes(300_000, "OR", cbsa="38900", local_state="OR")
    lived_in_washington = taxes(300_000, "WA", cbsa="38900", local_state="OR")
    assert lived_in_oregon.local > 0
    assert lived_in_washington.local == 0
    assert taxes(300_000, "OR", cbsa="38900", include_local=False, local_state="OR").local == 0


def test_portland_local_taxes_start_above_thresholds():
    assert taxes(120_000, "OR", cbsa="38900", local_state="OR").local == 0


@pytest.mark.parametrize("state,cbsa", [("TX", None), ("NY", "35620"), ("OH", "17410"), ("CA", None), ("MD", "12580")])
def test_gross_for_take_home_inverts_taxes(state, cbsa):
    target = 85_000
    gross = gross_for_take_home(target, state, "single", cbsa=cbsa, local_state=state)
    assert taxes(gross, state, "single", cbsa=cbsa, local_state=state).take_home == pytest.approx(target, abs=1)


def test_bad_filing_status():
    with pytest.raises(ValueError):
        federal_income_tax(50_000, "hoh")
