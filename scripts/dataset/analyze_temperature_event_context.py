#!/usr/bin/env python3
"""Inspect humidity and cross-sensor context around sustained high temperatures.

This script treats the 30 C threshold as an exploratory review filter only.
It does not classify readings as unsafe, faulty, or invalid and never edits inputs.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[2]
    profile_root = (
        project_root / "data" / "processed" / "dataset_profile_20261203"
    )
    parser = argparse.ArgumentParser(
        description="Analyze humidity and other sensors around sustained warm periods."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=(
            project_root / "data" / "raw" / "sensor_data"
            / "extracted_20261203" / "raw"
        ),
    )
    parser.add_argument(
        "--runs-file",
        type=Path,
        default=(profile_root / "temperature_extremes" / "temperature_review_runs.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=(profile_root / "temperature_event_context"),
    )
    parser.add_argument(
        "--buffer-minutes", type=float, default=30.0,
        help="Context before and after each calendar-day event window (default: 30).",
    )
    return parser.parse_args()


def load_sensor(path: Path, sensor_id: str) -> pd.DataFrame:
    frame = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)
    required = {"Date", "Time", "Temperature (C)", "Humidity (%)"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"{path.name}: missing expected columns {missing}")

    stamp_text = frame["Date"].str.strip() + " " + frame["Time"].str.strip()
    frame["timestamp"] = pd.to_datetime(
        stamp_text, format="%d.%m.%Y %H:%M:%S", errors="coerce"
    )
    frame["temperature_c"] = pd.to_numeric(
        frame["Temperature (C)"].str.strip(), errors="coerce"
    )
    frame["humidity_pct"] = pd.to_numeric(
        frame["Humidity (%)"].str.strip(), errors="coerce"
    )
    frame = frame.loc[
        frame["timestamp"].notna() & frame["temperature_c"].notna()
    ].copy()
    frame["sensor_id"] = sensor_id
    return frame.sort_values("timestamp", kind="stable").reset_index(drop=True)[
        ["timestamp", "sensor_id", "temperature_c", "humidity_pct"]
    ]


def build_event_windows(runs: pd.DataFrame, buffer_minutes: float) -> pd.DataFrame:
    if runs.empty:
        raise ValueError("No high-temperature runs were found in the runs file.")
    required = {"sensor_id", "start_timestamp", "end_timestamp", "reading_count"}
    missing = sorted(required - set(runs.columns))
    if missing:
        raise ValueError(f"Runs file is missing required columns: {missing}")

    runs = runs.copy()
    runs["start_timestamp"] = pd.to_datetime(runs["start_timestamp"], errors="coerce")
    runs["end_timestamp"] = pd.to_datetime(runs["end_timestamp"], errors="coerce")
    runs = runs.dropna(subset=["start_timestamp", "end_timestamp"])
    runs["event_date"] = runs["start_timestamp"].dt.strftime("%Y%m%d")

    # Runs from multiple sensors on the same date are grouped into one review window.
    grouped = []
    buffer = pd.Timedelta(minutes=buffer_minutes)
    for event_date, day_runs in runs.groupby("event_date", sort=True):
        start = day_runs["start_timestamp"].min()
        end = day_runs["end_timestamp"].max()
        grouped.append({
            "event_id": f"EVENT_{event_date}",
            "event_date": event_date,
            "high_run_start": start,
            "high_run_end": end,
            "context_start": start - buffer,
            "context_end": end + buffer,
            "high_temperature_runs_on_date": int(len(day_runs)),
            "sensors_with_high_runs": ";".join(sorted(day_runs["sensor_id"].unique())),
        })
    return pd.DataFrame(grouped)


def safe_corr(frame: pd.DataFrame) -> float | None:
    paired = frame[["temperature_c", "humidity_pct"]].dropna()
    if len(paired) < 2:
        return None
    if paired["temperature_c"].nunique() < 2 or paired["humidity_pct"].nunique() < 2:
        return None
    return float(paired["temperature_c"].corr(paired["humidity_pct"]))


def summarize_frame(frame: pd.DataFrame, event: pd.Series) -> dict:
    temp = frame["temperature_c"].dropna()
    humidity = frame["humidity_pct"].dropna()
    max_row = frame.loc[frame["temperature_c"].idxmax()] if not temp.empty else None
    return {
        "event_id": event["event_id"],
        "event_date": event["event_date"],
        "sensor_id": frame["sensor_id"].iloc[0] if not frame.empty else None,
        "observed_readings": int(len(frame)),
        "temperature_min_c": float(temp.min()) if not temp.empty else None,
        "temperature_mean_c": float(temp.mean()) if not temp.empty else None,
        "temperature_max_c": float(temp.max()) if not temp.empty else None,
        "temperature_max_timestamp": max_row["timestamp"] if max_row is not None else None,
        "humidity_valid_readings": int(len(humidity)),
        "humidity_mean_pct": float(humidity.mean()) if not humidity.empty else None,
        "humidity_min_pct": float(humidity.min()) if not humidity.empty else None,
        "humidity_max_pct": float(humidity.max()) if not humidity.empty else None,
        "temperature_humidity_pearson_r": safe_corr(frame),
        "readings_at_or_above_30c": int((temp >= 30.0).sum()),
    }


def run_details(data_by_sensor: dict[str, pd.DataFrame], runs: pd.DataFrame) -> list[dict]:
    output = []
    for _, run in runs.iterrows():
        sensor_id = run["sensor_id"]
        frame = data_by_sensor[sensor_id]
        start = pd.Timestamp(run["start_timestamp"])
        end = pd.Timestamp(run["end_timestamp"])
        during = frame.loc[frame["timestamp"].between(start, end)].copy()
        if during.empty:
            continue
        during = during.sort_values("timestamp")
        temp = during["temperature_c"]
        humidity = during["humidity_pct"]
        temp_changes = temp.diff()
        time_deltas = during["timestamp"].diff().dt.total_seconds()
        five_second_changes = temp_changes.loc[time_deltas.eq(5)]
        output.append({
            "sensor_id": sensor_id,
            "run_start": start,
            "run_end": end,
            "run_readings_in_source": int(run["reading_count"]),
            "context_rows_found": int(len(during)),
            "temperature_start_c": float(temp.iloc[0]),
            "temperature_end_c": float(temp.iloc[-1]),
            "temperature_min_c": float(temp.min()),
            "temperature_mean_c": float(temp.mean()),
            "temperature_max_c": float(temp.max()),
            "humidity_valid_readings": int(humidity.notna().sum()),
            "humidity_start_pct": float(humidity.iloc[0]) if pd.notna(humidity.iloc[0]) else None,
            "humidity_end_pct": float(humidity.iloc[-1]) if pd.notna(humidity.iloc[-1]) else None,
            "humidity_mean_pct": float(humidity.mean()) if humidity.notna().any() else None,
            "humidity_min_pct": float(humidity.min()) if humidity.notna().any() else None,
            "humidity_max_pct": float(humidity.max()) if humidity.notna().any() else None,
            "temperature_humidity_pearson_r": safe_corr(during),
            "max_absolute_temp_change_per_5sec_c": (
                float(five_second_changes.abs().max()) if not five_second_changes.empty else None
            ),
            "five_second_temperature_change_count": int(len(five_second_changes)),
        })
    return output


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.resolve()
    runs_file = args.runs_file.resolve()
    output_dir = args.output_dir.resolve()
    if args.buffer_minutes < 0:
        print("ERROR: --buffer-minutes must be non-negative.", file=sys.stderr)
        return 2
    if not input_dir.is_dir():
        print(f"ERROR: Input directory not found: {input_dir}", file=sys.stderr)
        return 2
    if not runs_file.is_file():
        print(f"ERROR: Review-runs file not found: {runs_file}", file=sys.stderr)
        return 2

    runs = pd.read_csv(runs_file)
    events = build_event_windows(runs, args.buffer_minutes)
    data_by_sensor: dict[str, pd.DataFrame] = {}
    for number in range(1, 10):
        sensor_id = f"SENSOR{number:02d}"
        path = input_dir / f"{sensor_id}.CSV"
        if not path.is_file():
            print(f"ERROR: Missing sensor file: {path}", file=sys.stderr)
            return 2
        data_by_sensor[sensor_id] = load_sensor(path, sensor_id)

    context_summaries = []
    bins = []
    for _, event in events.iterrows():
        start = pd.Timestamp(event["context_start"])
        end = pd.Timestamp(event["context_end"])
        for sensor_id, sensor_data in data_by_sensor.items():
            frame = sensor_data.loc[sensor_data["timestamp"].between(start, end)].copy()
            if frame.empty:
                context_summaries.append({
                    "event_id": event["event_id"], "event_date": event["event_date"],
                    "sensor_id": sensor_id, "observed_readings": 0,
                    "temperature_min_c": None, "temperature_mean_c": None,
                    "temperature_max_c": None, "temperature_max_timestamp": None,
                    "humidity_valid_readings": 0, "humidity_mean_pct": None,
                    "humidity_min_pct": None, "humidity_max_pct": None,
                    "temperature_humidity_pearson_r": None,
                    "readings_at_or_above_30c": 0,
                })
                continue
            summary = summarize_frame(frame, event)
            context_summaries.append(summary)

            if sensor_id in {"SENSOR01", "SENSOR02"}:
                indexed = frame.set_index("timestamp")
                aggregated = indexed.resample("5min").agg(
                    observed_readings=("temperature_c", "count"),
                    temperature_mean_c=("temperature_c", "mean"),
                    temperature_min_c=("temperature_c", "min"),
                    temperature_max_c=("temperature_c", "max"),
                    humidity_mean_pct=("humidity_pct", "mean"),
                    humidity_min_pct=("humidity_pct", "min"),
                    humidity_max_pct=("humidity_pct", "max"),
                ).dropna(subset=["observed_readings"])
                aggregated = aggregated.reset_index().rename(columns={"timestamp": "bin_start"})
                aggregated.insert(0, "sensor_id", sensor_id)
                aggregated.insert(0, "event_id", event["event_id"])
                bins.extend(aggregated.to_dict("records"))

    output_dir.mkdir(parents=True, exist_ok=True)
    context_df = pd.DataFrame(context_summaries)
    run_df = pd.DataFrame(run_details(data_by_sensor, runs))
    bins_df = pd.DataFrame(bins)
    events.to_csv(output_dir / "temperature_event_windows.csv", index=False)
    context_df.to_csv(output_dir / "temperature_event_context_by_sensor.csv", index=False)
    run_df.to_csv(output_dir / "temperature_review_run_humidity_detail.csv", index=False)
    bins_df.to_csv(output_dir / "sensor01_sensor02_five_minute_bins.csv", index=False)

    print("Temperature event-context analysis completed.")
    print(f"Input directory : {input_dir}")
    print(f"Review-runs file: {runs_file}")
    print(f"Output directory: {output_dir}")
    print("Event windows:")
    print(events[["event_id", "context_start", "context_end", "sensors_with_high_runs"]].to_string(index=False))
    print("\nCross-sensor context summary:")
    print(context_df[["event_id", "sensor_id", "observed_readings", "temperature_mean_c", "temperature_max_c", "humidity_mean_pct", "readings_at_or_above_30c"]].to_string(index=False))
    print("\nReports written:")
    for name in [
        "temperature_event_windows.csv",
        "temperature_event_context_by_sensor.csv",
        "temperature_review_run_humidity_detail.csv",
        "sensor01_sensor02_five_minute_bins.csv",
    ]:
        print(f"  - {name}")
    print("\nNo missing readings were interpolated and no source files were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
