from pathlib import Path

import folium
import geopandas as gpd

PROCESSED = Path("data/processed")


def main():
    basins = gpd.read_file(PROCESSED / "basins.geojson")
    basins["area_km2"] = basins["area_km2"].round(1)

    # Centre the map on the middle of the study area.
    west, south, east, north = basins.total_bounds
    m = folium.Map(location=[(south + north) / 2, (west + east) / 2], zoom_start=9)

    # Two background maps to switch between: streets/rivers, and topography.
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(m)
    folium.TileLayer("OpenTopoMap", name="OpenTopoMap (relief)").add_to(m)

    folium.GeoJson(
        basins,
        name="Sub-basins",
        style_function=lambda f: {"color": "red", "weight": 2, "fillOpacity": 0.1},
        tooltip=folium.GeoJsonTooltip(
            fields=["basin_no", "HYBAS_ID", "area_km2"],
            aliases=["basin_no", "HydroBASINS ID", "area in study area (km²)"],
        ),
    ).add_to(m)

    # A visible number in the middle of each basin piece.
    for _, row in basins.iterrows():
        p = row.geometry.representative_point()
        folium.Marker(
            [p.y, p.x],
            icon=folium.DivIcon(html=f"<b style='font-size:14px'>{row['basin_no']}</b>"),
        ).add_to(m)

    folium.LayerControl().add_to(m)
    out = PROCESSED / "basins_map.html"
    m.save(out)
    print(f"Open {out} in a browser.")


if __name__ == "__main__":
    main()
