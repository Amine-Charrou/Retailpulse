
from datetime import date
from pathlib import Path

import pandas as pd

from retailpulse.configuration import AppSettings, load_settings
from retailpulse.data_generation.customers import generate_customers
from retailpulse.data_generation.inventory import generate_inventory_snapshot
from retailpulse.data_generation.inventory_movements import (
    generate_inventory_movements,
)
from retailpulse.data_generation.products import generate_products
from retailpulse.data_generation.purchase_orders import (
    generate_purchase_order_deliveries,
    generate_purchase_orders,
)
from retailpulse.data_generation.sales import generate_sales
from retailpulse.data_generation.stores import generate_stores
from retailpulse.data_generation.suppliers import generate_suppliers


def generate_all_datasets(
    settings: AppSettings | None = None,
    output_dir: str | Path | None = None,
    transaction_count: int = 5000,
    purchase_order_count: int = 1000,
    snapshot_date: date | None = None,
) -> dict[str, pd.DataFrame]:
    """Generate all RetailPulse datasets and export them as CSV files."""
    settings = settings or load_settings()

    if output_dir is None:
        output_path = Path(settings.data.generated)
    else:
        output_path = Path(output_dir)

    output_path.mkdir(parents=True, exist_ok=True)

    datasets = {
        "stores": generate_stores(settings),
        "products": generate_products(settings),
        "customers": generate_customers(settings),
        "suppliers": generate_suppliers(settings),
    }

    sales_df = generate_sales(
        settings=settings,
        transaction_count=transaction_count,
    )
    datasets["sales"] = sales_df

    purchase_orders_df = generate_purchase_orders(
        settings=settings,
        purchase_order_count=purchase_order_count,
    )

    purchase_order_deliveries_df = generate_purchase_order_deliveries(
        purchase_orders=purchase_orders_df,
        settings=settings,
    )

    inventory_snapshot_df = generate_inventory_snapshot(
        settings=settings,
        snapshot_date=snapshot_date,
        sales_df=sales_df,
        purchase_order_deliveries_df=purchase_order_deliveries_df,
    )

    inventory_movements_df = generate_inventory_movements(
        inventory_snapshot_df=inventory_snapshot_df,
        sales_df=sales_df,
        purchase_order_deliveries_df=purchase_order_deliveries_df,
    )

    datasets["inventory_snapshot"] = inventory_snapshot_df
    datasets["purchase_orders"] = purchase_orders_df
    datasets["purchase_order_deliveries"] = purchase_order_deliveries_df
    datasets["inventory_movements"] = inventory_movements_df
    for dataset_name, dataframe in datasets.items():
        output_file = output_path / f"{dataset_name}.csv"
        dataframe.to_csv(output_file, index=False)

    return datasets
