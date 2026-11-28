"""Unit tests for the synthetic POS sales generator."""

from retailpulse.data_generation.sales import generate_sales


def test_sales_generator_returns_records() -> None:
    sales = generate_sales(transaction_count=20)

    assert not sales.empty


def test_sales_generator_is_reproducible() -> None:
    first = generate_sales(transaction_count=20)
    second = generate_sales(transaction_count=20)

    assert first.equals(second)


def test_sales_have_valid_transaction_types_and_signs() -> None:
    sales = generate_sales(transaction_count=20)

    sale_lines = sales[sales["transaction_type"] == "SALE"]
    return_lines = sales[sales["transaction_type"] == "RETURN"]

    assert (sale_lines["quantity"] > 0).all()
    assert (sale_lines["net_sales_amount_mad"] > 0).all()
    assert (return_lines["quantity"] < 0).all()
    assert (return_lines["net_sales_amount_mad"] < 0).all()


def test_returns_reference_original_sale_lines() -> None:
    sales = generate_sales(transaction_count=20)

    sale_line_ids = {
        f"{row.transaction_id}:{row.transaction_line_id}"
        for row in sales[sales["transaction_type"] == "SALE"].itertuples()
    }

    return_refs = sales.loc[
        sales["transaction_type"] == "RETURN",
        "original_sale_line_id",
    ]

    assert return_refs.notna().all()
    assert set(return_refs).issubset(sale_line_ids)


def test_anonymous_sales_are_supported() -> None:
    sales = generate_sales(transaction_count=100)

    assert sales["customer_id"].isna().any()


def test_invalid_transaction_count_raises_error() -> None:
    import pytest

    with pytest.raises(
        ValueError,
        match="transaction_count must be non-negative",
    ):
        generate_sales(transaction_count=-1)


def test_zero_transaction_count_returns_empty_dataframe() -> None:
    sales = generate_sales(transaction_count=0)

    assert sales.empty        