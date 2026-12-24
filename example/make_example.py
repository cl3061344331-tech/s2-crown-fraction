"""Create a small synthetic example (no real data): a 10 m grid and four crowns."""
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent
CRS = "EPSG:32648"
X0, Y0 = 500000, 3000000  # arbitrary origin

with rasterio.open(HERE / "reference.tif", "w", driver="GTiff", height=5, width=5, count=1,
                   dtype="uint16", crs=CRS, transform=from_origin(X0, Y0, 10, 10)) as dst:
    dst.write(np.zeros((5, 5), dtype="uint16"), 1)

crowns = [  # x offset, y offset, radius (m), class
    (15, 15, 3.0, "infested"),  # inside one pixel
    (30, 25, 2.5, "infested"),  # split between two pixels
    (14, 17, 2.0, "infested"),  # overlaps the first crown
    (42, 42, 3.0, "healthy"),
]
gpd.GeoDataFrame(
    {"class": [c[3] for c in crowns]},
    geometry=[Point(X0 + x, Y0 - y).buffer(r) for x, y, r, _ in crowns], crs=CRS,
).to_file(HERE / "crowns.gpkg", layer="crowns", driver="GPKG")
print("Created reference.tif and crowns.gpkg in", HERE.name)
