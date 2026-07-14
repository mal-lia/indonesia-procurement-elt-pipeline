# indonesia-procurement-elt-pipeline
An end-to-end Python &amp; SQL pipeline that reconciles yearly schema drift, normalizes vendor entities, and models Indonesian public procurement (OCDS) data for BI-readiness. With production-ready ELT pipeline processing Indonesian government procurement data with automated price anomaly detection (IQR) and vendor market concentration modeling.

# Vendor & Tender Procurement Analytics

An end-to-end data engineering pipeline that extracts, cleans, models, and
analyzes Indonesian government procurement data (tenders and awards),
built as a working demonstration of a Data Wrangling → SQL modeling →
BI-ready analytics workflow.

## Data source

Public tender and award records published under the Open Contracting Data
Standard (OCDS), sourced from **Open Tender** — a collaboration between
[Indonesia Corruption Watch (ICW)](https://antikorupsi.org/) and the
National Public Procurement Agency ([LKPP](https://www.lkpp.go.id/)),
aggregated from every regional Electronic Procurement Service (LPSE) under
Presidential Regulation No. 16 of 2018. Data is published under an open
license (ODbL) for public research, oversight, and analysis.

Three yearly extracts are used: **2023** (full year, ~136k procurement
records), **2024** (partial), and **2025** (near-empty at time of
extraction — the source publishes on a rolling basis). The pipeline is
designed to add each new year's file as it becomes available without code
changes.

## Why the raw data needs a pipeline

The raw exports are not analysis-ready:

- **Schema drift across years** — the 2023 `main.csv` includes five
  `planning_budget_*` columns that are absent from 2024/2025.
- **Two record types share one table** — `main.csv` mixes executed tenders
  (`tender_status = complete`) with procurement-plan entries
  (`tender_status = planning`) that carry no tender value at all.
- **Vendor name inconsistency** — the same company appears as
  `"PT. Alocita Mandiri"`, `"PT Alocita Mandiri"`, and similar variants,
  which silently fragments any vendor-level aggregation.
- **No relational structure** — tenders, awards, suppliers, and line items
  arrive as flat, independently-keyed CSVs that must be joined correctly to
  mean anything.

## Architecture

```
data/raw/{year}/*.csv   (OCDS exports, one folder per year)
        |
        v
  extract.py            reconciles yearly schema drift to a canonical
                         column set, tags each row with source_year
        |
        v
  transform.py           - splits tenders vs. planning records
                          - coerces types, drops incomplete required fields
                          - normalizes vendor/buyer names for matching
                          - flags per-category price outliers (IQR)
        |
        v
  quality.py              writes output/data_quality_report.json
                          (raw vs. cleaned row counts, null rates)
        |
        v
  load.py + sql/01, 02    creates SQLite staging + mart schema,
                          loads cleaned frames (idempotent per year)
        |
        v
  sql/03_mart_load.sql    joins staging tables into fact_award
        |
        v
  sql/04_analysis_queries.sql   vendor concentration, spend trend,
                                 category share, price anomalies
        |
        v
  scripts/export_for_bi.py      flat CSV export for Tableau / Power BI
```

Run the whole thing with:

```bash
pip install -r requirements.txt
python run_pipeline.py --years 2023 2024
python scripts/export_for_bi.py --db data/processed/procurement.db --out output/bi_export
```

## Data model

Staging tables mirror the cleaned source entities 1:1. The mart is a single
denormalized fact table plus two lookup views, which keeps the SQL in
`04_analysis_queries.sql` simple (no repeated multi-way joins per query).

```mermaid
erDiagram
    STG_TENDERS ||--o{ STG_AWARDS : "ocid = main_ocid"
    STG_AWARDS ||--o{ STG_AWARD_SUPPLIERS : "id = awards_id"
    STG_AWARDS ||--o{ STG_AWARD_ITEMS : "id = awards_id"
    STG_TENDERS ||--o{ STG_TENDER_ITEMS : "tender_id"
    STG_TENDERS ||--o{ STG_PLANNING_RECORDS : "buyer_id"

    STG_TENDERS {
        text ocid PK
        text tender_id
        text tender_status
        text buyer_name_normalized
        real tender_min_value_amount
        int source_year
    }
    STG_AWARDS {
        text id
        text main_ocid FK
        real value_amount
        text award_date
    }
    STG_AWARD_SUPPLIERS {
        text main_ocid FK
        text awards_id FK
        text vendor_name_normalized
    }
    STG_AWARD_ITEMS {
        text main_ocid FK
        text awards_id FK
        text classification_description
    }
    FACT_AWARD {
        text award_id
        text ocid FK
        text vendor_name_normalized
        text classification_description
        real value_amount
        bool is_price_outlier
    }
```

`fact_award` grain: one row per (award, vendor, item classification).
Multi-supplier consortium awards legitimately fan out to more than one row,
so spend is attributable per vendor rather than double-counted at the
award level.

## Findings (2023–2024 combined, IDR)

Numbers below come directly from `sql/04_analysis_queries.sql` run against
the loaded 2023-2024 dataset (78,210 fact rows, Rp 279 trillion total
awarded spend, 26,705 distinct vendors, 585 distinct buyer institutions).

**1. Spend is heavily concentrated in construction.** `Pekerjaan
Konstruksi` (construction works) accounts for roughly 73% of total awarded
value despite being a minority of transactions by count — consulting and
goods procurement are numerous but individually small.

**2. A handful of state-owned contractors capture the largest single
awards.** The largest individual awards are concentrated among a small set
of state-owned construction firms (Hutama Karya, Pembangunan Perumahan,
Adhi Karya, Waskita Karya, Brantas Abipraya), consistent with their role as
the designated contractors for large national infrastructure projects
rather than an indication of irregularity on its own — this is exactly the
kind of pattern that benefits from further, entity-specific investigation
rather than a summary statistic.

**3. Vendor concentration varies sharply by buyer.** Using a
Herfindahl-Hirschman Index computed per buyer, several institutions with
meaningful award volume (≥ Rp 5B total) show HHI scores above 7,000 —
effectively a small number of vendors capturing nearly all of that buyer's
spend — while others show a much more competitive, distributed vendor base.
This is presented descriptively: a high HHI can reflect a genuinely narrow
supplier market (e.g. specialized works) as easily as limited competition,
and is a starting point for review rather than a conclusion.

**4. ~9,600 awards (about 12%) sit outside the normal price range for
their procurement category**, flagged using a per-category IQR fence
rather than a single global threshold (construction and consulting
services operate on entirely different price scales, so a shared cutoff
would misfire on both). This is a screening signal, not proof of
overpricing — legitimate reasons include project scale, remote-location
logistics, or specialized scope.

## Repository layout

```
├── run_pipeline.py
├── scripts/export_for_bi.py
├── src/vendor_analytics/
│   ├── config.py       pipeline configuration (paths, thresholds)
│   ├── schema.py        canonical raw schema + drift reconciliation
│   ├── extract.py       CSV extraction across years
│   ├── transform.py     cleaning, normalization, outlier flagging
│   ├── quality.py       data quality report generation
│   ├── load.py           SQLite staging load + mart refresh
│   └── pipeline.py       CLI orchestration
├── sql/
│   ├── 01_staging_schema.sql
│   ├── 02_mart_schema.sql
│   ├── 03_mart_load.sql
│   └── 04_analysis_queries.sql
├── data/                 raw + processed data (gitignored)
└── output/                data quality report + BI export (gitignored)
```

## Notes on scope and limitations

- Currency is filtered to IDR only; non-IDR records (if any) are excluded
  rather than converted, since the source does not provide a reliable
  exchange rate for arbitrary award dates.
- Vendor name normalization is rule-based (legal-suffix stripping +
  whitespace/punctuation cleanup). It resolves the common formatting
  variants seen in this dataset but is not a full entity-resolution system
  — a vendor with a genuinely different legal name from a subsidiary would
  still appear as a separate entity.
- The 2025 export contains only two records at the time of writing and is
  supported by the pipeline but excluded from the findings above.
- This project is built for portfolio and analytical purposes; the price
  anomaly and concentration metrics are descriptive screens, not audit
  findings, and are worded accordingly.
