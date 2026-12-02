from __future__ import annotations

from pathlib import Path

import pytest

from flowforge.core.config import PlantConfig, load_plant_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.generator import generate_dataset

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def plant_config() -> PlantConfig:
    return load_plant_config(ROOT / "configs" / "plant.yaml")


@pytest.fixture(scope="session")
def dataset(plant_config: PlantConfig) -> FlowForgeDataset:
    return generate_dataset(plant_config)
