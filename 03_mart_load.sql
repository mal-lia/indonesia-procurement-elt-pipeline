-- Populates fact_award from the staging layer. Run after 01_staging_schema.sql
-- has been loaded by the Python pipeline and after 02_mart_schema.sql has
-- created the target table.

DELETE FROM fact_award;

INSERT INTO fact_award (
    award_id,
    ocid,
    tender_id,
    source_year,
    award_date,
    tender_title,
    procuring_entity_id,
    procuring_entity_name,
    buyer_name_normalized,
    vendor_name,
    vendor_name_normalized,
    classification_description,
    value_amount,
    is_price_outlier,
    category_median
)
SELECT
    a.id                              AS award_id,
    a.main_ocid                       AS ocid,
    t.tender_id                       AS tender_id,
    a.source_year                     AS source_year,
    a.award_date                      AS award_date,
    t.tender_title                    AS tender_title,
    t.procuring_entity_id             AS procuring_entity_id,
    t.procuring_entity_name           AS procuring_entity_name,
    t.buyer_name_normalized           AS buyer_name_normalized,
    s.vendor_name                     AS vendor_name,
    s.vendor_name_normalized          AS vendor_name_normalized,
    ai.classification_description     AS classification_description,
    a.value_amount                    AS value_amount,
    COALESCE(pf.is_price_outlier, 0)  AS is_price_outlier,
    pf.category_median                AS category_median
FROM stg_awards a
JOIN stg_tenders t
    ON t.ocid = a.main_ocid
JOIN stg_award_suppliers s
    ON s.main_ocid = a.main_ocid AND s.awards_id = a.id
JOIN stg_award_items ai
    ON ai.main_ocid = a.main_ocid AND ai.awards_id = a.id
LEFT JOIN stg_award_price_flags pf
    ON pf.main_ocid = a.main_ocid
    AND pf.award_id = a.id
    AND pf.classification_description = ai.classification_description;
