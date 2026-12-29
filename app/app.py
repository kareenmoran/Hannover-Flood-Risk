from pathlib import Path
import geopandas as gpd
import numpy as np
import pydeck as pdk
import streamlit as st

st.set_page_config(
    page_title="Region Hannover — Flood Risk & Terrain",
    page_icon="🌊",
    layout="wide",
)

DATA_PATH = Path("data/processed/hannover_flood_h3.parquet")


@st.cache_data
def load_data():
    return gpd.read_parquet(DATA_PATH)


def color_risk(tier):
    palette = {
        "Low": [46, 160, 110, 155],
        "Moderate": [244, 211, 94, 175],
        "High": [242, 132, 47, 200],
        "Extreme": [208, 35, 35, 225],
    }
    return palette.get(str(tier), [150, 150, 150, 140])


def color_elev(val):
    # Low plain (35m, deep blue) -> mid (85m, teal/tan) -> hills (160m+, warm brown)
    t = float(np.clip((val - 35.0) / 125.0, 0.0, 1.0))
    if t < 0.5:
        u = t * 2
        return [int(30 + 110 * u), int(110 + 90 * u), int(190 - 70 * u), 190]
    u = (t - 0.5) * 2
    return [int(140 + 80 * u), int(200 - 110 * u), int(120 - 65 * u), 200]


def color_dist(val):
    # Near water (0m, bright cyan-blue) -> far (2500m+, muted slate)
    t = float(np.clip(val / 2500.0, 0.0, 1.0))
    return [int(20 + 110 * t), int(185 - 90 * t), int(245 - 125 * t), 200]


gdf = load_data()

st.sidebar.title("Map Controls")
layer_choice = st.sidebar.radio(
    "Select Layer",
    [
        "Flood Susceptibility Index",
        "Elevation (m)",
        "Distance to Waterways (m)",
    ],
)

tier_filter = st.sidebar.multiselect(
    "Filter Risk Tiers",
    ["Low", "Moderate", "High", "Extreme"],
    default=["Low", "Moderate", "High", "Extreme"],
)

filtered = gdf[gdf["risk_tier"].astype(str).isin(tier_filter)].copy()

st.title("Region Hannover: Flood Risk & Terrain Susceptibility")
st.caption(
    f"Source: **Copernicus DEM GLO-30** & **OpenStreetMap Waterways (6,460 segments)** "
    f"| Spatial Grid: **H3 Resolution 8 ({len(gdf):,} hexes)**"
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Median Elevation", f"{gdf['elev_mean'].median():.1f} m")
c2.metric("Median Slope", f"{gdf['slope_mean'].median():.2f}°")
c3.metric("Median Dist. to Water", f"{gdf['dist_water_m'].median():.0f} m")
c4.metric(
    "Extreme Risk Hexes",
    f"{(gdf['risk_tier'] == 'Extreme').sum():,} ({(gdf['risk_tier'] == 'Extreme').mean() * 100:.1f}%)",
)

if layer_choice == "Flood Susceptibility Index":
    filtered["fill_color"] = filtered["risk_tier"].astype(str).apply(color_risk)
    tooltip_html = (
        "<b>Risk Tier:</b> {risk_tier} ({flood_score_str}/100)<br/>"
        "<b>Elevation:</b> {elev_mean_str} m<br/>"
        "<b>Slope:</b> {slope_mean_str}°<br/>"
        "<b>Dist. to Water:</b> {dist_water_str} m"
    )
elif layer_choice == "Elevation (m)":
    filtered["fill_color"] = filtered["elev_mean"].apply(color_elev)
    tooltip_html = (
        "<b>Elevation (mean):</b> {elev_mean_str} m<br/>"
        "<b>Elevation (min):</b> {elev_min_str} m<br/>"
        "<b>Slope:</b> {slope_mean_str}°"
    )
else:
    filtered["fill_color"] = filtered["dist_water_m"].apply(color_dist)
    tooltip_html = (
        "<b>Dist. to Water:</b> {dist_water_str} m<br/>"
        "<b>Risk Tier:</b> {risk_tier}<br/>"
        "<b>Elevation:</b> {elev_mean_str} m"
    )

deck_df = filtered[
    ["h3_id", "elev_mean", "elev_min", "slope_mean", "dist_water_m", "flood_score", "risk_tier", "fill_color"]
].copy()
deck_df["risk_tier"] = deck_df["risk_tier"].astype(str)
deck_df["flood_score_str"] = deck_df["flood_score"].map("{:.1f}".format)
deck_df["elev_mean_str"] = deck_df["elev_mean"].map("{:.1f}".format)
deck_df["elev_min_str"] = deck_df["elev_min"].map("{:.1f}".format)
deck_df["slope_mean_str"] = deck_df["slope_mean"].map("{:.2f}".format)
deck_df["dist_water_str"] = deck_df["dist_water_m"].map("{:.0f}".format)

layer = pdk.Layer(
    "H3HexagonLayer",
    data=deck_df,
    get_hexagon="h3_id",
    get_fill_color="fill_color",
    pickable=True,
    auto_highlight=True,
    extruded=False,
    opacity=0.85,
)

view_state = pdk.ViewState(
    latitude=52.375,
    longitude=9.735,
    zoom=9.5,
    pitch=0,
)

st.pydeck_chart(
    pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
        tooltip={"html": tooltip_html, "style": {"backgroundColor": "#1e1e1e", "color": "white"}},
    ),
    width="stretch",
)