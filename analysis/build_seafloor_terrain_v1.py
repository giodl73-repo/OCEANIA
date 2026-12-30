"""Sample a WGS84 terrain window and two centre sections for every approved GEBCO ID."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import zlib

import numpy as np

from build_seafloor_gazetteer_v1 import GEBCO, GEOD
from build_seafloor_inventory_v1 import ARCHIVE, BASE, CELLS, GRID_URLS, PAGES, encoded, match_inventory, native_cell
from seafloor_terrain import MID, OUTPUT, PACK_SIZE, SIZE, STEP_M, read_terrain


BED_URL = BASE + "gebco_2026_sub_ice_topo/gebco_2026_sub_ice.tif"
BLOCK = 512
OFFSETS = np.arange(-MID, MID + 1) * STEP_M
EAST, NORTH = np.meshgrid(OFFSETS, OFFSETS[::-1])
BEARING = np.rad2deg(np.arctan2(EAST, NORTH))
RADIUS = np.hypot(EAST, NORTH)


def census():
    with ZipFile(ARCHIVE) as archive:
        pages = {name: archive.read(name) for name in PAGES}
        locator_cells = {(row, col): (z, tid) for row, col, z, tid in json.loads(archive.read(CELLS))}
    records = []
    for item in match_inventory(pages):
        lon, lat = float(item["singlePointLongitude"]), float(item["singlePointLatitude"])
        z, tid = locator_cells[native_cell(lon, lat)]
        records.append({"id": int(item["featureId"]), "locator": (lon, lat), "type": item["genericTerm"],
                        "z": z, "tid": tid, "bed": lat < -60 and (z is None or z >= 0 or not tid)})
    return sorted(records, key=lambda r: r["id"])


def window_cells(locator):
    """Nearest native cells in a locally equidistant square. Rows run north to south."""
    lon, lat = locator
    x, y, _ = GEOD.fwd(np.full(RADIUS.shape, lon), np.full(RADIUS.shape, lat), BEARING, RADIUS)
    rows = np.clip(np.ceil((y + 90) * 240).astype(np.int32) - 1, 0, 43199)
    cols = np.clip(np.ceil((x + 180) * 240).astype(np.int32) - 1, 0, 86399)
    # A meridian through a grid edge can round either way after geodesic projection.
    row, col = native_cell(lon, lat)
    rows[MID, MID] = row
    cols[:, MID] = col
    if lat == 0:
        rows[MID, :] = row
    return rows, cols


def blocks_for(records):
    required = set()
    for record in records:
        rows, cols = window_cells(record["locator"])
        codes = np.unique(((43199 - rows) // BLOCK) * 1000 + cols // BLOCK)
        required.update((int(code // 1000), int(code % 1000), record["bed"]) for code in codes)
    return required


def cache_blocks(cache, required):
    """Fetch each required geographic COG block once, with resumable scratch files."""
    import rasterio
    from rasterio.windows import Window

    cache.mkdir(parents=True, exist_ok=True)
    env = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "3",
           "GDAL_HTTP_TIMEOUT": "35", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif"}

    def read(url, batch, label):
        with rasterio.Env(**env), rasterio.open(url) as src:
            if (src.shape != (43200, 86400) or src.crs.to_epsg() != 4326 or src.block_shapes != [(BLOCK, BLOCK)]
                    or src.nodata != (127 if label == "tid" else -32767)
                    or src.dtypes != (("int8",) if label == "tid" else ("int16",))
                    or not np.allclose(tuple(src.transform)[:6], (1/240, 0, -180, 0, -1/240, 90), rtol=0, atol=1e-10)):
                raise ValueError(f"Unexpected registration or type for {url}")
            for row, col in batch:
                y, x = row * BLOCK, col * BLOCK
                window = Window(x, y, min(BLOCK, 86400 - x), min(BLOCK, 43200 - y))
                array = src.read(1, window=window)
                file = cache / f"{label}-{row}-{col}.npy"
                with file.with_suffix(".tmp").open("wb") as stream:
                    np.save(stream, array, allow_pickle=False)
                file.with_suffix(".tmp").replace(file)

    for label, url in zip(("surface", "tid", "bed"), (*GRID_URLS, BED_URL)):
        blocks = {(row, col) for row, col, bed in required if label != "bed" or bed}
        pending = sorted((r, c) for r, c in blocks if not (cache / f"{label}-{r}-{c}.npy").is_file())
        print(f"{label}: {len(blocks):,} blocks, {len(pending):,} to read", flush=True)
        if not pending:
            continue
        workers = min(8, len(pending))
        with ThreadPoolExecutor(workers) as pool:
            jobs = [pool.submit(read, url, pending[i::workers], label) for i in range(workers)]
            for job in as_completed(jobs):
                job.result()


@lru_cache(maxsize=128)
def cached_block(cache, label, row, col):
    return np.load(cache / f"{label}-{row}-{col}.npy", allow_pickle=False)


def read_samples(cache, rows, cols, label):
    top_rows = 43199 - rows
    blocks = top_rows // BLOCK * 1000 + cols // BLOCK
    result = np.empty(rows.shape, dtype="i1" if label == "tid" else "<i2")
    for number in np.unique(blocks):
        block = cached_block(cache, label, *divmod(int(number), 1000))
        select = blocks == number
        result[select] = block[top_rows[select] % BLOCK, cols[select] % BLOCK]
    return result


def pack_elevation(array):
    # Difference coding along each row is lossless, including missing values.
    return np.diff(array, axis=1, prepend=np.zeros((SIZE, 1), dtype="<i2")).astype("<i2").tobytes()


def encode_pack(records, cache):
    raw = bytearray()
    for record in records:
        rows, cols = window_cells(record["locator"])
        z = read_samples(cache, rows, cols, "surface")
        tid = read_samples(cache, rows, cols, "tid")
        if (z[MID, MID], tid[MID, MID]) != (record["z"], record["tid"]):
            raise ValueError(f"Terrain window disagrees with the pinned locator for {record['id']}")
        raw.extend(record["id"].to_bytes(4, "little"))
        raw.extend(bytes([record["bed"]]))
        # A row-major cell ID fits in unsigned 32 bits. Delta coding also handles the date line.
        addresses = rows.astype("<u4") * 86400 + cols.astype("<u4")
        raw.extend(np.diff(addresses, axis=1, prepend=np.zeros((SIZE, 1), dtype="<u4")).astype("<u4").tobytes())
        raw.extend(pack_elevation(z))
        raw.extend(tid.tobytes())
        if record["bed"]:
            raw.extend(pack_elevation(read_samples(cache, rows, cols, "bed")))
    return zlib.compress(raw, level=6)


def acquire(records, cache):
    cache_blocks(cache, blocks_for(records))
    OUTPUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT.parent) as staging:
        packs = []
        for index in range(0, len(records), PACK_SIZE):
            batch = records[index:index + PACK_SIZE]
            content = encode_pack(batch, cache)
            file = Path(staging) / f"{index // PACK_SIZE:02}.bin"
            file.write_bytes(content)
            packs.append({"file": file.name, "count": len(batch), "sha256": hashlib.sha256(content).hexdigest()})
        manifest = {"schema": "osw.seafloor-terrain.v1", "count": len(records), "grid": GEBCO, "elevation": GRID_URLS[0],
                    "tid": GRID_URLS[1], "sub_ice": BED_URL, "size": SIZE, "step_m": STEP_M, "packs": packs}
        for pack in packs:
            (Path(staging) / pack["file"]).replace(OUTPUT / pack["file"])
        (OUTPUT / "manifest.json").write_bytes(encoded(manifest))
        print(f"Archived {len(records):,} windows in {len(packs)} packs", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--acquire", type=Path, help="Scratch directory for resumable native grid blocks")
    mode.add_argument("--check", action="store_true", help="Recompute all geodesic positions and check archived cells offline")
    args = parser.parse_args()
    records = census()
    if args.acquire:
        acquire(records, args.acquire)
    else:
        manifest = json.loads((OUTPUT / "manifest.json").read_bytes())
        if (manifest["grid"], manifest["elevation"], manifest["tid"], manifest["sub_ice"]) != (GEBCO, *GRID_URLS, BED_URL):
            raise ValueError("Terrain sources differ from the pinned GEBCO grids")
        for record, (key, _, addresses, z, tid, bed) in zip(records, read_terrain(manifest), strict=True):
            rows, cols = window_cells(record["locator"])
            if (key != record["id"] or record["bed"] != (bed is not None)
                    or (record["z"], record["tid"]) != (z[MID, MID], tid[MID, MID])
                    or not np.array_equal(rows, addresses // 86400) or not np.array_equal(cols, addresses % 86400)):
                raise ValueError(f"Archived terrain or registration mismatch at {key}")
        print(f"Verified {len(records):,} windows and {len(records) * SIZE**2:,} native sample positions")
