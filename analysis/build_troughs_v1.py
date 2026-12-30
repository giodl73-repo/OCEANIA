"""Build the pinned GEBCO Trough register and native-grid sections."""

from argparse import ArgumentParser
from collections import Counter
import csv
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from shapely import from_wkt, to_geojson, union_all

from build_seafloor_gazetteer_v1 import API, GEOD, ROOT, SOURCE, coordinates
from build_trench_profiles_v1 import build, cached_reader, process


PILOTS = (558, 2129, 6530, 890408)
REGIONAL_LOCATORS = {1322, 1333, 2093, 2294}
CANYON_PILOTS = (2145, 2057, 1370, 651, 1407, 2409, 359)


def outline_area_km2(shapes):
    outlines = [shape for shape in shapes if shape.geom_type in {"Polygon", "MultiPolygon"}]
    if not outlines:
        return None
    if len(outlines) > 1 and any(shape.bounds[2] - shape.bounds[0] >= 180 for shape in outlines):
        return None
    footprint = outlines[0] if len(outlines) == 1 else union_all(outlines)
    polygons = [footprint] if footprint.geom_type == "Polygon" else list(footprint.geoms)

    def ring_area(ring):
        area, _ = GEOD.polygon_area_perimeter(*ring.xy)
        return abs(area)

    area = sum(ring_area(polygon.exterior) - sum(ring_area(ring) for ring in polygon.interiors) for polygon in polygons)
    return round(area / 1_000_000, 1)


def build_feature(item):
    feature_id = int(item["featureId"])
    term = item["genericTerm"]
    # Mixed source collections can contain an outline, a line, or distinct points.
    shapes = []
    for wkt in item["geometries"]:
        geometry = from_wkt(wkt)
        shapes.extend(geometry.geoms if geometry.geom_type == "GeometryCollection" else [geometry])
    withheld_outline = term in {"Hill", "Seamount"} and any(not shape.is_valid for shape in shapes)
    if withheld_outline:
        shapes = [shape for shape in shapes if shape.is_valid]
    if any(shape.is_empty or not shape.is_valid or shape.geom_type not in {
        "Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"
    } for shape in shapes):
        raise ValueError(f"Unexpected geometry for {term} {feature_id}")
    lines = [shape for shape in shapes if shape.geom_type in {"LineString", "MultiLineString"}]
    displayed = [shape for shape in shapes if shape.geom_type not in {"Point", "MultiPoint"}]
    feature = {
        "id": feature_id, "state_id": int(item["featureStateId"]), "type": term,
        "name": f"{item['name'].strip()} {term}",
        "locator": coordinates(item["singlePointLongitude"], item["singlePointLatitude"]),
        "geometry": [json.loads(to_geojson(shape)) for shape in (*lines, *[s for s in displayed if s not in lines])],
        "reference_line_km": round(sum(GEOD.geometry_length(line) for line in lines) / 1000, 1) if lines else None,
        "outline_area_km2": outline_area_km2(displayed),
        "reported": {field: item.get(key) for field, key in {
            "min_depth_m": "minDepth", "max_depth_m": "maxDepth", "relief_m": "totalRelief", "dimensions": "dimension"
        }.items()},
        "source_url": f"{API}/feature/{feature_id}",
    }
    if withheld_outline:
        feature["source_note"] = "The source outline is self-intersecting. The atlas shows the gazetteer locator and reported values."
    return feature


def catalog(inventory, term, select_sections=None):
    pages = [json.loads(page) for page in inventory.values()]
    with ZipFile(SOURCE) as original:
        rows = csv.DictReader(StringIO(original.read("approved.csv").decode("utf-8-sig"), newline=""))
        expected = Counter(row["Specific Term"].strip() for row in rows if row["Generic Term"] == term)
    features = [feature for page in pages for feature in page["items"]]
    if (any(page["totalPages"] != len(pages) or page["totalItems"] != len(features) or page["page"] != index
            for index, page in enumerate(pages, start=1))
            or any((feature["genericTerm"], feature["approvalState"]) != (term, "APPROVED") for feature in features)
            or Counter(feature["name"].strip() for feature in features) != expected
            or len({feature["featureId"] for feature in features}) != len(features)):
        raise ValueError(f"Approved {term} inventory disagrees with the pinned GEBCO census")
    entries = sorted((build_feature(feature) for feature in features), key=lambda item: item["name"].casefold())
    if select_sections is not None:
        return entries, select_sections(entries)
    if term == "Trough":
        return entries, trough_sections(entries)
    if term == "Canyon":
        marked = {feature["id"]: feature for feature in entries}
        sections = [marked[feature_id] for feature_id in CANYON_PILOTS]
        sections.extend(feature for feature in entries if feature["id"] not in CANYON_PILOTS
                        and any(value is not None for value in feature["reported"].values()))
        selected = {feature["id"] for feature in sections}
        remaining = [feature for feature in entries if feature["id"] not in selected]
        sections.extend(feature for feature in remaining if feature["geometry"])
        sections.extend(feature for feature in remaining if not feature["geometry"])
        return entries, [{**feature, "allow_locator_fallback": True,
                          "constrain_floor_to_outline": feature["outline_area_km2"] is not None,
                          "reference_line_buffer_km": 3 if feature["reference_line_km"] is not None else None,
                          "width_heights_m": (100, 250, 500)} for feature in sections]
    return entries, [{**feature, "allow_locator_fallback": True,
                      "constrain_floor_to_outline": feature["outline_area_km2"] is not None,
                      "measure_outline_depth": feature["outline_area_km2"] is not None} for feature in entries]


