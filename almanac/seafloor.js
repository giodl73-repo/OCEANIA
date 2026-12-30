"use strict";

const element = (id) => document.getElementById(id);
const format = (value, digits = 0) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value);
const metric = (value, unit, digits = 0) => value === null ? "Unavailable" : `${format(value, digits)} ${unit}`;
const outlineArea = (area) => area === 0 ? "< 0.05 km²" : metric(area, "km²", 1);
const flankDifference = (value) => value === null ? "Unavailable" : value === 0 ? "Same depth" : `${format(Math.abs(value))} m ${value < 0 ? "deeper" : "shallower"}`;
const catalogs = {
  trench: { term: "Trench", plural: "Trenches", defaults: [1463, 1870], dataFile: "trench-profiles.json" },
  trough: { term: "Trough", plural: "Troughs", defaults: [2129, 558], dataFile: "trough-data.json" },
  deep: { term: "Deep", plural: "Deeps", defaults: [563, 890143], dataFile: "deep-data.json" },
  canyon: { term: "Canyon", plural: "Canyons", defaults: [2145, 2057], dataFile: "canyon-data.json" },
  seamount: { term: "Seamount", plural: "Seamounts", defaults: [6561, 736], dataFile: "seamount-data.json",
    summit: { widths: [250, 500, 1000], shapeDepth: 500, flankBand: "14–37" } },
  hill: { term: "Hill", plural: "Hills", defaults: [889904, 889154], dataFile: "hill-data.json",
    summit: { widths: [50, 100, 250], shapeDepth: 100, flankBand: "4–14", distinctWidthCells: true } },
  guyot: { term: "Guyot", plural: "Guyots", defaults: [6112, 2346], dataFile: "guyot-data.json",
    summit: { widths: [100, 250, 500], shapeDepth: 100, flankBand: "20–50", nearSummit: 50, distinctWidthCells: true } },
  knoll: { term: "Knoll", plural: "Knolls", defaults: [5660, 6788], dataFile: "knoll-data.json",
    summit: { widths: [50, 100, 250], shapeDepth: 100, flankBand: "4–14", nearSummit: 50, distinctWidthCells: true, widthRatio: true } },
  peak: { term: "Peak", plural: "Peaks", defaults: [889332, 889340], dataFile: "peak-data.json",
    summit: { widths: [50, 100, 250], shapeDepth: 100, flankBand: "4–14", nearSummit: 50, distinctWidthCells: true,
      widthRatio: true, widthsInsideOutline: true, widthDigits: 2 } },
};
const requestedType = new URLSearchParams(location.search).get("type");
const catalogType = Object.hasOwn(catalogs, requestedType) ? requestedType : "trench";
const { term, plural, defaults: [defaultFeature, defaultSecond], dataFile, summit } = catalogs[catalogType];
const namedCatalog = catalogType !== "trench";
const isCanyon = catalogType === "canyon";
const relativeReference = summit ? "summit" : "floor";
const widthAtOffset = (profile, offset) => profile?.threshold_widths.find((width) =>
  (summit ? width.depth_below_summit_m : width.height_above_floor_m) === offset);
const featureParam = namedCatalog ? "feature" : "trench";

function pairedWidthRatio(profile, drop) {
  const primary = widthAtOffset(profile, drop)?.width_km;
  const crossing = widthAtOffset(profile?.orthogonal, drop)?.width_km;
  return primary > 0 && crossing > 0 ? Math.max(primary, crossing) / Math.min(primary, crossing) : null;
}

