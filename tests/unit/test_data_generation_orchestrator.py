import pandas as pd

from retailpulse.data_generation.orchestrator import (
    generate_all_datasets,
)


def test_orchestrator_generates_expected_datasets(tmp_path):
    datasets = generate_all_datasets(
        output_dir=tmp_path,
        transaction_count=20,
        purchase_order_count=10,
    )

    expected_datasets = {
    "stores",
    "products",
    "customers",
    "suppliers",
    "sales",
    "inventory_snapshot",
    "purchase_orders",
    "purchase_order_deliveries",
    "inventory_movements",
    }

    assert set(datasets) == expected_datasets


def test_orchestrator_exports_csv_files(tmp_path):
    datasets = generate_all_datasets(
        output_dir=tmp_path,
        transaction_count=20,
        purchase_order_count=10,
    )

    for dataset_name in datasets:
        output_file = tmp_path / f"{dataset_name}.csv"
        assert output_file.exists()
        assert output_file.stat().st_size > 0


def test_exported_csv_can_be_read_back(tmp_path):
    datasets = generate_all_datasets(
        output_dir=tmp_path,
        transaction_count=20,
        purchase_order_count=10,
    )

    for dataset_name, dataframe in datasets.items():
        output_file = tmp_path / f"{dataset_name}.csv"
        loaded_dataframe = pd.read_csv(output_file)

        assert len(loaded_dataframe) == len(dataframe)
        assert list(loaded_dataframe.columns) == list(dataframe.columns)


def test_inventory_generation_receives_sales_data(tmp_path):
    datasets = generate_all_datasets(
        output_dir=tmp_path,
        transaction_count=20,
        purchase_order_count=10,
    )

    inventory = datasets["inventory_snapshot"]

    assert "sold_quantity" in inventory.columns
    assert "returned_quantity" in inventory.columns
    assert "closing_stock" in inventory.columns


def test_orchestrator_accepts_zero_transactions_and_orders(tmp_path):
    datasets = generate_all_datasets(
        output_dir=tmp_path,
        transaction_count=0,
        purchase_order_count=0,
    )

    assert datasets["sales"].empty
    assert datasets["purchase_orders"].empty
    assert not datasets["inventory_snapshot"].empty


def test_orchestrator_creates_output_directory(tmp_path):
    output_dir = tmp_path / "nested" / "generated"

    generate_all_datasets(
        output_dir=output_dir,
        transaction_count=5,
        purchase_order_count=5,
    )

    assert output_dir.is_dir()
    assert (output_dir / "sales.csv").exists()
