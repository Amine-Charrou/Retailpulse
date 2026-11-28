from datetime import date

import pandas as pd
import pytest

from retailpulse.configuration import load_settings
from retailpulse.data_generation.inventory import generate_inventory_snapshot
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.stores import generate_stores


def test_inventory_generator_returns_records():
    inventory = generate_inventory_snapshot()

    assert not inventory.empty


def test_inventory_has_unique_store_product_pairs():
    inventory = generate_inventory_snapshot()

    assert not inventory.duplicated(
        subset=["store_id", "product_id"]
    ).any()


def test_inventory_closing_stock_formula():
    inventory = generate_inventory_snapshot()

    expected_closing_stock = (
        inventory["opening_stock"]
        + inventory["received_quantity"]
        + inventory["returned_quantity"]
        - inventory["sold_quantity"]
        + inventory["adjustment_quantity"]
    )

    assert (
        inventory["closing_stock"] == expected_closing_stock
    ).all()


def test_inventory_is_reproducible():
    first = generate_inventory_snapshot()
    second = generate_inventory_snapshot()

    pd.testing.assert_frame_equal(first, second)


def test_inventory_uses_sales_for_snapshot_date():
    settings = load_settings()
    snapshot_date = settings.generator.end_date

    store_id = generate_stores(settings).iloc[0]["store_id"]
    product_id = generate_products(settings).iloc[0]["product_id"]

    sales = pd.DataFrame(
        [
            {
                "transaction_timestamp": pd.Timestamp(snapshot_date),
                "transaction_type": "SALE",
                "store_id": store_id,
                "product_id": product_id,
                "quantity": 3,
            },
            {
                "transaction_timestamp": pd.Timestamp(snapshot_date),
                "transaction_type": "RETURN",
                "store_id": store_id,
                "product_id": product_id,
                "quantity": -1,
            },
        ]
    )

    inventory = generate_inventory_snapshot(
        settings=settings,
        snapshot_date=snapshot_date,
        sales_df=sales,
    )

    matching_rows = inventory[
        (inventory["store_id"] == store_id)
        & (inventory["product_id"] == product_id)
    ]

    assert len(matching_rows) == 1

    row = matching_rows.iloc[0]

    assert row["sold_quantity"] == 3
    assert row["returned_quantity"] == 1


def test_inventory_rejects_date_outside_configured_range():
    settings = load_settings()

    with pytest.raises(ValueError):
        generate_inventory_snapshot(
            settings=settings,
            snapshot_date=date(2030, 1, 1),
        )