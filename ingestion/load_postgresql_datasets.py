import argparse
import math
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

CONFIG = dotenv_values(
    ROOT / ".env.postgres",
    interpolate=False
)

DATASETS = [
    (
        "product_spoilage_reference",
        ROOT / "data/reference/product_spoilage_reference.csv",
        "product_name",
        20
    ),
    (
        "raw_container_metadata",
        ROOT / "data/reference/container_metadata.csv",
        "container_id",
        5
    )
]

NUMERIC_COLUMNS = {
    "quantity",
    "recommended_temp_min_c",
    "recommended_temp_max_c",
    "best_temp_c",
    "humidity_min_pct",
    "humidity_max_pct",
    "shelf_life_min_hours",
    "shelf_life_max_hours"
}


def validate_dataset(path, key, expected):
    df = pd.read_csv(path)

    if len(df) != expected:
        raise ValueError(f"Unexpected row count: {path.name}")

    if df.isna().any().any():
        raise ValueError(f"Missing values: {path.name}")

    for col in df.select_dtypes(include=["object", "str"]):
        df[col] = df[col].str.strip()
        if df[col].eq("").any():
            raise ValueError(f"Empty values: {col}")

    if df[key].str.casefold().duplicated().any():
        raise ValueError(f"Duplicate key: {key}")

    for col in NUMERIC_COLUMNS.intersection(df.columns):
        df[col] = pd.to_numeric(df[col], errors="raise")

        if not df[col].map(math.isfinite).all():
            raise ValueError(f"Invalid numeric value: {col}")

    if "quantity" in df.columns:
        if (df["quantity"] <= 0).any():
            raise ValueError("Quantity must be positive")

    if "humidity_min_pct" in df.columns:
        valid = (
            (df["humidity_min_pct"] >= 0)
            & (df["humidity_max_pct"] <= 100)
            & (df["humidity_min_pct"] <= df["humidity_max_pct"])
            & (df["recommended_temp_min_c"] <= df["best_temp_c"])
            & (df["best_temp_c"] <= df["recommended_temp_max_c"])
            & (df["shelf_life_min_hours"] > 0)
            & (df["shelf_life_min_hours"] <= df["shelf_life_max_hours"])
        )

        if not valid.all():
            raise ValueError("Invalid product reference ranges")

    print(f"PASS: {path.name} — {len(df)} rows")

    return df


def connect():
    return psycopg2.connect(
        host=CONFIG["POSTGRES_HOST"],
        port=CONFIG["POSTGRES_PORT"],
        dbname=CONFIG["POSTGRES_DATABASE"],
        user=CONFIG["POSTGRES_USER"],
        password=CONFIG["POSTGRES_PASSWORD"],
        sslmode=CONFIG.get("POSTGRES_SSLMODE") or "require",
        connect_timeout=15
    )


def load_dataset(cur, table, df):
    target = sql.Identifier("raw", table)

    cur.execute(
        sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE")
        .format(target)
    )

    cur.execute(
        sql.SQL("SELECT COUNT(*) FROM {}").format(target)
    )

    if cur.fetchone()[0] != 0:
        raise RuntimeError(
            f"{table} is not empty. Loading cancelled."
        )

    query = sql.SQL(
        "INSERT INTO {} ({}) VALUES %s"
    ).format(
        target,
        sql.SQL(", ").join(
            sql.Identifier(col) for col in df.columns
        )
    )

    rows = list(df.itertuples(index=False, name=None))

    execute_values(cur, query.as_string(cur), rows)

    cur.execute(
        sql.SQL("SELECT COUNT(*) FROM {}").format(target)
    )

    count = cur.fetchone()[0]

    if count != len(df):
        raise RuntimeError(f"Row count mismatch: {table}")

    print(f"Verified: {table} — {count} rows")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    validated = []

    for table, path, key, expected in DATASETS:
        df = validate_dataset(path, key, expected)
        validated.append((table, df))

    products = set(
        validated[0][1]["product_name"].str.casefold()
    )

    metadata_products = set(
        validated[1][1]["product_name"].str.casefold()
    )

    if not metadata_products.issubset(products):
        raise ValueError("Unmatched metadata products")

    print("PASS: Container-to-product matching")

    if args.dry_run:
        print("Dry run completed. Nothing loaded.")
        return

    conn = connect()

    try:
        with conn.cursor() as cur:
            for table, df in validated:
                load_dataset(cur, table, df)

        conn.commit()
        print("SUCCESS: All reference datasets committed.")

    except Exception:
        conn.rollback()
        print("FAILED: Transaction rolled back.")
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()