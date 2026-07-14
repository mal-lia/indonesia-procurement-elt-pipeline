-- Analysis layer. Each block is a standalone, runnable query against
-- fact_award. Views are created for the metrics that are reused across
-- multiple downstream questions (vendor concentration, yearly trend);
-- one-off questions are left as plain SELECTs.

-- ---------------------------------------------------------------------
-- 1. Vendor concentration per buyer (Herfindahl-Hirschman Index)
--
-- HHI is the sum of squared market shares (0-10000 scale, share in
-- percent). A buyer awarding all spend to one vendor scores 10000;
-- an evenly split market across many vendors approaches 0. Values
-- above 2500 are conventionally read as "highly concentrated".
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS vendor_concentration_by_buyer;
CREATE VIEW vendor_concentration_by_buyer AS
WITH vendor_spend AS (
    SELECT
        buyer_name_normalized,
        vendor_name_normalized,
        SUM(value_amount) AS vendor_total
    FROM fact_award
    WHERE buyer_name_normalized IS NOT NULL
    GROUP BY buyer_name_normalized, vendor_name_normalized
),
buyer_spend AS (
    SELECT
        buyer_name_normalized,
        SUM(vendor_total) AS buyer_total,
        COUNT(*)          AS vendor_count
    FROM vendor_spend
    GROUP BY buyer_name_normalized
)
SELECT
    v.buyer_name_normalized,
    b.buyer_total,
    b.vendor_count,
    ROUND(SUM(POWER(100.0 * v.vendor_total / b.buyer_total, 2)), 1) AS hhi,
    CASE
        WHEN SUM(POWER(100.0 * v.vendor_total / b.buyer_total, 2)) >= 2500 THEN 'highly_concentrated'
        WHEN SUM(POWER(100.0 * v.vendor_total / b.buyer_total, 2)) >= 1500 THEN 'moderately_concentrated'
        ELSE 'competitive'
    END AS concentration_label
FROM vendor_spend v
JOIN buyer_spend b USING (buyer_name_normalized)
WHERE b.vendor_count >= 3
GROUP BY v.buyer_name_normalized, b.buyer_total, b.vendor_count
ORDER BY hhi DESC;

-- Top 20 most concentrated buyers by spend value (only buyers with
-- meaningful total spend are interesting; tiny buyers trivially score
-- high HHI with two or three transactions).
SELECT *
FROM vendor_concentration_by_buyer
WHERE buyer_total >= 5000000000
ORDER BY hhi DESC
LIMIT 20;


-- ---------------------------------------------------------------------
-- 2. Yearly spend trend by procurement category, with year-over-year
--    growth computed via a window LAG.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS category_yearly_trend;
CREATE VIEW category_yearly_trend AS
WITH yearly AS (
    SELECT
        classification_description,
        source_year,
        COUNT(*)          AS award_count,
        SUM(value_amount) AS total_value
    FROM fact_award
    GROUP BY classification_description, source_year
)
SELECT
    classification_description,
    source_year,
    award_count,
    total_value,
    LAG(total_value) OVER (
        PARTITION BY classification_description ORDER BY source_year
    ) AS prior_year_value,
    ROUND(
        100.0 * (total_value - LAG(total_value) OVER (
            PARTITION BY classification_description ORDER BY source_year
        )) / NULLIF(LAG(total_value) OVER (
            PARTITION BY classification_description ORDER BY source_year
        ), 0),
        1
    ) AS yoy_growth_pct
FROM yearly
ORDER BY classification_description, source_year;

SELECT * FROM category_yearly_trend ORDER BY source_year, total_value DESC;


-- ---------------------------------------------------------------------
-- 3. Category share of total national spend, ranked.
-- ---------------------------------------------------------------------
SELECT
    classification_description,
    COUNT(*)                                              AS award_count,
    SUM(value_amount)                                      AS total_value,
    ROUND(100.0 * SUM(value_amount) / SUM(SUM(value_amount)) OVER (), 2) AS pct_of_total_spend,
    RANK() OVER (ORDER BY SUM(value_amount) DESC)          AS spend_rank
FROM fact_award
GROUP BY classification_description
ORDER BY spend_rank;


-- ---------------------------------------------------------------------
-- 4. Price anomalies: awards flagged by the Python IQR pass, surfaced
--    with how far each sits from its category median.
-- ---------------------------------------------------------------------
SELECT
    award_id,
    ocid,
    source_year,
    procuring_entity_name,
    vendor_name,
    classification_description,
    value_amount,
    category_median,
    ROUND(value_amount / NULLIF(category_median, 0), 2) AS multiple_of_category_median
FROM fact_award
WHERE is_price_outlier = 1
ORDER BY multiple_of_category_median DESC
LIMIT 50;


-- ---------------------------------------------------------------------
-- 5. Vendor breadth vs. depth: how many distinct buyers each vendor
--    serves against lifetime award value, using NTILE to bucket vendors
--    into quartiles by total value for quick segmentation.
-- ---------------------------------------------------------------------
WITH vendor_profile AS (
    SELECT
        vendor_name_normalized,
        MIN(vendor_name)          AS display_name,
        COUNT(DISTINCT award_id)  AS awards_won,
        COUNT(DISTINCT buyer_name_normalized) AS distinct_buyers,
        SUM(value_amount)         AS lifetime_value
    FROM fact_award
    GROUP BY vendor_name_normalized
)
SELECT
    display_name,
    awards_won,
    distinct_buyers,
    lifetime_value,
    NTILE(4) OVER (ORDER BY lifetime_value) AS value_quartile
FROM vendor_profile
ORDER BY lifetime_value DESC
LIMIT 50;
