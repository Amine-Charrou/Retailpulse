
import pandas as pd

from retailpulse.configuration import load_settings
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.purchase_orders import (
    generate_purchase_order_deliveries,
    generate_purchase_orders,
)
from retailpulse.data_generation.stores import generate_stores
from retailpulse.data_generation.suppliers import generate_suppliers


def test_purchase_order_generator_returns_records():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=20
    )
    assert not purchase_orders.empty


def test_purchase_order_lines_have_unique_ids():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=20
    )
    assert purchase_orders["purchase_order_line_id"].is_unique


def test_purchase_orders_use_valid_dimension_ids():
    settings = load_settings()
    purchase_orders = generate_purchase_orders(
        settings=settings,
        purchase_order_count=20,
    )

    stores = generate_stores(settings)
    products = generate_products(settings)
    suppliers = generate_suppliers(settings)

    assert purchase_orders["store_id"].isin(
        stores["store_id"]
    ).all()
    assert purchase_orders["product_id"].isin(
        products["product_id"]
    ).all()
    assert purchase_orders["supplier_id"].isin(
        suppliers["supplier_id"]
    ).all()


def test_accepted_quantity_formula():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=20
    )

    expected_accepted = (
        purchase_orders["received_quantity"]
        - purchase_orders["rejected_quantity"]
    )

    assert (
        purchase_orders["accepted_quantity"] == expected_accepted
    ).all()


def test_received_and_rejected_quantities_are_valid():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=20
    )

    assert (
        purchase_orders["received_quantity"]
        <= purchase_orders["ordered_quantity"]
    ).all()

    assert (
        purchase_orders["rejected_quantity"]
        <= purchase_orders["received_quantity"]
    ).all()

    assert (purchase_orders["accepted_quantity"] >= 0).all()


def test_delivery_status_matches_received_quantity():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=30
    )

    pending = purchase_orders[
        purchase_orders["received_quantity"] == 0
    ]
    assert (pending["delivery_status"] == "PENDING").all()

    fully_received = purchase_orders[
        purchase_orders["received_quantity"]
        == purchase_orders["ordered_quantity"]
    ]
    assert (fully_received["delivery_status"] == "RECEIVED").all()

    partially_received = purchase_orders[
        (
            purchase_orders["received_quantity"] > 0
        )
        & (
            purchase_orders["received_quantity"]
            < purchase_orders["ordered_quantity"]
        )
    ]
    assert (
        partially_received["delivery_status"]
        == "PARTIALLY_RECEIVED"
    ).all()


def test_pending_orders_have_no_delivery_date_or_on_time_status():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=30
    )

    pending = purchase_orders[
        purchase_orders["delivery_status"] == "PENDING"
    ]

    assert pending["delivery_date"].isna().all()
    assert pending["is_on_time"].isna().all()


def test_partial_delivery_flag_is_consistent():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=30
    )

    expected_partial = (
        (purchase_orders["received_quantity"] > 0)
        & (
            purchase_orders["received_quantity"]
            < purchase_orders["ordered_quantity"]
        )
    )

    assert (
        purchase_orders["is_partial_delivery"] == expected_partial
    ).all()


def test_purchase_order_generator_is_reproducible():
    first = generate_purchase_orders(purchase_order_count=20)
    second = generate_purchase_orders(purchase_order_count=20)

    pd.testing.assert_frame_equal(first, second)


def test_zero_purchase_orders_returns_empty_dataframe():
    purchase_orders = generate_purchase_orders(
        purchase_order_count=0
    )

    assert purchase_orders.empty
    assert "purchase_order_line_id" in purchase_orders.columns


def test_delivery_events_have_unique_ids():
    purchase_orders = generate_purchase_orders(purchase_order_count=30)
    deliveries = generate_purchase_order_deliveries(purchase_orders)

    assert deliveries["delivery_id"].is_unique


def test_delivery_event_quantities_reconcile_to_po_lines():
    purchase_orders = generate_purchase_orders(purchase_order_count=30)
    deliveries = generate_purchase_order_deliveries(purchase_orders)

    totals = deliveries.groupby("purchase_order_line_id").agg(
        delivered_quantity=("delivered_quantity", "sum"),
        rejected_quantity=("rejected_quantity", "sum"),
        accepted_quantity=("accepted_quantity", "sum"),
    )

    reconciled = purchase_orders.set_index("purchase_order_line_id").join(
        totals,
        how="left",
        rsuffix="_delivery",
    )

    for column in [
        "delivered_quantity",
        "rejected_quantity_delivery",
        "accepted_quantity_delivery",
    ]:
        reconciled[column] = reconciled[column].fillna(0)

    assert (
        reconciled["delivered_quantity"]
        == reconciled["received_quantity"]
    ).all()

    assert (
        reconciled["rejected_quantity_delivery"]
        == reconciled["rejected_quantity"]
    ).all()

    assert (
        reconciled["accepted_quantity_delivery"]
        == reconciled["accepted_quantity"]
    ).all()


def test_pending_po_lines_have_no_delivery_events():
    purchase_orders = generate_purchase_orders(purchase_order_count=50)
    deliveries = generate_purchase_order_deliveries(purchase_orders)

    pending_line_ids = set(
        purchase_orders.loc[
            purchase_orders["received_quantity"] == 0,
            "purchase_order_line_id",
        ]
    )

    delivered_line_ids = set(deliveries["purchase_order_line_id"])

    assert pending_line_ids.isdisjoint(delivered_line_ids)


def test_delivery_events_are_reproducible():
    purchase_orders = generate_purchase_orders(purchase_order_count=30)

    first = generate_purchase_order_deliveries(purchase_orders)
    second = generate_purchase_order_deliveries(purchase_orders)

    pd.testing.assert_frame_equal(first, second)