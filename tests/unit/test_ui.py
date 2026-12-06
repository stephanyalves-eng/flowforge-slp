from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from flowforge.analytics.study import Study, load_study
from flowforge.ui.charts import (
    ci_figure,
    departments_in_messages,
    frontier_figure,
    layout_alt_text,
    layout_figure,
    paired_figure,
    scenario_cost_figure,
)
from flowforge.ui.theme import (
    DEFAULT_THEME,
    OKABE_ITO,
    contrast_ratio,
    load_theme,
)
from flowforge.ui.views.data_manager import safe_extract

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def study(study_dir: Path, dataset_dir: Path) -> Study:
    return load_study(study_dir, dataset_dir)


def test_contrast_ratio_known_values() -> None:
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast_ratio("#FFFFFF", "#FFFFFF") == pytest.approx(1.0)


def test_default_theme_is_accessible_and_labelled_neutral() -> None:
    assert contrast_ratio(DEFAULT_THEME.text, DEFAULT_THEME.background) >= 4.5
    assert "placeholder" in DEFAULT_THEME.status.lower()
    assert len(OKABE_ITO) == len(set(OKABE_ITO))


def test_committed_tokens_are_sa_design_system_and_accessible() -> None:
    t = load_theme()
    assert t.is_brand and "SA Design System 2.0" in t.name
    assert t.primary == "#06402B" and t.background == "#FBF9F4"
    for fg in (t.text, t.muted, t.primary, t.favorable, t.unfavorable):
        assert contrast_ratio(fg, t.background) >= 4.5, fg
    # the brand accent is decoration only: it is not one of the categorical data colours
    assert t.accent not in t.categorical


def test_load_theme_without_tokens_and_with_tokens(tmp_path: Path) -> None:
    assert load_theme(tmp_path / "missing.json") is DEFAULT_THEME
    ok = tmp_path / "tokens.json"
    ok.write_text(
        json.dumps({"name": "x", "colors": {"primary": "#112233", "text": "#000000"}}),
        encoding="utf-8",
    )
    t = load_theme(ok)
    assert t.is_brand and t.primary == "#112233"
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"colors": {"text": "#EEEEEE", "background": "#FFFFFF"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="contrast"):
        load_theme(bad)


def test_layout_figure_elements(study: Study) -> None:
    lid = study.layout_of("S3-K3")
    flows = pd.DataFrame(
        [
            {"from_id": f.from_id, "to_id": f.to_id, "units_per_day": f.trips_per_day}
            for f in study.dataset.flows
        ]
    )
    fig = layout_figure(
        study.dataset,
        lid,
        baseline_layout_id=study.layout_of("S0"),
        flows=flows,
        violations={"D05"},
    )
    names = {t.name for t in fig.data}
    assert {"Departments", "Access points"} <= names
    labels = " ".join(str(x) for t in fig.data if t.name == "Departments" for x in t.text)
    assert "D05" in labels and "(moved)" in labels and "[violation]" in labels
    assert any(s.line.width == 4 for s in fig.layout.shapes)  # violation outline
    assert fig.layout.xaxis.title.text and fig.layout.yaxis.title.text


def test_alt_text_and_message_parsing(study: Study) -> None:
    alt = layout_alt_text(study.dataset, study.layout_of("S3-K3"), study.layout_of("S0"), set())
    assert "D05" in alt and "none" in alt
    assert departments_in_messages(["D01 overlaps D02", "x"]) == {"D01", "D02"}


def test_every_chart_has_title_and_axis_titles(study: Study) -> None:
    sc = study.tables["scenarios"]
    figs = [
        scenario_cost_figure(sc),
        frontier_figure(sc),
        ci_figure(study.tables["simulation_summary"], "lead_time_h_mean", "h"),
        paired_figure(study.tables["simulation_paired"], "lead_time_h_mean"),
    ]
    for fig in figs:
        assert fig.layout.title.text, "chart without a title"
        assert fig.layout.xaxis.title.text and fig.layout.yaxis.title.text


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_safe_extract_rejects_zip_slip(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsafe path"):
        safe_extract(_zip({"../evil.txt": b"x"}), tmp_path / "t")
    assert not (tmp_path / "evil.txt").exists()
    ok = tmp_path / "ok"
    ok.mkdir()
    safe_extract(_zip({"a/b.txt": b"x"}), ok)
    assert (ok / "a" / "b.txt").read_bytes() == b"x"
