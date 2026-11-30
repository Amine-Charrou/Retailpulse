"""Generate inventory movement events for the snapshot date."""

from __future__ import annotations

from datetime import date

import pandas as pd

MOVEMENT_COLUMNS = [
    "movement_id",
    "movement_date",
    "movement_type",
    "store_id",
    "product_id",
    "movement_quantity",
    "source_dataset",
    "source_record_id",
]


def generate_inventory_movements(
    inventory_snapshot_df: pd.DataFrame,
    sales_df: pd.DataFrame,
    purchase_order_deliveries_df: pd.DataFrame,
) -> pd.DataFrame:
    """Generate stock movements that reconcile to the inventory snapshot."""
    if inventory_snapshot_df.empty:
        return pd.DataFrame(columns=MOVEMENT_COLUMNS)

    snapshot = inventory_snapshot_df.copy()
    snapshot_date = pd.to_datetime(snapshot["snapshot_date"]).dt.date.iloc[0]

    rows = []

    def add_movement(
        movement_date: date,
        movement_type: str,
        store_id: str,
        product_id: str,
        quantity: int,
        source_dataset: str,
        source_record_id: str,
    ) -> None:
        if quantity == 0:
            return

        rows.append(
            {
                "movement_id": f"MOV-{len(rows) + 1:09d}",
                "movement_date": movement_date,
                "movement_type": movement_type,
                "store_id": store_id,
                "product_id": product_id,
                "movement_quantity": int(quantity),
                "source_dataset": source_dataset,
                "source_record_id": source_record_id,
            }
        )

    # Opening stock establishes the starting balance for each store-product.
    for row in snapshot.to_dict(orient="records"):
        store_id = row["store_id"]
        product_id = row["product_id"]
        pair_id = f"{store_id}:{product_id}"

        add_movement(
            snapshot_date,
            "OPENING_BALANCE",
            store_id,
            product_id,
            int(row["opening_stock"]),
            "inventory_snapshot",
            pair_id,
        )

    # Accepted supplier deliveries increase inventory.
    if not purchase_order_deliveries_df.empty:
        deliveries = purchase_order_deliveries_df.copy()
        deliveries["delivery_date"] = pd.to_datetime(
            deliveries["delivery_date"]
        ).dt.date

        deliveries = deliveries[
            deliveries["delivery_date"] == snapshot_date
        ]

        for row in deliveries.to_dict(orient="records"):
            add_movement(
                row["delivery_date"],
                "RECEIPT",
                row["store_id"],
                row["product_id"],
                int(row["accepted_quantity"]),
                "purchase_order_deliveries",
                row["delivery_id"],
            )

    # POS sales reduce stock; returns increase stock.
    if not sales_df.empty:
        sales = sales_df.copy()
        sales["transaction_timestamp"] = pd.to_datetime(
            sales["transaction_timestamp"]
        )
        sales = sales[
            sales["transaction_timestamp"].dt.date == snapshot_date
        ]

        for row in sales.to_dict(orient="records"):
            transaction_type = row["transaction_type"]
            pos_quantity = int(row["quantity"])

            if transaction_type == "SALE":
                movement_type = "SALE"
                movement_quantity = -pos_quantity
            elif transaction_type == "RETURN":
                movement_type = "RETURN"
                movement_quantity = -pos_quantity
            else:
                continue

            source_record_id = (
                f"{row['transaction_id']}:{row['transaction_line_id']}"
            )

            add_movement(
                row["transaction_timestamp"].date(),
                movement_type,
                row["store_id"],
                row["product_id"],
                movement_quantity,
                "sales",
                source_record_id,
            )

    # Adjustments reconcile the snapshot's explicit adjustment quantity.
    for row in snapshot.to_dict(orient="records"):
        add_movement(
            snapshot_date,
            "ADJUSTMENT",
            row["store_id"],
            row["product_id"],
            int(row["adjustment_quantity"]),
            "inventory_snapshot",
            f"{row['store_id']}:{row['product_id']}",
        )

    return pd.DataFrame(rows, columns=MOVEMENT_COLUMNS)