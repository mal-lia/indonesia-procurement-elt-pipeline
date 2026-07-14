-- Staging schema: one table per cleaned entity produced by the Python
-- extract/transform layer. Staging tables are reloaded per pipeline run
-- (delete-by-year then insert) and are not intended to be queried directly
-- by end users; see 02_mart_schema.sql for the analysis-ready model.

PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS stg_tenders (
    id                          TEXT PRIMARY KEY,
    ocid                        TEXT NOT NULL UNIQUE,
    tender_id                   TEXT,
    tender_title                TEXT,
    tender_main_category        TEXT,
    tender_date_published       TEXT,
    tender_status               TEXT,
    tender_value_currency       TEXT,
    tender_min_value_amount     REAL,
    procuring_entity_id         TEXT,
    procuring_entity_name       TEXT,
    buyer_id                    TEXT,
    buyer_name                  TEXT,
    buyer_name_normalized       TEXT,
    source_year                 INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stg_planning_records (
    id                              TEXT PRIMARY KEY,
    ocid                            TEXT NOT NULL UNIQUE,
    buyer_id                        TEXT,
    buyer_name                      TEXT,
    buyer_name_normalized           TEXT,
    planning_budget_id              TEXT,
    planning_budget_description     TEXT,
    planning_budget_project         TEXT,
    planning_budget_amount          REAL,
    planning_budget_currency        TEXT,
    source_year                     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stg_awards (
    id             TEXT NOT NULL,
    main_ocid      TEXT NOT NULL,
    main_id        TEXT,
    award_date     TEXT,
    title          TEXT,
    value_amount   REAL NOT NULL,
    value_currency TEXT,
    source_year    INTEGER NOT NULL,
    PRIMARY KEY (id, main_ocid)
);

CREATE TABLE IF NOT EXISTS stg_award_suppliers (
    id                     TEXT,
    main_ocid              TEXT NOT NULL,
    awards_id              TEXT NOT NULL,
    vendor_name            TEXT NOT NULL,
    vendor_name_normalized TEXT NOT NULL,
    source_year            INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stg_award_items (
    id                            TEXT,
    main_ocid                     TEXT NOT NULL,
    awards_id                     TEXT NOT NULL,
    classification_description    TEXT NOT NULL,
    delivery_location_description TEXT,
    source_year                   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stg_tender_items (
    id                          TEXT,
    main_ocid                   TEXT NOT NULL,
    tender_id                   TEXT NOT NULL,
    classification_description  TEXT NOT NULL,
    source_year                 INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stg_parties (
    id              TEXT,
    main_ocid       TEXT NOT NULL,
    name            TEXT NOT NULL,
    name_normalized TEXT,
    roles           TEXT,
    source_year     INTEGER NOT NULL
);

-- Recomputed in full on every pipeline run from the complete stg_awards /
-- stg_award_items population (see load.refresh_price_flags), not scoped
-- to a single year's batch: per-category IQR fences need the whole
-- historical distribution to stay correct as new years are added.
CREATE TABLE IF NOT EXISTS stg_award_price_flags (
    main_ocid                  TEXT NOT NULL,
    award_id                   TEXT NOT NULL,
    classification_description TEXT NOT NULL,
    is_price_outlier           INTEGER NOT NULL,
    category_median            REAL,
    PRIMARY KEY (main_ocid, award_id, classification_description)
);

CREATE INDEX IF NOT EXISTS idx_stg_tenders_year ON stg_tenders (source_year);
CREATE INDEX IF NOT EXISTS idx_stg_tenders_buyer ON stg_tenders (buyer_name_normalized);
CREATE INDEX IF NOT EXISTS idx_stg_awards_ocid ON stg_awards (main_ocid);
CREATE INDEX IF NOT EXISTS idx_stg_award_suppliers_ocid ON stg_award_suppliers (main_ocid, awards_id);
CREATE INDEX IF NOT EXISTS idx_stg_award_suppliers_vendor ON stg_award_suppliers (vendor_name_normalized);
CREATE INDEX IF NOT EXISTS idx_stg_award_items_ocid ON stg_award_items (main_ocid, awards_id);
CREATE INDEX IF NOT EXISTS idx_stg_tender_items_ocid ON stg_tender_items (main_ocid, tender_id);
