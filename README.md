# Region Hannover: Flood Risk & Terrain Susceptibility Mapping

A geospatial hydrology and terrain analysis mapping flood-prone corridors, elevation gradients, and drainage proximity across **Region Hannover, Germany** using Copernicus 30m DEM data, OpenStreetMap waterways, and an H3 spatial grid.

## Key Findings

- **Spatial Grid:** **6,780 H3 Resolution 8 hexagons** covering Region Hannover
- **Median Elevation:** **61.7 m** (ranging from lowlands along the Leine valley up to the Deister ridge)
- **Median Slope:** **2.52°** (predominantly flat plain susceptible to slow drainage)
- **Median Distance to Waterways:** **608 m** (across **6,460** OSM river, canal, and stream segments)
- **Risk Tier Distribution (Quartile Classification):**
  - **Low:** 1,695 hexes (25.0%)
  - **Moderate:** 1,695 hexes (25.0%)
  - **High:** 1,695 hexes (25.0%)
  - **Extreme:** 1,695 hexes (25.0%)

## Dashboard Preview

## Dashboard Preview

| Flood Susceptibility Index | Elevation (m) | Distance to Waterways (m) |
| :---: | :---: | :---: |
| ![Flood Risk Map](outputs/maps/flood_susceptibility_index.png) | ![Elevation Map](outputs/maps/elevation.png) | ![Waterways Map](outputs/maps/distance_waterways.png) |

## Methodology & Data

- **Elevation Data:** Copernicus DEM GLO-30 (`cop-dem-glo-30`), streamed and mosaicked via the **Microsoft Planetary Computer STAC API**.
- **Waterway Network:** OpenStreetMap `waterway` features (rivers, canals, and streams) extracted via `osmnx` (**6,460 segments**).
- **Terrain Processing:** DEM reprojected to UTM Zone 32N (`EPSG:32632`) for metric slope calculation and Euclidean distance to nearest waterway.
- **Composite Flood Susceptibility Index (0–100):** Weighted combination of **Low Elevation / Valley Floor (40%)**, **Proximity to Waterways (35%)**, and **Flat Terrain / Poor Drainage (25%)**.
- **Visualization:** Interactive web dashboard built with **Streamlit** and **pydeck**.

## Project Structure

- `src/ingest.py` — Fetches and clips Copernicus 30m DEM tiles and OSM waterways.
- `src/model_flood.py` — Reprojects DEM to UTM, computes slope, waterway distance, H3 Res 8 aggregations, and the Flood Susceptibility Index.
- `app/app.py` — Interactive Streamlit + pydeck dashboard.
- `outputs/maps/` — Dashboard map screenshots.
- `environment.yml` — Reproducible Conda environment.

## How to Run Locally
```bash
conda env create -f environment.yml
conda activate geo-flood-risk
python -u src/ingest.py
python -u src/model_flood.py
streamlit run app/app.py