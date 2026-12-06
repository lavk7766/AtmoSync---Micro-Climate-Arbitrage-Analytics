import argparse
import math

from psycopg2.extras import execute_values

from load_commodity_prices import read_long
from load_postgresql_datasets import connect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows, series, months, skipped = read_long()

    if not rows:
        raise ValueError("No commodity records found")

    keys = set()

    for month, commodity, unit, price, source in rows:
        if not commodity.strip() or not unit.strip():
            raise ValueError("Missing commodity or unit")

        if not math.isfinite(price) or price < 0:
            raise ValueError("Invalid commodity price")
        if price == 0:
            print(f"WARNING: Zero price retained: {month}, {commodity}")

        key = (month, commodity)

        if key in keys:
            raise ValueError(f"Duplicate commodity record: {key}")

        keys.add(key)

    print(f"PASS: {series} commodity series")
    print(f"PASS: {months} historical months")
    print(f"PASS: {len(rows)} valid price records")
    print(f"Skipped month rows: {skipped}")
    print("PASS: No duplicate commodity keys")

    if args.dry_run:
        print("Dry run completed. Nothing loaded.")
        return

    conn = connect()

    try:
        with conn.cursor() as cur:

            cur.execute("""
                LOCK TABLE raw.raw_commodity_price_monthly
                IN SHARE ROW EXCLUSIVE MODE
            """)

            cur.execute("""
                SELECT COUNT(*)
                FROM raw.raw_commodity_price_monthly
            """)

            if cur.fetchone()[0] != 0:
                raise RuntimeError(
                    "Commodity table is not empty. Loading cancelled."
                )

            execute_values(
                cur,
                """
                INSERT INTO raw.raw_commodity_price_monthly
                (
                    price_month,
                    commodity,
                    unit,
                    price,
                    source_file
                )
                VALUES %s
                """,
                rows,
                page_size=2000
            )

            cur.execute("""
                SELECT COUNT(*)
                FROM raw.raw_commodity_price_monthly
            """)

            count = cur.fetchone()[0]

            if count != len(rows):
                raise RuntimeError("Row count mismatch")

            print(f"Verified: {count} commodity records")

        conn.commit()
        print("SUCCESS: Commodity dataset committed.")

    except Exception:
        conn.rollback()
        print("FAILED: Transaction rolled back.")
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()