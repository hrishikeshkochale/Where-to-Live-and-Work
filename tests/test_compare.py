import pandas as pd
import pytest

from wheretolive import compare
from wheretolive import dataset as data

CHICAGO, AUSTIN, NYC, PORTLAND = "16980", "12420", "35620", "38900"


def test_same_metro_needs_same_salary():
    c = compare.equivalent_salary(90_000, AUSTIN, AUSTIN)
    assert c.destination.salary == pytest.approx(90_000, abs=1)


def test_real_take_home_is_equalized():
    c = compare.equivalent_salary(120_000, CHICAGO, NYC)
    assert c.destination.real_take_home == pytest.approx(c.origin.real_take_home, rel=1e-4)
    assert c.destination.salary > c.origin.salary
    assert c.destination.local_place == "New York City"


def test_round_trip_returns_to_start():
    there = compare.equivalent_salary(110_000, CHICAGO, AUSTIN)
    back = compare.equivalent_salary(there.destination.salary, AUSTIN, CHICAGO)
    assert back.destination.salary == pytest.approx(110_000, abs=5)


def test_residence_state_choice():
    oregon = compare.equivalent_salary(150_000, AUSTIN, PORTLAND, destination_state="OR")
    washington = compare.equivalent_salary(150_000, AUSTIN, PORTLAND, destination_state="WA")
    assert washington.destination.salary < oregon.destination.salary
    with pytest.raises(ValueError):
        compare.equivalent_salary(150_000, AUSTIN, PORTLAND, destination_state="CA")


def test_pay_percentile_interpolates():
    row = pd.Series({"p10": 50, "p25": 60, "p50": 80, "p75": 100, "p90": 120})
    assert compare.pay_percentile(80, row) == pytest.approx(50)
    assert compare.pay_percentile(70, row) == pytest.approx(37.5)
    assert compare.pay_percentile(10, row) == 5
    assert compare.pay_percentile(500, row) == 95


@pytest.mark.parametrize("n,s", [(1, "1st"), (2, "2nd"), (3, "3rd"), (11, "11th"), (12, "12th"), (63, "63rd")])
def test_ordinal(n, s):
    assert compare.ordinal(n) == s


def test_rank_metros_sorted_and_filtered():
    df = compare.rank_metros("29-1141", min_jobs=1_000, states=["TX"])
    assert (df["jobs"] >= 1_000).all()
    assert df["states"].str.contains("TX").all()
    assert df["real_take_home"].is_monotonic_decreasing
    by_rent = compare.rank_metros("29-1141", by="rent_to_income", min_jobs=1_000)
    assert by_rent["rent_to_income"].dropna().is_monotonic_increasing


def test_score_is_bounded():
    df = compare.rank_metros("15-1252", by="score")
    assert df["score"].between(0, 100).all()


def test_personal_table_origin_row_needs_current_salary():
    df = compare.personal_table(130_000, AUSTIN, "15-1252", min_jobs=0, sort="median")
    row = df[df["cbsa"].eq(AUSTIN)].iloc[0]
    assert row["needed_salary"] == pytest.approx(130_000, abs=1)
    assert row["rank_offer"] == pytest.approx(130_000, rel=1e-6)
    assert df["median_vs_needed"].is_monotonic_decreasing


def test_featured_occupations_rank_without_errors():
    for soc in data.FEATURED:
        assert len(compare.rank_metros(soc, min_jobs=200)) > 20


def test_rank_match_interpolates_and_scales_tails():
    origin = pd.Series({"p10": 50, "p25": 60, "p50": 80, "p75": 100, "p90": 120})
    dest = pd.Series({"p10": 100, "p25": 120, "p50": 160, "p75": 200, "p90": 240})
    mid = compare.rank_matched_salary(90, origin, dest)
    assert mid.percentile == pytest.approx(62.5)
    assert mid.salary == pytest.approx(180)
    assert not mid.outside_published_range
    low = compare.rank_matched_salary(40, origin, dest)
    assert low.outside_published_range and low.salary == pytest.approx(80)
    high = compare.rank_matched_salary(150, origin, dest)
    assert high.salary == pytest.approx(300)


def test_rank_offer_same_metro_is_neutral():
    c = compare.equivalent_salary(120_000, AUSTIN, AUSTIN)
    offer = compare.rank_offer(c, "15-1252")
    assert offer.match.salary == pytest.approx(120_000, rel=1e-6)
    assert offer.vs_today == pytest.approx(0, abs=1e-6)


def test_personal_table_rank_columns():
    df = compare.personal_table(134_000, CHICAGO, "15-1252", min_jobs=500)
    assert df["rank_offer_vs_needed"].dropna().is_monotonic_decreasing
    assert 40 < df.attrs["origin_percentile"] < 60
    by_median = compare.personal_table(134_000, CHICAGO, "15-1252", min_jobs=500, sort="median")
    assert by_median["median_vs_needed"].is_monotonic_decreasing


def test_remote_table():
    df = compare.remote_table(150_000, CHICAGO, min_metro_jobs=100_000)
    assert df["vs_today"].is_monotonic_decreasing
    home = df[df["cbsa"].eq(CHICAGO)].iloc[0]
    assert home["vs_today"] == pytest.approx(0, abs=1e-9)
    assert (df["total_jobs"] >= 100_000).all()
    texas = df[df["state"].eq("TX")]
    assert (texas["state_tax"] == 0).all()
    with pytest.raises(ValueError):
        compare.remote_table(0, CHICAGO)


def test_rank_phrase():
    assert compare.rank_phrase(5) == "below the 10th percentile"
    assert compare.rank_phrase(95) == "above the 90th percentile"
    assert compare.rank_phrase(62.4) == "at the 62nd percentile"


def test_monthly_payment_matches_amortization_formula():
    # 300,000 at 6% for 30 years is a textbook 1,798.65 a month
    assert compare.monthly_payment(300_000, 0.06) == pytest.approx(1_798.65, abs=0.01)
    assert compare.monthly_payment(120_000, 0.0, years=10) == pytest.approx(1_000)


def test_home_cost_uses_typical_home_and_local_tax_rate():
    m = data.metros().loc[AUSTIN]
    h = compare.home_cost(AUSTIN, down_share=0.2, rate=0.07)
    assert h.price == pytest.approx(m["home_value"])
    assert h.loan == pytest.approx(0.8 * m["home_value"])
    assert h.property_tax == pytest.approx(m["home_value"] * m["property_tax_rate"] / 12)
    assert h.income_needed == pytest.approx(h.monthly * 12 / 0.28)
    assert 0.01 < m["property_tax_rate"] < 0.025


def test_home_table_with_occupation():
    df = compare.home_table("29-1141", min_jobs=1_000)
    assert df["median_vs_needed"].is_monotonic_decreasing
    assert (df["jobs"] >= 1_000).all()
    cheaper = compare.home_table(None, down_share=0.5)
    assert cheaper["income_needed"].is_monotonic_increasing
