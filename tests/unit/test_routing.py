from __future__ import annotations

import math

import pytest

from flowforge.core.schemas import Corridor, FlowForgeDataset, Obstacle, PlantSpec, Slot
from flowforge.geometry.routing import RoutingNetwork


def test_tiny_routed_distances_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    net = RoutingNetwork(tiny_dataset.plant, tiny_dataset.slots)
    # access points: SL01 (5, 9)  SL02 (15, 9)  SL03 (5, 11); corridor y in [9, 11]
    assert net.distance_m("SL01", "SL02") == pytest.approx(10.0)  # same side: |dx| only
    assert net.distance_m("SL01", "SL03") == pytest.approx(2.0)  # across the corridor: |dy|
    assert net.distance_m("SL02", "SL03") == pytest.approx(12.0)  # 10 + 2
    assert net.distance_m("SL01", "SL01") == 0.0
    assert net.distance_m("SL03", "SL02") == net.distance_m("SL02", "SL03")  # symmetric
    assert net.unreachable_slots() == ()


def test_matrix_matches_pairwise(tiny_dataset: FlowForgeDataset) -> None:
    net = RoutingNetwork(tiny_dataset.plant, tiny_dataset.slots)
    m = net.matrix(["SL01", "SL02", "SL03"])
    assert m[0, 1] == pytest.approx(10.0)
    assert m[2, 1] == pytest.approx(12.0)
    assert (m == m.T).all()


def _plant(corridors: tuple[Corridor, ...], obstacles: tuple[Obstacle, ...] = ()) -> PlantSpec:
    return PlantSpec(
        plant_id="P",
        name="p",
        width_m=40,
        height_m=40,
        shifts_per_day=1,
        shift_duration_h=8,
        working_days_per_month=20,
        corridors=corridors,
        obstacles=obstacles,
    )


def _slot(sid: str, x: float, y: float, ax: float, ay: float) -> Slot:
    return Slot(slot_id=sid, x_m=x, y_m=y, width_m=4, height_m=4, access_x_m=ax, access_y_m=ay)


def test_slot_off_corridor_is_unreachable_never_zero() -> None:
    plant = _plant((Corridor(corridor_id="C", x_m=0, y_m=10, width_m=40, height_m=2),))
    slots = (_slot("A", 0, 6, 2, 10), _slot("B", 30, 20, 32, 20))  # B's access is off-corridor
    net = RoutingNetwork(plant, slots)
    assert math.isinf(net.distance_m("A", "B"))
    assert set(net.unreachable_slots()) == {"A", "B"}


def test_two_corridors_route_through_intersection() -> None:
    horizontal = Corridor(corridor_id="H", x_m=0, y_m=10, width_m=40, height_m=2)
    vertical = Corridor(corridor_id="V", x_m=20, y_m=0, width_m=2, height_m=40)
    plant = _plant((horizontal, vertical))
    slots = (_slot("A", 0, 6, 2, 10), _slot("B", 22, 30, 22, 30))  # A touches H, B touches V
    d = RoutingNetwork(plant, slots).distance_m("A", "B")
    # Manhattan A (2,10) -> B (22,30) = 20 + 20 = 40; the monotone path runs along H to the
    # portal corner (22,10), then up V: exact here because a portal corner lies on that path
    assert d == pytest.approx(40.0)


def test_obstacle_blocks_corridor_leg() -> None:
    corridor = Corridor(corridor_id="C", x_m=0, y_m=10, width_m=40, height_m=2)
    wall = Obstacle(obstacle_id="W", x_m=18, y_m=10, width_m=2, height_m=2)  # fills the corridor
    plant = _plant((corridor,), (wall,))
    slots = (_slot("A", 0, 12, 2, 12), _slot("B", 30, 12, 32, 12))  # both touch the corridor top
    assert math.isinf(RoutingNetwork(plant, slots).distance_m("A", "B"))


def test_obstacle_outside_path_does_not_block() -> None:
    corridor = Corridor(corridor_id="C", x_m=0, y_m=10, width_m=40, height_m=2)
    wall = Obstacle(obstacle_id="W", x_m=18, y_m=30, width_m=2, height_m=2)
    plant = _plant((corridor,), (wall,))
    slots = (_slot("A", 0, 6, 2, 10), _slot("B", 30, 6, 32, 10))
    assert RoutingNetwork(plant, slots).distance_m("A", "B") == pytest.approx(30.0)


def test_generated_expanded_plant_is_fully_connected(dataset_expanded: FlowForgeDataset) -> None:
    net = RoutingNetwork(dataset_expanded.plant, dataset_expanded.slots)
    assert net.unreachable_slots() == ()
    # triangle inequality on a sample (routed distances form a metric)
    ids = net.slot_ids
    for a in ids:
        for b in ids:
            for c in ids:
                assert net.distance_m(a, c) <= net.distance_m(a, b) + net.distance_m(b, c) + 1e-9
