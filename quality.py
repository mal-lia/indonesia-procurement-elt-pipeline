"""Lightweight data quality reporting.

Produces a JSON-serializable summary comparing raw vs. cleaned row counts
and null rates for key fields. This is intentionally simple (no external
validation framework) so the report is easy to read and easy to extend.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def null_rate(frame: pd.DataFrame, column: str) -> float:
    if column not in frame.columns or len(frame) == 0:
        return 1.0
    return round(float(frame[column].isna().mean()), 4)


def summarize_table(name: str, raw: pd.DataFrame, cleaned: pd.DataFrame, key_columns: list[str]) -> dict:
    return {
        "table": name,
        "raw_rows": int(len(raw)),
        "cleaned_rows": int(len(cleaned)),
        "rows_dropped": int(len(raw) - len(cleaned)),
        "drop_rate": round(1 - (len(cleaned) / len(raw)), 4) if len(raw) else None,
        "null_rates_cleaned": {col: null_rate(cleaned, col) for col in key_columns},
    }


def write_report(sections: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump({"tables": sections}, fh, indent=2, default=str)
    logger.info("data quality report written to %s", path)
