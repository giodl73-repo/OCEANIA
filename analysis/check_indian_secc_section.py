"""Calculate scoped Indian Ocean countercurrent width candidates from NOAA daily grids."""

import calendar
import csv
import gzip
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np
from pyproj import Geod
from scipy.ndimage import label

SOURCE = Path(__file__).resolve().parents[1] / "research/source-data/indian-secc-noaa-80e-2013.csv"
COMPARISON = SOURCE.with_name("indian-secc-noaa-75-85e-2013.csv.gz")
JULY_GRID = SOURCE.with_name("indian-secc-noaa-july2013-native-grid.csv.gz")
JULY_YEARS = SOURCE.with_name("indian-secc-noaa-july-2012-2019-corridor.csv.gz")
MONTHLY_CORRIDOR = SOURCE.with_name("indian-secc-noaa-monthly-corridor-2012-2019.csv.gz")
RAMA = SOURCE.with_name("indian-secc-rama-july2013-daily-current.csv")
RAMA_MONTHLY = SOURCE.with_name("indian-secc-rama-monthly-comparison.csv")
LONGITUDE = 80.125
THRESHOLDS = (0, 0.05, 0.10)
GEOD = Geod(ellps="WGS84")


def section_edges(latitude, velocity, peak, threshold):
    if velocity[peak] <= threshold:
        return "below threshold", None
    south = north = peak
    while south > 0 and velocity[south - 1] > threshold:
        south -= 1
    while north < len(latitude) - 1 and velocity[north + 1] > threshold:
        north += 1
    if south == 0 or north == len(latitude) - 1:
        return "edge outside section", None

    def crossing(a, b):
        fraction = (threshold - velocity[a]) / (velocity[b] - velocity[a])
        return latitude[a] + fraction * (latitude[b] - latitude[a])

    return "resolved", (crossing(south - 1, south), crossing(north, north + 1))


def width(latitude, velocity, peak, threshold, longitude=LONGITUDE):
    status, edges = section_edges(latitude, velocity, peak, threshold)
    if edges is None:
        return status, None
    south, north = edges
    return status, round(GEOD.inv(longitude, south, longitude, north)[2] / 1_000)


