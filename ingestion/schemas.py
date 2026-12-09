"""Declarative contracts for the nine Olist source files.

Each ``SourceSpec`` describes the expected columns and logical types, the natural key used for
duplicate detection and idempotent upserts, columns that must never be null, and foreign keys
that are checked during validation. The specs were written after inspecting the real files
(see reports/data_quality_report.md); they are the single source of truth used by validation,
Parquet export and the PostgreSQL raw-layer DDL.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

LogicalType = Literal["string", "int", "float", "timestamp"]

PG_TYPES: dict[str, str] = {
    "string": "TEXT",
    "int": "BIGINT",
    "float": "DOUBLE PRECISION",
    "timestamp": "TIMESTAMP",
}


@dataclass(frozen=True)
class ForeignKey:
    column: str
    ref_source: str
    ref_column: str
    # severity "error": orphans are quarantined; "warn": orphans are kept and reported
    severity: Literal["error", "warn"] = "warn"


@dataclass(frozen=True)
class SourceSpec:
    name: str  # logical name == raw table name
    filename: str
    columns: dict[str, LogicalType]
    primary_key: tuple[str, ...] | None
    required: tuple[str, ...] = ()
    foreign_keys: tuple[ForeignKey, ...] = ()
    # Nullable columns where missingness is expected business behaviour, with the reason.
    expected_missing: dict[str, str] = field(default_factory=dict)
    encoding: str = "utf-8-sig"  # handles the BOM present in the translation file

    @property
    def table(self) -> str:
        return self.name

    @property
    def key_columns(self) -> tuple[str, ...]:
        """Columns that identify a row in the raw table (natural key or file row number)."""
        return self.primary_key or ("_source_row_number",)


SOURCES: dict[str, SourceSpec] = {
    "customers": SourceSpec(
        name="customers",
        filename="olist_customers_dataset.csv",
        columns={
            "customer_id": "string",
            "customer_unique_id": "string",
            "customer_zip_code_prefix": "string",
            "customer_city": "string",
            "customer_state": "string",
        },
        primary_key=("customer_id",),
        required=("customer_id", "customer_unique_id", "customer_state"),
    ),
    "geolocation": SourceSpec(
        name="geolocation",
        filename="olist_geolocation_dataset.csv",
        columns={
            "geolocation_zip_code_prefix": "string",
            "geolocation_lat": "float",
            "geolocation_lng": "float",
            "geolocation_city": "string",
            "geolocation_state": "string",
        },
        primary_key=None,  # no natural key: many points per zip prefix, exact duplicates exist
        required=("geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"),
    ),
    "orders": SourceSpec(
        name="orders",
        filename="olist_orders_dataset.csv",
        columns={
            "order_id": "string",
            "customer_id": "string",
            "order_status": "string",
            "order_purchase_timestamp": "timestamp",
            "order_approved_at": "timestamp",
            "order_delivered_carrier_date": "timestamp",
            "order_delivered_customer_date": "timestamp",
            "order_estimated_delivery_date": "timestamp",
        },
        primary_key=("order_id",),
        required=("order_id", "customer_id", "order_status", "order_purchase_timestamp",
                  "order_estimated_delivery_date"),
        foreign_keys=(ForeignKey("customer_id", "customers", "customer_id", "error"),),
        expected_missing={
            "order_approved_at": "Orders canceled or still 'created' before payment approval.",
            "order_delivered_carrier_date": "Orders not yet handed to the carrier, canceled or unavailable.",
            "order_delivered_customer_date": "Orders in transit, canceled, unavailable or lost at data snapshot.",
        },
    ),
    "order_items": SourceSpec(
        name="order_items",
        filename="olist_order_items_dataset.csv",
        columns={
            "order_id": "string",
            "order_item_id": "int",
            "product_id": "string",
            "seller_id": "string",
            "shipping_limit_date": "timestamp",
            "price": "float",
            "freight_value": "float",
        },
        primary_key=("order_id", "order_item_id"),
        required=("order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"),
        foreign_keys=(
            ForeignKey("order_id", "orders", "order_id", "error"),
            ForeignKey("product_id", "products", "product_id", "error"),
            ForeignKey("seller_id", "sellers", "seller_id", "error"),
        ),
    ),
    "order_payments": SourceSpec(
        name="order_payments",
        filename="olist_order_payments_dataset.csv",
        columns={
            "order_id": "string",
            "payment_sequential": "int",
            "payment_type": "string",
            "payment_installments": "int",
            "payment_value": "float",
        },
        primary_key=("order_id", "payment_sequential"),
        required=("order_id", "payment_sequential", "payment_type", "payment_value"),
        foreign_keys=(ForeignKey("order_id", "orders", "order_id", "error"),),
    ),
    "order_reviews": SourceSpec(
        name="order_reviews",
        filename="olist_order_reviews_dataset.csv",
        columns={
            "review_id": "string",
            "order_id": "string",
            "review_score": "int",
            "review_comment_title": "string",
            "review_comment_message": "string",
            "review_creation_date": "timestamp",
            "review_answer_timestamp": "timestamp",
        },
        # review_id alone is NOT unique in the real data (one survey can cover several orders,
        # and some orders received several surveys), so the natural key is the pair.
        primary_key=("review_id", "order_id"),
        required=("review_id", "order_id", "review_score", "review_creation_date"),
        foreign_keys=(ForeignKey("order_id", "orders", "order_id", "error"),),
        expected_missing={
            "review_comment_title": "Free-text title is optional for customers.",
            "review_comment_message": "Free-text comment is optional for customers.",
        },
    ),
    "products": SourceSpec(
        name="products",
        filename="olist_products_dataset.csv",
        columns={
            "product_id": "string",
            "product_category_name": "string",
            # Source column names contain the typo "lenght"; renamed in dbt staging.
            "product_name_lenght": "float",
            "product_description_lenght": "float",
            "product_photos_qty": "float",
            "product_weight_g": "float",
            "product_length_cm": "float",
            "product_height_cm": "float",
            "product_width_cm": "float",
        },
        primary_key=("product_id",),
        required=("product_id",),
        foreign_keys=(
            ForeignKey("product_category_name", "category_translation", "product_category_name", "warn"),
        ),
        expected_missing={
            "product_category_name": "Category not supplied by seller; mapped to 'unknown' in staging.",
            "product_name_lenght": "Listing metadata missing together with category.",
            "product_description_lenght": "Listing metadata missing together with category.",
            "product_photos_qty": "Listing metadata missing together with category.",
            "product_weight_g": "Dimensions missing for a handful of products.",
            "product_length_cm": "Dimensions missing for a handful of products.",
            "product_height_cm": "Dimensions missing for a handful of products.",
            "product_width_cm": "Dimensions missing for a handful of products.",
        },
    ),
    "sellers": SourceSpec(
        name="sellers",
        filename="olist_sellers_dataset.csv",
        columns={
            "seller_id": "string",
            "seller_zip_code_prefix": "string",
            "seller_city": "string",
            "seller_state": "string",
        },
        primary_key=("seller_id",),
        required=("seller_id", "seller_state"),
    ),
    "category_translation": SourceSpec(
        name="category_translation",
        filename="product_category_name_translation.csv",
        columns={"product_category_name": "string", "product_category_name_english": "string"},
        primary_key=("product_category_name",),
        required=("product_category_name", "product_category_name_english"),
    ),
}

# Load order respects foreign keys (parents first).
LOAD_ORDER: tuple[str, ...] = (
    "category_translation",
    "customers",
    "sellers",
    "products",
    "geolocation",
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
)

METADATA_COLUMNS: dict[str, str] = {
    "_source_row_number": "BIGINT NOT NULL",
    "_source_file": "TEXT NOT NULL",
    "_source_checksum": "TEXT NOT NULL",
    "_pipeline_run_id": "TEXT NOT NULL",
    "_loaded_at": "TIMESTAMPTZ NOT NULL DEFAULT now()",
}
