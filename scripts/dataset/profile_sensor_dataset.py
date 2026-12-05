#!/usr/bin/env python3
"""Reproducible profiler for AtmoSync raw and preprocessed sensor CSV archives.

Expected input layout:
  data/raw/sensor_data/extracted_20261203/raw/SENSOR01.CSV ... SENSOR09.CSV
  data/raw/sensor_data/extracted_20261203/preprocessed/SENSOR01_preprocessed.csv ...

The script does not modify source files. CSVs are parsed with the semicolon
separator and the source date/time format. Repeated header rows and malformed
column counts are counted and reported rather than silently treated as data.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from typing import Any

try:
    import pandas as pd
except ImportError as exc:  # pragma: no cover - environment-specific message
    raise SystemExit(
        "pandas is required. Install it in the active environment with: python -m pip install pandas"
    ) from exc

EXPECTED_HEADERS = {
    "raw": ["Date", "Time", "Temperature (C)", "Humidity (%)"],
    "preprocessed": ["Date", "Time", "Temperature", "Humidity"],
}
DATE_FORMAT = "%d.%m.%Y %H:%M:%S"
EXPECTED_INTERVAL_SECONDS = 5.0


def clean_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def read_sensor_file(path: Path, dataset_type: str) -> tuple[pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    """Read one sensor CSV while auditing structural issues."""
    expected_header = EXPECTED_HEADERS[dataset_type]
    header: list[str] | None = None
    records: list[dict[str, str]] = []
    malformed_rows: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    first_data_line = 2

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        try:
            raw_header = next(reader)
        except StopIteration:
            raise ValueError(f"File is empty: {path}")

        header = [clean_text(value) for value in raw_header]
        if header != expected_header:
            raise ValueError(
                f"Unexpected header in {path.name}: {header!r}; expected {expected_header!r}"
            )

        for line_number, row in enumerate(reader, start=first_data_line):
            counters["rows_after_header"] += 1
            cleaned = [clean_text(value) for value in row]

            if not cleaned or all(value == "" for value in cleaned):
                counters["blank_rows"] += 1
                continue

            if cleaned == header:
                counters["repeated_header_rows"] += 1
                continue

            if len(cleaned) != len(header):
                counters["malformed_column_count_rows"] += 1
                malformed_rows.append(
                    {
                        "dataset_type": dataset_type,
                        "sensor_id": path.stem.replace("_preprocessed", "").upper(),
                        "filename": path.name,
                        "source_line_number": line_number,
                        "expected_column_count": len(header),
                        "actual_column_count": len(cleaned),
                        "row_content": " | ".join(cleaned),
                    }
                )
                continue

            records.append(dict(zip(header, cleaned)))

    frame = pd.DataFrame.from_records(records, columns=header)
    sensor_id = path.stem.replace("_preprocessed", "").upper()
    structure = {
        "dataset_type": dataset_type,
        "sensor_id": sensor_id,
        "filename": path.name,
        "file_size_bytes": path.stat().st_size,
        "column_count": len(header),
        "columns": "|".join(header),
        "rows_after_header": int(counters["rows_after_header"]),
        "blank_rows": int(counters["blank_rows"]),
        "repeated_header_rows": int(counters["repeated_header_rows"]),
        "malformed_column_count_rows": int(counters["malformed_column_count_rows"]),
        "structurally_valid_data_rows": len(frame),
    }
    return frame, structure, malformed_rows


def numeric_column(frame: pd.DataFrame, column: str) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return numeric values, blank mask, and nonblank-but-unparseable mask."""
    text = frame[column].map(clean_text)
    blank = text.eq("")
    numeric = pd.to_numeric(text.mask(blank), errors="coerce")
    invalid = (~blank) & numeric.isna()
    return numeric, blank, invalid


