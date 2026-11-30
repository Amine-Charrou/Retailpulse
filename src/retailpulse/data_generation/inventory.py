import random
from datetime import date

import pandas as pd

from retailpulse.configuration import AppSettings, load_settings
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.stores import generate_stores


def generate_inventory_snapshot(
    settings: AppSettings | None = None,
    snapshot_date: date | None = None,
    sales_df: pd.DataFrame | None = None,
    purchase_order_deliveries_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Generate a synthetic inventory snapshot for each store-product pair."""
    settings = settings or load_settings()
    generator_settings = settings.generator

    snapshot_date = snapshot_date or generator_settings.end_date

    if not (
        generator_settings.start_date
        <= snapshot_date
        <= generator_settings.end_date
    ):
        raise ValueError(
            "snapshot_date must be within the configured date range"
        )

    rng = random.Random(generator_settings.seed + 5)

    stores = generate_stores(settings)
    products = generate_products(settings)

    sales_by_pair: dict[tuple[str, str], dict[str, int]] = {}

    if sales_df is not None and not sales_df.empty:
        sales = sales_df.copy()

        sales["transaction_timestamp"] = pd.to_datetime(
            sales["transaction_timestamp"]
        )

        sales = sales[
            sales["transaction_timestamp"].dt.date == snapshot_date
        ]

        if not sales.empty:
            grouped_sales = sales.groupby(
                ["store_id", "product_id", "transaction_type"]
            )["quantity"].sum()

            for (store_id, product_id, transaction_type), quantity in (
                grouped_sales.items()
            ):
                pair = (store_id, product_id)

                if pair not in sales_by_pair:
                    sales_by_pair[pair] = {
                        "sold_quantity": 0,
                        "returned_quantity": 0,
                    }

                if transaction_type == "SALE":
                    sales_by_pair[pair]["sold_quantity"] += int(quantity)

                elif transaction_type == "RETURN":
                    sales_by_pair[pair]["returned_quantity"] += int(
                        -quantity
                    )

    receipts_by_pair: dict[tuple[str, str], int] = {}

    if purchase_order_deliveries_df is not None:
        deliveries = purchase_order_deliveries_df.copy()

        if not deliveries.empty:
            deliveries["delivery_date"] = pd.to_datetime(
                deliveries["delivery_date"]
            ).dt.date

            deliveries = deliveries[
                deliveries["delivery_date"] == snapshot_date
            ]

            grouped_receipts = deliveries.groupby(
                ["store_id", "product_id"]
            )["accepted_quantity"].sum()

            for (store_id, product_id), quantity in grouped_receipts.items():
                receipts_by_pair[(store_id, product_id)] = int(quantity)                

    inventory_rows = []

    for store_id in stores["store_id"]:
        for product_id in products["product_id"]:
            opening_stock = rng.randint(20, 100)
            if purchase_order_deliveries_df is None:
                received_quantity = rng.randint(0, 20)
            else:
                received_quantity = receipts_by_pair.get(
                    (store_id, product_id),
                    0,
                )
            adjustment_quantity = rng.randint(-2, 2)

            pair_sales = sales_by_pair.get(
                (store_id, product_id),
                {
                    "sold_quantity": 0,
                    "returned_quantity": 0,
                },
            )

            sold_quantity = pair_sales["sold_quantity"]
            returned_quantity = pair_sales["returned_quantity"]

            closing_stock = (
                opening_stock
                + received_quantity
                + returned_quantity
                - sold_quantity
                + adjustment_quantity
            )

            inventory_rows.append(
                {
                    "snapshot_date": snapshot_date,
                    "store_id": store_id,
                    "product_id": product_id,
                    "opening_stock": opening_stock,
                    "received_quantity": received_quantity,
                    "sold_quantity": sold_quantity,
                    "returned_quantity": returned_quantity,
                    "adjustment_quantity": adjustment_quantity,
                    "closing_stock": closing_stock,
                }
            )

    return pd.DataFrame(inventory_rows)