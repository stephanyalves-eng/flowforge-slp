from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
PAGES = [
    "app/Home.py",
    *(f"app/pages/{p.name}" for p in sorted((ROOT / "app" / "pages").glob("*.py"))),
]


@pytest.fixture()
def study_env(monkeypatch: pytest.MonkeyPatch, study_dir: Path, dataset_dir: Path) -> None:
    monkeypatch.setenv("FLOWFORGE_STUDY_DIR", str(study_dir))
    monkeypatch.setenv("FLOWFORGE_DATASET_DIR", str(dataset_dir))


def test_there_are_seven_pages_plus_home() -> None:
    assert len(PAGES) == 8


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_without_exception(page: str, study_env: None) -> None:
    at = AppTest.from_file(str(ROOT / page), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    text = " ".join(w.value for w in at.warning)
    assert "SYNTHETIC" in text or page == "app/Home.py"  # synthetic label on every page


@pytest.mark.parametrize("page", PAGES[1:])
def test_missing_study_shows_error_state(
    page: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FLOWFORGE_STUDY_DIR", str(tmp_path / "nothing"))
    at = AppTest.from_file(str(ROOT / page), default_timeout=60).run()
    assert not at.exception
    assert any("No study found" in e.value for e in at.error)
    assert any(b.label == "Build study now" for b in at.button)


def test_pages_are_thin_wrappers() -> None:
    for page in (ROOT / "app" / "pages").glob("*.py"):
        assert len(page.read_text(encoding="utf-8").splitlines()) <= 8, page.name
        text = page.read_text(encoding="utf-8")
        assert "flowforge.ui.views" in text
        assert "cp_model" not in text and "simpy" not in text  # no engine inside the UI


def _load(script: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(script, ROOT / "scripts" / f"{script}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_export_dashboard_script(tmp_path: Path, study_dir: Path, dataset_dir: Path) -> None:
    mod = _load("export_dashboard")
    out = tmp_path / "pbi"
    rc = mod.main(["--study", str(study_dir), "--dataset", str(dataset_dir), "--out", str(out)])
    assert rc == 0 and (out / "manifest.json").exists()


def test_build_study_script(tmp_path: Path) -> None:
    mod = _load("build_study")
    out = tmp_path / "s"
    assert mod.main(["--out", str(out), "--replications", "2"]) == 0
    assert (out / "study_meta.json").exists()
