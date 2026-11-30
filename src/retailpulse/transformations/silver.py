"""Source-aligned Bronze-to-Silver transformations for RetailPulse."""

from uuid import uuid4

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import (
    abs as spark_abs,
    col,
    concat_ws,
    current_timestamp,
    lit,
    row_number,
    to_date,
    trim,
    when,
    upper,
    xxhash64,
    
)
from pyspark.sql.window import Window


DATASETS = (
    "stores",
    "products",
    "customers",
    "suppliers",
    "sales",
    "inventory_snapshot",
    "purchase_orders",
    "purchase_order_deliveries",
    "inventory_movements",
)

# Canonical Silver names mapped from the actual Bronze CSV schemas.
SOURCE_RENAMES = {
    "stores": {},
    "products": {
        "unit_price_mad": "selling_price",
        "unit_cost_mad": "unit_cost",
        "launch_date": "effective_start_date",
    },
    "customers": {
        "segment": "customer_segment",
        "registration_date": "effective_start_date",
    },
    "suppliers": {
        "product_category": "supplier_category",
    },
    "sales": {
        "unit_price_mad": "unit_price",
        "discount_amount_mad": "discount_amount",
        "net_sales_amount_mad": "net_sales_amount",
    },
    "inventory_snapshot": {},
    "purchase_orders": {},
    "purchase_order_deliveries": {
        "delivery_date": "delivery_timestamp",
        "delivered_quantity": "received_quantity",
    },
    "inventory_movements": {
        "movement_date": "movement_timestamp",
        "movement_quantity": "quantity",
    },
}

BUSINESS_KEYS = {
    "stores": ("store_id",),
    "products": ("product_id",),
    "customers": ("customer_id",),
    "suppliers": ("supplier_id",),
    "sales": ("transaction_id", "transaction_line_id"),
    "inventory_snapshot": ("store_id", "product_id", "snapshot_date"),
    "purchase_orders": ("purchase_order_id", "purchase_order_line_id"),
    "purchase_order_deliveries": ("delivery_id",),
    "inventory_movements": ("movement_id",),
}

REQUIRED_COLUMNS = {
    "stores": (
        "store_id", "store_name", "city", "region", "store_type",
        "opening_date", "is_active", "effective_start_date",
        "source_updated_at", "source_system",
    ),
    "products": (
        "product_id", "product_name", "category", "unit_of_measure",
        "unit_cost", "selling_price", "is_active", "effective_start_date",
        "source_updated_at", "source_system",
    ),
    "customers": (
        "customer_id", "customer_segment", "loyalty_status", "is_active",
        "effective_start_date", "source_updated_at", "source_system",
    ),
    "suppliers": (
        "supplier_id", "supplier_name", "supplier_category", "is_active",
        "source_updated_at", "source_system",
    ),
    "sales": (
        "transaction_id", "transaction_line_id", "source_record_id",
        "transaction_timestamp", "transaction_type", "store_id", "product_id",
        "quantity", "unit_price", "discount_amount", "net_sales_amount",
        "source_updated_at", "source_system",
    ),
    "inventory_snapshot": (
        "snapshot_date", "store_id", "product_id", "opening_stock",
        "received_quantity", "sold_quantity", "returned_quantity",
        "adjustment_quantity", "closing_stock", "source_updated_at",
        "source_system",
    ),
    "purchase_orders": (
        "purchase_order_id", "purchase_order_line_id", "store_id",
        "supplier_id", "product_id", "order_date", "expected_delivery_date",
        "ordered_quantity", "source_updated_at", "source_system",
    ),
    "purchase_order_deliveries": (
        "delivery_id", "purchase_order_id", "purchase_order_line_id",
        "delivery_timestamp", "received_quantity", "rejected_quantity",
        "accepted_quantity", "source_updated_at", "source_system",
    ),
    "inventory_movements": (
        "movement_id", "store_id", "product_id", "movement_type",
        "movement_timestamp", "quantity", "source_system",
    ),
}

