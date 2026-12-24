import sys
from pathlib import Path

import numpy as np
import pytest
import shapely
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from crown_fraction import check_total_area, pixel_fractions

GRID = from_origin(0, 30, 10, 10)  # 3 x 3 pixels of 10 m
SHAPE = (3, 3)
BOUNDS = (0, 0, 30, 30)


def fractions(*crowns):
    records = pixel_fractions(np.array(crowns), GRID, SHAPE)
    check_total_area(records, np.array(crowns), BOUNDS)
    return {(r["row"], r["col"]): r["crown_fraction"] for r in records}


def test_crown_inside_one_pixel():
    assert fractions(shapely.box(12, 12, 16, 17)) == pytest.approx({(1, 1): 0.20})


def test_crown_split_between_pixels():
    assert fractions(shapely.box(8, 12, 14, 17)) == pytest.approx({(1, 0): 0.10, (1, 1): 0.20})


def test_overlap_is_counted_once():
    assert fractions(shapely.box(10, 10, 15, 15), shapely.box(13, 10, 18, 15)) == pytest.approx({(1, 1): 0.40})


def test_full_pixel_and_shared_edges():
    assert fractions(shapely.box(10, 10, 20, 20)) == pytest.approx({(1, 1): 1.0})


def test_crown_partly_outside_the_image():
    assert fractions(shapely.box(-5, 20, 5, 30)) == pytest.approx({(0, 0): 0.50})
