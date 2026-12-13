import argparse

import ee

# Earth Engine dataset IDs
S2_SR = "COPERNICUS/S2_SR_HARMONIZED"  # Sentinel-2 surface reflectance, harmonized
CLOUD_SCORE_PLUS = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"  # per-pixel cloud score

# A rough test box over glaciers of the Zhetysu Alatau (lon/lat, WGS84).
# This is ONLY for the connection check; the real study area will come from
# glacier outlines (RGI/GLIMS) + buffer in src/study_area.py.
TEST_BOX = [79.5, 44.9, 80.5, 45.3]  # [west, south, east, north]


def main():
    parser = argparse.ArgumentParser(description="Check Earth Engine access.")
    parser.add_argument("--project", required=True, help="Google Cloud project ID")
    args = parser.parse_args()

    #connect
    ee.Initialize(project=args.project)
    print(f"Earth Engine initialised with project '{args.project}'.")

    region = ee.Geometry.Rectangle(TEST_BOX)

    # Sentinel-2 images over the box in our summer window.
    s2 = (
        ee.ImageCollection(S2_SR)
        .filterBounds(region)
        .filterDate("2024-07-20", "2024-09-16")
    )
    n_s2 = s2.size().getInfo()  # getInfo() asks the server for the actual value
    print(f"Sentinel-2 SR images, 20 Jul - 15 Sep 2024: {n_s2}")

    # Step 3: Cloud Score+ images for the same box and dates.
    csp = (
        ee.ImageCollection(CLOUD_SCORE_PLUS)
        .filterBounds(region)
        .filterDate("2024-07-20", "2024-09-16")
    )
    n_csp = csp.size().getInfo()
    print(f"Cloud Score+ images, same window:            {n_csp}")

    if n_s2 == 0:
        print("PROBLEM: no Sentinel-2 images found - check the box and dates.")
    elif n_csp < n_s2:
        print("Note: fewer Cloud Score+ than Sentinel-2 images; some scenes "
              "will have no cloud mask. Check before building composites.")
    else:
        print("OK: Earth Engine works and both datasets are reachable.")


if __name__ == "__main__":
    main()
