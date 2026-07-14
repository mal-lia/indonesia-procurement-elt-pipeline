"""Extraction layer: reads raw per-year OCDS CSV exports into pandas frames.

Each table is read year by year, reconciled against its canonical column
set (see `schema.py`), tagged with a `source_year` column, and concatenated
into a single frame. Missing columns for a given year are added as nulls
rather than raising, since schema drift between yearly exports is expected
and documented behaviour of the source.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from vendor_analytics.config import PipelineConfig
from vendor_analytics.schema import CANONICAL_COLUMNS

logger = logging.getLogger(__name__)


class RawFileMissingError(FileNotFoundError):
    """Raised when an expected raw CSV file is absent for a requested year."""


def _read_single_year(table: str, year: int, raw_dir: Path) -> pd.DataFrame:
    path = raw_dir / str(year) / f"{table}.csv"
    if not path.exists():
        raise RawFileMissingError(f"{table}.csv not found for year {year} at {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=True, low_memory=False)
    canonical = CANONICAL_COLUMNS[table]
    missing = [col for col in canonical if col not in frame.columns]
    unexpected = [col for col in frame.columns if col not in canonical]

    if missing:
        logger.info("table=%s year=%s missing columns backfilled as null: %s", table, year, missing)
    if unexpected:
        logger.warning("table=%s year=%s dropping unexpected columns: %s", table, year, unexpected)

    frame = frame.reindex(columns=canonical)
    frame["source_year"] = year
    return frame


def extract_table(table: str, config: PipelineConfig) -> pd.DataFrame:
    if table not in CANONICAL_COLUMNS:
        raise KeyError(f"no canonical schema registered for table '{table}'")

    frames: list[pd.DataFrame] = []
    for year in config.years:
        try:
            frames.append(_read_single_year(table, year, config.raw_dir))
        except RawFileMissingError as exc:
            logger.warning("skipping year %s for table %s: %s", year, table, exc)

    if not frames:
        raise RawFileMissingError(f"no usable raw files found for table '{table}' across years {config.years}")

    combined = pd.concat(frames, ignore_index=True)
    logger.info("table=%s extracted rows=%d years=%s", table, len(combined), config.years)
    return combined


def extract_all(config: PipelineConfig) -> dict[str, pd.DataFrame]:
    return {table: extract_table(table, config) for table in CANONICAL_COLUMNS}