CAST_TYPES = {
    "stores": {
        "opening_date": "date",
        "effective_start_date": "date",
        "source_updated_at": "timestamp",
    },
    "products": {
        "unit_cost": "decimal(18,2)",
        "selling_price": "decimal(18,2)",
        "gross_margin_pct": "decimal(9,4)",
        "effective_start_date": "date",
        "source_updated_at": "timestamp",
    },
    "customers": {
        "registration_date": "date",
        "effective_start_date": "date",
        "source_updated_at": "timestamp",
    },
    "suppliers": {
        "effective_start_date": "date",
        "source_updated_at": "timestamp",
    },
    "sales": {
        "transaction_timestamp": "timestamp",
        "quantity": "decimal(18,3)",
        "unit_price": "decimal(18,2)",
        "discount_amount": "decimal(18,2)",
        "net_sales_amount": "decimal(18,2)",
        "source_updated_at": "timestamp",
    },
    "inventory_snapshot": {
        "snapshot_date": "date",
        "opening_stock": "decimal(18,3)",
        "received_quantity": "decimal(18,3)",
        "sold_quantity": "decimal(18,3)",
        "returned_quantity": "decimal(18,3)",
        "adjustment_quantity": "decimal(18,3)",
        "closing_stock": "decimal(18,3)",
        "source_updated_at": "timestamp",
    },
    "purchase_orders": {
        "order_date": "date",
        "expected_delivery_date": "date",
        "delivery_date": "date",
        "ordered_quantity": "decimal(18,3)",
        "received_quantity": "decimal(18,3)",
        "rejected_quantity": "decimal(18,3)",
        "accepted_quantity": "decimal(18,3)",
        "source_updated_at": "timestamp",
    },
    "purchase_order_deliveries": {
        "delivery_timestamp": "timestamp",
        "received_quantity": "decimal(18,3)",
        "rejected_quantity": "decimal(18,3)",
        "accepted_quantity": "decimal(18,3)",
        "source_updated_at": "timestamp",
    },
    "inventory_movements": {
        "movement_timestamp": "timestamp",
        "quantity": "decimal(18,3)",
        "source_updated_at": "timestamp",
    },
}


def _rename_source_columns(df: DataFrame, dataset: str) -> DataFrame:
    """Rename source fields to canonical Silver names without overwriting fields."""
    for source_name, target_name in SOURCE_RENAMES[dataset].items():
        if source_name in df.columns and target_name not in df.columns:
            df = df.withColumnRenamed(source_name, target_name)
        elif source_name in df.columns and target_name in df.columns:
            # The canonical field wins; remove the redundant source alias.
            df = df.drop(source_name)
    return df


def _normalize_and_cast(df: DataFrame, dataset: str) -> DataFrame:
    """Standardize names, trim strings, add technical metadata, and cast fields."""
    df = _rename_source_columns(df, dataset)

    # Customer names are not needed for the agreed analytical customer dimension.
    if dataset == "customers" and "customer_name" in df.columns:
        df = df.drop("customer_name")

    for field_name, field_type in df.dtypes:
        if field_type == "string":
            df = df.withColumn(field_name, trim(col(field_name)))

    # Derive the effective date only where a meaningful source date exists.
    if dataset == "stores" and "effective_start_date" not in df.columns:
        df = df.withColumn("effective_start_date", col("opening_date").cast("date"))

    if dataset == "suppliers" and "effective_start_date" not in df.columns:
        # Supplier source has no effective date; use first-observed ingestion date
        # as a baseline, not as a claimed real-world supplier start date.
        df = df.withColumn(
            "effective_start_date",
            to_date(col("_ingestion_timestamp")),
        )

    if dataset == "sales" and "source_record_id" not in df.columns:
        df = df.withColumn(
            "source_record_id",
            concat_ws(":", col("transaction_id"), col("transaction_line_id")),
        )

    # All nine CSV sources carry these ingestion metadata fields.
    if "source_updated_at" not in df.columns:
        df = df.withColumn(
            "source_updated_at",
            col("_ingestion_timestamp").cast("timestamp"),
        )

    if "source_system" not in df.columns:
        df = df.withColumn("source_system", lit("retailpulse_csv"))

    # Keep sales quantities and net sales signed consistently for returns.
    if dataset == "sales":
        df = df.withColumn(
            "quantity",
            when(
                col("transaction_type") == "RETURN",
                -spark_abs(col("quantity")),
            ).otherwise(spark_abs(col("quantity"))),
        )
        df = df.withColumn(
            "net_sales_amount",
            when(
                col("transaction_type") == "RETURN",
                -spark_abs(col("net_sales_amount")),
            ).otherwise(spark_abs(col("net_sales_amount"))),
        )

    for field_name, field_type in CAST_TYPES[dataset].items():
        if field_name in df.columns:
            df = df.withColumn(field_name, col(field_name).cast(field_type))

    return df


