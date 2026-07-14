"""Transformation layer: type coercion, deduplication, and normalization.

Design notes
------------
The `main` table mixes two record types under one schema: rows with
`tender_status == "complete"` describe executed tenders with a value and a
category, while rows with `tender_status == "planning"` are procurement-plan
entries (RUP) carrying only a planning budget line. Analysing them together
under a single "tender value" produces misleading aggregates, so this layer
splits them into two frames (`tenders`, `planning_records`) at the source.
"""

from __future__ import annotations

import logging
import re

import numpy as np
import pandas as pd

from vendor_analytics.config import BASE_CURRENCY, TENDER_STATUS_COMPLETE, TENDER_STATUS_PLANNING
from vendor_analytics.schema import DATE_COLUMNS, NUMERIC_COLUMNS, REQUIRED_NON_NULL

logger = logging.getLogger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")
_LEGAL_SUFFIX_RE = re.compile(
    r"^(PT|CV|UD|PD|FIRMA|KOPERASI|PERUM|PERSERO)\b\.?\s*", flags=re.IGNORECASE
)


def _strip_whitespace(series: pd.Series) -> pd.Series:
    return series.str.strip().replace({"": pd.NA, "-": pd.NA}).map(
        lambda v: _WHITESPACE_RE.sub(" ", v) if isinstance(v, str) else v
    )


def normalize_entity_name(name: str | float) -> str | None:
    """Produce a comparison-friendly vendor/buyer name.

    Strips common Indonesian legal-entity prefixes (PT, CV, UD, ...),
    collapses whitespace and punctuation noise, and upper-cases the result
    so that "PT. Alocita Mandiri" and "PT Alocita Mandiri" resolve to the
    same vendor for concentration analysis.
    """
    if not isinstance(name, str) or not name.strip():
        return None
    cleaned = name.strip().upper()
    cleaned = _LEGAL_SUFFIX_RE.sub("", cleaned)
    cleaned = re.sub(r"[.,]", "", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned or None


def _coerce_dates(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in frame.columns:
            frame[col] = pd.to_datetime(frame[col], errors="coerce", utc=True)
    return frame


def _coerce_numeric(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    return frame


def _drop_incomplete_required(frame: pd.DataFrame, table: str) -> pd.DataFrame:
    required = REQUIRED_NON_NULL.get(table, [])
    if not required:
        return frame
    before = len(frame)
    frame = frame.dropna(subset=required)
    dropped = before - len(frame)
    if dropped:
        logger.info("table=%s dropped %d rows missing required fields %s", table, dropped, required)
    return frame


def clean_main(raw_main: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = raw_main.copy()
    for col in frame.select_dtypes(include="object").columns:
        frame[col] = _strip_whitespace(frame[col])

    frame = _coerce_dates(frame, DATE_COLUMNS["main"])
    frame = _coerce_numeric(frame, NUMERIC_COLUMNS["main"])
    frame = _drop_incomplete_required(frame, "main")
    frame = frame.drop_duplicates(subset=["ocid"])

    frame["buyer_name_normalized"] = frame["buyer_name"].map(normalize_entity_name)

    is_complete = frame["tender_status"] == TENDER_STATUS_COMPLETE
    is_planning = frame["tender_status"] == TENDER_STATUS_PLANNING

    tenders = frame.loc[is_complete].copy()
    tenders = tenders[tenders["tender_value_currency"].fillna(BASE_CURRENCY) == BASE_CURRENCY]

    planning_records = frame.loc[is_planning].copy()

    logger.info(
        "main split into tenders=%d planning_records=%d (dropped_other_status=%d)",
        len(tenders),
        len(planning_records),
        len(frame) - len(tenders) - len(planning_records),
    )
    return tenders, planning_records


def clean_awards(raw_awards: pd.DataFrame) -> pd.DataFrame:
    frame = raw_awards.copy()
    for col in ("title",):
        frame[col] = _strip_whitespace(frame[col])

    frame = _coerce_dates(frame, DATE_COLUMNS["awards"])
    frame = _coerce_numeric(frame, NUMERIC_COLUMNS["awards"])
    frame = _drop_incomplete_required(frame, "awards")
    frame = frame[frame["value_currency"].fillna(BASE_CURRENCY) == BASE_CURRENCY]
    frame = frame[frame["value_amount"] > 0]
    frame = frame.drop_duplicates(subset=["id", "main_ocid"])
    return frame


def clean_awards_suppliers(raw_suppliers: pd.DataFrame) -> pd.DataFrame:
    frame = raw_suppliers.copy()
    frame["name"] = _strip_whitespace(frame["name"])
    frame = frame.dropna(subset=["name", "awards_id", "main_ocid"])
    frame["vendor_name_normalized"] = frame["name"].map(normalize_entity_name)
    frame = frame.dropna(subset=["vendor_name_normalized"])
    frame = frame.drop_duplicates(subset=["awards_id", "main_ocid", "vendor_name_normalized"])
    return frame


def clean_line_items(raw_items: pd.DataFrame, id_column: str) -> pd.DataFrame:
    frame = raw_items.copy()
    frame["classification_description"] = _strip_whitespace(frame["classification_description"])
    frame = frame.dropna(subset=["classification_description", id_column, "main_ocid"])
    frame = frame.drop_duplicates(subset=["main_ocid", id_column, "classification_description"])
    return frame


def clean_parties(raw_parties: pd.DataFrame) -> pd.DataFrame:
    frame = raw_parties.copy()
    frame["name"] = _strip_whitespace(frame["name"])
    frame = frame.dropna(subset=["id", "name", "main_ocid"])
    frame["name_normalized"] = frame["name"].map(normalize_entity_name)
    frame = frame.drop_duplicates(subset=["id", "main_ocid", "roles"])
    return frame


def flag_price_outliers(
    awards: pd.DataFrame,
    items: pd.DataFrame,
    iqr_multiplier: float,
    min_group_size: int,
) -> pd.DataFrame:
    """Flag award amounts that are extreme relative to their own item category.

    Uses a per-category IQR fence rather than a single global threshold,
    since procurement categories span several orders of magnitude in value
    (a construction tender and a consulting service are not comparable on
    an absolute scale). Categories with fewer than `min_group_size` awards
    are skipped since IQR is unstable on very small samples.
    """
    merged = awards.merge(
        items[["main_ocid", "awards_id", "classification_description"]],
        left_on=["main_ocid", "id"],
        right_on=["main_ocid", "awards_id"],
        how="inner",
    )

    grouped = merged.groupby("classification_description")["value_amount"]
    stats = grouped.agg(
        group_size="size",
        q1=lambda s: s.quantile(0.25),
        q3=lambda s: s.quantile(0.75),
        category_median="median",
    )
    stats["iqr"] = stats["q3"] - stats["q1"]
    stats["upper_fence"] = stats["q3"] + iqr_multiplier * stats["iqr"]
    stats["lower_fence"] = stats["q1"] - iqr_multiplier * stats["iqr"]

    merged = merged.merge(stats, left_on="classification_description", right_index=True, how="left")
    eligible = merged["group_size"] >= min_group_size
    merged["is_price_outlier"] = eligible & (
        (merged["value_amount"] > merged["upper_fence"]) | (merged["value_amount"] < merged["lower_fence"])
    )
    merged.loc[~eligible, "category_median"] = np.nan

    return merged[["main_ocid", "id", "classification_description", "is_price_outlier", "category_median"]]
