
from retailpulse.data_generation.orchestrator import generate_all_datasets


def main() -> None:
    datasets = generate_all_datasets()

    print("RetailPulse data generation completed.")
    print(f"Generated {len(datasets)} datasets:")

    for dataset_name, dataframe in datasets.items():
        print(f"- {dataset_name}: {len(dataframe):,} rows")


if __name__ == "__main__":
    main()
