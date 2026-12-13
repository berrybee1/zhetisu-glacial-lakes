import argparse
from pathlib import Path

import ee
import geopandas as gpd
import matplotlib.pyplot as plt

#Dataset IDs
GLIMS = "GLIMS/current"  # GLIMS glacier outlines, latest snapshot
GAUL_COUNTRIES = "FAO/GAUL/2015/level0"  # country borders
HYDROBASINS_L7 = "WWF/HydroSHEDS/v1/Basins/hybas_7"  # sub-basins, level 7

# Box around the whole Zhetysu (Dzungarian) Alatau
SEARCH_BOX = [78.5, 44.0, 82.5, 46.0] # W, S, E, N

#3 km around every glacier
BUFFER_M = 3000

UTM_44N = "EPSG:32644"  # metric projection for longitude
LONLAT = "EPSG:4326"    # ordinary longitude/latitude

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
FIGURES = Path("docs/figures")


def download_once(collection, path):
    if path.exists():
        print(f" using existing {path}")
        return gpd.read_file(path)

    # computeFeatures fetches all pages of results and returns a GeoDataFrame(EPSG:4326).
    gdf = ee.data.computeFeatures(
        {"expression": collection, "fileFormat": "GEOPANDAS_GEODATAFRAME"}
    )
    if gdf.crs is None:
        gdf = gdf.set_crs(LONLAT)
    gdf.to_file(path, driver="GeoJSON")
    print(f"  downloaded {len(gdf)} features -> {path}")
    return gdf


def download_raw_data():
    box = ee.Geometry.Rectangle(SEARCH_BOX)

    print("Glacier outlines (GLIMS):")
    glaciers = (
        ee.FeatureCollection(GLIMS)
        .filterBounds(box)
        .filter(ee.Filter.eq("line_type", "glac_bound"))
    )
    glaciers = download_once(glaciers, RAW / "glims_glaciers.geojson")

    print("Kazakhstan border (FAO GAUL 2015):")
    kz = ee.FeatureCollection(GAUL_COUNTRIES).filter(
        ee.Filter.eq("ADM0_NAME", "Kazakhstan")
    )
    kz_in_box = ee.FeatureCollection(
        [ee.Feature(kz.geometry().intersection(box, ee.ErrorMargin(10)))]
    )
    kz = download_once(kz_in_box, RAW / "kazakhstan_border_box.geojson")

    print("Sub-basins (HydroBASINS level 7):")
    basins = ee.FeatureCollection(HYDROBASINS_L7).filterBounds(box)
    basins = download_once(basins, RAW / "hydrobasins_l7.geojson")

    return glaciers, kz, basins


def build_study_area(glaciers, kz):
    glaciers_m = glaciers.to_crs(UTM_44N)
    kz_m = kz.to_crs(UTM_44N)

    # growing every outline by 3000 metres merging overlapping buffers into one polygon.
    zone = glaciers_m.buffer(BUFFER_M).union_all()

    # Keep only what lies inside Kazakhstan.
    zone_kz = zone.intersection(kz_m.union_all())

    study_area = gpd.GeoDataFrame(geometry=[zone_kz], crs=UTM_44N)
    study_area["area_km2"] = study_area.area / 1e6  # m² -> km²
    study_area["buffer_m"] = BUFFER_M
    return study_area


def basins_in_study_area(basins, study_area):
    #cutting sub basins to the study area
    basins_m = basins.to_crs(UTM_44N)[["HYBAS_ID", "geometry"]]
    clipped = gpd.clip(basins_m, study_area)

    clipped = clipped.copy()
    clipped["HYBAS_ID"] = clipped["HYBAS_ID"].astype("int64")
    clipped["area_km2"] = clipped.area / 1e6
    # Drop slivers smaller than 1 km²
    clipped = clipped[clipped["area_km2"] >= 1.0]

    # Number basins west to east
    clipped["x"] = clipped.representative_point().x
    clipped = clipped.sort_values("x").drop(columns="x").reset_index(drop=True)
    clipped.insert(0, "basin_no", range(1, len(clipped) + 1))
    return clipped


def save_outputs(study_area, basins, glaciers):
    PROCESSED.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)

    study_area.to_crs(LONLAT).to_file(PROCESSED / "study_area.geojson", driver="GeoJSON")
    basins.to_crs(LONLAT).to_file(PROCESSED / "basins.geojson", driver="GeoJSON")

    table_path = PROCESSED / "basins.csv"
    if table_path.exists():
        print(f"  kept existing {table_path} (delete it to rebuild)")
    else:
        table = basins[["basin_no", "HYBAS_ID", "area_km2"]].copy()
        table["area_km2"] = table["area_km2"].round(1)
        table["river"] = ""
        table.to_csv(table_path, index=False)

    # Map
    fig, ax = plt.subplots(figsize=(10, 6))
    basins_ll = basins.to_crs(LONLAT)
    basins_ll.plot(ax=ax, facecolor="none", edgecolor="grey", linewidth=0.6)
    study_area.to_crs(LONLAT).plot(ax=ax, color="lightblue", alpha=0.6)
    glaciers.to_crs(LONLAT).plot(ax=ax, color="white", edgecolor="steelblue", linewidth=0.2)
    for _, row in basins_ll.iterrows():
        p = row.geometry.representative_point()
        ax.annotate(str(row["basin_no"]), (p.x, p.y), ha="center", fontsize=8)

    ax.set_xlabel("Longitude (°E)")
    ax.set_ylabel("Latitude (°N)")
    ax.set_title(
        f"Study area: glaciers + {BUFFER_M / 1000:.0f} km buffer, Kazakh side "
        f"({study_area['area_km2'].iloc[0]:.0f} km², n = {len(basins)} sub-basins)"
    )
    fig.text(
        0.01, 0.01,
        "Sources: GLIMS glacier outlines; FAO GAUL 2015 borders; "
        "HydroBASINS level 7 (Lehner & Grill 2013). Numbers = basin_no.",
        fontsize=7,
    )
    fig.savefig(FIGURES / "study_area.png", dpi=200, bbox_inches="tight")
    print(f"Map saved to {FIGURES / 'study_area.png'}")


def main():
    parser = argparse.ArgumentParser(description="Build the study area.")
    parser.add_argument("--project", required=True, help="Google Cloud project ID")
    args = parser.parse_args()

    ee.Initialize(project=args.project)
    RAW.mkdir(parents=True, exist_ok=True)

    glaciers, kz, basins = download_raw_data()
    if len(glaciers) == 0:
        raise SystemExit("No glacier outlines found: check SEARCH_BOX and the GLIMS filter.")

    study_area = build_study_area(glaciers, kz)
    basins = basins_in_study_area(basins, study_area)
    save_outputs(study_area, basins, glaciers)

    # GLIMS can hold several outlines of the same glacier (different years or
    # analysts), so we count unique glacier IDs as well as outlines.
    print()
    print(f"Glacier outlines downloaded: {len(glaciers)} "
          f"({glaciers['glac_id'].nunique()} unique glaciers)")
    print(f"Study area (Kazakh side):    {study_area['area_km2'].iloc[0]:.0f} km²")
    print(f"Sub-basins in study area:    {len(basins)}")
    print(f"Next: open {FIGURES / 'study_area.png'} and write the river name "
          f"for each basin_no into {PROCESSED / 'basins.csv'}.")


if __name__ == "__main__":
    main()
