"""Recompute the Davis Strait, Fred Spiess and REDSOX geometry checks."""

import csv
import json
from math import cos, pi, radians, sin, sqrt

import numpy as np
from scipy.ndimage import label
from shapely import intersects_xy
from shapely.geometry import Polygon

from seafloor_terrain import DISTANCE, GEOD, OUTPUT, read_terrain


def davis_widths():
    source = OUTPUT.parent.parent / "research/source-data/seafloor-gazetteer-v1/davis-strait-gebco2026-section.csv"
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    latitude = float(rows[0]["latitude_deg"])
    columns = [int(row["column_west_to_east"]) for row in rows]
    assert len(rows) == 3601 and columns == list(range(columns[0], columns[0] + len(rows)))
    assert all(float(row["latitude_deg"]) == latitude and int(row["row_south_to_north"]) == 37320
               for row in rows)
    points = [(float(row["longitude_deg"]), -int(row["elevation_m"])) for row in rows]
    wgs84_f = 1 / 298.257223563
    east_km_per_degree = (pi / 180 * 6378.137 * cos(radians(latitude))
                          / sqrt(1 - wgs84_f * (2 - wgs84_f) * sin(radians(latitude))**2))
    expected = {300: (263.959, 265.827), 400: (236.665, 237.530),
                500: (142.336, 142.336), 600: (101.159, 101.416)}
    for level, result in expected.items():
        crossings = []
        assert points[0][1] <= level and points[-1][1] <= level
        for (west, first), (east, second) in zip(points, points[1:]):
            if (first > level) != (second > level):
                crossings.append(west + (east - west) * (level - first) / (second - first))
        assert len(crossings) % 2 == 0
        widths = [(east - west) * east_km_per_degree for west, east in zip(crossings[::2], crossings[1::2])]
        actual = (round(max(widths), 3), round(sum(widths), 3))
        assert actual == result, (level, actual, result)
        print(f"Davis Strait at {level} m: main opening {actual[0]:.3f} km, all intervals {actual[1]:.3f} km")


def fred_spiess_extent():
    # SCUFN 22 section 8.2.c.ii lists the four vertices in perimeter order.
    extent = Polygon([(-127 - 9/60, 32 + 23/60), (-127 - 8/60, 32 + 12/60),
                      (-127 - 24/60, 32 + 11/60), (-127 - 22/60, 32 + 21/60)])
    manifest = json.loads((OUTPUT / "manifest.json").read_bytes())
    _, _, _, surface, tid, _ = next(row for row in read_terrain(manifest) if row[0] == 5560)
    east, north = np.meshgrid(DISTANCE * 1000, DISTANCE[::-1] * 1000)
    lon, lat, _ = GEOD.fwd(np.full(east.shape, -127.25), np.full(north.shape, 32.26666667),
                           np.degrees(np.arctan2(east, north)), np.hypot(east, north))
    inside = intersects_xy(extent, lon, lat)
    assert not (inside[[0, -1], :].any() or inside[:, [0, -1]].any())
    wet = (surface < 0) & (surface >= -12000) & (tid > 0) & (tid != 127)
    assert np.all(wet[inside])
    top = np.unravel_index(np.argmax(np.where(inside, surface, -32768)), surface.shape)
    components, _ = label(wet & (surface > int(surface[top]) - 500))
    patch = components == components[top]
    assert inside.sum() == 1759 and surface[top] == -1121
    assert surface[inside].min() == -4399 and patch.sum() == 45 and np.all(inside[patch])
    print("Fred Spiess: 1,759 section-window positions inside extent, all 45 footprint centres inside")


def redsox_bounds():
    source = OUTPUT.parent.parent / "research/source-data"
    with (source / "redsox1-section3-stations.csv").open(encoding="utf-8", newline="") as handle:
        stations = {r["station"]: float(r["cumulative_km"]) for r in csv.DictReader(handle)}
    with (source / "redsox1-section3-gebco2026.csv").open(encoding="utf-8", newline="") as handle:
        section = [(float(r["distance_km"]), -int(r["elevation_m"]), int(r["tid"])) for r in csv.DictReader(handle)]
    # TEOS-10 depths for 300 dbar at 12.2° N and 350 dbar at 12.36° N.
    cases = [
        (300, 298.0654, "075", "074", "071", "070", 38.258, 37.129, (9.69, 13.60, 15.30)),
        (350, 347.6989, "060", "061", "062", "063", 38.282, 37.473, (39.30, 2.73, 3.68)),
    ]
    for pressure, depth, shallow, first, inner, outer, salty, fresh, expected in cases:
        saline_edge = stations[inner] + (stations[outer] - stations[inner]) * (38 - salty) / (fresh - salty)
        intersections = []
        for (x, a, tid_a), (y, b, tid_b) in zip(section, section[1:]):
            if stations[shallow] - .001 <= x < saline_edge and (a > depth) != (b > depth):
                assert tid_a == tid_b == 11 and a < depth < b
                intersections.append(x + (y - x) * (depth - a) / (b - a))
        assert len(intersections) == 1
        bed_edge = intersections[0]
        assert bed_edge < stations[first] < saline_edge
        result = tuple(round(value, 2) for value in
                       (bed_edge, saline_edge - stations[first], saline_edge - bed_edge))
        assert result == expected, (pressure, result)
        print(f"REDSOX at {pressure} dbar: grid bed crossing {result[0]} km, span bounds {result[1]}–{result[2]} km")

    def salinity_edge(first, second, first_salinity, second_salinity, threshold):
        return stations[first] + (stations[second] - stations[first]) * (
            (threshold - first_salinity) / (second_salinity - first_salinity))

    west = salinity_edge("072", "071", 38.138, 38.258, 38.2)
    east = salinity_edge("071", "070", 38.258, 37.129, 38.2)
    assert (round(west, 2), round(east, 2), round(east - west, 2)) == (21.18, 23.91, 2.73)
    print("REDSOX Southern Channel at 300 dbar: a 2.73 km component has two crossings at salinity 38.2")


if __name__ == "__main__":
    davis_widths()
    fred_spiess_extent()
    redsox_bounds()
