import pytest

from wheretolive import compare, jobs
from wheretolive import dataset as data

SOFTWARE, NURSES = "15-1252", "29-1141"
AUSTIN, CHICAGO = "12420", "16980"


def test_levels_use_the_published_percentiles():
    for level, (_, lo, hi) in jobs.LEVELS.items():
        if level == "match":
            continue
        df = jobs.market(SOFTWARE, level, min_jobs=1000).set_index("cbsa")
        row = data.wages_for(SOFTWARE).loc[AUSTIN]
        assert df.at[AUSTIN, "target_low"] == row[f"p{lo}"]
        assert df.at[AUSTIN, "target_high"] == row[f"p{hi}"]
        assert row[f"p{lo}"] <= df.at[AUSTIN, "target_mid"] <= row[f"p{hi}"]


def test_openings_share_the_national_projection_by_jobs():
    df = jobs.market(NURSES, min_jobs=0).set_index("cbsa")
    national = data.projections().at[NURSES, "openings_per_year"]
    us_jobs = data.occupations().at[NURSES, "us_jobs"]
    assert df.at[CHICAGO, "openings"] == pytest.approx(national * df.at[CHICAGO, "jobs"] / us_jobs)
    assert df["openings"].sum() < national  # metros hold most, not all, of the jobs


def test_floor_is_the_salary_that_keeps_your_life():
    df = jobs.market(SOFTWARE, origin=CHICAGO, salary=134_000, min_jobs=1000).set_index("cbsa")
    expected = compare.equivalent_salary(134_000, CHICAGO, AUSTIN).destination.salary
    assert df.at[AUSTIN, "needed"] == pytest.approx(expected)
    assert df.at[AUSTIN, "target_vs_needed"] == pytest.approx(df.at[AUSTIN, "target_mid"] / expected - 1)


def test_match_carries_your_pay_rank():
    df = jobs.market(SOFTWARE, "match", origin=CHICAGO, salary=134_000, min_jobs=1000).set_index("cbsa")
    w = data.wages_for(SOFTWARE)
    expected = compare.rank_matched_salary(134_000, w.loc[CHICAGO], w.loc[AUSTIN]).salary
    assert df.at[AUSTIN, "target_mid"] == pytest.approx(expected)
    assert df.at[AUSTIN, "target_low"] <= expected <= df.at[AUSTIN, "target_high"]
    with pytest.raises(ValueError):
        jobs.market(SOFTWARE, "match")


def test_sorting_filtering_and_links():
    df = jobs.market(SOFTWARE, sort="lq", states=["TX"], min_jobs=500)
    assert df["lq"].is_monotonic_decreasing
    assert df["states"].str.contains("TX").all()
    assert df.index[0] == 1
    links = jobs.search_links("Software Developers", "Austin, TX")
    assert links["Indeed"] == "https://www.indeed.com/jobs?q=Software+Developers&l=Austin%2C+TX"
    assert links["LinkedIn"].endswith("keywords=Software+Developers&location=Austin%2C+TX")
    with pytest.raises(ValueError):
        jobs.market(SOFTWARE, sort="salary")
