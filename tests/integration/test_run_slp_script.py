from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_run_slp_script_writes_outputs(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("run_slp", ROOT / "scripts" / "run_slp.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["--out", str(tmp_path)]) == 0
    text = (tmp_path / "diagnostics.md").read_text(encoding="utf-8")
    assert "SYNTHETIC dataset FF-SLP-001" in text
    assert "APPROXIMATE_MANHATTAN_CENTROID" in text
    assert (tmp_path / "from_to_units_per_day.csv").exists()
