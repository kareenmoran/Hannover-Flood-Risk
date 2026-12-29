import json
from pathlib import Path
import geopandas as gpd
import osmnx as ox
import pystac_client
import planetary_computer
import rioxarray
from rioxarray.merge import merge_arrays
from shapely.geometry import box

RAW_DIR = Path("data/raw")
PROC_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROC_DIR.mkdir(parents=True, exist_ok=True)

# Region Hannover bounding box (WGS84: min_lon, min_lat, max_lon, max_lat)
BBOX = [9.25, 52.10, 10.25, 52.65]
AOI_GEOJSON = box(*BBOX).__geo_interface__

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"


def fetch_dem():
    print("Searching Microsoft Planetary Computer for Copernicus 30m DEM tiles...")
    catalog = pystac_client.Client.open(
        STAC_URL,
        modifier=planetary_computer.sign_inplace,
    )

    search = catalog.search(
        collections=["cop-dem-glo-30"],
        intersects=AOI_GEOJSON,
    )
    items = list(search.items())
    if not items:
        raise RuntimeError("No Copernicus DEM tiles found for the bounding box.")

    print(f"Found {len(items)} DEM tile(s): {[it.id for it in items]}")

    arrays = []
    for it in items:
        href = it.assets["data"].href
        da = rioxarray.open_rasterio(href, masked=True).squeeze("band", drop=True)
        arrays.append(da)

    if len(arrays) == 1:
        dem = arrays[0]
    else:
        print("Merging multiple DEM tiles...")
        dem = merge_arrays(arrays)

    clipped = dem.rio.clip_box(*BBOX, crs="EPSG:4326")
    out_path = RAW_DIR / "hannover_dem.tif"
    clipped.rio.to_raster(out_path, compress="deflate")

    meta = {
        "source": "Copernicus DEM GLO-30 (cop-dem-glo-30)",
        "tiles": [it.id for it in items],
        "bbox": BBOX,
        "resolution_deg": [float(abs(clipped.rio.resolution()[0])), float(abs(clipped.rio.resolution()[1]))],
        "shape": list(clipped.shape),
    }
    with open(PROC_DIR / "dem_meta.json", "w") as f:
        json.dump(meta, f, indent=2)

    print(f"Saved clipped DEM -> {out_path} (shape: {clipped.shape[1]}x{clipped.shape[0]} px)")


def fetch_waterways():
    print("\nFetching OpenStreetMap waterways for Region Hannover...")
    tags = {"waterway": ["river", "canal", "stream"]}
    gdf = ox.features_from_bbox(bbox=tuple(BBOX), tags=tags)

    # Keep only line geometries (rivers, canals, streams)
    gdf = gdf[gdf.geometry.type.isin(["LineString", "MultiLineString"])].copy()
    keep_cols = [c for c in ["name", "waterway", "geometry"] if c in gdf.columns]
    gdf = gdf[keep_cols].to_crs("EPSG:4326")

    out_path = RAW_DIR / "hannover_waterways.parquet"
    gdf.to_parquet(out_path)
    print(f"Saved {len(gdf):,} waterway segments -> {out_path}")
    print(gdf["waterway"].value_counts().to_string())


def main():
    fetch_dem()
    fetch_waterways()
    print("\nDone! DEM and waterways are ready in data/raw/.")


if __name__ == "__main__":
    main()