def read_sections(source):
    sections = defaultdict(lambda: defaultdict(dict))
    opener = gzip.open if source.suffix == ".gz" else open
    with opener(source, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert next(reader) == dict(zip(reader.fieldnames, ("UTC", "degrees_north", "degrees_east", "m s-1")))
        for row in reader:
            t, lat = row["time"], float(row["latitude"])
            daily = sections[float(row["longitude"])]
            assert lat not in daily[t]
            daily[t][lat] = float(row["currents_U"])
    return sections


def monthly_profiles(daily, longitude, peak_band=(-7, -3)):
    latitude = [-14.875 + i * .25 for i in range(57)]
    assert len(daily) == 365 and all(sorted(profile) == latitude for profile in daily.values())
    for month in range(1, 13):
        prefix = f"2013-{month:02d}"
        profiles = [profile for t, profile in daily.items() if t.startswith(prefix)]
        assert len(profiles) == calendar.monthrange(2013, month)[1]
        u = [mean(profile[lat] for profile in profiles) for lat in latitude]
        peak = max((i for i, lat in enumerate(latitude) if peak_band[0] <= lat <= peak_band[1]), key=u.__getitem__)
        yield prefix, latitude[peak], u[peak], [width(latitude, u, peak, t, longitude) for t in THRESHOLDS]


def check_july_connectivity(comparison):
    sections = read_sections(JULY_GRID)
    longitudes = [75.125 + index * .25 for index in range(41)]
    latitudes = [-14.875 + index * .25 for index in range(57)]
    assert sorted(sections) == longitudes
    for lon, profiles in sections.items():
        assert len(profiles) == 31
        assert all(time.startswith("2013-07-") and sorted(profile) == latitudes
                   for time, profile in profiles.items())
        if lon in comparison:
            assert profiles == {time: comparison[lon][time] for time in profiles}

    days = sorted(sections[longitudes[0]])
    assert all(sorted(profiles) == days for profiles in sections.values())
    daily = np.array([[[sections[lon][day][lat] for lon in longitudes]
                       for lat in latitudes] for day in days])
    velocity = daily.mean(axis=0)
    southern_band = [i for i, lat in enumerate(latitudes) if -7 <= lat <= -3]
    anchor_column = longitudes.index(80.125)
    anchor_row = max(southern_band, key=lambda row: velocity[row, anchor_column])
    east_column = longitudes.index(82.625)
    east_row = max(southern_band, key=lambda row: velocity[row, east_column])
    far_east = longitudes.index(85.125)
    north_east = latitudes.index(-3.125)
    assert (latitudes[anchor_row], latitudes[east_row]) == (-6.625, -6.875)
    for threshold in (.10, .15, .20, .25):
        regions, _ = label(velocity > threshold)
        seed = regions[anchor_row, anchor_column]
        assert seed != 0 and regions[east_row, east_column] == seed
        if threshold == .10:
            joined = regions == seed
            assert joined.sum() == 775 and joined.any(axis=0).all()
            assert not joined[[0, -1], :].any()
            assert regions[north_east, far_east] not in (0, seed)
    print("July native grid: both southern peaks connect at 0.10–0.25 m/s; the far-eastern northern peak is separate at 0.10 m/s")

    expected = {0.10: (31, 28, 31), 0.15: (31, 25, 31), 0.20: (31, 25, 31), 0.25: (31, 18, 22)}
    for threshold, reference in expected.items():
        eligible = connected = fixed = 0
        for profile in daily:
            regions, _ = label(profile > threshold)
            west = max(southern_band, key=lambda row: profile[row, anchor_column])
            east = max(southern_band, key=lambda row: profile[row, east_column])
            a, b = regions[west, anchor_column], regions[east, east_column]
            eligible += bool(a and b)
            connected += bool(a and a == b)
            p, q = regions[anchor_row, anchor_column], regions[east_row, east_column]
            fixed += bool(p and p == q)
        result = (eligible, connected, fixed)
        assert result == reference, (threshold, result)
        print(f"July daily connectivity at {threshold:.2f} m/s: {connected}/{eligible} moving peaks, {fixed}/31 fixed cells")

    pairs = defaultdict(list)
    site_profile = [mean(sections[lon][day][lat] for lon in (80.375, 80.625) for day in days)
                    for lat in latitudes]
    site_peak = max(southern_band, key=site_profile.__getitem__)
    status, (south, north) = section_edges(latitudes, site_profile, site_peak, .10)
    assert status == "resolved" and south < -8 < north < -4
    site_width = GEOD.inv(80.5, south, 80.5, north)[2] / 1_000
    assert (round(south, 3), round(north, 3), round(site_width, 1)) == (-8.425, -4.270, 459.5)
    print(f"Interpolated July section at 80.5 E: {abs(south):.3f}–{abs(north):.3f} S, {site_width:.1f} km")
    with RAMA.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            lat = int(row["latitude_deg"])
            assert row["depth_m"] == "10" and row["longitude_deg"] == "80.5"
            assert row["speed_qc"] == row["direction_qc"] == "1"
            date = row["mooring_time_utc"][:10] + "T00:00:00Z"
            grid = mean(sections[lon][date][y] for lon in (80.375, 80.625)
                        for y in (lat - .125, lat + .125))
            assert abs(grid - float(row["grid_eastward_m_s"])) < 1e-7
            pairs[lat].append((float(row["mooring_eastward_cm_s"]) / 100, grid))
    for lat, expected in [(-4, (1, .053, .027)), (-8, (18, .176, .239))]:
        observed, gridded = zip(*pairs[lat])
        assert all(u > 0 for u in (*observed, *gridded))
        actual = (len(observed), round(mean(observed), 3), round(mean(gridded) + 1e-12, 3))
        assert actual == expected, (lat, actual)
        print(f"RAMA {abs(lat)} S: {actual[0]} matched days, mooring/grid eastward means {actual[1]:.3f}/{actual[2]:.3f} m/s")


def corridor_month(source, year, month):
    lons = [80.125 + i * .25 for i in range(11)]
    lats = [-14.875 + i * .25 for i in range(57)]
    band = [i for i, lat in enumerate(lats) if -7 <= lat <= -3]

    def peaks(profile):
        return [max(band, key=lambda row: profile[row, column]) for column in (0, -1)]

    def connected(profile):
        west, east = peaks(profile)
        regions, _ = label(profile > .10)
        a, b = regions[west, 0], regions[east, -1]
        return bool(a and a == b)

    count = calendar.monthrange(year, month)[1]
    days = [f"{year}-{month:02d}-{day:02d}T00:00:00Z" for day in range(1, count + 1)]
    assert all(sorted(source[lon][day]) == lats for lon in lons for day in days)
    daily = np.array([[[source[lon][day][lat] for lon in lons] for lat in lats] for day in days])
    assert np.isfinite(daily).all()
    monthly = daily.mean(axis=0)
    west, east = peaks(monthly)
    left = width(lats, monthly[:, 0], west, .10, lons[0])
    right = width(lats, monthly[:, -1], east, .10, lons[-1])
    return left, right, connected(monthly), sum(connected(profile) for profile in daily)


def check_july_recurrence():
    corridor = read_sections(JULY_YEARS)
    reference = read_sections(JULY_GRID)
    assert sorted(corridor) == [80.125 + i * .25 for i in range(11)]
    expected = [
        (251, None, False, 17), (455, 453, True, 28), (None, None, True, 30),
        (291, 312, True, 13), (375, 456, True, 30), (611, 506, True, 28),
        (None, 330, False, 7), (None, 246, False, 5),
    ]
    for year, known in zip(range(2012, 2020), expected, strict=True):
        source = reference if year == 2013 else corridor
        left, right, joined, days = corridor_month(source, year, 7)
        assert (left[1], right[1], joined, days) == known, (year, left, right, joined, days)
        print(f"July {year}: {left}, {right}; monthly connection {joined}; {days}/31 daily connections")


def check_2013_seasons():
    path = SOURCE.with_name("indian-secc-noaa-2013-corridor-excluding-july.csv.gz")
    corridor = read_sections(path)
    july = read_sections(JULY_GRID)
    assert sorted(corridor) == [80.125 + i * .25 for i in range(11)]
    assert all(len(days) == 334 for days in corridor.values())
    expected = [
        (None, None, True, 31), (402, 541, True, 28), (626, 557, True, 31),
        (666, 589, True, 30), (None, None, True, 31), (426, 367, True, 26),
        (455, 453, True, 28), (243, 293, True, 22), (None, None, True, 24),
        (None, None, True, 31), (166, None, False, 12), (None, 31, False, 0),
    ]
    for month, known in enumerate(expected, 1):
        left, right, joined, days = corridor_month(july if month == 7 else corridor, 2013, month)
        actual = (left[1], right[1], joined, days)
        assert actual == known, (month, actual)
        print(f"2013-{month:02d}: {left}, {right}; monthly connection {joined}; {days} daily connections")


def archive_monthly_comparison():
    lons = [80.125 + i * .25 for i in range(11)]
    lats = [-14.875 + i * .25 for i in range(57)]
    band = [i for i, lat in enumerate(lats) if -7 <= lat <= -3]
    profiles = defaultdict(dict)
    sample_counts = {}
    with gzip.open(MONTHLY_CORRIDOR, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            month = row["month"]
            year, number = map(int, month.split("-"))
            days = int(row["daily_sample_count"])
            assert 0 < days <= calendar.monthrange(year, number)[1]
            assert sample_counts.setdefault(month, days) == days
            key = float(row["latitude_deg"]), float(row["longitude_deg"])
            assert key not in profiles[month]
            profiles[month][key] = float(row["mean_zonal_geostrophic_velocity_m_s"])
    expected_months = [f"{year}-{month:02d}" for year in range(2012, 2020)
                       for month in range(1, 11 if year == 2019 else 13)]
    assert sorted(profiles) == expected_months
    expected_keys = {(lat, lon) for lat in lats for lon in lons}
    incomplete = {}
    for month, values in profiles.items():
        assert values.keys() == expected_keys
        year, number = map(int, month.split("-"))
        if sample_counts[month] != calendar.monthrange(year, number)[1]:
            incomplete[month] = sample_counts[month]
    print("Excluded incomplete months:", incomplete)
    matched = defaultdict(dict)
    with RAMA_MONTHLY.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            month, lat = row["month"], int(row["latitude_deg"])
            assert month not in incomplete and month not in matched[lat]
            assert 25 <= int(row["mooring_good_days"]) <= sample_counts[month] == int(row["grid_days"])
            grid = mean(profiles[month][y, x] for y in (lat - .125, lat + .125) for x in (80.375, 80.625))
            assert abs(grid - float(row["grid_eastward_m_s"])) < .000001
            obs = float(row["mooring_eastward_m_s"])
            assert obs != 0 and grid != 0
            matched[lat][month] = (obs, grid)
    for lat, expected in [(-4, (22, 17, 13, .126)), (-8, (15, 11, 2, .067))]:
        pairs = matched[lat].values()
        result = (len(pairs), sum((obs > 0) == (grid > 0) for obs, grid in pairs),
                  sum(obs > 0 and grid > 0 for obs, grid in pairs),
                  round(mean(abs(obs - grid) for obs, grid in pairs), 3))
        assert result == expected, (lat, result)
        print(f"RAMA monthly {abs(lat)} S: {result[1]}/{result[0]} direction agreements; {result[2]} both eastward")
    assert matched[-4].keys() & matched[-8].keys() == {"2014-01"}

    def measure(profile):
        west, east = [max(band, key=lambda row: profile[row, column]) for column in (0, -1)]
        regions, _ = label(profile > .10)
        a, b = regions[west, 0], regions[east, -1]
        left = width(lats, profile[:, 0], west, .10, lons[0])[1]
        right = width(lats, profile[:, -1], east, .10, lons[-1])[1]
        return bool(a and a == b), left, right

    for number in range(1, 13):
        fields = []
        for month, values in sorted(profiles.items()):
            if int(month[-2:]) != number or month in incomplete:
                continue
            fields.append(np.array([[values[lat, lon] for lon in lons] for lat in lats]))
        assert np.isfinite(fields).all()
        yearly = [measure(profile) for profile in fields]
        connected = [row for row in yearly if row[0]]
        paired = [row for row in connected if None not in row]
        ranges = [(min(r[i] for r in paired), max(r[i] for r in paired)) for i in (1, 2)] if paired else []
        composite = measure(np.mean(fields, axis=0))
        yield number, len(fields), len(connected), len(paired), ranges, composite


if __name__ == "__main__":
    expected = [
        (None, None, None), (595, 562, 402), (None, None, 626), (None, None, 666),
        (None, None, None), (None, 469, 426), (764, 500, 455), (384, 316, 243),
        (None, None, None), (None, None, None), (293, 263, 166), (None, None, None),
    ]
    original = read_sections(SOURCE)
    assert set(original) == {LONGITUDE}
    for (month, lat, u, results), reference in zip(monthly_profiles(original[LONGITUDE], LONGITUDE), expected, strict=True):
        actual = tuple(value for _, value in results)
        assert actual == reference, (month, actual, reference)
        print(f"{month} peak {u:.3f} m/s at {lat:+.3f} degrees: {results}")
    sections = read_sections(COMPARISON)
    assert sorted(sections) == [75.125, 77.625, 80.125, 82.625, 85.125]
    assert sections[LONGITUDE] == original[LONGITUDE]
    expected_counts = {(-7, -3): (16, 21, 32), (-5, -1): (12, 17, 26)}
    expected_july = {(-7, -3): (501, 342, 455, 453, 519), (-5, -1): (210, 189, 455, 453, 59)}
    for band in expected_counts:
        profiles = [list(monthly_profiles(daily, longitude, band))
                    for longitude, daily in sorted(sections.items())]
        counts = tuple(sum(row[3][i][1] is not None for rows in profiles for row in rows)
                       for i in range(len(THRESHOLDS)))
        july = tuple(rows[6][3][2][1] for rows in profiles)
        assert (counts, july) == (expected_counts[band], expected_july[band])
        print(f"Peak band {band}: closed section-month counts {counts}; July 0.10 m/s widths {july} km")
    check_july_connectivity(sections)
    check_july_recurrence()
    check_2013_seasons()
    for result in archive_monthly_comparison():
        print(result)
