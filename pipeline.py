"""End-to-end orchestration for the vendor/tender procurement pipeline.

Usage
-----
    python run_pipeline.py --years 2023 2024 --raw-dir data/raw --db data/processed/procurement.db
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import time

from vendor_analytics import extract, load, quality, transform
from vendor_analytics.config import PipelineConfig, build_config

logger = logging.getLogger("vendor_analytics.pipeline")


def configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )


def run_extract_transform(config: PipelineConfig) -> dict:
    raw = extract.extract_all(config)

    tenders, planning_records = transform.clean_main(raw["main"])
    awards = transform.clean_awards(raw["awards"])
    awards_suppliers = transform.clean_awards_suppliers(raw["awards_suppliers"])
    awards_items = transform.clean_line_items(raw["awards_items"], id_column="awards_id")
    tender_items = transform.clean_line_items(raw["tender_items"], id_column="tender_id")
    parties = transform.clean_parties(raw["parties"])

    cleaned = {
        "tenders": tenders,
        "planning_records": planning_records,
        "awards": awards,
        "awards_suppliers": awards_suppliers,
        "awards_items": awards_items,
        "tender_items": tender_items,
        "parties": parties,
    }

    report_sections = [
        quality.summarize_table("tenders", raw["main"], tenders, ["ocid", "buyer_name", "tender_value_currency"]),
        quality.summarize_table("awards", raw["awards"], awards, ["value_amount", "value_currency"]),
        quality.summarize_table(
            "awards_suppliers", raw["awards_suppliers"], awards_suppliers, ["vendor_name_normalized"]
        ),
        quality.summarize_table("parties", raw["parties"], parties, ["name_normalized", "roles"]),
    ]
    quality.write_report(report_sections, config.quality_report_path)

    return cleaned


def run_pipeline(config: PipelineConfig) -> None:
    started = time.monotonic()
    logger.info("pipeline start years=%s db=%s", config.years, config.db_path)

    cleaned = run_extract_transform(config)

    conn = sqlite3.connect(config.db_path)
    try:
        load.initialize_schema(conn)
        load.load_staging(conn, cleaned, config.years)
        load.refresh_price_flags(conn, config.iqr_multiplier, config.min_group_size_for_outliers)
        load.refresh_mart(conn)
    finally:
        conn.close()

    elapsed = time.monotonic() - started
    logger.info("pipeline complete elapsed_seconds=%.1f", elapsed)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Vendor/tender procurement analytics pipeline")
    parser.add_argument("--years", type=int, nargs="+", required=True, help="Years to extract, e.g. --years 2023 2024")
    parser.add_argument("--raw-dir", type=str, default=None, help="Override raw data directory")
    parser.add_argument("--db", type=str, default=None, help="Override SQLite database path")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    configure_logging(args.verbose)

    overrides = {}
    if args.raw_dir:
        from pathlib import Path

        overrides["raw_dir"] = Path(args.raw_dir)
    if args.db:
        from pathlib import Path

        overrides["db_path"] = Path(args.db)

    config = build_config(args.years, **overrides)
    run_pipeline(config)


if __name__ == "__main__":
    main()
