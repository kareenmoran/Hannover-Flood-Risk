from pathlib import Path
import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import calculate_default_transform, reproject, Resampling
from shapely.geometry import Polygon

RAW_DIR = Path("data/raw")
PROC_DIR = Path("data/processed")
PROC_DIR.mkdir(parents=True, exist_ok=True)

DEM_PATH = RAW_DIR / "hannover_dem.tif"
WATER_PATH = RAW_DIR / "hannover_waterways.parquet"
OUT_PATH = PROC_DIR / "hannover_flood_h3.parquet"

UTM_CRS = "EPSG:32632"
H3_RES = 8


def minmax(series: pd.Series) -> pd.Series:
    lo = series.quantile(0.02)
    hi = series.quantile(0.98)
    return ((series - lo) / (hi - lo)).clip(0.0, 1.0)


def main():
    print("Loading DEM and computing terrain slope in UTM (EPSG:32632)...")
    with rasterio.open(DEM_PATH) as src:
        dem = src.read(1).astype("float32")
        dem[dem == src.nodata] = np.nan
        transform = src.transform
        crs = src.crs

        # Reproject to UTM to get accurate meter cell sizes for slope
        dst_transform, dst_width, dst_height = calculate_default_transform(
            crs, UTM_CRS, src.width, src.height, *src.bounds
        )
        dem_utm = np.full((dst_height, dst_width), np.nan, dtype="float32")
        reproject(
            source=dem,
            destination=dem_utm,
            src_transform=transform,
            src_crs=crs,
            dst_transform=dst_transform,
            dst_crs=UTM_CRS,
            resampling=Resampling.bilinear,
        )

    dx = abs(dst_transform.a)
    dy = abs(dst_transform.e)
    gy, gx = np.gradient(dem_utm, dy, dx)
    slope_deg = np.degrees(np.arctan(np.sqrt(gx**2 + gy**2)))

    # Save processed terrain rasters
    profile = {
        "driver": "GTiff",
        "height": dst_height,
        "width": dst_width,
        "count": 1,
        "dtype": "float32",
        "crs": UTM_CRS,
        "transform": dst_transform,
        "compress": "deflate",
        "nodata": np.nan,
    }
    with rasterio.open(PROC_DIR / "hannover_dem_utm.tif", "w", **profile) as dst:
        dst.write(dem_utm, 1)
    with rasterio.open(PROC_DIR / "hannover_slope_deg.tif", "w", **profile) as dst:
        dst.write(slope_deg.astype("float32"), 1)

    valid_elev = dem_utm[np.isfinite(dem_utm)]
    valid_slope = slope_deg[np.isfinite(slope_deg)]
    print(f"  Elevation range: {valid_elev.min():.1f}m – {valid_elev.max():.1f}m (median: {np.median(valid_elev):.1f}m)")
    print(f"  Slope range:     {valid_slope.min():.2f}° – {valid_slope.max():.1f}° (median: {np.median(valid_slope):.2f}°)")

    # Subsample grid slightly (every 2nd pixel) for fast, dense H3 aggregation
    print(f"\nAggregating terrain to H3 Resolution {H3_RES}...")
    rows, cols = np.indices(dem_utm.shape)
    mask = np.isfinite(dem_utm) & np.isfinite(slope_deg)
    mask[::2, ::2] = mask[::2, ::2]
    r_sub = rows[::2, ::2][mask[::2, ::2]]
    c_sub = cols[::2, ::2][mask[::2, ::2]]
    e_sub = dem_utm[::2, ::2][mask[::2, ::2]]
    s_sub = slope_deg[::2, ::2][mask[::2, ::2]]

    xs, ys = rasterio.transform.xy(dst_transform, r_sub, c_sub)
    pts = gpd.GeoDataFrame(
        {"elev_m": e_sub, "slope_deg": s_sub},
        geometry=gpd.points_from_xy(xs, ys),
        crs=UTM_CRS,
    ).to_crs("EPSG:4326")

    pts["h3_id"] = [
        h3.latlng_to_cell(lat, lon, H3_RES)
        for lat, lon in zip(pts.geometry.y, pts.geometry.x)
    ]

    agg = pts.groupby("h3_id").agg(
        elev_mean=("elev_m", "mean"),
        elev_min=("elev_m", "min"),
        slope_mean=("slope_deg", "mean"),
        pixel_count=("elev_m", "count"),
    ).reset_index()

    # Build H3 hexagon polygons
    def cell_to_poly(cid):
        boundary = h3.cell_to_boundary(cid)
        return Polygon([(lon, lat) for lat, lon in boundary])

    gdf = gpd.GeoDataFrame(
        agg,
        geometry=[cell_to_poly(cid) for cid in agg["h3_id"]],
        crs="EPSG:4326",
    )

    # Distance from each H3 centroid to nearest river/canal/stream (meters)
    print("Computing distance to nearest river/canal/stream...")
    water = gpd.read_parquet(WATER_PATH).to_crs(UTM_CRS)
    water_union = water.geometry.union_all()
    centroids_utm = gdf.to_crs(UTM_CRS).geometry.centroid
    gdf["dist_water_m"] = centroids_utm.distance(water_union).values

    # Composite Flood Susceptibility Index (0–100)
    low_elev = 1.0 - minmax(gdf["elev_mean"])
    near_water = 1.0 - minmax(gdf["dist_water_m"])
    flat_terrain = 1.0 - minmax(gdf["slope_mean"])

    gdf["flood_score"] = (
        0.40 * low_elev
        + 0.35 * near_water
        + 0.25 * flat_terrain
    ) * 100.0

    labels = ["Low", "Moderate", "High", "Extreme"]
    gdf["risk_tier"] = pd.qcut(gdf["flood_score"], q=4, labels=labels)
    
    print("\n--- FLOOD SUSCEPTIBILITY SUMMARY ---")
    print(f"Total H3 Res 8 hexagons: {len(gdf):,}")
    print(f"Flood Score range: {gdf['flood_score'].min():.1f} – {gdf['flood_score'].max():.1f} (median: {gdf['flood_score'].median():.1f})")
    print(f"Median dist to water: {gdf['dist_water_m'].median():.0f} m")
    print("\nDistribution by Risk Tier:")
    tier_counts = gdf["risk_tier"].value_counts().reindex(labels)
    for tier, count in tier_counts.items():
        pct = count / len(gdf) * 100
        print(f"  {tier:8s}: {count:5,d} hexes ({pct:5.1f}%)")

    gdf.to_parquet(OUT_PATH)
    print(f"\nSaved: {OUT_PATH}")


if __name__ == "__main__":
    main()