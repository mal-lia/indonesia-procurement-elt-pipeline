-- Mart schema: a single denormalized fact table plus two lookup views.
-- The fact grain is one row per (award, vendor, item classification),
-- which matches the near 1:1 cardinality of awards_items and
-- awards_suppliers relative to awards in the source data. A handful of
-- multi-supplier consortium awards will legitimately fan out to more than
-- one row, which is intentional (spend should be attributable per vendor).

DROP TABLE IF EXISTS fact_award;
CREATE TABLE fact_award (
    award_id                    TEXT NOT NULL,
    ocid                        TEXT NOT NULL,
    tender_id                   TEXT,
    source_year                 INTEGER NOT NULL,
    award_date                  TEXT,
    tender_title                TEXT,
    procuring_entity_id         TEXT,
    procuring_entity_name       TEXT,
    buyer_name_normalized       TEXT,
    vendor_name                 TEXT,
    vendor_name_normalized      TEXT NOT NULL,
    classification_description  TEXT NOT NULL,
    value_amount                REAL NOT NULL,
    is_price_outlier            INTEGER NOT NULL DEFAULT 0,
    category_median             REAL,
    PRIMARY KEY (award_id, ocid, vendor_name_normalized, classification_description)
);

CREATE INDEX idx_fact_award_year ON fact_award (source_year);
CREATE INDEX idx_fact_award_vendor ON fact_award (vendor_name_normalized);
CREATE INDEX idx_fact_award_buyer ON fact_award (buyer_name_normalized);
CREATE INDEX idx_fact_award_category ON fact_award (classification_description);

DROP VIEW IF EXISTS dim_vendor;
CREATE VIEW dim_vendor AS
SELECT
    vendor_name_normalized,
    MIN(vendor_name)      AS display_name,
    COUNT(DISTINCT award_id) AS total_awards_won,
    SUM(value_amount)     AS lifetime_award_value
FROM fact_award
GROUP BY vendor_name_normalized;

DROP VIEW IF EXISTS dim_buyer;
CREATE VIEW dim_buyer AS
SELECT
    buyer_name_normalized,
    MIN(procuring_entity_name) AS display_name,
    COUNT(DISTINCT award_id)   AS total_awards_issued,
    SUM(value_amount)          AS total_spend
FROM fact_award
GROUP BY buyer_name_normalized;
