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
    # taxable 94,100 through six 2026 brackets, less the 158 dollar exemption credit
    expected = (11_456 * 0.01 + 15_701 * 0.02 + 15_704 * 0.04 + 16_637 * 0.06 + 15_699 * 0.08
                + (94_100 - 75_197) * 0.093 - 158)
    assert state_income_tax(100_000, "CA").tax == pytest.approx(expected)


def test_flat_states():
    assert state_income_tax(100_000, "PA").tax == pytest.approx(3_070)
    assert state_income_tax(100_000, "IL").tax == pytest.approx((100_000 - 2_925) * 0.0495)
    assert state_income_tax(300_000, "IL").tax == pytest.approx(300_000 * 0.0495)  # no exemption above 250k
    assert state_income_tax(100_000, "GA").tax == pytest.approx((100_000 - 15_000) * 0.0499)


def test_connecticut_exemption_phase_out_and_personal_credit():
    # exemption 15,000 less 10,000 above 30,000 of AGI, taxable 35,000, then a 10% personal tax credit
    assert state_income_tax(40_000, "CT").tax == pytest.approx((200 + 25_000 * 0.045) * 0.9)


def test_connecticut_recapture_adds_tax_at_high_income():
    plain = 10_000 * 0.02 + 40_000 * 0.045 + 50_000 * 0.055 + 100_000 * 0.06 + 50_000 * 0.065 + 50_000 * 0.069
    # 300,000 of income: 250 add-back, 250 low and 1,800 middle recapture
    assert state_income_tax(300_000, "CT").tax == pytest.approx(plain + 250 + 250 + 1_800)


def test_maryland_exemption_steps_down():
    # half exemption between 100k and 125k: taxable 110,000 - 3,350 - 1,600
    assert state_income_tax(110_000, "MD").tax == pytest.approx(20 + 30 + 40 + 97_000 * 0.0475 + 5_050 * 0.05)


def test_alabama_deducts_federal_tax_and_phases_standard_deduction():
    fed = federal_income_tax(80_000)
    taxable = 80_000 - 2_500 - 1_500 - fed
    assert state_income_tax(80_000, "AL").tax == pytest.approx(10 + 100 + (taxable - 3_000) * 0.05)


def test_utah_credit_phases_out():
    expected = 50_000 * 0.0445 - (966 - 0.013 * (50_000 - 18_696))
    assert state_income_tax(50_000, "UT").tax == pytest.approx(expected)


def test_new_york_recapture_reaches_flat_rate():
    r = state_income_tax(300_000, "NY")
    assert r.tax == pytest.approx(0.0685 * r.taxable_income)
    below = state_income_tax(100_000, "NY")
    assert below.tax < 0.059 * below.taxable_income


def test_nyc_single_100k_matches_policyengine():
    # PolicyEngine US 2.196: 4,859.75 state tax; 3,174.69 city tax after the school tax credits
    t = taxes(100_000, "NY", "single", cbsa="35620", local_state="NY")
    assert t.state == pytest.approx(4_859.75, abs=0.05)
    assert t.local == pytest.approx(3_174.69, abs=0.05)


def test_south_carolina_2026_reform():
    # Act 110 of 2026: deduction of 15,000 phasing out from 40,000 over 55,000; 5.21% less 966
    deduction = 15_000 * (1 - 10_000 / 55_000)
    assert state_income_tax(50_000, "SC").tax == pytest.approx(0.0521 * (50_000 - deduction) - 966)
    assert state_income_tax(100_000, "SC").tax == pytest.approx(0.0521 * 100_000 - 966)


def test_ohio_and_west_virginia_2026():
    assert state_income_tax(100_000, "OH").tax == pytest.approx(26_050 * 0.01274 + 72_050 * 0.0275)
    assert state_income_tax(30_000, "OH").tax == pytest.approx(0.01274 * 26_050 + 0.0275 * 1_550)
    assert state_income_tax(100_000, "WV").tax == pytest.approx(1_950.5 + 38_000 * 0.0458)


def test_massachusetts_deducts_payroll_tax_and_idaho_grocery_credit():
    assert state_income_tax(100_000, "MA").tax == pytest.approx((100_000 - 4_400 - 2_000) * 0.05)
    idaho = state_income_tax(100_000, "ID")
    assert idaho.tax == pytest.approx((100_000 - 16_100 - 4_922.74) * 0.053 - 155)


def test_federal_itemizes_state_and_local_tax():
    t = taxes(300_000, "NY", cbsa="35620", local_state="NY")
    assert t.federal < federal_income_tax(300_000)
    assert t.federal == pytest.approx(federal_income_tax(300_000, state_local_tax=t.state + t.local))
    # no-income-tax states keep the standard deduction
    assert taxes(300_000, "TX").federal == pytest.approx(federal_income_tax(300_000))


def test_salt_cap_phases_down():
    from wheretolive.taxes import salt_cap
    assert salt_cap(200_000) == 40_400
    assert salt_cap(605_000) == pytest.approx(40_400 - 30_000)
    assert salt_cap(2_000_000) == 10_000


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
