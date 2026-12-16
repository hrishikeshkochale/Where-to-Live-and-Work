import pytest

from wheretolive import costs
from wheretolive import dataset as data


def test_bea_method_is_published_rpp():
    m = data.metros()
    assert costs.price_index("bea").equals(m["rpp_all"].astype(float))


def test_current_method_moves_only_by_housing_and_is_bounded():
    m = data.metros()
    cur, bea = costs.price_index("current"), costs.price_index("bea")
    lo, hi = costs.RELATIVE_GROWTH_CLIP
    max_shift = costs.HOUSING_WEIGHT * m["rpp_housing"] * (hi - 1) + 1e-9
    assert ((cur - bea).abs() <= max_shift).all()
    missing = m["rent"].isna() | m[f"rent_{costs.rpp_year()}"].isna()
    assert (cur[missing] == bea[missing]).all()


def test_relative_rent_growth_is_clipped():
    rel = costs.relative_rent_growth().dropna()
    assert rel.between(*costs.RELATIVE_GROWTH_CLIP).all()


def test_housing_weight_matches_bea_components():
    w = costs.implied_weights()
    assert w.sum() == pytest.approx(1.0)
    assert w["housing"] == pytest.approx(costs.HOUSING_WEIGHT, abs=0.01)


def test_unknown_method():
    with pytest.raises(ValueError):
        costs.price_index("magic")