def trough_sections(troughs):
    # Preserve the original sections and their relief tile addresses.
    by_id = {feature["id"]: feature for feature in troughs}
    pilots = [by_id[feature_id] for feature_id in PILOTS]
    reported = [feature for feature in troughs if feature["id"] not in PILOTS
                and any(value is not None for value in feature["reported"].values())]
    previous = set(PILOTS) | {feature["id"] for feature in reported}
    additional = [{**feature, "allow_locator_fallback": True} for feature in troughs
                  if feature["id"] not in previous and (feature["geometry"] or feature["id"] in REGIONAL_LOCATORS)]
    previous.update(feature["id"] for feature in additional)
    locator_only = [{**feature, "allow_locator_fallback": True} for feature in troughs if feature["id"] not in previous]
    measured = [{**feature, "constrain_floor_to_outline": feature["outline_area_km2"] is not None}
                for feature in reported + additional + locator_only]
    return pilots + measured


def main(term="Trough", *, select_sections=None, processor=process, source_reader=cached_reader):
    slug = term.lower()
    archive_path = ROOT / f"research/source-data/seafloor-gazetteer-v1/{slug}-windows.zip"
    output = ROOT / f"almanac/{slug}-data.json"
    relief = ROOT / f"figures/osw-{slug}-regional-relief.webp"
    catalog_url = f"{API}/feature?genericTermEq={term}&approvalState=APPROVED&itemsPerPage=200"
    parser = ArgumentParser(description=f"Build the pinned GEBCO {term} register and native-grid sections.")
    parser.add_argument("--acquire", type=Path, metavar="CACHE_DIRECTORY")
    parser.add_argument("--inventory", type=Path, help=f"Approved {term} API response or numbered page directory for acquisition")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if (args.inventory and not args.acquire) or (args.acquire and args.check):
        parser.error("Use --inventory only with --acquire, or regenerate from the pinned archive")
    if args.acquire:
        original = {}
        if archive_path.is_file():
            with ZipFile(archive_path) as archive:
                original = {name: archive.read(name) for name in archive.namelist()}
        if args.inventory and args.inventory.is_dir():
            pages = sorted(args.inventory.glob("inventory-page-*.json"), key=lambda path: int(path.stem.rsplit("-", 1)[1]))
            inventory = {page.name: page.read_bytes() for page in pages}
        elif args.inventory:
            inventory = {"inventory.json": args.inventory.read_bytes()}
        else:
            inventory = read_inventory(original, original.__getitem__)
        if not inventory:
            parser.error("Supply --inventory when creating the first archive")
        entries, sections = catalog(inventory, term, select_sections)
        cached = source_reader(args.acquire)

        def read(name, url):
            return original[name] if name in original else cached(name, url)

        profiles, image = build(sections, read, workers=6, processor=processor)
        with TemporaryDirectory(dir=archive_path.parent) as directory:
            staged = Path(directory) / archive_path.name
            with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
                for name, raw in inventory.items():
                    archive.writestr(name, raw)
                for profile in (*profiles["profiles"].values(), *profiles.get("deferred_profiles", {}).values()):
                    for source in profile["sources"].values():
                        archive.writestr(source["file"], read(source["file"], source["url"]))
            staged.replace(archive_path)
    else:
        with ZipFile(archive_path) as archive:
            inventory = read_inventory(archive.namelist(), archive.read)
            entries, sections = catalog(inventory, term, select_sections)
            profiles, image = build(sections, lambda name, _: archive.read(name), workers=1, processor=processor)

    geometry_by_id = {feature["id"]: feature["geometry"] for feature in entries}
    for profile in (*profiles["profiles"].values(), *profiles.get("deferred_profiles", {}).values()):
        feature_id = profile.pop("trench_id")
        profile["feature_id"] = feature_id
        if not geometry_by_id[feature_id]:
            profile["selection"]["locator_only"] = True
    if len(inventory) == 1:
        raw = next(iter(inventory.values()))
        catalog_source = {"url": catalog_url, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    else:
        catalog_source = {"url": catalog_url, "pages": [
            {"file": name, "url": f"{catalog_url}&page={index}", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            for index, (name, raw) in enumerate(inventory.items(), start=1)
        ]}
    artifact = {
        **profiles, "schema": f"osw.{slug}-gazetteer.v1", "type": term, "features": entries,
        "catalog_source": catalog_source,
    }
    payload = (json.dumps(artifact, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    encoded = BytesIO()
    image.save(encoded, "WEBP", quality=86, method=6)
    if args.check:
        if payload != output.read_bytes() or encoded.getvalue() != relief.read_bytes():
            raise SystemExit(f"{term} index, profiles, or relief disagree with the pinned windows")
    else:
        output.write_bytes(payload)
        relief.write_bytes(encoded.getvalue())


def read_inventory(names, read):
    if "inventory.json" in names:
        return {"inventory.json": read("inventory.json")}
    pages = sorted((name for name in names if name.startswith("inventory-page-")),
                   key=lambda name: int(Path(name).stem.rsplit("-", 1)[1]))
    return {name: read(name) for name in pages}


if __name__ == "__main__":
    main()
