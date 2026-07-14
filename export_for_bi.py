#!/usr/bin/env python3
"""Exports mart views/tables to flat CSV files for BI tools such as
Tableau Public or Power BI, which read local files more reliably than a
live SQLite connection in the free tiers of those products.

Usage: python scripts/export_for_bi.py --db data/processed/procurement.db --out output/bi_export
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

EXPORTS = {
    "fact_award": "SELECT * FROM fact_award",
    "vendor_concentration_by_buyer": "SELECT * FROM vendor_concentration_by_buyer",
    "category_yearly_trend": "SELECT * FROM category_yearly_trend",
    "dim_vendor": "SELECT * FROM dim_vendor",
    "dim_buyer": "SELECT * FROM dim_buyer",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export mart tables/views to CSV for BI tools")
    parser.add_argument("--db", type=str, required=True)
    parser.add_argument("--out", type=str, required=True)
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(args.db)
    try:
        for name, query in EXPORTS.items():
            frame = pd.read_sql_query(query, conn)
            destination = out_dir / f"{name}.csv"
            frame.to_csv(destination, index=False)
            print(f"{name}: {len(frame)} rows -> {destination}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
