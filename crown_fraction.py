"""Proportion of delineated tree-crown area within each Sentinel-2 pixel.

For every pixel of a reference image, the script intersects the pixel square with
the delineated crown polygons and divides the covered area by the full pixel area
(100 m2 for a 10 m Sentinel-2 pixel):

    crown fraction = area(union of crowns within the pixel) / pixel area

Areas are computed from the vector geometry, without rasterising the crowns.
Overlapping crowns are merged first, so shared area is counted once.

Example:
    python crown_fraction.py --crowns crowns.gpkg --reference s2_10m.tif --out results --min-fraction 0.15
"""
import argparse
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import shapely

NODATA = -9999.0


def read_crowns(path, crs, layer=None, class_field=None, class_value=None):
    """Read crown polygons, keep one class if requested, and reproject them to crs."""
    crowns = gpd.read_file(path, **({"layer": layer} if layer else {}))
    if crowns.crs is None:
        raise ValueError("The crown file has no coordinate reference system.")
    if class_field:
        if class_field not in crowns:
            raise ValueError(f"Field '{class_field}' is not in the crown file.")
        crowns = crowns[crowns[class_field].astype(str) == str(class_value)]
    crowns = crowns[crowns.geometry.notna() & ~crowns.geometry.is_empty]
    if crowns.empty:
        raise ValueError("No crown polygons to process.")
    if not crowns.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("The crown file must contain polygons only.")
    geometry = crowns.to_crs(crs).geometry.to_numpy()
    invalid = ~shapely.is_valid(geometry)
    if invalid.any():
        print(f"Repaired {int(invalid.sum())} invalid crown polygon(s).")
        geometry[invalid] = shapely.make_valid(geometry[invalid])
    return geometry


def check_grid(reference):
    """The pixel area is only meaningful on a north-up grid in metres."""
    t = reference.transform
    if reference.crs is None or not reference.crs.is_projected or reference.crs.linear_units_factor[1] != 1:
        raise ValueError("The reference image must use a projected CRS in metres (e.g. UTM).")
    if t.b or t.d or t.a <= 0 or t.e >= 0:
        raise ValueError("The reference image must be north-up.")


def pixel_fractions(crowns, transform, shape):
    """Return one record per pixel that contains crown area.

    crowns: array of shapely polygons in the CRS of the grid
    transform, shape: affine transform and (rows, columns) of the reference grid
    """
    t, (height, width) = transform, shape
    pixel_area = abs(t.a * t.e)
    parts = {}
    for crown in crowns:
        xmin, ymin, xmax, ymax = crown.bounds
        rows = np.arange(max(0, math.floor((ymax - t.f) / t.e)), min(height, math.ceil((ymin - t.f) / t.e)))
        cols = np.arange(max(0, math.floor((xmin - t.c) / t.a)), min(width, math.ceil((xmax - t.c) / t.a)))
        if not len(rows) or not len(cols):
            continue
        rows, cols = (v.ravel() for v in np.meshgrid(rows, cols, indexing="ij"))
        cells = shapely.box(t.c + cols * t.a, t.f + (rows + 1) * t.e, t.c + (cols + 1) * t.a, t.f + rows * t.e)
        pieces = shapely.intersection(cells, crown)
        for row, col, piece in zip(rows, cols, pieces):
            if piece.area > 0:
                parts.setdefault((int(row), int(col)), []).append(piece)

    records = []
    for (row, col), pieces in sorted(parts.items()):
        area = shapely.union_all(pieces).area
        records.append({
            "pixel_id": f"R{row + 1:05d}_C{col + 1:05d}",  # one-based row and column
            "row": row,
            "col": col,
            "x": t.c + (col + 0.5) * t.a,
            "y": t.f + (row + 0.5) * t.e,
            "n_crowns": len(pieces),
            "crown_area_m2": area,
            "crown_fraction": min(area / pixel_area, 1.0),
        })
    return records


def check_total_area(records, crowns, bounds):
    """The pixel areas must add up to the merged crown area inside the image."""
    expected = shapely.union_all(crowns).intersection(shapely.box(*bounds)).area
    total = sum(r["crown_area_m2"] for r in records)
    if abs(total - expected) > max(1e-6, expected * 1e-8):
        raise RuntimeError(f"Area check failed: pixels {total:.6f} m2, crowns {expected:.6f} m2.")


def write_outputs(pixels, reference, out):
    out.mkdir(parents=True, exist_ok=True)
    pixels.drop(columns="geometry").to_csv(out / "crown_fraction.csv", index=False, float_format="%.6f")
    pixels.to_file(out / "crown_fraction.gpkg", layer="pixels", driver="GPKG")
    grid = np.full((reference.height, reference.width), NODATA, dtype="float32")
    grid[pixels["row"], pixels["col"]] = pixels["crown_fraction"]
    with rasterio.open(out / "crown_fraction.tif", "w", driver="GTiff", height=reference.height,
                       width=reference.width, count=1, dtype="float32", nodata=NODATA, crs=reference.crs,
                       transform=reference.transform, compress="deflate") as dst:
        dst.write(grid, 1)
        dst.set_band_description(1, "crown area / pixel area")


def main():
    parser = argparse.ArgumentParser(description="Proportion of delineated crown area within each pixel.")
    parser.add_argument("--crowns", required=True, help="crown polygons (GeoPackage, GeoJSON or Shapefile)")
    parser.add_argument("--reference", required=True, help="GeoTIFF that defines the pixel grid, e.g. a 10 m Sentinel-2 image")
    parser.add_argument("--out", required=True, type=Path, help="output folder")
    parser.add_argument("--layer", help="layer name, if the crown file has several layers")
    parser.add_argument("--class-field", help="attribute that holds the crown class")
    parser.add_argument("--class-value", help="class to keep, e.g. infested")
    parser.add_argument("--min-fraction", type=float, default=0.0,
                        help="mark pixels with at least this crown fraction as selected (default: 0)")
    args = parser.parse_args()
    if (args.class_field is None) != (args.class_value is None):
        parser.error("--class-field and --class-value must be used together.")

    with rasterio.open(args.reference) as reference:
        check_grid(reference)
        crowns = read_crowns(args.crowns, reference.crs, args.layer, args.class_field, args.class_value)
        records = pixel_fractions(crowns, reference.transform, reference.shape)
        if not records:
            raise ValueError("The crowns do not overlap the reference image.")
        check_total_area(records, crowns, reference.bounds)
        half_x, half_y = reference.transform.a / 2, -reference.transform.e / 2
        pixels = gpd.GeoDataFrame(
            records, crs=reference.crs,
            geometry=[shapely.box(r["x"] - half_x, r["y"] - half_y, r["x"] + half_x, r["y"] + half_y) for r in records])
        pixels["selected"] = (pixels["crown_fraction"] >= args.min_fraction).astype(int)
        write_outputs(pixels, reference, args.out)

    print(f"{len(crowns)} crowns, {len(pixels)} pixels with crown area, "
          f"{int(pixels['selected'].sum())} with crown fraction >= {args.min_fraction:g}")
    print(f"Results: {args.out}")


if __name__ == "__main__":
    main()
