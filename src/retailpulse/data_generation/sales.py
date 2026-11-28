"""Generate synthetic POS sales and return transaction lines."""

from __future__ import annotations

import random
from datetime import datetime, time, timedelta

import pandas as pd

from retailpulse.configuration import AppSettings, load_settings
from retailpulse.data_generation.customers import generate_customers
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.stores import generate_stores


def generate_sales(
    settings: AppSettings | None = None,
    transaction_count: int = 5000,
) -> pd.DataFrame:
    """Generate reproducible synthetic POS transaction lines."""
    if transaction_count < 0:
      raise ValueError("transaction_count must be non-negative")

    settings = settings or load_settings()
    rng = random.Random(settings.generator.seed + 4)

    stores = generate_stores(settings)
    products = generate_products(settings)
    customers = generate_customers(settings)

    store_ids = stores["store_id"].tolist()
    product_records = products.to_dict(orient="records")
    customer_ids = customers["customer_id"].tolist()

    start_datetime = datetime.combine(
        settings.generator.start_date,
        time.min,
    )
    end_datetime = datetime.combine(
        settings.generator.end_date,
        time.max,
    )
    date_range_seconds = int((end_datetime - start_datetime).total_seconds())

    rows = []
    original_sale_rows = []

    for transaction_number in range(1, transaction_count + 1):
        transaction_id = f"TXN-{transaction_number:07d}"
        transaction_timestamp = start_datetime + timedelta(
            seconds=rng.randint(0, date_range_seconds)
        )

        store_id = rng.choice(store_ids)
        customer_id = (
            rng.choice(customer_ids)
            if rng.random() >= 0.25
            else None
        )

        basket_size = rng.randint(1, 5)
        selected_products = rng.sample(
            product_records,
            k=min(basket_size, len(product_records)),
        )

        for line_number, product in enumerate(selected_products, start=1):
            quantity = rng.randint(1, 5)
            unit_price = float(product["unit_price_mad"])
            discount_rate = rng.choices(
                [0.0, 0.05, 0.10, 0.15],
                weights=[65, 20, 12, 3],
                k=1,
            )[0]

            gross_amount = quantity * unit_price
            discount_amount = round(gross_amount * discount_rate, 2)
            net_sales_amount = round(gross_amount - discount_amount, 2)

            line_id = f"LINE-{line_number:03d}"

            row = {
                "transaction_id": transaction_id,
                "transaction_line_id": line_id,
                "transaction_timestamp": transaction_timestamp,
                "transaction_type": "SALE",
                "store_id": store_id,
                "product_id": product["product_id"],
                "customer_id": customer_id,
                "quantity": quantity,
                "unit_price_mad": unit_price,
                "discount_amount_mad": discount_amount,
                "net_sales_amount_mad": net_sales_amount,
                "original_sale_line_id": None,
            }

            rows.append(row)
            original_sale_rows.append(row.copy())

    # Generate return lines linked to original sale lines.
    return_count = max(1, round(len(original_sale_rows) * 0.02))
    return_count = min(return_count, len(original_sale_rows))

    selected_returns = rng.sample(original_sale_rows, k=return_count)

    for return_number, original in enumerate(selected_returns, start=1):
        return_quantity = -rng.randint(1, original["quantity"])
        unit_price = original["unit_price_mad"]

        original_discount_rate = (
            original["discount_amount_mad"]
            / (original["quantity"] * unit_price)
            if original["quantity"] * unit_price
            else 0.0
        )

        return_gross_amount = return_quantity * unit_price
        return_discount_amount = round(
            return_gross_amount * original_discount_rate,
            2,
        )
        return_net_amount = round(
            return_gross_amount - return_discount_amount,
            2,
        )

        return_timestamp = original["transaction_timestamp"] + timedelta(
            days=rng.randint(1, 30)
        )
        return_timestamp = min(return_timestamp, end_datetime)

        rows.append(
            {
                "transaction_id": f"RET-{return_number:07d}",
                "transaction_line_id": "LINE-001",
                "transaction_timestamp": return_timestamp,
                "transaction_type": "RETURN",
                "store_id": original["store_id"],
                "product_id": original["product_id"],
                "customer_id": original["customer_id"],
                "quantity": return_quantity,
                "unit_price_mad": unit_price,
                "discount_amount_mad": return_discount_amount,
                "net_sales_amount_mad": return_net_amount,
                "original_sale_line_id": (
                    f"{original['transaction_id']}:"
                    f"{original['transaction_line_id']}"
                ),
            }
        )

    return pd.DataFrame(rows)
