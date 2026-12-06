from __future__ import annotations

from pathlib import Path

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from flowforge.core.config import load_plant_config, load_slp_config
from flowforge.core.schemas import Closeness
from flowforge.data.generator import generate_dataset
from flowforge.slp.from_to import build_from_to, dominant_flows
from flowforge.slp.relationships import derive_flow_relationships

ROOT = Path(__file__).resolve().parents[2]
BASE = load_plant_config(ROOT / "configs" / "plant.yaml")
SLP = load_slp_config(ROOT / "configs" / "slp.yaml")


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_from_to_invariants(seed: int) -> None:
    ds = generate_dataset(BASE.model_copy(update={"random_seed": seed}))
    ft = build_from_to(ds)
    # non-negative, zero diagonal
    assert (ft.units_per_day >= 0).all()
    assert np.allclose(np.diag(ft.units_per_day), 0)
    # conservation: total units moved = sum over products of demand * (operations - 1)
    steps: dict[str, int] = {}
    for r in ds.routing:
        steps[r.product_id] = steps.get(r.product_id, 0) + 1
    expected = sum(p.demand_per_day * (steps[p.product_id] - 1) for p in ds.products)
    assert np.isclose(ft.total_units_per_day, expected)
    # per-product matrices add up to the total
    parts = sum(build_from_to(ds, [p.product_id]).units_per_day for p in ds.products)
    assert np.allclose(parts, ft.units_per_day)
    # symmetric matrix is symmetric and preserves the total
    sym = ft.symmetric_units_per_day()
    assert np.allclose(sym, sym.T)
    assert np.isclose(sym.sum(), 2 * ft.total_units_per_day)


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_flow_derived_relationships_invariants(seed: int) -> None:
    ds = generate_dataset(BASE.model_copy(update={"random_seed": seed}))
    ft = build_from_to(ds)
    derived = derive_flow_relationships(ft, SLP.flow_thresholds)
    assert len(derived) == 45
    assert all(r.closeness is not Closeness.X for r in derived)
    assert any(r.closeness is Closeness.A for r in derived)  # the maximum pair is always A
    top = dominant_flows(ft, 0.8)
    assert top[-1].cumulative_share >= 0.8 - 1e-9
    shares = [f.units_per_day for f in top]
    assert shares == sorted(shares, reverse=True)
