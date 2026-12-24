# Crown area proportion within Sentinel-2 pixels

This script calculates the proportion of delineated tree-crown area within each Sentinel-2 pixel. It takes crown polygons delineated on high-resolution UAV imagery and a co-registered Sentinel-2 image, and returns one value per pixel:

```
crown fraction = area(union of crowns within the pixel) / pixel area
```

- The pixel area is the full pixel (100 m² for 10 m bands).
- Areas are computed from the polygon geometry, without rasterising the crowns.
- Overlapping crowns are merged, so shared area is counted once.
- The pixel areas are checked against the total merged crown area on every run.

## Installation

Python 3.10 or later:

```
pip install -r requirements.txt
```

## Usage

```
python crown_fraction.py --crowns crowns.gpkg --reference s2_10m.tif --out results --min-fraction 0.15
```

| Argument | Description |
|---|---|
| `--crowns` | Crown polygons (GeoPackage, GeoJSON or Shapefile) |
| `--reference` | GeoTIFF that defines the pixel grid; north-up, projected CRS in metres |
| `--out` | Output folder |
| `--min-fraction` | Pixels with at least this fraction are marked as selected (default 0) |
| `--layer` | Layer name, if the crown file has several layers |
| `--class-field`, `--class-value` | Keep only the crowns of one class |

The crowns and the reference image must be co-registered beforehand. The script does not shift either of them.

## Output

| File | Content |
|---|---|
| `crown_fraction.csv` | One row per pixel that contains crown area |
| `crown_fraction.gpkg` | The same table with pixel squares |
| `crown_fraction.tif` | Crown fraction on the grid of the reference image |

Main columns: `pixel_id` (one-based row and column), `x` and `y` (pixel centre), `n_crowns`, `crown_area_m2`, `crown_fraction` (0–1) and `selected` (1 if `crown_fraction` ≥ `--min-fraction`).

Pixels without a delineated crown are written as NoData (-9999). They should not be read as healthy pixels.

## Example

The example uses synthetic data:

```
python example/make_example.py
python crown_fraction.py --crowns example/crowns.gpkg --reference example/reference.tif --out example/results --class-field class --class-value infested --min-fraction 0.15
```

## Tests

```
pip install pytest
pytest
```

## Data

This repository contains code only. The UAV imagery, crown delineations and sample locations are not included.