def _business_rule_checks(dataset: str, df: DataFrame) -> list:
    """Return invalid-row conditions based only on fields in the source contract."""
    checks = []

    if dataset == "stores":
        if "latitude" in df.columns:
            checks.append(
                when(
                    col("latitude").isNotNull()
                    & ~col("latitude").between(-90, 90),
                    lit("latitude_out_of_range"),
                )
            )
        if "longitude" in df.columns:
            checks.append(
                when(
                    col("longitude").isNotNull()
                    & ~col("longitude").between(-180, 180),
                    lit("longitude_out_of_range"),
                )
            )

    elif dataset == "products":
        checks.extend(
            [
                when(col("unit_cost") < 0, lit("negative_unit_cost")),
                when(col("selling_price") < 0, lit("negative_selling_price")),
            ]
        )

    elif dataset == "sales":
        checks.extend(
            [
                when(
                    ~col("transaction_type").isin("SALE", "RETURN"),
                    lit("invalid_transaction_type"),
                ),
                when(
                    (col("transaction_type") == "SALE") & (col("quantity") <= 0),
                    lit("sale_quantity_must_be_positive"),
                ),
                when(
                    (col("transaction_type") == "RETURN") & (col("quantity") >= 0),
                    lit("return_quantity_must_be_negative"),
                ),
                when(col("unit_price") < 0, lit("negative_unit_price")),
                when((col("discount_amount") < 0)& (col("transaction_type") != "RETURN"),lit("negative_discount_amount"),
                ),
            ]
        )

    elif dataset == "inventory_snapshot":
        for field_name in (
            "opening_stock", "received_quantity", "sold_quantity",
            "returned_quantity", "closing_stock",
        ):
            checks.append(
                when(col(field_name) < 0, lit(f"negative_{field_name}"))
            )

        expected_closing_stock = (
            col("opening_stock")
            + col("received_quantity")
            + col("returned_quantity")
            - col("sold_quantity")
            + col("adjustment_quantity")
        )
        checks.append(
            when(
                col("closing_stock").cast("decimal(18,3)")
                != expected_closing_stock.cast("decimal(18,3)"),
                lit("inventory_reconciliation_failed"),
            )
        )

    elif dataset == "purchase_orders":
        checks.extend(
            [
                when(col("ordered_quantity") < 0, lit("negative_ordered_quantity")),
                when(
                    col("received_quantity") < 0,
                    lit("negative_received_quantity"),
                ),
                when(
                    col("rejected_quantity") < 0,
                    lit("negative_rejected_quantity"),
                ),
                when(
                    col("accepted_quantity") < 0,
                    lit("negative_accepted_quantity"),
                ),
            ]
        )

    elif dataset == "purchase_order_deliveries":
        checks.extend(
            [
                when(
                    col("received_quantity") < 0,
                    lit("negative_received_quantity"),
                ),
                when(
                    col("rejected_quantity") < 0,
                    lit("negative_rejected_quantity"),
                ),
                when(
                    col("accepted_quantity") < 0,
                    lit("negative_accepted_quantity"),
                ),
                when(
                    col("accepted_quantity") + col("rejected_quantity")
                    != col("received_quantity"),
                    lit("delivery_quantity_reconciliation_failed"),
                ),
            ]
        )

    return checks


