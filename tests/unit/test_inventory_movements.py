import pandas as pd

from retailpulse.configuration import load_settings
from retailpulse.data_generation.inventory import generate_inventory_snapshot
from retailpulse.data_generation.inventory_movements import (
    generate_inventory_movements,
)
from retailpulse.data_generation.purchase_orders import (
    generate_purchase_order_deliveries,
    generate_purchase_orders,
)
from retailpulse.data_generation.sales import generate_sales


def build_inventory_data():
    settings = load_settings()

    sales = generate_sales(
        settings=settings,
        transaction_count=100,
    )

    purchase_orders = generate_purchase_orders(
        settings=settings,
        purchase_order_count=30,
    )

    deliveries = generate_purchase_order_deliveries(
        purchase_orders=purchase_orders,
        settings=settings,
    )

    snapshot = generate_inventory_snapshot(
        settings=settings,
        snapshot_date=settings.generator.end_date,
        sales_df=sales,
        purchase_order_deliveries_df=deliveries,
    )

    movements = generate_inventory_movements(
        inventory_snapshot_df=snapshot,
        sales_df=sales,
        purchase_order_deliveries_df=deliveries,
    )

    return snapshot, movements


def test_inventory_movements_have_unique_ids():
    _, movements = build_inventory_data()

    assert movements["movement_id"].is_unique


def test_inventory_movement_types_are_valid():
    _, movements = build_inventory_data()

    expected_types = {
        "OPENING_BALANCE",
        "RECEIPT",
        "SALE",
        "RETURN",
        "ADJUSTMENT",
    }

    assert set(movements["movement_type"]).issubset(expected_types)


def test_inventory_movements_reconcile_to_snapshot():
    snapshot, movements = build_inventory_data()

    movement_totals = movements.groupby(
        ["store_id", "product_id"]
    )["movement_quantity"].sum()

    reconciled = snapshot.set_index(
        ["store_id", "product_id"]
    ).join(movement_totals.rename("total_movement_quantity"))

    assert reconciled["total_movement_quantity"].notna().all()

    assert (
        reconciled["total_movement_quantity"]
        == reconciled["closing_stock"]
    ).all()


def test_inventory_movement_generation_is_reproducible():
    first_snapshot, first_movements = build_inventory_data()
    second_snapshot, second_movements = build_inventory_data()

    pd.testing.assert_frame_equal(first_snapshot, second_snapshot)
    pd.testing.assert_frame_equal(first_movements, second_movements)