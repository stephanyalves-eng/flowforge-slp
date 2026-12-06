from __future__ import annotations

import itertools
from collections.abc import Callable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.craft import run_craft
from flowforge.optimization.exhaustive import solve_exhaustive
from flowforge.optimization.objective import CostModel

SIZES = st.tuples(st.integers(3, 5), st.integers(0, 2)).map(lambda t: (t[0], t[0] + t[1]))


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), size=SIZES)
def test_cpsat_equals_exhaustive_and_craft_is_sound(
    random_model_factory: Callable[[int, int, int], CostModel], seed: int, size: tuple[int, int]
) -> None:
    n, m = size
    model = random_model_factory(seed, n, m)
    assert model.evaluate(model.baseline).feasible  # generator guarantees a feasible baseline

    ex = solve_exhaustive(model)
    assert ex.breakdown is not None and ex.feasible_count >= 1

    cs = solve_cpsat(model, scale=1_000_000, seed=seed)
    assert cs.status == "OPTIMAL"
    assert cs.breakdown is not None and cs.assignment is not None
    assert cs.breakdown.feasible
    # CP-SAT proves optimality of the scaled model; the exact objective of its layout must match
    # the enumerated optimum up to the documented rounding bound
    assert cs.breakdown.z_total == pytest.approx(
        ex.breakdown.z_total, abs=2 * cs.rounding_error_bound + 1e-9
    )
    assert cs.breakdown.z_total >= ex.breakdown.z_total - 1e-9  # never better than the optimum

    craft = run_craft(model)
    assert craft.breakdown.feasible
    assert craft.breakdown.z_total >= ex.breakdown.z_total - 1e-9
    assert craft.breakdown.z_total <= model.evaluate(model.baseline).z_total + 1e-9
    zs = [s.z_after for s in craft.history]
    assert all(b < a for a, b in itertools.pairwise(zs))


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), size=SIZES, cap=st.integers(0, 3))
def test_relocation_bounds_agree_with_enumeration(
    random_model_factory: Callable[[int, int, int], CostModel],
    seed: int,
    size: tuple[int, int],
    cap: int,
) -> None:
    model = random_model_factory(seed, *size)
    ex = solve_exhaustive(model, max_relocations=cap)
    cs = solve_cpsat(model, max_relocations=cap, seed=seed)
    assert ex.breakdown is not None  # the baseline (0 relocations) is always feasible
    assert cs.breakdown is not None and cs.assignment is not None
    assert len(model.relocations(cs.assignment)) <= cap
    assert cs.breakdown.z_total == pytest.approx(
        ex.breakdown.z_total, abs=2 * cs.rounding_error_bound + 1e-9
    )
