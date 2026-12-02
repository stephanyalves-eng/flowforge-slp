from __future__ import annotations

from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from flowforge.core.config import load_plant_config
from flowforge.core.validation import validate_dataset
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all

ROOT = Path(__file__).resolve().parents[2]
BASE = load_plant_config(ROOT / "configs" / "plant.yaml")


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_any_seed_yields_valid_reproducible_dataset(seed: int) -> None:
    cfg = BASE.model_copy(update={"random_seed": seed})
    ds = generate_dataset(cfg)
    assert validate_all(ds).ok
    assert not validate_dataset(ds).warnings
    assert ds == generate_dataset(cfg)
