#!/usr/bin/env python3
"""Profile historical sensor temperature extremes without modifying source data.

The default 30 C threshold is an exploratory review filter only. It is not a
food-safety limit, product threshold, or automatic anomaly classification.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[2]
    default_input = (
        project_root
        / "data"
        / "raw"
        / "sensor_data"
        / "extracted_20261203"
        / "raw"
    )
    default_output = (
        project_root
        / "data"
        / "processed"
        / "dataset_profile_20261203"
        / "temperature_extremes"
    )

    parser = argparse.ArgumentParser(
        description="Analyze historical temperature extremes by sensor."
    )
    parser.add_argument("--input-dir", type=Path, default=default_input)
    parser.add_argument("--output-dir", type=Path, default=default_output)
    parser.add_argument(
        "--review-threshold",
        type=float,
        default=30.0,
        help="Exploratory high-temperature review filter in Celsius (default: 30).",
    )
    parser.add_argument(
        "--context-minutes",
        type=float,
        default=5.0,
        help="Minutes of context on each side of each sensor's maximum (default: 5).",
    )
    return parser.parse_args()


def load_sensor(path: Path, sensor_id: str) -> tuple[pd.DataFrame, dict[str, int]]:
    frame = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)
    required = {"Date", "Time", "Temperature (C)", "Humidity (%)"}
    missing_columns = sorted(required.difference(frame.columns))
    if missing_columns:
        raise ValueError(f"{path.name}: missing expected columns: {missing_columns}")

    timestamp_text = frame["Date"].str.strip() + " " + frame["Time"].str.strip()
    frame["timestamp"] = pd.to_datetime(
        timestamp_text, format="%d.%m.%Y %H:%M:%S", errors="coerce"
    )
    frame["temperature_c"] = pd.to_numeric(
        frame["Temperature (C)"].str.strip(), errors="coerce"
    )
    frame["humidity_pct"] = pd.to_numeric(
        frame["Humidity (%)"].str.strip(), errors="coerce"
    )

    counts = {
        "source_rows": int(len(frame)),
        "invalid_or_header_timestamp_rows": int(frame["timestamp"].isna().sum()),
        "missing_or_non_numeric_temperature_rows": int(
            frame["temperature_c"].isna().sum()
        ),
        "missing_or_non_numeric_humidity_rows": int(
            frame["humidity_pct"].isna().sum()
        ),
    }

    valid = frame.loc[
        frame["timestamp"].notna() & frame["temperature_c"].notna(),
        ["timestamp", "temperature_c", "humidity_pct"],
    ].copy()
    valid["sensor_id"] = sensor_id
    valid = valid.sort_values("timestamp", kind="stable").reset_index(drop=True)
    return valid, counts


def analyze_sensor(
    data: pd.DataFrame,
    sensor_id: str,
    source_counts: dict[str, int],
    threshold: float,
    context_minutes: float,
) -> tuple[dict, pd.DataFrame, list[dict], pd.DataFrame]:
    temperatures = data["temperature_c"].dropna()
    if temperatures.empty:
        raise ValueError(f"{sensor_id}: no valid numeric temperature readings")

    q1 = float(temperatures.quantile(0.25))
    q3 = float(temperatures.quantile(0.75))
    iqr = q3 - q1
    upper_iqr_fence = q3 + 1.5 * iqr
    median = float(temperatures.median())
    mad = float((temperatures - median).abs().median())
    robust_z = (
        0.6745 * (temperatures - median).abs() / mad if mad > 0 else None
    )

    max_index = data["temperature_c"].idxmax()
    max_row = data.loc[max_index]
    max_timestamp = max_row["timestamp"]

    high = data.loc[data["temperature_c"] >= threshold].copy()
    high["review_threshold_c"] = threshold

    high_runs: list[dict] = []
    if not high.empty:
        # Consecutive review readings must be exactly one nominal sample apart.
        high = high.sort_values("timestamp", kind="stable").reset_index(drop=True)
        new_run = high["timestamp"].diff().dt.total_seconds().ne(5)
        new_run.iloc[0] = True
        high["run_id"] = new_run.cumsum()
        for run_id, run in high.groupby("run_id", sort=True):
            high_runs.append(
                {
                    "sensor_id": sensor_id,
                    "run_id": int(run_id),
                    "review_threshold_c": threshold,
                    "start_timestamp": run["timestamp"].iloc[0],
                    "end_timestamp": run["timestamp"].iloc[-1],
                    "reading_count": int(len(run)),
                    "observed_span_seconds": float(
                        (run["timestamp"].iloc[-1] - run["timestamp"].iloc[0]).total_seconds()
                    ),
                    "maximum_temperature_c": float(run["temperature_c"].max()),
                    "mean_temperature_c": float(run["temperature_c"].mean()),
                }
            )
        high = high.drop(columns=["run_id"])

    context_delta = pd.Timedelta(minutes=context_minutes)
    context = data.loc[
        data["timestamp"].between(
            max_timestamp - context_delta, max_timestamp + context_delta
        )
    ].copy()
    context["maximum_reading_timestamp"] = max_timestamp
    context["context_window_minutes_each_side"] = context_minutes

    summary = {
        "sensor_id": sensor_id,
        **source_counts,
        "valid_numeric_temperature_readings": int(len(temperatures)),
        "minimum_temperature_c": float(temperatures.min()),
        "q01_temperature_c": float(temperatures.quantile(0.01)),
        "q05_temperature_c": float(temperatures.quantile(0.05)),
        "median_temperature_c": median,
        "q95_temperature_c": float(temperatures.quantile(0.95)),
        "q99_temperature_c": float(temperatures.quantile(0.99)),
        "q999_temperature_c": float(temperatures.quantile(0.999)),
        "q3_temperature_c": q3,
        "iqr_upper_fence_c": float(upper_iqr_fence),
        "readings_above_iqr_upper_fence": int((temperatures > upper_iqr_fence).sum()),
        "mad_temperature_c": mad,
        "readings_robust_z_above_3_5": (
            int((robust_z > 3.5).sum()) if robust_z is not None else None
        ),
        "mean_temperature_c": float(temperatures.mean()),
        "std_temperature_c": float(temperatures.std(ddof=1)),
        "maximum_temperature_c": float(max_row["temperature_c"]),
        "maximum_timestamp": max_timestamp,
        "humidity_at_maximum_pct": (
            float(max_row["humidity_pct"])
            if pd.notna(max_row["humidity_pct"])
            else None
        ),
        "review_threshold_c": threshold,
        "readings_at_or_above_review_threshold": int(len(high)),
        "percent_at_or_above_review_threshold": float(
            len(high) / len(temperatures) * 100
        ),
        "review_runs": int(len(high_runs)),
        "longest_review_run_readings": max(
            (run["reading_count"] for run in high_runs), default=0
        ),
        "longest_review_run_observed_span_seconds": max(
            (run["observed_span_seconds"] for run in high_runs), default=0.0
        ),
    }

    return summary, high, high_runs, context


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve()
    if not input_dir.is_dir():
        print(f"ERROR: Input directory does not exist: {input_dir}", file=sys.stderr)
        return 2
    if args.context_minutes < 0:
        print("ERROR: --context-minutes must be non-negative.", file=sys.stderr)
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    summaries: list[dict] = []
    high_frames: list[pd.DataFrame] = []
    all_runs: list[dict] = []
    contexts: list[pd.DataFrame] = []

    for number in range(1, 10):
        sensor_id = f"SENSOR{number:02d}"
        path = input_dir / f"{sensor_id}.CSV"
        if not path.is_file():
            print(f"ERROR: Missing expected file: {path}", file=sys.stderr)
            return 2
        data, source_counts = load_sensor(path, sensor_id)
        summary, high, runs, context = analyze_sensor(
            data,
            sensor_id,
            source_counts,
            args.review_threshold,
            args.context_minutes,
        )
        summaries.append(summary)
        if not high.empty:
            high_frames.append(high)
        all_runs.extend(runs)
        if not context.empty:
            contexts.append(context)
        print(
            f"{sensor_id}: max={summary['maximum_temperature_c']:.2f} C "
            f"at {summary['maximum_timestamp']}; "
            f">={args.review_threshold:.1f} C readings="
            f"{summary['readings_at_or_above_review_threshold']}; "
            f"review runs={summary['review_runs']}"
        )

    summary_df = pd.DataFrame(summaries)
    high_df = (
        pd.concat(high_frames, ignore_index=True)
        if high_frames
        else pd.DataFrame(
            columns=["timestamp", "temperature_c", "humidity_pct", "sensor_id", "review_threshold_c"]
        )
    )
    runs_df = pd.DataFrame(all_runs)
    context_df = (
        pd.concat(contexts, ignore_index=True)
        if contexts
        else pd.DataFrame(
            columns=["timestamp", "temperature_c", "humidity_pct", "sensor_id"]
        )
    )

    summary_path = output_dir / "temperature_extreme_summary.csv"
    high_path = output_dir / "temperature_readings_at_or_above_review_threshold.csv"
    runs_path = output_dir / "temperature_review_runs.csv"
    context_path = output_dir / "temperature_maximum_context.csv"

    summary_df.to_csv(summary_path, index=False)
    high_df.to_csv(high_path, index=False)
    runs_df.to_csv(runs_path, index=False)
    context_df.to_csv(context_path, index=False)

    print("\nAnalysis complete.")
    print(f"Input : {input_dir}")
    print(f"Output: {output_dir}")
    print("Review threshold is exploratory only; it is not a safety limit.")
    for path in (summary_path, high_path, runs_path, context_path):
        print(f"  - {path.name} ({len(pd.read_csv(path)):,} rows)")

    print("\nSUMMARY")
    display_cols = [
        "sensor_id",
        "q99_temperature_c",
        "q999_temperature_c",
        "maximum_temperature_c",
        "maximum_timestamp",
        "readings_at_or_above_review_threshold",
        "review_runs",
        "longest_review_run_observed_span_seconds",
    ]
    print(summary_df[display_cols].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