def profile_one_file(path: Path, dataset_type: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    frame, structure, malformed_rows = read_sensor_file(path, dataset_type)
    sensor_id = structure["sensor_id"]

    temperature_column = "Temperature (C)" if dataset_type == "raw" else "Temperature"
    humidity_column = "Humidity (%)" if dataset_type == "raw" else "Humidity"

    date_text = frame["Date"].map(clean_text)
    time_text = frame["Time"].map(clean_text)
    missing_timestamp_component = date_text.eq("") | time_text.eq("")
    timestamp_text = date_text + " " + time_text
    timestamps = pd.to_datetime(timestamp_text, format=DATE_FORMAT, errors="coerce")
    invalid_timestamp = timestamps.isna() & (~missing_timestamp_component)
    missing_timestamp = timestamps.isna() & missing_timestamp_component

    temperature, missing_temperature, invalid_temperature = numeric_column(frame, temperature_column)
    humidity, missing_humidity, invalid_humidity = numeric_column(frame, humidity_column)

    valid_timestamps = timestamps.dropna()
    duplicate_timestamp_rows = int(valid_timestamps.duplicated(keep="first").sum())
    row_order_deltas = timestamps.dropna().diff().dt.total_seconds()
    out_of_order_steps = int((row_order_deltas < 0).sum())

    unique_sorted_timestamps = valid_timestamps.drop_duplicates().sort_values()
    intervals = unique_sorted_timestamps.diff().dt.total_seconds().dropna()
    interval_mode = None
    if not intervals.empty:
        modes = intervals.mode()
        interval_mode = float(modes.iloc[0]) if not modes.empty else None

    interval_count = int(intervals.size)
    five_second_intervals = int((intervals == EXPECTED_INTERVAL_SECONDS).sum())
    non_five_second_intervals = int((intervals != EXPECTED_INTERVAL_SECONDS).sum())
    intervals_over_five_seconds = int((intervals > EXPECTED_INTERVAL_SECONDS).sum())
    intervals_under_five_seconds = int((intervals < EXPECTED_INTERVAL_SECONDS).sum())

    row_count = len(frame)
    complete_pairs = int((~missing_temperature & ~invalid_temperature & ~missing_humidity & ~invalid_humidity).sum())
    both_measurements_missing = int((missing_temperature & missing_humidity).sum())

    summary: dict[str, Any] = {
        **structure,
        "missing_timestamp_rows": int(missing_timestamp.sum()),
        "invalid_timestamp_rows": int(invalid_timestamp.sum()),
        "valid_timestamp_rows": int(timestamps.notna().sum()),
        "unique_timestamp_count": int(valid_timestamps.nunique()),
        "duplicate_timestamp_rows": duplicate_timestamp_rows,
        "out_of_order_timestamp_steps": out_of_order_steps,
        "timestamp_start": unique_sorted_timestamps.iloc[0].isoformat(sep=" ") if not unique_sorted_timestamps.empty else None,
        "timestamp_end": unique_sorted_timestamps.iloc[-1].isoformat(sep=" ") if not unique_sorted_timestamps.empty else None,
        "temperature_missing_rows": int(missing_temperature.sum()),
        "temperature_invalid_rows": int(invalid_temperature.sum()),
        "temperature_valid_values": int(temperature.notna().sum()),
        "humidity_missing_rows": int(missing_humidity.sum()),
        "humidity_invalid_rows": int(invalid_humidity.sum()),
        "humidity_valid_values": int(humidity.notna().sum()),
        "complete_temperature_humidity_pairs": complete_pairs,
        "both_measurements_missing_rows": both_measurements_missing,
        "timestamp_interval_count": interval_count,
        "sampling_interval_mode_seconds": interval_mode,
        "five_second_intervals": five_second_intervals,
        "non_five_second_intervals": non_five_second_intervals,
        "intervals_over_five_seconds": intervals_over_five_seconds,
        "intervals_under_five_seconds": intervals_under_five_seconds,
        "maximum_interval_seconds": float(intervals.max()) if not intervals.empty else None,
    }

    measurement_rows: list[dict[str, Any]] = []
    for metric_name, values, missing_mask, invalid_mask in (
        ("temperature_c", temperature, missing_temperature, invalid_temperature),
        ("humidity_pct", humidity, missing_humidity, invalid_humidity),
    ):
        valid_values = values.dropna()
        measurement_rows.append(
            {
                "dataset_type": dataset_type,
                "sensor_id": sensor_id,
                "metric": metric_name,
                "valid_value_count": int(valid_values.size),
                "missing_value_count": int(missing_mask.sum()),
                "invalid_value_count": int(invalid_mask.sum()),
                "minimum": float(valid_values.min()) if not valid_values.empty else None,
                "maximum": float(valid_values.max()) if not valid_values.empty else None,
                "mean": float(valid_values.mean()) if not valid_values.empty else None,
                "median": float(valid_values.median()) if not valid_values.empty else None,
                "standard_deviation_sample": float(valid_values.std()) if len(valid_values) > 1 else None,
                "q25": float(valid_values.quantile(0.25)) if not valid_values.empty else None,
                "q75": float(valid_values.quantile(0.75)) if not valid_values.empty else None,
            }
        )

    quality_categories = {
        "blank_rows": summary["blank_rows"],
        "repeated_header_rows": summary["repeated_header_rows"],
        "malformed_column_count_rows": summary["malformed_column_count_rows"],
        "missing_timestamp_rows": summary["missing_timestamp_rows"],
        "invalid_timestamp_rows": summary["invalid_timestamp_rows"],
        "duplicate_timestamp_rows": summary["duplicate_timestamp_rows"],
        "out_of_order_timestamp_steps": summary["out_of_order_timestamp_steps"],
        "temperature_missing_rows": summary["temperature_missing_rows"],
        "temperature_invalid_rows": summary["temperature_invalid_rows"],
        "humidity_missing_rows": summary["humidity_missing_rows"],
        "humidity_invalid_rows": summary["humidity_invalid_rows"],
        "non_five_second_intervals": summary["non_five_second_intervals"],
        "intervals_over_five_seconds": summary["intervals_over_five_seconds"],
    }
    quality_rows = [
        {
            "dataset_type": dataset_type,
            "sensor_id": sensor_id,
            "issue_type": issue_type,
            "count": int(count),
        }
        for issue_type, count in quality_categories.items()
    ]

    return summary, measurement_rows, quality_rows, malformed_rows


def main() -> int:
    script_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=script_root / "data" / "raw" / "sensor_data" / "extracted_20261203",
        help="Directory containing raw/ and preprocessed/ folders.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=script_root / "data" / "processed" / "dataset_profile_20261203",
        help="Directory where CSV profile reports will be written.",
    )
    args = parser.parse_args()

    raw_dir = args.input_dir / "raw"
    preprocessed_dir = args.input_dir / "preprocessed"
    if not raw_dir.is_dir() or not preprocessed_dir.is_dir():
        parser.error(
            f"Expected both '{raw_dir}' and '{preprocessed_dir}' directories. "
            "Check --input-dir."
        )

    files_by_type = {
        "raw": sorted(raw_dir.glob("SENSOR*.CSV")),
        "preprocessed": sorted(preprocessed_dir.glob("SENSOR*_preprocessed.csv")),
    }
    if len(files_by_type["raw"]) != 9 or len(files_by_type["preprocessed"]) != 9:
        parser.error(
            "Expected 9 raw and 9 preprocessed CSV files; found "
            f"{len(files_by_type['raw'])} raw and {len(files_by_type['preprocessed'])} preprocessed."
        )

    summaries: list[dict[str, Any]] = []
    measurement_stats: list[dict[str, Any]] = []
    quality_issues: list[dict[str, Any]] = []
    malformed_records: list[dict[str, Any]] = []

    for dataset_type, files in files_by_type.items():
        for path in files:
            summary, measurements, quality, malformed = profile_one_file(path, dataset_type)
            summaries.append(summary)
            measurement_stats.extend(measurements)
            quality_issues.extend(quality)
            malformed_records.extend(malformed)
            print(
                f"Profiled {dataset_type:12s} {summary['sensor_id']}: "
                f"{summary['structurally_valid_data_rows']:,} rows, "
                f"{summary['complete_temperature_humidity_pairs']:,} complete pairs"
            )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "sensor_file_summary.csv": pd.DataFrame(summaries),
        "measurement_statistics.csv": pd.DataFrame(measurement_stats),
        "data_quality_issues.csv": pd.DataFrame(quality_issues),
        "malformed_rows.csv": pd.DataFrame(
            malformed_records,
            columns=[
                "dataset_type", "sensor_id", "filename", "source_line_number",
                "expected_column_count", "actual_column_count", "row_content",
            ],
        ),
    }

    for filename, report in outputs.items():
        report.to_csv(args.output_dir / filename, index=False, encoding="utf-8-sig")

    print("\nProfiling completed successfully.")
    print(f"Input directory : {args.input_dir.resolve()}")
    print(f"Output directory: {args.output_dir.resolve()}")
    print("Reports written:")
    for filename in outputs:
        print(f"  - {filename}")

    totals = pd.DataFrame(summaries).groupby("dataset_type")[
        ["structurally_valid_data_rows", "complete_temperature_humidity_pairs",
         "repeated_header_rows", "malformed_column_count_rows"]
    ].sum()
    print("\nDATASET TOTALS")
    print(totals.to_string())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