def transform_dataset(df: DataFrame, dataset: str) -> tuple[DataFrame, DataFrame]:
    """Clean and validate one Bronze dataset; return valid and quarantined rows."""
    if dataset not in DATASETS:
        raise ValueError(f"Unsupported RetailPulse dataset: {dataset}")

    # Enrichment and source-to-Silver mapping must happen BEFORE schema validation.
    df = _normalize_and_cast(df, dataset)

    missing_columns = set(REQUIRED_COLUMNS[dataset]) - set(df.columns)
    if missing_columns:
        raise ValueError(
            f"{dataset}: missing required columns after mapping: "
            f"{sorted(missing_columns)}"
        )

    invalid_conditions = []
    dtype_by_name = dict(df.dtypes)

    for field_name in REQUIRED_COLUMNS[dataset]:
        condition = col(field_name).isNull()
        if dtype_by_name[field_name] == "string":
            condition = condition | (trim(col(field_name)) == "")
        invalid_conditions.append(
            when(condition, lit(f"missing_or_invalid_{field_name}"))
        )

    # Deterministically retain the latest row for each business key.
    # Older/replayed copies are sent to quarantine, not all copies.
    key_columns = BUSINESS_KEYS[dataset]
    hash_columns = [col(name) for name in df.columns]
    duplicate_window = Window.partitionBy(*key_columns).orderBy(
        col("_ingestion_timestamp").desc_nulls_last(),
        col("_ingestion_batch_id").desc_nulls_last(),
        xxhash64(*hash_columns).desc(),
    )
    df = df.withColumn("_duplicate_rank", row_number().over(duplicate_window))

    invalid_conditions.append(
        when(
            col("_duplicate_rank") > 1,
            lit("duplicate_business_key_superseded"),
        )
    )
    invalid_conditions.extend(_business_rule_checks(dataset, df))

    df = df.withColumn(
        "_dq_reason",
        concat_ws(" | ", *invalid_conditions),
    )

    run_id = str(uuid4())
    df = (
        df.withColumn("_silver_processed_at", current_timestamp())
        .withColumn("_silver_run_id", lit(run_id))
        .drop("_duplicate_rank")
    )

    invalid_records = df.filter(col("_dq_reason") != "")
    valid_records = df.filter(col("_dq_reason") == "").drop("_dq_reason")

    return valid_records, invalid_records


def transform_bronze_to_silver(
    spark: SparkSession,
    catalog: str = "retailpulse",
    bronze_schema: str = "default",
    silver_schema: str = "silver",
    datasets: tuple[str, ...] = DATASETS,
) -> dict[str, dict[str, int]]:
    """Run a full-batch Silver transformation; overwrite Silver outputs."""
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{silver_schema}")

    results = {}
    for dataset in datasets:
        bronze_table = f"{catalog}.{bronze_schema}.bronze_{dataset}"
        silver_table = f"{catalog}.{silver_schema}.silver_{dataset}"
        quarantine_table = f"{catalog}.{silver_schema}.quarantine_{dataset}"

        bronze_df = spark.table(bronze_table)
        valid_df, invalid_df = transform_dataset(bronze_df, dataset)

        valid_count = valid_df.count()
        invalid_count = invalid_df.count()

        (
            valid_df.write.format("delta")
            .mode("overwrite")
            .option("overwriteSchema", "true")
            .saveAsTable(silver_table)
        )
        (
            invalid_df.write.format("delta")
            .mode("overwrite")
            .option("overwriteSchema", "true")
            .saveAsTable(quarantine_table)
        )

        results[dataset] = {
            "valid_records": valid_count,
            "quarantined_records": invalid_count,
        }

    return results
