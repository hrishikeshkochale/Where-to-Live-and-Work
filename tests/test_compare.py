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
    df = compare.personal_table(130_000, AUSTIN, "15-1252", min_jobs=0)
    row = df[df["cbsa"].eq(AUSTIN)].iloc[0]
    assert row["needed_salary"] == pytest.approx(130_000, abs=1)
    assert df["median_vs_needed"].is_monotonic_decreasing


def test_featured_occupations_rank_without_errors():
    for soc in data.FEATURED:
        assert len(compare.rank_metros(soc, min_jobs=200)) > 20
