"""Load layer: writes cleaned frames into SQLite staging tables and
triggers the SQL-side mart refresh.

Loading is idempotent per year: rows for `source_year` values present in
the incoming frame are deleted before insert, so re-running the pipeline
for the same year does not create duplicates, while previously loaded
years that are not part of the current run are left untouched.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"

_MAIN_TO_STAGING = {
    "id": "id",
    "ocid": "ocid",
    "tender_id": "tender_id",
    "tender_title": "tender_title",
    "tender_mainProcurementCategory": "tender_main_category",
    "tender_datePublished": "tender_date_published",
    "tender_status": "tender_status",
    "tender_value_currency": "tender_value_currency",
    "tender_minValue_amount": "tender_min_value_amount",
    "tender_procuringEntity_id": "procuring_entity_id",
    "tender_procuringEntity_name": "procuring_entity_name",
    "buyer_id": "buyer_id",
    "buyer_name": "buyer_name",
    "buyer_name_normalized": "buyer_name_normalized",
    "source_year": "source_year",
}

_PLANNING_TO_STAGING = {
    "id": "id",
    "ocid": "ocid",
    "buyer_id": "buyer_id",
    "buyer_name": "buyer_name",
    "buyer_name_normalized": "buyer_name_normalized",
    "planning_budget_id": "planning_budget_id",
    "planning_budget_description": "planning_budget_description",
    "planning_budget_project": "planning_budget_project",
    "planning_budget_amount_amount": "planning_budget_amount",
    "planning_budget_amount_currency": "planning_budget_currency",
    "source_year": "source_year",
}

_AWARDS_TO_STAGING = {
    "id": "id",
    "main_ocid": "main_ocid",
    "main_id": "main_id",
    "date": "award_date",
    "title": "title",
    "value_amount": "value_amount",
    "value_currency": "value_currency",
    "source_year": "source_year",
}

_SUPPLIERS_TO_STAGING = {
    "id": "id",
    "main_ocid": "main_ocid",
    "awards_id": "awards_id",
    "name": "vendor_name",
    "vendor_name_normalized": "vendor_name_normalized",
    "source_year": "source_year",
}

_AWARD_ITEMS_TO_STAGING = {
    "id": "id",
    "main_ocid": "main_ocid",
    "awards_id": "awards_id",
    "classification_description": "classification_description",
    "deliveryLocation_description": "delivery_location_description",
    "source_year": "source_year",
}

_TENDER_ITEMS_TO_STAGING = {
    "id": "id",
    "main_ocid": "main_ocid",
    "tender_id": "tender_id",
    "classification_description": "classification_description",
    "source_year": "source_year",
}

_PARTIES_TO_STAGING = {
    "id": "id",
    "main_ocid": "main_ocid",
    "name": "name",
    "name_normalized": "name_normalized",
    "roles": "roles",
    "source_year": "source_year",
}


def _run_script(conn: sqlite3.Connection, filename: str) -> None:
    script = (SQL_DIR / filename).read_text(encoding="utf-8")
    conn.executescript(script)


def initialize_schema(conn: sqlite3.Connection) -> None:
    _run_script(conn, "01_staging_schema.sql")
    _run_script(conn, "02_mart_schema.sql")
    logger.info("staging and mart schema initialized")


def _write(
    conn: sqlite3.Connection,
    frame: pd.DataFrame,
    column_map: dict[str, str],
    table: str,
    years: tuple[int, ...],
) -> None:
    if frame.empty:
        logger.warning("table=%s received an empty frame, skipping load", table)
        return

    projected = frame[list(column_map.keys())].rename(columns=column_map)
    conn.execute(f"DELETE FROM {table} WHERE source_year IN ({','.join('?' * len(years))})", years)
    projected.to_sql(table, conn, if_exists="append", index=False)
    logger.info("table=%s loaded rows=%d", table, len(projected))


def load_staging(conn: sqlite3.Connection, cleaned: dict[str, pd.DataFrame], years: tuple[int, ...]) -> None:
    with conn:
        _write(conn, cleaned["tenders"], _MAIN_TO_STAGING, "stg_tenders", years)
        _write(conn, cleaned["planning_records"], _PLANNING_TO_STAGING, "stg_planning_records", years)
        _write(conn, cleaned["awards"], _AWARDS_TO_STAGING, "stg_awards", years)
        _write(conn, cleaned["awards_suppliers"], _SUPPLIERS_TO_STAGING, "stg_award_suppliers", years)
        _write(conn, cleaned["awards_items"], _AWARD_ITEMS_TO_STAGING, "stg_award_items", years)
        _write(conn, cleaned["tender_items"], _TENDER_ITEMS_TO_STAGING, "stg_tender_items", years)
        _write(conn, cleaned["parties"], _PARTIES_TO_STAGING, "stg_parties", years)


def refresh_price_flags(conn: sqlite3.Connection, iqr_multiplier: float, min_group_size: int) -> None:
    """Recomputes price-outlier flags from the full, cumulative staging
    population rather than the current run's batch.

    This intentionally re-reads `stg_awards` / `stg_award_items` back out
    of SQLite (not the in-memory frames from this run) so that a partial,
    single-year pipeline run still produces outlier fences based on every
    year loaded so far, keeping the flag consistent regardless of the
    order or batching of `--years` across separate invocations.
    """
    from vendor_analytics.transform import flag_price_outliers

    awards = pd.read_sql_query(
        "SELECT id, main_ocid, value_amount FROM stg_awards", conn
    )
    items = pd.read_sql_query(
        "SELECT main_ocid, awards_id, classification_description FROM stg_award_items", conn
    )

    if awards.empty or items.empty:
        logger.warning("insufficient cumulative staging data to compute price flags, skipping")
        return

    flags = flag_price_outliers(
        awards=awards,
        items=items,
        iqr_multiplier=iqr_multiplier,
        min_group_size=min_group_size,
    )
    flags = flags.rename(columns={"id": "award_id"})[
        ["main_ocid", "award_id", "classification_description", "is_price_outlier", "category_median"]
    ]
    flags["is_price_outlier"] = flags["is_price_outlier"].astype(int)

    with conn:
        conn.execute("DELETE FROM stg_award_price_flags")
        flags.to_sql("stg_award_price_flags", conn, if_exists="append", index=False)
    logger.info("stg_award_price_flags recomputed rows=%d (cumulative population)", len(flags))


def refresh_mart(conn: sqlite3.Connection) -> None:
    with conn:
        _run_script(conn, "03_mart_load.sql")
    row_count = conn.execute("SELECT COUNT(*) FROM fact_award").fetchone()[0]
    logger.info("fact_award refreshed, rows=%d", row_count)