function svg(tag, attrs, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function html(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function descriptionList(target, values, grouped = false) {
  target.replaceChildren();
  for (const [label, value] of values) {
    const definition = [html("dt", label), html("dd", value)];
    if (grouped) {
      const group = html("div");
      group.append(...definition);
      target.append(group);
    } else {
      target.append(...definition);
    }
  }
}

function position([longitude, latitude]) {
  return [longitude + 180, 90 - latitude];
}

function coordinateLabel([longitude, latitude], digits = 4) {
  const direction = (value, positive, negative) => `${Math.abs(value).toFixed(digits)}° ${value < 0 ? negative : positive}`;
  return `${direction(latitude, "N", "S")}, ${direction(longitude, "E", "W")}`;
}

function geographicPath(points) {
  let path = "";
  let previous = null;
  for (const point of points) {
    if (!previous) {
      path += `M${position(point).join(" ")}`;
    } else if (Math.abs(point[0] - previous[0]) > 180) {
      // Split the displayed segment at the antimeridian. Length uses the original vertices.
      const eastward = previous[0] > 0;
      const boundary = eastward ? 180 : -180;
      const adjusted = point[0] + (eastward ? 360 : -360);
      const longitudeSpan = adjusted - previous[0];
      const fraction = longitudeSpan ? (boundary - previous[0]) / longitudeSpan : 0;
      const latitude = previous[1] + fraction * (point[1] - previous[1]);
      path += `L${position([boundary, latitude]).join(" ")}M${position([-boundary, latitude]).join(" ")}`;
      path += `L${position(point).join(" ")}`;
    } else {
      path += `L${position(point).join(" ")}`;
    }
    previous = point;
  }
  return path;
}

function outline(geometry) {
  const { type, coordinates } = geometry;
  if (type === "LineString") return geographicPath(coordinates);
  const lines = type === "MultiPolygon" ? coordinates.flat() : coordinates;
  return lines.map(geographicPath).join("");
}

function featureUrl(id, hash = "trench-map", station, section) {
  const params = new URLSearchParams();
  if (namedCatalog) params.set("type", catalogType);
  params.set(featureParam, id);
  if (station !== undefined) params.set("station", station);
  if (section === "orthogonal") params.set("section", section);
  return `?${params}#${hash}`;
}

function updateFeatureLocation(id) {
  const url = new URL(location.href);
  url.searchParams.set(featureParam, id);
  url.searchParams.delete("station");
  url.searchParams.delete("section");
  url.hash = "trench-map";
  history.replaceState(null, "", url);
}

function csvUrl(rows) {
  const text = rows.map((row) => row.map((field) => {
    const value = String(field ?? "");
    return /[",\r\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
  }).join(",")).join("\n") + "\n";
  return URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
}

function renderCatalog(features, profiles, regionalImageSize, publication, labelFor, deferred = {}) {
  const selector = element("trench-select");
  const marks = element("trench-marks");
  const rows = element("trench-rows");
  const entries = new Map(features.map((feature) => [String(feature.id), feature]));
  const mapLinks = new Map();
  const featureRows = new Map();
  const published = new Map(publication.records.map(([id, length, depth]) => [id, { length, depth }]));
  const study = element("trench-study");
  const summitWidths = (prefix = "") => summit.widths.map((drop) => `${prefix}width_${drop}m_below_summit_km`);
  const summary = summit ? [["gebco_feature_id", catalogType, "gazetteer_outline_area_km2", "reported_dimensions",
    "reported_min_depth_m", "reported_max_depth_m", "reported_relief_m", "cut_id", "cut_length_km", "summit_depth_m",
    "local_relief_m", "a_side_drop_m", "b_side_drop_m", ...summitWidths(), "summit_search_scope", "profile_status", "source_url",
    "perpendicular_cut_id", ...summitWidths("perpendicular_"), "footprint_status", "footprint_reference_depth_m", "footprint_area_km2",
    "volume_above_reference_km3"]]
    : [["gebco_feature_id", catalogType, "reference_line_km", "published_axis_length_km", "published_maximum_depth_m",
    "cut_id", "cut_length_km", "deepest_cut_cell_m",
    "local_floor_m", "width_250m_above_floor_km", "width_500m_above_floor_km", "local_width_height_m", "local_width_km",
    "relief_toward_a_flank_m", "relief_toward_b_flank_m", "relief_from_endpoint_a_m", "relief_from_endpoint_b_m",
    "source_authority", "source_url", "reported_dimensions", "reported_max_depth_m", "catalog_feature_id", "gazetteer_outline_area_km2",
    "outline_span_on_cut_km", "profile_status"]];
  if (namedCatalog) summary[0].push("locator_only", "gazetteer_longitude", "gazetteer_latitude");
  if (catalogType === "deep") summary[0].push("deepest_outline_cell_m", "outline_eligible_cells", "outline_total_cells");
  if (isCanyon) summary[0].push("width_100m_above_floor_km", "profile_floor_scope");
  if (catalogType === "seamount") summary[0].push("reported_match_status", "depth_matching_summits", "summit_depth_tolerance_m",
    "minimum_local_relief_m", "primary_candidate_relief_m", "perpendicular_candidate_relief_m", "summit_distance_from_locator_km", "profile_limit");
  if (summit?.nearSummit) summary[0].push("upper_50m_area_km2", "upper_50m_share_of_connected_patch_pct", "profile_limit");
  if (summit?.widthRatio) summary[0].push("wider_to_narrower_cut_ratio_at_100m");
  for (const trench of features) {
    const profile = profiles.get(trench.id);
    const paper = published.get(trench.id);
    const label = labelFor(trench);
    selector.add(new Option(label, trench.id));
    const mapLink = svg("a", { href: featureUrl(trench.id), "aria-label": label, tabindex: -1 });
    mapLink.append(svg("title", {}, label));
    for (const geometry of trench.geometry) {
      const path = outline(geometry);
      mapLink.append(svg("path", { d: path, class: "feature-hit" }), svg("path", { d: path, class: "feature-outline" }));
    }
    const [cx, cy] = position(trench.locator);
    mapLink.append(svg("circle", { cx, cy, r: 2.8, class: "feature-target" }),
      svg("circle", { cx, cy, r: 1, class: "feature-pin" }));
    mapLink.dataset.trench = trench.id;
    mapLinks.set(trench.id, mapLink);
    marks.append(mapLink);

    const link = html("a", label);
    link.href = featureUrl(trench.id);
    link.dataset.trench = trench.id;
    const nameCell = html("th");
    nameCell.scope = "row";
    nameCell.append(link);
    const row = html("tr");
    const width = widthAtOffset(profile, 250);
    const width100 = isCanyon ? widthAtOffset(profile, 100) : null;
    const width500 = widthAtOffset(profile, 500);
    const localWidth = profile?.threshold_widths.find((entry) => entry.rule === "half_smaller_flank_relief");
    const metricSource = summit ? trench.outline_area_km2 : (namedCatalog ? trench.reference_line_km : paper?.length);
    const depth = summit ? profile?.summit_depth_m : profile?.deepest_m;
    const tableWidth = summit ? widthAtOffset(profile, summit.widths[0]) : (isCanyon ? width100 : width);
    row.append(nameCell, html("td", metricSource == null ? "—" : (summit ? outlineArea(metricSource) : metric(metricSource, "km", 1))),
      html("td", depth == null ? "—" : metric(depth, "m")), html("td", tableWidth ? `≈ ${metric(tableWidth.width_km, "km", 1)}` : "—"));
    rows.append(row);
    featureRows.set(String(trench.id), row);
    if (summit) {
      const receipt = profile ?? deferred[trench.id];
      const crossing = profile?.orthogonal;
      const footprint = profile?.summit_footprint;
      summary.push([trench.id, trench.name, trench.outline_area_km2, trench.reported.dimensions, trench.reported.min_depth_m,
        trench.reported.max_depth_m, trench.reported.relief_m, profile?.id, profile?.stations.at(-1)[0], profile?.summit_depth_m,
        profile?.local_relief_m, profile?.flank_drop_m[0], profile?.flank_drop_m[1],
        ...summit.widths.map((drop) => widthAtOffset(profile, drop)?.width_km), receipt?.summit_search.scope,
        receipt?.status ?? "gazetteer_only", trench.source_url,
        crossing?.id, ...summit.widths.map((drop) => widthAtOffset(crossing, drop)?.width_km), footprint?.status,
        footprint?.base_depth_m, footprint?.area_km2, footprint?.volume_km3]);
    } else summary.push([trench.source_authority ? null : trench.id, trench.name, trench.reference_line_km, paper?.length, paper?.depth,
      profile?.id, profile?.stations.at(-1)[0], profile?.deepest_m,
      profile?.floor_m ?? profile?.deepest_m, width?.width_km, width500?.width_km, localWidth?.height_above_floor_m, localWidth?.width_km,
      profile?.flank_relief_m?.[0], profile?.flank_relief_m?.[1], profile?.endpoint_relief_m.start ?? profile?.endpoint_relief_m.west,
      profile?.endpoint_relief_m.end ?? profile?.endpoint_relief_m.east, trench.source_authority ?? "GEBCO", trench.source_url,
      trench.reported.dimensions, trench.reported.max_depth_m, trench.id, trench.outline_area_km2,
      profile?.outline_span?.width_km, profile?.status ?? deferred[trench.id]?.status ?? "gazetteer_only"]);
    if (namedCatalog) summary.at(-1).push(trench.geometry.length === 0, ...trench.locator);
    if (isCanyon) {
      const selected = profile ?? deferred[trench.id];
      const scope = selected?.selection.floor_scope ?? (selected ? "gazetteer_locator" : null);
      summary.at(-1).push(width100?.width_km, scope);
    }
    if (catalogType === "deep") {
      const depth = (profile ?? deferred[trench.id])?.outline_depth;
      summary.at(-1).push(depth?.deepest_m, depth?.eligible_cell_count, depth?.outline_cell_count);
    }
    if (catalogType === "seamount") {
      const receipt = profile ?? deferred[trench.id];
      const check = receipt?.summit_match;
      summary.at(-1).push(check?.status, check?.depth_matching_candidates.length, check?.summit_depth_tolerance_m,
        check?.minimum_local_relief_m, check?.local_relief_m?.[0], check?.local_relief_m?.[1],
        receipt?.summit_search.distance_from_locator_km, receipt?.reason);
    }
    if (summit?.nearSummit) {
      const upper = profile?.summit_footprint?.near_summit_surface;
      summary.at(-1).push(upper?.area_km2, upper?.patch_area_pct, deferred[trench.id]?.reason);
    }
    if (summit?.widthRatio) summary.at(-1).push(pairedWidthRatio(profile, summit.shapeDepth)?.toFixed(3));
  }
  element("trench-summary-csv").href = csvUrl(summary);

  function select(id, replaceLocation = false) {
    const trench = entries.get(String(id)) ?? entries.get(String(defaultFeature));
    const profile = profiles.get(trench.id);
    const paper = published.get(trench.id);
    selector.value = trench.id;
    for (const [featureId, link] of mapLinks) link.setAttribute("aria-current", String(trench.id === featureId));
    const heading = element("trench-name");
    heading.textContent = labelFor(trench);
    heading.tabIndex = -1;
    const support = trench.reference_line_km === null
      ? (trench.geometry.length ? "Gazetteer locator and outline." : "Gazetteer locator.")
      : "Reference-line length follows the gazetteer line on WGS84.";
    const context = trench.source_note ?? (paper ? "Study values use Kioka and Strasser’s trench extents." : publication.excluded[trench.id]);
    element("trench-support").textContent = [trench.source_authority ? `Name source: ${trench.source_authority}.` : support, context].filter(Boolean).join(" ");
    const reported = [
      ["Reported dimensions", trench.reported.dimensions, ""],
      ["Reported maximum depth", trench.reported.max_depth_m, "m"],
      ["Reported minimum depth", trench.reported.min_depth_m, "m"],
      ["Reported relief", trench.reported.relief_m, "m"],
    ].filter(([, value]) => value !== null).map(([label, value, unit]) => [label, unit ? metric(value, unit) : value]);
    const dimensions = [["Locator", coordinateLabel(trench.locator)]];
    if (trench.reference_line_km !== null) dimensions.push(["Reference-line length", metric(trench.reference_line_km, "km", 1)]);
    if (trench.outline_area_km2 != null) dimensions.push(["Gazetteer outline area", outlineArea(trench.outline_area_km2)]);
    if (paper) dimensions.push(["Published axis length", metric(paper.length, "km")], ["Published maximum depth", metric(paper.depth, "m")]);
    dimensions.push(...(reported.length ? reported : [["Reported dimensions", "Unavailable"]]));
    const receipt = profile ?? deferred[trench.id];
    const outlineDepth = receipt?.outline_depth;
    if (outlineDepth) dimensions.push(["Deepest grid cell inside outline", metric(outlineDepth.deepest_m, "m")]);
    if (catalogType === "peak" && receipt?.summit_search) {
      dimensions.push(["Distinct submerged grid cells inside outline", format(receipt.summit_search.eligible_cell_count)]);
      if (!profile && receipt.summit_search.depth_m != null) {
        dimensions.push(["Shallowest grid cell inside outline", metric(receipt.summit_search.depth_m, "m")]);
      }
    }
    if (profile && summit) {
      dimensions.push(["Local summit depth", metric(profile.summit_depth_m, "m")],
        ["Local relief to the shallower flank", metric(profile.local_relief_m, "m")]);
      const width = widthAtOffset(profile, summit.widths[0]);
      if (width) dimensions.push([`Width ${summit.widths[0]} m below summit`, `≈ ${metric(width.width_km, "km", 1)}`]);
    } else if (profile) {
      const width = profile.threshold_widths[0];
      dimensions.push(["Deepest cell on this cut", metric(profile.deepest_m, "m")]);
      if (width) dimensions.push([`Cut width at ${format(width.depth_m)} m`, `≈ ${metric(width.width_km, "km", 1)}`]);
      const relief = profile.flank_relief_m?.[0] ?? profile.endpoint_relief_m.west ?? profile.endpoint_relief_m.start;
      if (relief != null) {
        dimensions.push(profile.selection.floor_scope === "gazetteer_outline"
          ? ["Median A-side seabed", flankDifference(relief)]
          : ["Cut relief toward A", metric(relief, "m")]);
      }
    }
    if (receipt?.summit_match) {
      const check = receipt.summit_match;
      const minimum = Math.max(0, check.reported_minimum_depth_m - check.summit_depth_tolerance_m);
      const maximum = check.reported_minimum_depth_m + check.summit_depth_tolerance_m;
      dimensions.push(["Depth range for a summit match", `${format(minimum)}–${metric(maximum, "m")}`]);
      dimensions.push(["Summits matching reported depth within 20 km", format(check.depth_matching_candidates.length)]);
      if (check.local_relief_m) dimensions.push(["Local relief required on each cut", metric(check.minimum_local_relief_m, "m")]);
      if (profile) dimensions.push(["Summit distance from locator", metric(profile.summit_search.distance_from_locator_km, "km", 1)]);
    }
    descriptionList(element("trench-metrics"), dimensions);
    element("trench-source").href = trench.source_url;
    element("trench-source").textContent = trench.source_authority ? `${trench.source_authority} source` : "Gazetteer record";
    const studyUrl = trench.study_url ?? (trench.source_authority ? null : publication.source?.url);
    study.hidden = !studyUrl;
    if (studyUrl) study.href = studyUrl;
    const inventory = element("catalog-inventory-record");
    inventory.hidden = Boolean(trench.source_authority);
    if (!inventory.hidden) inventory.href = `seafloor-inventory.html?${new URLSearchParams({ type: term, feature: trench.id })}`;
    element("trench-link").href = featureUrl(trench.id);
    element("trench-profile").hidden = !profile;
    element("trench-profile-link").hidden = !profile;
    element("catalog-profile-link").hidden = !profile;
    const pending = element("profile-pending");
    pending.hidden = Boolean(profile);
    if (!profile) pending.textContent = deferred[trench.id]?.reason ?? "No feature-specific profile. Open the local terrain map for two sections through the gazetteer locator.";
    if (replaceLocation) updateFeatureLocation(trench.id);
    if (profile) renderProfile(trench, profile, regionalImageSize, replaceLocation, labelFor(trench));
  }

  selector.addEventListener("change", () => select(selector.value, true));
  for (const control of [marks, rows]) {
    control.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-trench]");
      if (!link || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(link.dataset.trench, true);
      if (control === rows) element("trench-name").focus();
    });
  }
  select(new URLSearchParams(location.search).get(featureParam));
  if (namedCatalog) {
    const needle = (name) => name.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();
    const search = element("catalog-search");
    const coverage = element("catalog-coverage");
    if (isCanyon) {
      coverage.add(new Option("With a width 100 m above floor", "width-100"), coverage.querySelector('[value="width-250"]'));
    }
    if (summit) {
      const gazetteerOnly = coverage.querySelector('[value="gazetteer"]');
      coverage.add(new Option(`Widths on both cuts ${summit.shapeDepth} m below summit`, `paired-${summit.shapeDepth}`), gazetteerOnly);
      coverage.add(new Option(`Closed footprint ${summit.shapeDepth} m below summit`, "closed-footprint"), gazetteerOnly);
      if (catalogType === "seamount") coverage.add(new Option("Passes reported summit checks", "reported-match"), gazetteerOnly);
      if (Object.keys(deferred).length) coverage.add(new Option("Profile coverage limit", "coverage-limit"), gazetteerOnly);
    }
    function filter() {
      const term = needle(search.value);
      let count = 0;
      const filtered = [];
      const includes = {
        all: () => true,
        profiled: Boolean,
        mapped: (profile) => Boolean(profile && !profile.selection.locator_only),
        locator: (profile) => profile?.selection.locator_only === true,
        "closed-footprint": (profile) => profile?.summit_footprint?.status === "closed",
        "reported-match": (profile) => profile?.summit_match?.status === "accepted",
        "coverage-limit": (_profile, id) => Boolean(deferred[id]),
        gazetteer: (profile) => !profile,
      }[coverage.value] ?? ((profile) => {
        const offset = Number(coverage.value.split("-")[1]);
        return Boolean(widthAtOffset(profile, offset)
          && (!coverage.value.startsWith("paired-") || widthAtOffset(profile?.orthogonal, offset)));
      });
      for (const [id, feature] of entries) {
        const matches = includes(profiles.get(feature.id), id) && (id === term || needle(feature.name).includes(term));
        mapLinks.get(feature.id).style.display = matches ? "" : "none";
        featureRows.get(id).hidden = !matches;
        if (matches) {
          filtered.push(new Option(labelFor(feature), id));
          count += 1;
        }
      }
      const selected = selector.value;
      selector.replaceChildren(...filtered);
      selector.disabled = !count;
      element("catalog-detail").hidden = !count;
      if (filtered.some((option) => option.value === selected)) selector.value = selected;
      else if (count) select(selector.value, true);
      else {
        element("trench-profile").hidden = true;
        element("catalog-profile-link").hidden = true;
      }
      element("catalog-matches").textContent = `${format(count)} of ${format(features.length)} ${plural.toLowerCase()} match.`;
    }
    search.addEventListener("input", filter);
    coverage.addEventListener("change", () => {
      const url = new URL(location.href);
      if (coverage.value === "all") url.searchParams.delete("coverage");
      else url.searchParams.set("coverage", coverage.value);
      history.replaceState(null, "", url);
      filter();
    });
    const requestedCoverage = new URLSearchParams(location.search).get("coverage");
    if (requestedCoverage && Array.from(coverage.options).some((option) => option.value === requestedCoverage)) {
      coverage.value = requestedCoverage;
      filter();
    }
  }
}

const GEBCO_TID = new Map([
  [0, "land"], [10, "singlebeam"], [11, "multibeam"], [12, "seismic"], [13, "isolated sounding"], [14, "ENC sounding"],
  [15, "lidar"], [16, "optical depth"], [17, "combined direct measurements"], [40, "satellite-gravity prediction"],
  [41, "interpolation"], [42, "chart contours"], [43, "ENC contours"], [44, "mixed depths with gravity-guided interpolation"],
  [45, "airborne-gravity prediction"], [46, "grounded iceberg draft"], [47, "grounded Argo float"], [48, "animal-borne logger"],
  [70, "mixed-source grid"], [71, "unknown source"], [72, "steering points"],
]);

function drawRegionalMap(trench, profile, imageSize, alternate) {
  const map = element("profile-map");
  const content = element("profile-map-content");
  content.replaceChildren();
  const bounds = profile.region_bounds ?? [140, 35, 146, 38.5];
  const [west, south, east, north] = bounds;
  const [left, top, width, height] = profile.relief_tile ?? [0, 0, 240, 140];
  const source = profile.relief_tile ? `../figures/osw-${catalogType}-regional-relief.webp` : "../figures/osw-japan-trench-relief-gebco-2026.webp";
  const [imageWidth, imageHeight] = profile.relief_tile ? imageSize : [width, height];
  map.setAttribute("viewBox", `${left} ${top} ${width} ${height}`);
  content.append(svg("image", { href: source, width: imageWidth, height: imageHeight, "aria-hidden": "true" }));
  const centre = (west + east) / 2;
  const unwrap = (longitude) => longitude + 360 * Math.round((centre - longitude) / 360);
  const project = ([longitude, latitude]) => [left + (unwrap(longitude) - west) / (east - west) * width,
    top + (north - latitude) / (north - south) * height];
  const outlineDepth = profile.outline_depth;
  const mapNote = element("profile-map-note");
  const showGeometry = outlineDepth || ((isCanyon || summit) && trench.geometry.length);
  mapNote.hidden = !showGeometry;
  const footprint = profile.summit_footprint?.geometry;
  const near = profile.summit_footprint?.near_summit_surface;
  for (const [geometry, cssClass] of [[footprint, "profile-summit-footprint"], [near?.geometry, "profile-summit-upper"]]) {
    if (!geometry) continue;
    const rings = geometry.type === "MultiPolygon" ? geometry.coordinates.flat() : geometry.coordinates;
    const path = rings.map((ring) => `M${ring.map(project).join("L")}Z`).join("");
    content.append(svg("path", { d: path, class: cssClass, "fill-rule": "evenodd" }));
  }
  if (showGeometry) {
    const paths = trench.geometry.flatMap(({ type, coordinates }) => {
      if (type === "LineString") return [coordinates];
      if (type === "MultiLineString") return coordinates;
      if (type === "Polygon") return coordinates;
      if (type === "MultiPolygon") return coordinates.flat();
      return [];
    });
    const path = paths.map((points) => `M${points.map(project).join("L")}`).join("");
    content.append(svg("path", { d: path, class: "profile-source-geometry" }));
    mapNote.textContent = outlineDepth ? "The dashed line marks the gazetteer outline." : "Dashed lines show gazetteer geometry within this view.";
  }
  const [x1, y1] = project(profile.start);
  const [x2, y2] = project(profile.end);
  const [locatorX, locatorY] = project(trench.locator);
  const marker = svg("circle", { r: 3.4 });
  if (alternate) {
    const alternateRoute = alternate.stations.map(([, lon, lat]) => project([lon, lat]).join(" "));
    content.append(svg("path", { d: `M${alternateRoute.join("L")}`, class: "profile-alternate-route" }));
  }
  const route = profile.stations.map(([, lon, lat]) => project([lon, lat]).join(" "));
  content.append(svg("path", { d: `M${route.join("L")}`, class: "profile-route" }),
    svg("path", { d: `M${locatorX - 3} ${locatorY}h6m-3 -3v6`, fill: "none", stroke: "white", "stroke-width": 1.3 }),
    svg("text", { x: x1 + (x1 <= x2 ? -9 : 7), y: y1 - 5 }, "A"),
    svg("text", { x: x2 + (x2 >= x1 ? 7 : -9), y: y2 - 5 }, "B"), marker);
  if (outlineDepth?.coordinates) {
    const [x, y] = project(outlineDepth.coordinates);
    if (x >= left && x <= left + width && y >= top && y <= top + height) {
      content.append(svg("path", { d: `M${x} ${y - 4}l4 4 -4 4 -4 -4Z`, class: "deepest-outline-cell" }));
      mapNote.textContent += ` The diamond marks the deepest eligible grid cell inside it at ${metric(outlineDepth.deepest_m, "m")}.`;
    }
  }
  if (summit) {
    const [x, y] = project(profile.summit_search.coordinates);
    content.append(svg("path", { d: `M${x} ${y - 6}l6 6 -6 6 -6 -6Z`, class: "profile-summit" }));
    const symbols = "The diamond marks the local summit. The dot tracks the selected station.";
    mapNote.textContent = showGeometry ? `${mapNote.textContent} ${symbols}` : symbols;
    if (alternate) mapNote.textContent += " The dotted blue line marks the other cut.";
    if (footprint) mapNote.textContent += ` The shaded patch shows the connected footprint ${summit.shapeDepth} m below the summit.`;
    if (near) mapNote.textContent += ` The lighter areas within it lie within ${near.depth_below_summit_m} m of the summit.`;
    mapNote.hidden = false;
  }
  return { project, marker };
}

function traceStations(stations, x, y) {
  let path = "";
  let drawing = false;
  for (const [distance, , , , , depth] of stations) {
    if (depth !== null) path += `${drawing ? "L" : "M"}${x(distance).toFixed(2)} ${y(depth).toFixed(2)}`;
    drawing = depth !== null;
  }
  return path;
}

function profileStep(span) {
  const target = Math.max(50, span / 4);
  return [50, 100, 200, 250, 500, 750, 1000, 1500, 2000, 2500].find((value) => value >= target) ?? 3000;
}

function renderProfile(trench, measured, imageSize, resetStation, label, requestedSection) {
  const parameters = new URLSearchParams(location.search);
  const sectionControl = element("profile-section-select");
  const hasCrossing = Boolean(measured.orthogonal);
  const section = requestedSection ?? (resetStation ? null : parameters.get("section"));
  const showOrthogonal = hasCrossing && section === "orthogonal";
  const profile = showOrthogonal ? { ...measured, ...measured.orthogonal } : measured;
  const alternate = showOrthogonal ? measured : measured.orthogonal;
  element("profile-section-control").hidden = !hasCrossing;
  if (hasCrossing) {
    sectionControl.value = showOrthogonal ? "orthogonal" : "primary";
    sectionControl.onchange = () => {
      const url = new URL(location.href);
      if (sectionControl.value === "orthogonal") url.searchParams.set("section", "orthogonal");
      else url.searchParams.delete("section");
      url.searchParams.delete("station");
      url.hash = "trench-profile";
      history.replaceState(null, "", url);
      renderProfile(trench, measured, imageSize, true, label, sectionControl.value);
    };
  }
  const stations = profile.stations;
  const chart = element("profile-chart-content");
  chart.replaceChildren();
  const stationInput = element("profile-station");
  const defaultIndex = profile.summit_station ?? profile.floor_station ?? profile.deepest_stations[0];
  const depths = stations.map((sample) => sample[5]).filter((depth) => depth !== null);
  const step = profileStep(profile.deepest_m - Math.min(...depths));
  const shallow = Math.floor(Math.min(...depths) / step) * step;
  const deep = Math.max(shallow + step, Math.ceil(profile.deepest_m / step) * step);
  const length = stations.at(-1)[0];
  const x = (distance) => 66 + (distance / length) * 626;
  const y = (depth) => 22 + ((depth - shallow) / (deep - shallow)) * 206;
  const outlineSpan = profile.outline_span;
  if (outlineSpan) {
    chart.append(svg("rect", { class: "outline-band", x: x(outlineSpan.start_km), y: y(shallow),
      width: x(outlineSpan.end_km) - x(outlineSpan.start_km), height: y(deep) - y(shallow) }));
  }
  for (let depth = shallow; depth <= deep; depth += step) {
    chart.append(svg("line", { x1: 66, x2: 692, y1: y(depth), y2: y(depth), class: "grid" }),
      svg("text", { x: 56, y: y(depth) + 5, "text-anchor": "end" }, format(depth)));
  }
  for (let distance = 0; distance <= length; distance += 20) {
    chart.append(svg("text", { x: x(distance), y: 254, "text-anchor": "middle" }, distance));
  }
  chart.append(svg("text", { x: 380, y: 279, "text-anchor": "middle" }, "Distance from endpoint A (km)"),
    svg("text", { x: 14, y: 126, transform: "rotate(-90 14 126)", "text-anchor": "middle" }, "Depth (m)"));
  for (const width of profile.threshold_widths) {
    chart.append(svg("line", { x1: x(width.start_km ?? width.west_km), x2: x(width.end_km ?? width.east_km),
      y1: y(width.depth_m), y2: y(width.depth_m), class: "threshold" }));
  }
  const marker = svg("circle", { r: 5, class: "station" });
  chart.append(svg("path", { d: traceStations(stations, x, y), class: "bed" }));
  if (summit) {
    const summitX = x(stations[profile.summit_station][0]);
    const summitY = y(profile.summit_depth_m);
    chart.append(svg("path", { d: `M${summitX} ${summitY - 8}l8 8 -8 8 -8 -8Z`, class: "profile-summit" }));
  }
  chart.append(marker);

  const regional = drawRegionalMap(trench, profile, imageSize, alternate);
  const isPilot = Boolean(profile.site_reference);
  element("profile-title").textContent = `Across the ${label}`;
  element("profile-chart-title").textContent = `Seabed depth along the ${label} section`;
  const profileLocator = trench.source_authority ? "approximate source-map locator" : "gazetteer locator";
  let description = `${format(length, 1)} km local GEBCO 2026 section placed using the ${profile.selection.method}. The cross marks the ${profileLocator} when it falls inside the inset.`;
  if (isPilot) description = "A west-to-east GEBCO 2026 cut near Expedition 386’s Basin S2 sites.";
  if (profile.selection.locator_only) {
    description = `${format(length, 1)} km local GEBCO 2026 section near the gazetteer locator (cross). The gazetteer supplies a point. Depth, width, and relief describe this section.`;
  }
  if (profile.selection.floor_scope === "near_gazetteer_line") {
    description += ` The width reference floor is within ${format(profile.selection.reference_line_buffer_km)} km of the mapped line.`;
  }
  if (summit) {
    const scope = profile.summit_search.scope === "gazetteer_outline" ? "inside the gazetteer outline"
      : `within ${format(profile.summit_search.radius_km)} km of the gazetteer locator`;
    const anchor = measured.summit_match ? "a GEBCO 2026 summit that passes checks for reported depth and local relief"
      : "the shallowest submerged GEBCO 2026 cell";
    description = `A ${format(length, 1)} km section through ${anchor} ${scope}. Flank relief uses median depths ${summit.flankBand} km from the local summit.`;
    if (hasCrossing) description += ` Bearing ${format(profile.bearing_deg)}° from the summit toward endpoint B.`;
  }
  element("profile-description").textContent = description;
  const outlineFloor = profile.selection.floor_scope === "gazetteer_outline";
  const separateFloor = outlineFloor || profile.floor_m !== profile.deepest_m;
  const reachesEndpoint = outlineSpan && (outlineSpan.start_km === 0 || outlineSpan.end_km >= length - .001);
  const outlineCaption = reachesEndpoint ? "The shaded outline interval reaches an endpoint."
    : "The shading marks where the cut crosses the gazetteer outline.";
  const outlineDistance = summit && outlineSpan ? ` The shaded interval spans ${metric(outlineSpan.width_km, "km", 1)}.` : "";
  element("profile-chart-caption").textContent = outlineSpan
    ? `${outlineCaption}${outlineDistance} Distance begins at endpoint A. The vertical scale is enlarged.`
    : "Distance starts at endpoint A. The vertical scale is enlarged. Depth is derived from GEBCO elevation.";
  const limit = element("profile-limit");
  const unresolved = profile.unresolved_drops_m ?? profile.unresolved_heights_m ?? [];
  limit.hidden = isPilot || !unresolved.length;
  const missing = new Intl.ListFormat("en").format(unresolved.map((height) => `${format(height)} m`));
  const fallback = profile.threshold_widths.find((width) => width.rule === "half_smaller_flank_relief");
  const fallbackText = fallback ? ` The narrower height interval shown here uses half the smaller flank relief.` : "";
  limit.textContent = summit?.widthsInsideOutline ? `The cut did not resolve both width edges inside the mapped outline at ${missing} below the local summit.`
    : summit?.distinctWidthCells ? `Grid coverage did not resolve a width at ${missing} below the local summit.`
    : `The cut did not resolve both width edges at ${missing} ${summit ? "below the local summit" : "above the local floor"}.${fallbackText}`;

  const details = summit ? [
    ["Local summit depth", metric(profile.summit_depth_m, "m")],
    ["Local relief to the shallower flank", metric(profile.local_relief_m, "m")],
    ...profile.threshold_widths.map((width) => [`Width ${format(width.depth_below_summit_m)} m below summit`, `≈ ${metric(width.width_km, "km", summit.widthDigits ?? 1)}`]),
    ...profile.flank_drop_m.map((drop, index) => [`Median ${index === 0 ? "A" : "B"}-side seabed`, flankDifference(drop === null ? null : -drop)]),
  ] : [
    [separateFloor ? "Deepest cell on full cut" : "Deepest sampled cell", metric(profile.deepest_m, "m")],
    ...(separateFloor ? [[outlineFloor ? "Width reference floor within outline" : "Local floor used for widths", metric(profile.floor_m, "m")]] : []),
    ...(outlineSpan ? [["Cut distance inside outline", metric(outlineSpan.width_km, "km", 1)]] : []),
    ...profile.threshold_widths.map((width) => [width.height_above_floor_m
      ? `Width ${format(width.height_above_floor_m)} m above floor` : `Width at ${format(width.depth_m)} m`,
    `≈ ${metric(width.width_km, "km", 1)}`]),
    [isPilot ? "Relief from west end" : "Median A-side seabed", isPilot ? metric(profile.endpoint_relief_m.west, "m") : flankDifference(profile.flank_relief_m[0])],
    [isPilot ? "Relief from east end" : "Median B-side seabed", isPilot ? metric(profile.endpoint_relief_m.east, "m") : flankDifference(profile.flank_relief_m[1])],
  ];
  descriptionList(element("profile-metrics"), details, true);
  element("summit-shape").hidden = !hasCrossing;
  if (hasCrossing) {
    element("summit-shape-title").textContent = `Shape ${summit.shapeDepth} m below the summit`;
    const footprint = measured.summit_footprint;
    const pair = [["Primary width", measured], ["Perpendicular width", measured.orthogonal]].map(([name, cut]) => {
      const width = widthAtOffset(cut, summit.shapeDepth);
      return [name, width ? `≈ ${metric(width.width_km, "km", summit.widthDigits ?? 1)}` : "Unavailable"];
    });
    if (summit.widthRatio) {
      const ratio = pairedWidthRatio(measured, summit.shapeDepth);
      if (ratio != null) pair.push(["Wider cut ÷ narrower cut", `${format(ratio, 2)}×`]);
    }
    if (footprint?.status === "closed") {
      pair.push(["Connected area", metric(footprint.area_km2, "km²", 2)],
        ["Volume above this depth", metric(footprint.volume_km3, "km³", 3)]);
    }
    if (footprint?.near_summit_surface) {
      const near = footprint.near_summit_surface;
      pair.push([`Area within ${near.depth_below_summit_m} m of summit`, metric(near.area_km2, "km²", 2)],
        ["Share of the connected patch", `${format(near.patch_area_pct, 1)}%`]);
    }
    descriptionList(element("summit-shape-metrics"), pair, true);
    element("summit-shape-note").textContent = footprint?.status === "closed"
      ? `The area and volume cover the connected summit terrain above ${metric(footprint.base_depth_m, "m")} depth inside the gazetteer outline.`
      : (footprint?.status === "too_few_cells" ? "Fewer than four native grid cells support the footprint at this depth."
        : footprint ? "The summit terrain reaches the limit of the mapped or submerged grid coverage at this depth."
          : "Area and volume require a mapped outline around the summit.");
  }
  const reference = measured.fine_grid_reference;
  const referencePanel = element("summit-grid-reference");
  referencePanel.hidden = !reference;
  if (!reference) referencePanel.open = false;
  if (reference) {
    descriptionList(element("summit-grid-metrics"), [
      ["GEBCO summit cell", metric(reference.gebco_depth_m, "m")],
      ["Median GMRT depth inside cell", metric(reference.median_depth_m, "m", 1)],
      ["GMRT depth range inside cell", `${format(reference.minimum_depth_m, 1)}–${metric(reference.maximum_depth_m, "m", 1)}`],
    ], true);
    const [eastWest, northSouth] = reference.node_spacing_m.map((spacing) => format(spacing, 1));
    element("summit-grid-note").textContent = `The comparison uses ${format(reference.submerged_nodes)} submerged GMRT nodes out of ${format(reference.candidate_nodes)} inside one GEBCO cell. The returned nodes are spaced about ${eastWest} × ${northSouth} m. The two grids may share survey inputs.`;
    element("summit-grid-source").href = reference.attribution_url;
  }

  const savedStation = !resetStation && parameters.has("station") ? Number(parameters.get("station")) : defaultIndex;
  stationInput.max = String(stations.length - 1);
  stationInput.value = String(Number.isInteger(savedStation) && savedStation >= 0 && savedStation < stations.length ? savedStation : defaultIndex);
  function selectStation() {
    const index = Number(stationInput.value);
    const [distance, lon, lat, row, column, depth, tid] = stations[index];
    const [cx, cy] = regional.project([lon, lat]);
    regional.marker.setAttribute("cx", cx);
    regional.marker.setAttribute("cy", cy);
    marker.style.visibility = depth === null ? "hidden" : "visible";
    if (depth !== null) {
      marker.setAttribute("cx", x(distance));
      marker.setAttribute("cy", y(depth));
    }
    const reading = `${format(distance, 2)} km from ${isPilot ? "the west end" : "endpoint A"} · ${metric(depth, "m")} depth`;
    stationInput.setAttribute("aria-valuetext", reading);
    const type = GEBCO_TID.has(tid) ? ` · ${GEBCO_TID.get(tid)}` : "";
    element("profile-sample").textContent = `${reading}. ${coordinateLabel([lon, lat])}. Grid cell ${row}, ${column}. Source type ${tid ?? "unavailable"}${type}.`;
    element("profile-link").href = featureUrl(trench.id, isPilot ? "japan-profile" : "trench-profile", index, showOrthogonal ? "orthogonal" : null);
  }
  stationInput.oninput = selectStation;
  selectStation();

  const download = element("profile-csv");
  if (download.href.startsWith("blob:")) URL.revokeObjectURL(download.href);
  download.href = csvUrl([["profile_id", "grid_release", "station", ...profile.sample_columns],
    ...stations.map((sample, index) => [profile.id, "GEBCO_2026", index, ...sample])]);
  download.download = `${profile.id}.csv`;
  element("profile-data").href = isPilot ? "seafloor-data.json" : dataFile;

  const site = profile.site_reference;
  element("expedition-reference").hidden = !site;
  element("expedition-metrics").replaceChildren();
  if (!site) return;
  const siteList = html("dl");
  descriptionList(siteList, [
    ...Object.entries(site.water_depth_m).map(([label, depth]) => [`Water depth at ${label}`, metric(depth, "m")]),
    ...Object.entries(site.basin_floor_width_m).map(([label, width]) => [`Basin-floor width · ${label}`, `≈ ${metric(width, "m")}`]),
  ]);
  element("expedition-metrics").append(siteList);
  element("expedition-source").href = site.url;
}

function drawComparison(cuts, reference, narrow) {
  const chart = element("compare-chart");
  const content = element("compare-chart-content");
  const width = narrow ? 520 : 740;
  chart.setAttribute("viewBox", `0 0 ${width} 310`);
  content.replaceChildren();

  const relative = reference === relativeReference;
  const anchorName = summit ? "local summit" : "local floor";
  const plot = cuts.map(({ trench, profile }, index) => {
    const anchor = profile.stations[profile.summit_station ?? profile.floor_station];
    const origin = relative ? anchor[5] : 0;
    return { trench, profile, anchor, origin, style: index === 0 ? "first" : "second" };
  });
  const measured = plot.flatMap(({ profile, origin }) => profile.stations.filter((row) => row[5] !== null).map((row) => origin - row[5]));
  const step = profileStep(Math.max(...measured) - Math.min(...measured));
  const bottom = Math.floor(Math.min(...measured) / step) * step;
  const top = Math.max(bottom + step, Math.ceil(Math.max(...measured) / step) * step);
  const span = Math.max(...plot.map(({ profile, anchor }) => Math.max(anchor[0], profile.stations.at(-1)[0] - anchor[0])));
  const xStep = span <= 20 ? (narrow ? 10 : 5) : (narrow ? 20 : 15);
  const radius = Math.ceil(span / xStep) * xStep;
  const right = width - 22;
  const x = (offset) => 72 + ((offset + radius) / (2 * radius)) * (right - 72);
  const y = (height) => 25 + ((top - height) / (top - bottom)) * 222;
  const axis = relative ? (summit ? "Height relative to summit (m)" : "Height above local floor (m)") : "Depth below sea level (m)";

  for (let height = bottom; height <= top; height += step) {
    content.append(svg("line", { x1: 72, x2: right, y1: y(height), y2: y(height), class: "grid" }),
      svg("text", { x: 64, y: y(height) + 5, "text-anchor": "end" }, format(relative ? height : Math.abs(height))));
  }
  for (let offset = -radius; offset <= radius; offset += xStep) {
    content.append(svg("text", { x: x(offset), y: 270, "text-anchor": "middle" }, format(offset)));
  }
  content.append(svg("line", { x1: x(0), x2: x(0), y1: y(top), y2: y(bottom), class: "floor-guide" }),
    svg("text", { x: (72 + right) / 2, y: 297, "text-anchor": "middle" }, `Distance from ${anchorName} (km)`),
    svg("text", { x: 18, y: 136, transform: "rotate(-90 18 136)", "text-anchor": "middle" }, axis));

  for (const { profile, anchor, origin, style } of plot) {
    const trace = traceStations(profile.stations, (distance) => x(distance - anchor[0]), (depth) => y(origin - depth));
    content.append(svg("path", { class: `cut ${style}`, d: trace }));
    content.append(style === "first" ? svg("circle", { cx: x(0), cy: y(origin - anchor[5]), r: 4, class: style })
      : svg("rect", { x: x(0) - 3.5, y: y(origin - anchor[5]) - 3.5, width: 7, height: 7, class: style }));
  }
  const guide = svg("line", { y1: y(top), y2: y(bottom), class: "sample-guide" });
  const markers = plot.map(({ style }) => svg("circle", { r: 4, class: style }));
  content.append(guide, ...markers);
  element("compare-chart-title").textContent = `${cuts[0].label} and ${cuts[1].label} bathymetric profiles`;
  element("compare-chart-desc").textContent = `${axis}. Horizontal zero is the ${anchorName} on each cut. The first profile is solid and the second is dashed.`;
  element("compare-caption").textContent = relative
    ? `Both ${anchorName}s are set to zero to compare shape on a shared scale. Endpoint A is to the left on each cut.`
    : "Both cuts show grid depths below sea level on a shared scale. Endpoint A is to the left on each cut.";
  return {
    min: Math.ceil(Math.min(...plot.map(({ anchor }) => -anchor[0]))),
    max: Math.floor(Math.max(...plot.map(({ profile, anchor }) => profile.stations.at(-1)[0] - anchor[0]))),
    select(offset) {
      guide.setAttribute("x1", x(offset));
      guide.setAttribute("x2", x(offset));
      guide.style.visibility = offset === 0 ? "hidden" : "visible";
      return plot.map(({ profile, anchor, origin }, index) => {
        const target = anchor[0] + offset;
        const marker = markers[index];
        marker.style.visibility = "hidden";
        if (target < 0 || target > profile.stations.at(-1)[0]) return "outside this cut";
        const sample = profile.stations.reduce((nearest, row) => Math.abs(row[0] - target) < Math.abs(nearest[0] - target) ? row : nearest);
        if (sample[5] === null) return "depth unavailable";
        if (offset !== 0) {
          marker.style.visibility = "visible";
          marker.setAttribute("cx", x(sample[0] - anchor[0]));
          marker.setAttribute("cy", y(origin - sample[5]));
        }
        return `${metric(sample[5], "m")} deep`;
      });
    },
  };
}

function comparisonRows(cuts) {
  const standardWidth = (profile, height) => widthAtOffset(profile, height)?.width_km ?? null;
  const widthText = (width) => width === null ? "Unavailable" : `≈ ${metric(width, "km", 1)}`;
  if (summit) return [
    ["Gazetteer outline area", ({ trench }) => outlineArea(trench.outline_area_km2)],
    ["Reported minimum depth", ({ trench }) => metric(trench.reported.min_depth_m, "m")],
    ["Local summit depth", ({ profile }) => metric(profile.summit_depth_m, "m")],
    ["Local relief to the shallower flank", ({ profile }) => metric(profile.local_relief_m, "m")],
    ...summit.widths.map((drop) => [`Width ${format(drop)} m below summit`, ({ profile }) => widthText(standardWidth(profile, drop))]),
    [`Perpendicular width ${summit.shapeDepth} m below summit`, ({ profile }) => widthText(standardWidth(profile.orthogonal, summit.shapeDepth))],
    ...(summit.widthRatio ? [[`Wider cut ÷ narrower cut at ${summit.shapeDepth} m`, ({ profile }) => {
      const ratio = pairedWidthRatio(profile, summit.shapeDepth);
      return ratio == null ? "Unavailable" : `${format(ratio, 2)}×`;
    }]] : []),
    [`Footprint area ${summit.shapeDepth} m below summit`, ({ profile }) => metric(profile.summit_footprint?.area_km2 ?? null, "km²", 2)],
    [`Volume within upper ${summit.shapeDepth} m`, ({ profile }) => metric(profile.summit_footprint?.volume_km3 ?? null, "km³", 3)],
    ...(summit.nearSummit ? [[`Area within ${summit.nearSummit} m of summit`, ({ profile }) =>
      metric(profile.summit_footprint?.near_summit_surface?.area_km2 ?? null, "km²", 2)]] : []),
    ["Summit search area", ({ profile }) => profile.summit_search.scope === "gazetteer_outline" ? "Gazetteer outline"
      : profile.summit_match ? "Within 20 km of locator, checked against reported dimensions" : "Within 20 km of locator"],
  ];
  const heights = isCanyon ? [100, 250, 500] : [250, 500];
  const rows = [
    namedCatalog ? ["Gazetteer reference-line length", ({ trench }) => metric(trench.reference_line_km, "km", 1)]
      : ["Published axis length", ({ published }) => metric(published?.length ?? null, "km")],
    namedCatalog ? ["Gazetteer maximum depth", ({ trench }) => metric(trench.reported.max_depth_m, "m")]
      : ["Published maximum depth", ({ published }) => metric(published?.depth ?? null, "m")],
    ["Deepest cell on cut", ({ profile }) => metric(profile.deepest_m, "m")],
    ...heights.map((height) => [`Width ${height} m above floor`, ({ profile }) => widthText(standardWidth(profile, height))]),
    ["Median A-side seabed", ({ profile }) => flankDifference(profile.flank_relief_m[0])],
    ["Median B-side seabed", ({ profile }) => flankDifference(profile.flank_relief_m[1])],
  ];
  if (cuts.some(({ profile }) => profile.floor_m !== profile.deepest_m)) {
    rows.splice(3, 0, ["Local floor used for widths", ({ profile }) => metric(profile.floor_m, "m")]);
  }
  if (cuts.some(({ profile }) => profile.outline_span)) {
    rows.splice(rows.length - 2, 0, ["Cut distance inside outline", ({ profile }) => metric(profile.outline_span?.width_km ?? null, "km", 1)]);
  }
  const alternative = cuts.map(({ profile }) => profile.threshold_widths.find((width) => width.rule === "half_smaller_flank_relief"));
  if (alternative.some(Boolean)) rows.splice(rows.length - 2, 0, ["Width at an additional height", (_, index) => {
    const width = alternative[index];
    return width ? `${widthText(width.width_km)} at ${format(width.height_above_floor_m)} m above floor` : "—";
  }]);
  if (cuts.some(({ profile }) => profile.outline_depth)) {
    rows.splice(2, 0, ["Deepest grid cell inside outline", ({ profile }) => metric(profile.outline_depth?.deepest_m ?? null, "m")]);
  }
  if (namedCatalog) rows.push(["Gazetteer geometry", ({ trench }) => trench.geometry.length ? "Line or outline" : "Locator only"]);
  return rows;
}

function renderComparison(trenches, profiles, publication, labelFor) {
  const entries = new Map(trenches.map((trench) => [String(trench.id), trench]));
  const published = new Map(publication.records.map(([id, length, depth]) => [id, { length, depth }]));
  const controls = [element("compare-first"), element("compare-second")];
  const scale = element("compare-scale");
  const slider = element("compare-offset");
  const query = new URLSearchParams(location.search);
  const compact = matchMedia("(max-width: 38rem)");
  const requestedOffset = Number(query.get("compare-offset"));
  let offset = Number.isInteger(requestedOffset) ? requestedOffset : 0;
  for (const [index, control] of controls.entries()) {
    for (const feature of trenches) control.add(new Option(labelFor(feature), feature.id));
    const requested = query.get(index === 0 ? "compare-first" : "compare-second");
    const fallback = String(index === 0 ? defaultFeature : defaultSecond);
    control.value = entries.has(requested) ? requested : (entries.has(fallback) ? fallback : String(trenches[index].id));
  }
  scale.value = query.get("compare-scale") === "depth" ? "depth" : relativeReference;

  function update(remember) {
    const cuts = controls.map((control) => {
      const trench = entries.get(control.value);
      return { trench, label: labelFor(trench), profile: profiles.get(trench.id), published: published.get(trench.id) };
    });
    const legend = element("compare-legend");
    legend.replaceChildren(...cuts.map(({ label }) => html("li", label)));
    const head = html("tr");
    const heading = html("th", "Measurement");
    heading.scope = "col";
    head.append(heading);
    const profileLinks = cuts.map(({ label }) => {
      const cell = html("th");
      cell.scope = "col";
      const link = html("a", label);
      cell.append(link);
      head.append(cell);
      return link;
    });
    element("compare-head").replaceChildren(head);

    const table = element("compare-metrics");
    table.replaceChildren();
    for (const [name, measure] of comparisonRows(cuts)) {
      const row = html("tr");
      const label = html("th", name);
      label.scope = "row";
      row.append(label, ...cuts.map((cut, index) => html("td", measure(cut, index))));
      table.append(row);
    }
    const plot = drawComparison(cuts, scale.value, compact.matches);
    slider.min = String(plot.min);
    slider.max = String(plot.max);
    slider.value = String(Math.max(plot.min, Math.min(plot.max, offset)));
    function selectOffset(saveLocation) {
      offset = Number(slider.value);
      const readings = plot.select(offset);
      const label = offset === 0 ? `At each local ${relativeReference}` : `${format(Math.abs(offset))} km toward endpoint ${offset < 0 ? "A" : "B"}`;
      slider.setAttribute("aria-valuetext", label);
      element("compare-readout").textContent = `${label}. ${cuts.map((cut, index) => `${cut.label}, ${readings[index]}`).join(". ")}.`;
      const url = new URL(location.href);
      url.searchParams.set("compare-first", controls[0].value);
      url.searchParams.set("compare-second", controls[1].value);
      url.searchParams.set("compare-scale", scale.value);
      if (offset) url.searchParams.set("compare-offset", offset);
      else url.searchParams.delete("compare-offset");
      url.hash = "compare-trenches";
      element("compare-link").href = `${url.search}${url.hash}`;
      for (const [index, link] of profileLinks.entries()) {
        const target = new URL(url);
        target.searchParams.set(featureParam, cuts[index].trench.id);
        target.searchParams.delete("station");
        target.searchParams.delete("section");
        target.hash = "trench-profile";
        link.href = `${target.search}${target.hash}`;
      }
      if (saveLocation) history.replaceState(null, "", url);
    }
    slider.oninput = () => selectOffset(false);
    slider.onchange = () => selectOffset(true);
    selectOffset(remember);
  }

  for (const control of [...controls, scale]) control.addEventListener("change", () => update(true));
  compact.addEventListener("change", () => update(false));
  update(false);
}

function renderTypes(data) {
  function list(target, types) {
    for (const type of types) {
      const item = html("li");
      const slug = type.name.toLowerCase();
      const available = Object.hasOwn(catalogs, slug);
      const label = html("a", type.name);
      label.href = ["sea channel", "seachannel"].includes(slug) ? "ridges.html?type=sea-channel"
        : slug === "channel" ? "ridges.html?type=channel"
        : slug === "seamount province" ? "basins.html?type=seamount-province"
        : slug === "seamount chain" ? "ridges.html?type=seamount-chain"
        : slug === "abyssal plain" ? "ridges.html?type=abyssal-plain"
        : ["shoal", "shoals"].includes(slug) ? "basins.html?type=shoal"
        : slug === "guyots" ? "basins.html?type=guyots"
        : ["valleys", "sea valley", "sea valleys"].includes(slug) ? "ridges.html?type=valleys"
        : slug === "plain" ? "basins.html?type=plain"
        : slug === "saddle" ? "basins.html?type=saddle"
        : ["caldera", "calderas"].includes(slug) ? "basins.html?type=caldera"
        : ["slope", "continental slope"].includes(slug) ? "ridges.html?type=slope"
        : ["valley", "rift", "escarpment", "spur", "ridges", "levee", "rise", "seamounts", "terrace", "plateau", "reef", "reefs", "banks", "hills", "fan", "hole", "gap", "canyons", "shelf", "knolls", "passage"].includes(slug) ? `ridges.html?type=${slug}`
        : slug === "bank" ? "basins.html?type=bank" : slug === "fracture zone" ? "ridges.html?type=fracture-zone"
        : slug === "basin" ? "basins.html" : slug === "ridge" ? "ridges.html"
        : available ? (slug === "trench" ? "seafloor.html#trench-map" : `?type=${slug}#trench-map`)
        : `seafloor-inventory.html?type=${encodeURIComponent(type.name)}`;
      item.append(label, html("strong", format(type.count)));
      target.append(item);
    }
  }
  list(element("featured-types"), [...data.types.slice(0, 7), data.types.find((type) => type.name === "Trench")]);
  list(element("all-types"), data.types);
}

async function load() {
  try {
    const [gazetteer, supplemental] = await Promise.all([fetch("seafloor-data.json"), fetch(dataFile)]);
    if (!gazetteer.ok || !supplemental.ok) throw new Error("Source request failed");
    const [data, cuts] = await Promise.all([gazetteer.json(), supplemental.json()]);
    const requiredSchema = namedCatalog ? `osw.${catalogType}-gazetteer.v1` : "osw.trench-profiles.v1";
    if (data.schema !== "osw.seafloor-gazetteer.v1" || cuts.schema !== requiredSchema) throw new Error("Unsupported seafloor dataset");
    const profiles = new Map(Object.values(cuts.profiles).map((profile) => [profile.feature_id ?? profile.trench_id,
      { ...profile, sample_columns: cuts.sample_columns }]));
    const regional = cuts.regional_additions ?? [];
    const features = namedCatalog ? cuts.features : [...data.trenches, ...regional].sort((left, right) => left.name.localeCompare(right.name, "en"));
    if (!namedCatalog) profiles.set(data.profile.trench_id, data.profile);
    const measured = features.filter((feature) => profiles.has(feature.id));
    const expectedCount = namedCatalog ? data.types.find((entry) => entry.name === term).count : features.length;
    const indexedCount = namedCatalog ? features.length : measured.length;
    if (profiles.size !== measured.length || indexedCount !== expectedCount) {
      throw new Error("Profile and catalog addresses disagree");
    }
    const publication = cuts.published_axes ?? { records: [], excluded: {} };
    element(`catalog-${plural.toLowerCase()}`).setAttribute("aria-current", "page");
    if (namedCatalog) {
      const typeName = plural.toLowerCase();
      const text = {
        "seafloor-lead": `Find a named ${catalogType}, inspect its geometry and reported dimensions, or compare measured profiles.`,
        "map-title": plural, "trench-world-title": `World relief with named ${catalogType} locators and available GEBCO geometry`,
        "catalog-map-link": `${term} map`, "catalog-profile-link": `Selected ${catalogType} profile`, "catalog-compare-link": `Compare profiled ${typeName}`,
        "catalog-select-label": `Select a ${catalogType}`, "catalog-summary": `Browse the ${catalogType} table`,
        "catalog-table-axis": "Gazetteer reference-line length", "trench-summary-csv": `Download the ${catalogType} catalog and measurements (CSV)`,
        "trench-link": `Link to this ${catalogType}`, "compare-title": `Compare profiled ${typeName}`,
        "compare-first-label": `First ${catalogType}`, "compare-second-label": `Second ${catalogType}`,
      };
      for (const [id, value] of Object.entries(text)) element(id).textContent = value;
      element("catalog-search-label").hidden = false;
      element("catalog-coverage-label").hidden = false;
      element("catalog-matches").hidden = false;
      element("catalog-coverage").options[0].textContent = `All ${typeName}`;
      if (isCanyon) element("catalog-table-width").textContent = "Width 100 m above floor";
      if (summit) {
        element("catalog-table-axis").textContent = "Gazetteer outline area";
        element("catalog-table-depth").textContent = "Local summit depth";
        element("catalog-table-width").textContent = `Width ${summit.widths[0]} m below summit`;
        const widthFilter = element("catalog-coverage").querySelector('[value="width-250"]');
        widthFilter.value = `width-${summit.widths[0]}`;
        widthFilter.textContent = `With a width ${summit.widths[0]} m below summit`;
        element("compare-scale").options[0].value = "summit";
        element("compare-scale").options[0].textContent = "Height relative to summit";
        element("compare-offset-label").textContent = "Sample both cuts at the same distance from their summits";
      }
      element("trench-summary-csv").download = `osw-${catalogType}-summary.csv`;
      element("compare-metrics").closest("table").setAttribute("aria-label", `Measurements for the selected ${typeName}`);
    }
    const nameCounts = new Map();
    for (const { name } of features) nameCounts.set(name, (nameCounts.get(name) ?? 0) + 1);
    const labelFor = ({ name, locator }) => nameCounts.get(name) > 1 ? `${name} (${coordinateLabel(locator, 2)})` : name;
    renderCatalog(features, profiles, cuts.image_size, publication, labelFor, cuts.deferred_profiles);
    renderComparison(measured, profiles, publication, labelFor);
    renderTypes(data);
    element("gazetteer-status").textContent = namedCatalog
      ? `${format(features.length)} GEBCO ${plural.toLowerCase()} · ${format(measured.length)} with profiles · ${data.snapshot_date} snapshot`
      : `${format(data.count)} approved gazetteer entries · ${format(data.types.length)} feature types · ${format(data.trenches.length)} GEBCO trenches${regional.length ? ` and ${format(regional.length)} regional trench additions` : ""} · ${format(measured.length)} profiles`;
    element("seafloor-content").hidden = false;
    if (["#trench-map", "#japan-profile", "#trench-profile", "#compare-trenches", "#feature-types"].includes(location.hash)) {
      element(location.hash === "#japan-profile" ? "trench-profile" : location.hash.slice(1)).scrollIntoView();
    }
  } catch (error) {
    element("gazetteer-status").textContent = "The atlas data could not be loaded. Reload the page to try again.";
    console.error(error);
  }
}

load();
