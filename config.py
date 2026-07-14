"""Runtime configuration for the vendor/tender procurement pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_TABLE_NAMES: tuple[str, ...] = (
    "main",
    "awards",
    "awards_items",
    "awards_suppliers",
    "parties",
    "parties_additionalIdentifiers",
    "parties_details_classifications",
    "tender_items",
)

TENDER_STATUS_COMPLETE = "complete"
TENDER_STATUS_PLANNING = "planning"
BASE_CURRENCY = "IDR"


@dataclass(frozen=True)
class PipelineConfig:
    years: tuple[int, ...]
    raw_dir: Path = PROJECT_ROOT / "data" / "raw"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"
    db_path: Path = PROJECT_ROOT / "data" / "processed" / "procurement.db"
    quality_report_path: Path = PROJECT_ROOT / "output" / "data_quality_report.json"
    iqr_multiplier: float = 1.5
    zscore_threshold: float = 3.0
    min_group_size_for_outliers: int = 8

    def raw_year_dir(self, year: int) -> Path:
        return self.raw_dir / str(year)

    def __post_init__(self) -> None:
        for directory in (self.processed_dir, self.db_path.parent, self.quality_report_path.parent):
            directory.mkdir(parents=True, exist_ok=True)


def build_config(years: list[int] | tuple[int, ...], **overrides) -> PipelineConfig:
    return PipelineConfig(years=tuple(sorted(set(years))), **overrides)
