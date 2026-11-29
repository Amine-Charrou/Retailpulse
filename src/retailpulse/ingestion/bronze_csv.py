
"""Bronze CSV ingestion for RetailPulse."""

from uuid import uuid4

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, current_timestamp, lit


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


def ingest_csv_to_bronze(
    spark: SparkSession,
    source_dir: str,
    catalog: str = "retailpulse",
    schema: str = "default",
    datasets: tuple[str, ...] = DATASETS,
) -> dict[str, str]:
    """Read CSV datasets and append them to Bronze Delta tables."""

    batch_id = str(uuid4())

    spark.sql(
        f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}"
    )

    tables = {}

    for dataset in datasets:
        csv_path = f"{source_dir}/{dataset}.csv"

        df = (
            spark.read
            .format("csv")
            .option("header", "true")
            .option("inferSchema", "true")
            .option("mode", "FAILFAST")
            .load(csv_path)
        )

        bronze_df = (
            df
            .withColumn(
                "_source_file",
                col("_metadata.file_path"),
            )
            .withColumn(
                "_ingestion_timestamp",
                current_timestamp(),
            )
            .withColumn(
                "_ingestion_batch_id",
                lit(batch_id),
            )
        )

        table_name = (
            f"{catalog}.{schema}.bronze_{dataset}"
        )

        (
            bronze_df.write
            .format("delta")
            .mode("append")
            .saveAsTable(table_name)
        )

        tables[dataset] = table_name

    return tables
