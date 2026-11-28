
import random
from datetime import timedelta

import pandas as pd

from retailpulse.configuration import AppSettings, load_settings
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.stores import generate_stores
from retailpulse.data_generation.suppliers import generate_suppliers


def generate_purchase_orders(
    settings: AppSettings | None = None,
    purchase_order_count: int = 1000,
) -> pd.DataFrame:
    """Generate synthetic purchase order lines and aggregated deliveries."""
    if purchase_order_count < 0:
        raise ValueError("purchase_order_count must be non-negative")

    settings = settings or load_settings()
    generator_settings = settings.generator

    rng = random.Random(generator_settings.seed + 6)

    stores = generate_stores(settings)
    products = generate_products(settings)
    suppliers = generate_suppliers(settings)

    if purchase_order_count == 0:
        return pd.DataFrame(
            columns=[
                "purchase_order_id",
                "purchase_order_line_id",
                "store_id",
                "supplier_id",
                "product_id",
                "order_date",
                "expected_delivery_date",
                "ordered_quantity",
                "delivery_date",
                "received_quantity",
                "rejected_quantity",
                "accepted_quantity",
                "delivery_status",
                "is_partial_delivery",
                "is_on_time",
            ]
        )

    start_date = generator_settings.start_date
    end_date = generator_settings.end_date
    date_range_days = (end_date - start_date).days

    if date_range_days < 0:
        raise ValueError("Configured start_date must not exceed end_date")

    supplier_lookup = suppliers.set_index("supplier_id").to_dict("index")

    

    suppliers_by_category = {
        category: group["supplier_id"].tolist()
        for category, group in suppliers.groupby("product_category")
    }

    all_product_ids = products["product_id"].tolist()
    all_supplier_ids = suppliers["supplier_id"].tolist()
    all_store_ids = stores["store_id"].tolist()

    rows = []

    for order_number in range(1, purchase_order_count + 1):
        purchase_order_id = f"PO-{order_number:06d}"

        order_date = start_date + timedelta(
            days=rng.randint(0, date_range_days)
        )

        line_count = rng.randint(1, 5)
        selected_products = rng.sample(
            all_product_ids,
            k=min(line_count, len(all_product_ids)),
        )

        store_id = rng.choice(all_store_ids)

        for line_number, product_id in enumerate(
            selected_products,
            start=1,
        ):
            product_row = products.loc[
                products["product_id"] == product_id
            ].iloc[0]

            product_category = product_row["category"]

            category_supplier_ids = suppliers_by_category.get(
                product_category,
                [],
            )

            if category_supplier_ids:
                supplier_id = rng.choice(category_supplier_ids)
            else:
                supplier_id = rng.choice(all_supplier_ids)

            supplier = supplier_lookup[supplier_id]
            lead_time_days = int(supplier["lead_time_days"])

            expected_delivery_date = order_date + timedelta(
                days=lead_time_days
            )

            ordered_quantity = rng.randint(10, 200)

            delivery_outcome = rng.random()

            if delivery_outcome < 0.10:
                received_quantity = 0
            elif delivery_outcome < 0.35:
                received_quantity = rng.randint(
                    1,
                    ordered_quantity - 1,
                )
            else:
                received_quantity = ordered_quantity

            rejected_quantity = (
                rng.randint(0, max(0, received_quantity // 10))
                if received_quantity > 0
                else 0
            )

            accepted_quantity = (
                received_quantity - rejected_quantity
            )

            if received_quantity == 0:
                delivery_status = "PENDING"
                delivery_date = None
                is_on_time = None
            else:
                delivery_status = (
                    "RECEIVED"
                    if received_quantity == ordered_quantity
                    else "PARTIALLY_RECEIVED"
                )

                delivery_offset = rng.randint(-2, 4)
                delivery_date = expected_delivery_date + timedelta(
                    days=delivery_offset
                )
                is_on_time = delivery_date <= expected_delivery_date

            rows.append(
                {
                    "purchase_order_id": purchase_order_id,
                    "purchase_order_line_id": (
                        f"{purchase_order_id}-{line_number:02d}"
                    ),
                    "store_id": store_id,
                    "supplier_id": supplier_id,
                    "product_id": product_id,
                    "order_date": order_date,
                    "expected_delivery_date": expected_delivery_date,
                    "ordered_quantity": ordered_quantity,
                    "delivery_date": delivery_date,
                    "received_quantity": received_quantity,
                    "rejected_quantity": rejected_quantity,
                    "accepted_quantity": accepted_quantity,
                    "delivery_status": delivery_status,
                    "is_partial_delivery": (
                        0 < received_quantity < ordered_quantity
                    ),
                    "is_on_time": is_on_time,
                }
            )

    return pd.DataFrame(rows)
