from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE = Path(__file__).resolve().parent
METADATA_PATH = BASE / "data/reference/container_metadata.csv"
REFERENCE_PATH = BASE / "data/reference/product_spoilage_reference.csv"

METRICS = {
    "temperature_c": "Temperature (°C)",
    "humidity_pct": "Humidity (%)",
    "vibration_g": "Vibration (g)",
}
TEMP_COLUMNS = ["recommended_temp_min_c", "recommended_temp_max_c", "best_temp_c"]
TELEMETRY_COLUMNS = ["container_id", "timestamp", *METRICS]
STATUS_ORDER = ["Above range", "Below range", "No reference", "No data", "In range"]

st.set_page_config(
    page_title="AtmoSync | Control Center",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
.block-container { padding-top: 2rem; max-width: 1500px; }
.hero {
    background: linear-gradient(120deg, #142b43, #123b42);
    border: 1px solid #285b62;
    border-radius: 16px;
    padding: 24px 28px;
    margin-bottom: 18px;
}
.hero h1 { color: #f2fbff; font-size: 32px; padding: 0; margin: 4px 0; }
.hero p, .hero small { color: #a9c7d4; margin: 0; }
div[data-testid="stMetric"] {
    border: 1px solid rgba(128,150,180,0.4);
    border-radius: 12px;
    padding: 14px 16px;
}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------- DATA ----------------

def product_key(names: pd.Series) -> pd.Series:
    """Match product names regardless of case or stray spaces."""
    return names.astype(str).str.strip().str.casefold()


@st.cache_data
def load_reference_data():
    metadata = pd.read_csv(METADATA_PATH)
    reference = pd.read_csv(REFERENCE_PATH)

    required = {
        "container_id", "product_name", "quantity",
        "quantity_unit", "origin", "destination", "batch_id",
    }
    missing = required - set(metadata.columns)
    if missing:
        raise ValueError(f"Container metadata is missing: {', '.join(sorted(missing))}")
    if "product_name" not in reference.columns:
        raise ValueError("Product reference is missing: product_name")

    metadata["container_id"] = metadata["container_id"].astype(str).str.strip()
    metadata = metadata.drop_duplicates("container_id")
    for column in TEMP_COLUMNS:
        if column in reference.columns:
            reference[column] = pd.to_numeric(reference[column], errors="coerce")

    return metadata, reference


def temperature_limits(reference: pd.DataFrame) -> pd.DataFrame:
    """One temperature range per product (first reference row wins)."""
    limits = reference.reindex(columns=["product_name", *TEMP_COLUMNS]).copy()
    limits["key"] = product_key(limits["product_name"])
    return limits.drop_duplicates("key").drop(columns="product_name")


@st.cache_data
def simulate_telemetry(containers, limits, hours=24, seed=42):
    """Synthetic hourly readings centred on each product's reference range."""
    rng = np.random.default_rng(seed)
    end = pd.Timestamp.now().floor("h")
    times = pd.date_range(end=end, periods=hours, freq="h")
    lookup = limits.set_index("key")
    frames = []

    for container_id, key in zip(containers["container_id"], product_key(containers["product_name"])):
        low = high = np.nan
        if key in lookup.index:
            low, high = lookup.loc[key, TEMP_COLUMNS[:2]]
        if pd.isna(low) or pd.isna(high):
            low, high = 2.0, 16.0

        # A per-container offset lets some shipments drift out of range.
        centre = (low + high) / 2 + rng.normal(0, max(high - low, 1) * 0.4)
        frames.append(pd.DataFrame({
            "container_id": container_id,
            "timestamp": times,
            "temperature_c": (centre + rng.normal(0, 0.4, hours)).round(1),
            "humidity_pct": np.clip(rng.normal(80, 5, hours), 0, 100).round(1),
            "vibration_g": rng.uniform(0.1, 0.8, hours).round(2),
        }))

    return pd.concat(frames, ignore_index=True)


def read_uploaded_telemetry(file, known_ids):
    data = pd.read_csv(file)
    missing = set(TELEMETRY_COLUMNS) - set(data.columns)
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")

    data = data[TELEMETRY_COLUMNS].copy()
    data["container_id"] = data["container_id"].astype(str).str.strip()
    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True, format="mixed")
    data["timestamp"] = data["timestamp"].dt.tz_localize(None)
    for column in METRICS:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    total = len(data)
    data = data.dropna()
    data = data[data["container_id"].isin(known_ids)]
    if data.empty:
        raise ValueError("No valid rows match a container in the metadata.")

    return data, total - len(data)


def temperature_status(row):
    if pd.isna(row["temperature_c"]):
        return "No data"
    low, high = row["recommended_temp_min_c"], row["recommended_temp_max_c"]
    if pd.isna(low) or pd.isna(high):
        return "No reference"
    if row["temperature_c"] < low:
        return "Below range"
    if row["temperature_c"] > high:
        return "Above range"
    return "In range"


def build_fleet(containers, telemetry, limits):
    """Latest reading and temperature status for every container."""
    latest = telemetry.sort_values("timestamp").groupby("container_id", as_index=False).tail(1)
    fleet = containers.assign(key=product_key(containers["product_name"]))
    fleet = fleet.merge(limits, on="key", how="left").merge(latest, on="container_id", how="left")
    fleet["status"] = fleet.apply(temperature_status, axis=1)
    return fleet.drop(columns="key")


# ---------------- HELPERS ----------------

def show_chart(fig, height=360):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=55, b=10))
    st.plotly_chart(fig, width="stretch")


def add_range_band(fig, low, high):
    if pd.notna(low) and pd.notna(high):
        fig.add_hrect(y0=low, y1=high, fillcolor="#3ed6a3", opacity=0.12,
                      line_width=0, annotation_text="Recommended range")


def download_button(data, filename, label):
    st.download_button(label, data.to_csv(index=False), filename, "text/csv")


# ---------------- LOAD ----------------

try:
    containers, products = load_reference_data()
except Exception as exc:
    st.error(f"Unable to load project reference data: {exc}")
    st.stop()

if containers.empty:
    st.warning("Container metadata has no rows.")
    st.stop()

limits = temperature_limits(products)


# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.markdown("## 🌐 AtmoSync")
    st.caption("Micro-climate intelligence")

    page = st.radio(
        "Navigation",
        ["Overview", "Container Monitoring", "Product Intelligence",
         "Analytics", "Project Architecture"],
    )

    st.divider()
    upload = st.file_uploader(
        "Telemetry CSV (optional)", type="csv",
        help="Columns: " + ", ".join(TELEMETRY_COLUMNS),
    )

    telemetry = None
    if upload is not None:
        try:
            telemetry, skipped = read_uploaded_telemetry(upload, set(containers["container_id"]))
            source = f"Uploaded file: {upload.name}"
            if skipped:
                st.warning(f"Skipped {skipped} invalid or unknown rows.")
        except Exception as exc:
            st.error(f"Could not use this file. {exc}")

    if telemetry is None:
        telemetry = simulate_telemetry(containers, limits)
        source = "Synthetic demonstration"

    st.caption(f"**Data source:** {source}")
    st.download_button(
        "Download CSV template",
        ",".join(TELEMETRY_COLUMNS) + "\n",
        "telemetry_template.csv", "text/csv",
    )

    st.divider()
    chosen_products = st.multiselect(
        "Filter by product", sorted(containers["product_name"].dropna().unique()),
        placeholder="All products",
    )

    st.divider()
    st.caption("Developed by Lav Kumar")

if chosen_products:
    containers = containers[containers["product_name"].isin(chosen_products)]
    telemetry = telemetry[telemetry["container_id"].isin(containers["container_id"])]

fleet = build_fleet(containers, telemetry, limits)


# ---------------- HERO ----------------

st.markdown(
    """
<div class="hero">
    <small>COLD-CHAIN MONITORING · ACADEMIC PROTOTYPE</small>
    <h1>AtmoSync Control Center</h1>
    <p>Monitor container conditions and spot temperature deviations during shipment.</p>
</div>
""",
    unsafe_allow_html=True,
)


# ---------------- OVERVIEW ----------------

if page == "Overview":
    outside = fleet["status"].isin(["Above range", "Below range"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Containers", len(fleet))
    c2.metric("Products", fleet["product_name"].nunique())
    c3.metric("Out of range", int(outside.sum()), help="Based on each container's latest reading")
    c4.metric("Readings", len(telemetry))

    if outside.any():
        st.warning("Check temperature: " + ", ".join(fleet.loc[outside, "container_id"]))
    elif (fleet["status"] == "In range").all():
        st.success("All containers are within their reference temperature range.")

    st.subheader("Container fleet")
    table = fleet.sort_values("status", key=lambda s: s.map(STATUS_ORDER.index))[[
        "container_id", "product_name", "status", "temperature_c",
        "humidity_pct", "vibration_g", "origin", "destination", "timestamp",
    ]]
    st.dataframe(
        table, width="stretch", hide_index=True,
        column_config={
            "container_id": "Container",
            "product_name": "Product",
            "status": "Temperature status",
            **METRICS,
            "origin": "Origin",
            "destination": "Destination",
            "timestamp": st.column_config.DatetimeColumn("Last reading", format="DD MMM, HH:mm"),
        },
    )
    download_button(table, "atmosync_fleet_status.csv", "Download fleet report")

    left, right = st.columns(2)
    for column, metric in ((left, "temperature_c"), (right, "humidity_pct")):
        with column:
            show_chart(px.bar(
                fleet, x="container_id", y=metric, color="product_name",
                title=f"Latest {METRICS[metric]}",
                labels={"container_id": "Container", "product_name": "Product", **METRICS},
            ))


# ---------------- CONTAINER MONITORING ----------------

elif page == "Container Monitoring":
    selected = st.selectbox("Choose a container", fleet["container_id"])
    row = fleet[fleet["container_id"] == selected].iloc[0]
    history = telemetry[telemetry["container_id"] == selected].sort_values("timestamp")

    st.subheader(f"{selected} · {row['product_name']}")

    if history.empty:
        st.info("No readings for this container.")
    else:
        a, b, c, d = st.columns(4)
        a.metric("Temperature", f"{row['temperature_c']:.1f} °C")
        b.metric("Humidity", f"{row['humidity_pct']:.1f} %")
        c.metric("Vibration", f"{row['vibration_g']:.2f} g")
        d.metric("Status", row["status"])

        metric = st.radio("Trend", list(METRICS), format_func=METRICS.get, horizontal=True)
        fig = px.line(history, x="timestamp", y=metric, markers=True,
                      labels={"timestamp": "Time", **METRICS})
        if metric == "temperature_c":
            add_range_band(fig, row["recommended_temp_min_c"], row["recommended_temp_max_c"])
        show_chart(fig)

    x, y = st.columns(2)
    with x.container(border=True):
        st.write(f"**Product:** {row['product_name']}")
        st.write(f"**Quantity:** {row['quantity']} {row['quantity_unit']}")
        st.write(f"**Batch:** {row['batch_id']}")
    with y.container(border=True):
        st.write(f"**Origin:** {row['origin']}")
        st.write(f"**Destination:** {row['destination']}")
        st.write(f"**Data source:** {source}")

    if not history.empty:
        download_button(history, f"{selected}_readings.csv", "Download readings")


# ---------------- PRODUCT INTELLIGENCE ----------------

elif page == "Product Intelligence":
    names = sorted(products["product_name"].dropna().unique())
    if not names:
        st.info("The product reference file has no products.")
    else:
        name = st.selectbox("Select product", names)
        rows = products[products["product_name"] == name]
        st.dataframe(rows, width="stretch", hide_index=True)
        if len(rows) > 1:
            st.warning("This product has several reference rows. Status checks use the first one.")

        p = limits[limits["key"] == product_key(pd.Series([name])).iloc[0]].iloc[0]
        low, best, high = (p[c] for c in
                           ["recommended_temp_min_c", "best_temp_c", "recommended_temp_max_c"])

        if pd.notna(low) and pd.notna(high):
            fig = go.Figure(go.Scatter(
                x=[low, high], y=[name, name], mode="lines+markers",
                line=dict(width=12, color="#35b7c8"), name="Recommended range",
            ))
            if pd.notna(best):
                fig.add_trace(go.Scatter(
                    x=[best], y=[name], mode="markers", name="Best temperature",
                    marker=dict(size=20, color="#3ed6a3", symbol="diamond"),
                ))
            fig.update_layout(title="Temperature reference", xaxis_title="Temperature (°C)")
            show_chart(fig, height=240)
        else:
            st.info("No complete temperature range for this product.")

    st.caption("Reference values vary with variety, maturity and storage conditions.")


# ---------------- ANALYTICS ----------------

elif page == "Analytics":
    metric = st.selectbox("Environmental metric", list(METRICS), format_func=METRICS.get)
    labels = {"timestamp": "Time", "container_id": "Container", **METRICS}

    show_chart(px.line(telemetry.sort_values("timestamp"), x="timestamp", y=metric,
                       color="container_id", title="Trend over time", labels=labels))
    show_chart(px.box(telemetry, x="container_id", y=metric,
                      title="Spread per container", labels=labels))

    st.subheader("Summary per container")
    summary = (telemetry.groupby("container_id")[metric]
               .agg(["count", "min", "mean", "max"]).round(2).reset_index())
    st.dataframe(summary, width="stretch", hide_index=True)
    download_button(summary, f"{metric}_summary.csv", "Download summary")


# ---------------- ARCHITECTURE ----------------

elif page == "Project Architecture":
    st.subheader("System architecture")

    stages = [
        ("Sensor / Simulator", "Generate container telemetry", "Planned / simulated"),
        ("Apache Kafka", "Stream telemetry events", "Locally verified"),
        ("PostgreSQL", "Persist incoming records", "Integration pending local verification"),
        ("dbt", "Transform raw data into analytical models", "PostgreSQL migration pending"),
        ("BI Dashboard", "Present logistics and environmental insights", "Demo interface available"),
    ]
    for number, (title, description, status) in enumerate(stages, start=1):
        with st.container(border=True):
            st.markdown(f"**{number:02d} · {title}**")
            st.write(description)
            st.caption(f"Status: {status}")

    st.caption("Stage statuses are recorded by hand, not checked live. "
               "This dashboard does not yet read from Kafka or PostgreSQL.")

    st.subheader("Project objective")
    st.write(
        "AtmoSync combines transportation telemetry, container metadata and product "
        "storage references to help identify potential environmental deviations "
        "during shipment."
    )

    st.subheader("Individual contribution")
    st.markdown("""
**Lav Kumar, Team Lead & Data Pipeline Integration Engineer**

- Project architecture and integration planning
- Team coordination and task allocation
- Pipeline integration documentation
- Technical validation and GitHub progress tracking
""")


# ---------------- FOOTER ----------------

st.divider()
st.caption(
    f"AtmoSync · Academic project · Data source: {source}. "
    "Not a validated food-safety assessment."
)