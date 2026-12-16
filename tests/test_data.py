import pytest

from wheretolive import dataset as data
from wheretolive.taxes import params

EXPECTED_LOCAL_STATE = {
    "35620": "NY", "37980": "PA", "38300": "PA", "12580": "MD", "26900": "IN", "18140": "OH",
    "17410": "OH", "17140": "OH", "19820": "MI", "31140": "KY", "30460": "KY", "28140": "MO",
    "41180": "MO", "13820": "AL", "38900": "OR",
}


def test_shapes():
    assert len(data.metros()) == 387
    assert len(data.occupations()) == 818
    assert not data.metros()["state"].eq("PR").any()


def test_featured_professions_present():
    occ = data.occupations()
    for soc, title in data.FEATURED.items():
        assert occ.at[soc, "title"] == title
        assert occ.at[soc, "metros"] > 250


def test_every_metro_state_has_tax_parameters():
    states = set(params()["states"])
    for ss in data.metros()["state_list"]:
        assert set(ss) <= states


def test_local_taxes_point_at_the_right_metros():
    m = data.metros()
    local = params()["local"]
    for cbsa in local:
        assert cbsa in m.index
    for cbsa, state in EXPECTED_LOCAL_STATE.items():
        assert m.at[cbsa, "state"] == state


def test_wage_percentiles_are_ordered():
    w = data.wages().dropna(subset=["p10", "p25", "p50", "p75", "p90"])
    assert (w["p10"] <= w["p25"]).all()
    assert (w["p25"] <= w["p50"]).all()
    assert (w["p50"] <= w["p75"]).all()
    assert (w["p75"] <= w["p90"]).all()
    flagged = w[w["topcoded"]]
    assert (flagged[["p50", "p75", "p90"]].max(axis=1) >= data.manifest()["oews"]["top_code"]).all()


def test_known_values_survive_the_pipeline():
    # BLS OEWS May 2025: software developers in Austin
    row = data.wages_for("15-1252").loc["12420"]
    assert int(row["jobs"]) == 31_960
    assert int(row["p50"]) == 134_120


@pytest.mark.parametrize("query,cbsa", [
    ("austin", "12420"), ("Austin, TX", "12420"), ("12420", "12420"),
    ("Portland, ME", "38860"), ("portland", "38900"), ("new york", "35620"),
    # everyday names people type to the assistant and the CLI
    ("New York City", "35620"), ("NYC", "35620"), ("LA", "31080"), ("Bay Area", "41860"), ("SF", "41860"),
    ("Washington DC", "47900"), ("DC", "47900"), ("Twin Cities", "33460"), ("Philly", "37980"),
    ("Saint Louis", "41180"), ("St Louis", "41180"), ("Portland OR", "38900"), ("Portland ME", "38860"),
    ("Austin TX", "12420"), ("Columbia SC", "17900"), ("Jersey City", "35620"),
])
def test_find_metro(query, cbsa):
    assert data.find_metro(query) == cbsa


@pytest.mark.parametrize("query,soc", [
    ("software dev", "15-1252"), ("registered nurses", "29-1141"), ("13-2011", "13-2011"),
    ("data scientist", "15-2051"),
])
def test_find_occupation(query, soc):
    assert data.find_occupation(query) == soc


def test_unknown_lookups_raise():
    with pytest.raises(KeyError):
        data.find_metro("zzzz qqqq")
