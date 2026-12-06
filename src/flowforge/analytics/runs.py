"""User-adjustable study runs: validated settings, deterministic output folder, one call to run.

The app and scripts use this instead of editing YAML. Settings only override the protocol
parameters of the committed configs (seed, replications, CRN, confidence level, horizon,
selected relocation budget, solver time limit); no modelling value is introduced.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import Field

from flowforge.analytics.study import Study, compute_study_from, write_study
from flowforge.core.config import OptimizationConfig, SimulationConfig
from flowforge.core.provenance import config_hash
from flowforge.core.schemas import FFModel, FlowForgeDataset


class RunSettings(FFModel):
    replications: int = Field(ge=2, le=200)
    base_seed: int = Field(ge=0)
    common_random_numbers: bool = True
    confidence_level: float = Field(gt=0.5, lt=1.0)
    warmup_h: float = Field(ge=0.0)
    horizon_h: float | None = Field(default=None, gt=0.0)  # None: from the plant calendar
    working_hours_per_day: float | None = Field(default=None, gt=0.0, le=24.0)
    selected_relocation_budget: int | None = Field(default=None, ge=1)
    solver_time_limit_s: float = Field(ge=1.0, le=600.0)

    @classmethod
    def from_configs(cls, opt: OptimizationConfig, sim: SimulationConfig) -> RunSettings:
        return cls(
            replications=sim.replications,
            base_seed=sim.base_seed,
            common_random_numbers=sim.common_random_numbers,
            confidence_level=sim.confidence_level,
            warmup_h=sim.warmup_h,
            horizon_h=sim.horizon_h,
            working_hours_per_day=sim.working_hours_per_day,
            selected_relocation_budget=opt.selected_relocation_budget,
            solver_time_limit_s=opt.solver_time_limit_s,
        )

    def to_configs(
        self, opt: OptimizationConfig, sim: SimulationConfig
    ) -> tuple[OptimizationConfig, SimulationConfig]:
        return (
            opt.model_copy(
                update={
                    "selected_relocation_budget": self.selected_relocation_budget,
                    "solver_time_limit_s": self.solver_time_limit_s,
                }
            ),
            sim.model_copy(
                update={
                    "replications": self.replications,
                    "base_seed": self.base_seed,
                    "common_random_numbers": self.common_random_numbers,
                    "confidence_level": self.confidence_level,
                    "warmup_h": self.warmup_h,
                    "horizon_h": self.horizon_h,
                    "working_hours_per_day": self.working_hours_per_day,
                }
            ),
        )


def run_folder(root: Path, ds: FlowForgeDataset, settings: RunSettings) -> Path:
    """Deterministic folder name from the dataset and the settings (same inputs, same folder)."""
    key = config_hash(
        {"dataset": ds.provenance.config_hash, "settings": settings.model_dump(mode="json")}
    )[:10]
    return root / f"{ds.provenance.dataset_id}-{key}"


def run_and_store(
    ds: FlowForgeDataset,
    settings: RunSettings,
    opt: OptimizationConfig,
    sim: SimulationConfig,
    root: Path,
    progress: Callable[[str], None] | None = None,
) -> tuple[Study, Path]:
    """Optimize and simulate ``ds`` with the settings; write the study under ``root``."""
    opt2, sim2 = settings.to_configs(opt, sim)
    study = compute_study_from(ds, opt2, sim2, progress=progress)
    out = run_folder(root, ds, settings)
    write_study(study, out)
    return study, out
