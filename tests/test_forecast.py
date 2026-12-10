import io
import sys
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from wheretolive import dataset as data
from wheretolive import forecast

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import build_history as bh  # noqa: E402

AUSTIN, BOSTON, SOFTWARE = "12420", "14460", "15-1252"


def test_projection_grows_at_the_national_pace():
    p = forecast.project_value(100_000, 20_000, years=3)
    g = data.forecast_params()["national_growth"]
    assert p.median == pytest.approx(100_000 * (1 + g) ** 3)
    assert p.low < p.median < p.high
    assert p.year == p.base_year + 3
    with pytest.raises(ValueError):
        forecast.project_value(100_000, 20_000, years=5)


def test_ranges_widen_with_the_horizon_and_shrink_with_size():
    r = data.forecast_params()["ranges"]
    labels = data.forecast_params()["size_labels"]
    for lab in labels:
        widths = [r[h][lab][1] - r[h][lab][0] for h in ("1", "2", "3")]
        assert widths == sorted(widths)
    for h in ("1", "2", "3"):
        widths = [r[h][lab][1] - r[h][lab][0] for lab in labels]
        assert widths == sorted(widths, reverse=True)


def test_austin_software_developers():
    p = forecast.project(AUSTIN, SOFTWARE)
    assert p.base == 134_120
    assert p.size_label == "10,000 jobs or more"
    h = forecast.history(AUSTIN, SOFTWARE)
    assert h.index.tolist() == [2021, 2022, 2023, 2024, 2025]
    assert h.at[2025, "metro"] == 134_120
    assert h.at[2025, "us"] == 135_980
    assert not h["boundary_changed"].any()


def test_history_flags_redrawn_metros_and_skips_uncovered_occupations():
    assert forecast.history(BOSTON, SOFTWARE)["boundary_changed"].all()
    assert forecast.history(AUSTIN, "15-1211") is None  # computer systems analysts: not in the history set
    assert forecast.project(AUSTIN, "15-1211") is not None


def test_job_outlook():
    p = data.projections()
    assert set(data.occupations().index) <= set(p.index)
    assert p.at["00-0000", "growth_pct"] == pytest.approx(3.5)
    assert p.at[SOFTWARE, "growth_pct"] == pytest.approx(10.2)
    assert p.at["15-2051", "growth_pct"] == pytest.approx(34.6)


def test_assemble_recodes_new_england_and_flags_the_change():
    metro = {
        2023: pd.DataFrame({"AREA": ["71650", "12420"], "OCC_CODE": [SOFTWARE, SOFTWARE],
                            "TOT_EMP": ["50,000", "30,000"], "A_MEDIAN": ["150000", "#"]}),
        2025: pd.DataFrame({"AREA": ["14460", "12420"], "OCC_CODE": [SOFTWARE, SOFTWARE],
                            "TOT_EMP": ["52000", "31960"], "A_MEDIAN": ["160000", "134120"]}),
    }
    national = {y: pd.DataFrame({"OCC_CODE": ["00-0000", SOFTWARE], "O_GROUP": ["total", "detailed"],
                                 "TOT_EMP": ["1", "2"], "A_MEDIAN": ["50000", "130000"]}) for y in metro}
    hist, nat = bh.assemble(metro, national)
    boston = hist[hist["cbsa"] == BOSTON]
    assert boston["year"].tolist() == [2023, 2025]
    assert boston["boundary_changed"].all()
    austin = hist[hist["cbsa"] == AUSTIN].set_index("year")["median"]
    assert austin[2023] == 239_200  # BLS top code
    assert not hist.loc[hist["cbsa"] == AUSTIN, "boundary_changed"].any()
    assert len(nat) == 4


def test_read_oews_skips_excel_lock_files(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.append(["area", "occ_code", "a_median"])
    wb.active.append(["12420", SOFTWARE, "134120"])
    buf = io.BytesIO()
    wb.save(buf)
    path = tmp_path / "oesm22ma.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("oesm22ma/~$MSA_M2022_dl.xlsx", b"lock")
        z.writestr("oesm22ma/MSA_M2022_dl.xlsx", buf.getvalue())
    df = bh.read_oews(path, "MSA_M2022_dl.xlsx")
    assert df.columns.tolist() == ["AREA", "OCC_CODE", "A_MEDIAN"]
    assert df.iloc[0]["A_MEDIAN"] == "134120"


def test_projections_table():
    dash, none = chr(0x2013), chr(0x2014)  # BLS headers use an en dash; blank cells an em dash
    table = pd.DataFrame({
        "2025 National Employment Matrix code": ["00-0000", "11-0000", SOFTWARE, "99-9999"],
        "Occupation type": ["Summary", "Summary", "Line item", "Line item"],
        "Employment, 2025": ["170280.8", "1", "1717.8", "1"],
        "Employment, 2035": ["176198.5", "1", "1892.6", "1"],
        f"Employment change, percent, 2025{dash}35": ["3.5", "0", "10.2", "0"],
        f"Occupational openings, 2025{dash}35 annual average": ["17461.8", "0", "95.3", "0"],
        "Typical education needed for entry": [none, none, "Bachelor's degree", "None"],
    })
    out = bh.projections(table, [SOFTWARE])
    assert out["soc"].tolist() == ["00-0000", SOFTWARE]
    sw = out.set_index("soc").loc[SOFTWARE]
    assert (sw["jobs_start"], sw["jobs_end"], sw["openings_per_year"]) == (1_717_800, 1_892_600, 95_300)
    assert out.attrs["period"] == "2025-2035"
