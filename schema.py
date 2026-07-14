"""Canonical column definitions for each raw OCDS extract.

The source files are exported per calendar year from Open Tender / LKPP and
do not share an identical column set across years (e.g. `planning_budget_*`
fields are only present in the 2023 export). Every raw table is reconciled
against the canonical column list below before being concatenated, so that
downstream code can rely on a stable frame shape regardless of which years
are loaded.
"""

from __future__ import annotations

CANONICAL_COLUMNS: dict[str, list[str]] = {
    "main": [
        "id",
        "tag",
        "date",
        "ocid",
        "language",
        "initiationType",
        "buyer_id",
        "buyer_name",
        "tender_id",
        "tender_mainProcurementCategory",
        "tender_additionalProcurementCategories",
        "tender_title",
        "tender_datePublished",
        "tender_status",
        "tender_statusDetails",
        "tender_value_currency",
        "tender_minValue_amount",
        "tender_minValue_currency",
        "tender_tenderPeriod_startDate",
        "tender_procuringEntity_id",
        "tender_procuringEntity_name",
        "planning_budget_id",
        "planning_budget_description",
        "planning_budget_project",
        "planning_budget_amount_amount",
        "planning_budget_amount_currency",
    ],
    "awards": [
        "id",
        "date",
        "title",
        "value_amount",
        "value_currency",
        "main_ocid",
        "main_id",
    ],
    "awards_items": [
        "id",
        "classification_description",
        "deliveryLocation_description",
        "main_ocid",
        "main_id",
        "awards_id",
    ],
    "awards_suppliers": [
        "id",
        "name",
        "main_ocid",
        "main_id",
        "awards_id",
    ],
    "parties": [
        "id",
        "name",
        "roles",
        "main_ocid",
        "main_id",
    ],
    "parties_additionalIdentifiers": [
        "legalName",
        "main_ocid",
        "main_id",
        "parties_id",
    ],
    "parties_details_classifications": [
        "id",
        "description",
        "main_ocid",
        "main_id",
        "parties_id",
    ],
    "tender_items": [
        "id",
        "classification_description",
        "main_ocid",
        "main_id",
        "tender_id",
    ],
}

DATE_COLUMNS: dict[str, list[str]] = {
    "main": ["date", "tender_datePublished", "tender_tenderPeriod_startDate"],
    "awards": ["date"],
}

NUMERIC_COLUMNS: dict[str, list[str]] = {
    "main": ["tender_minValue_amount", "planning_budget_amount_amount"],
    "awards": ["value_amount"],
}

REQUIRED_NON_NULL: dict[str, list[str]] = {
    "main": ["id", "ocid", "buyer_id", "tender_status"],
    "awards": ["id", "main_ocid", "value_amount"],
}
