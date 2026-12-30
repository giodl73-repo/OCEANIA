"use strict";

const get = (id) => document.getElementById(id);
const number = (value, digits = 0) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value);
const lookup = (value) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();
const statusNames = { specialist: "Profile available · Feature-specific survey", mapped: "Supplementary mapped survey",
  local: "Local terrain only", geometry: "Mapped length or area" };

// Screen nearby highs for follow-up using the existing seamount depth tolerance.
function seamountSurveyCandidate(record) {
  if (record.coverage !== "local" || record.type !== "Seamount") return false;
  const reported = record.reported;
  const high = record.terrain.extremum;
  const minimum = reported.min_depth_m;
  if (!(minimum > 0) || !(reported.relief_m > 0) || high?.kind !== "high"
      || ["different_relief", "reversed_depths"].includes(reported.depth_check)
      || high.patch?.status !== "closed" || high.core_radius_km) return false;

  const [column, row] = high.position;
  const distanceKm = Math.hypot(column - 48, row - 48) * 0.5;
  const depthToleranceM = Math.max(100, 0.12 * minimum);
  return distanceKm <= 5 && Math.abs(high.depth_m - minimum) <= depthToleranceM
    && high.widths.some(({ offset_m, ew, sn }) => offset_m === high.plane_m && ew && sn);
}

const coverageChecks = {
  specialist: (r) => r.coverage === "specialist",
  mapped: (r) => r.coverage === "mapped",
  local: (r) => r.coverage === "local",
  seamount_review: seamountSurveyCandidate,
  bank_review: (r) => r.coverage === "local" && r.type === "Bank"
    && (r.terrain.extremum?.patch?.status === "closed"
      || r.terrain.shallow_spans?.some(({ ew, sn }) => ew && sn)),
  basin_review: (r) => r.coverage === "local" && r.type === "Basin"
    && r.terrain.extremum?.status === "resolved" && r.terrain.extremum.kind === "low",
  basin_wider: (r) => r.type === "Basin" && r.terrain.wider_search_status === "resolved",
  highs_wider: (r) => (r.type === "Guyot" || r.type === "Knoll") && r.terrain.wider_search_status === "resolved",
  seamount_hill_wider: (r) => (r.type === "Seamount" || r.type === "Hill") && r.terrain.wider_search_status === "resolved",
  wider_measured: (r) => r.terrain.wider_search_status === "resolved",
  wider_unresolved: (r) => Boolean(r.terrain.wider_search_status && r.terrain.wider_search_status !== "resolved"),
  shared_cell: (r) => Boolean(r.terrain.shared_extremum_cell),
  local_closed: (r) => localMeasurementClass(r) === "closed_footprint",
  local_relief: (r) => localMeasurementClass(r) === "relief_without_closed_footprint",
  local_context: (r) => localMeasurementClass(r) === "terrain_context",
  high: (r) => r.terrain.extremum?.kind === "high",
  low: (r) => r.terrain.extremum?.kind === "low",
  paired: (r) => r.terrain.extremum?.widths?.some((width) => width.ew && width.sn),
  closed: (r) => r.terrain.extremum?.patch?.status === "closed",
  shallow: (r) => r.terrain.shallow_spans?.some((width) => width.ew || width.sn),
  direct: (r) => r.terrain.direct_cells === r.terrain.distinct_cells,
  indirect: (r) => r.terrain.direct_cells === 0,
  bed: (r) => r.terrain.grid === "bed",
  geometry: (r) => r.reference_line_km !== null || r.outline_area_km2 !== null,
  profile_coverage_gap: (r) => r.status === "profile_coverage_gap",
  locator_processed: (r) => r.status === "locator_processed",
  other_terms: (r) => !r.atlas_type,
  sizes: (r) => Boolean(r.reported.sizes),
  axes: (r) => r.reported.sizes?.some((s) => s.kind === "axis_1"),
  range: (r) => r.reported.sizes?.some((s) => s.range_to != null),
  unit: (r) => r.reported.sizes?.some((s) => s.unit_unclear),
  depth_check: (r) => ["different_relief", "reversed_depths"].includes(r.reported.depth_check),
  mapped_limit: (r) => Boolean(r.mapped_survey?.limit),
  dry: (r) => r.locator_sample.depth_m === null,
};

function localMeasurementClass(record) {
  if (record.coverage !== "local") return null;
  const extremum = record.terrain.extremum;
  if (extremum?.patch?.status === "closed") return "closed_footprint";
  if (extremum?.status === "resolved") return "relief_without_closed_footprint";
  return "terrain_context";
}
const pageSize = 18;
const recordsById = new Map(), recordsByName = new Map();

function textElement(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function coordinateLabel([lon, lat], digits = 4) {
  return `${Math.abs(lat).toFixed(digits)}° ${lat < 0 ? "S" : "N"}, ${Math.abs(lon).toFixed(digits)}° ${lon < 0 ? "W" : "E"}`;
}

function sharedCellLocation({ terrain, locator: [lon, lat] }) {
  const shared = terrain.shared_extremum_cell;
  if (!shared) return null;
  const [row, column] = shared.native_cell;
  const cell = [-180 + (column + 0.5) / 240, -90 + (row + 0.5) / 240];
  const radians = Math.PI / 180;
  const meanLatitude = (lat + cell[1]) / 2 * radians;
  const longitudeDelta = ((cell[0] - lon + 540) % 360) - 180;
  const distanceKm = 6371 * radians * Math.hypot(cell[1] - lat, longitudeDelta * Math.cos(meanLatitude));
  return { cell, distanceKm };
}

function displayName(record) {
  return record.type === "UNKNOWN" ? record.name : `${record.name} ${record.type}`;
}

function km(value, unit) {
  if (value == null) return null;
  return unit === "km" ? value : unit === "m" ? value / 1000 : null;
}

function reportedSize(size) {
  const label = size.kind.replaceAll("_", " ");
  const title = `Reported ${label}${size.scope ? ` · ${size.scope}` : ""}`;
  const inKm = size.unit === "m" && !["depth", "average_depth", "contour_depth", "height"].includes(size.kind);
  const value = (v) => number(inKm ? km(v, size.unit) : v, 4);
  const amount = size.range_to == null ? value(size.value) : `${value(size.value)} to ${value(size.range_to)}`;
  const qualifier = size.qualifier === "approximate" ? "About " : size.qualifier ? `${size.qualifier} ` : "";
  return [title, `${qualifier}${amount} ${inKm ? "km" : size.unit}`];
}

function namingLink(text, field, query, id) {
  const link = textElement("a", text);
  link.href = `?${new URLSearchParams({ field, q: query, feature: id })}`;
  return link;
}

function describeNaming(record) {
  const entry = record.naming;
  const evidence = get("inventory-name-evidence");
  evidence.replaceChildren();
  const field = get("inventory-field").value;
  get("inventory-naming-title").textContent = `Name and discovery · ${displayName(record)}`;
  if (entry.origin) evidence.append(textElement("p", entry.origin));
  const facts = document.createElement("dl");
  for (const [label, role, date] of [["Discovery", "discoverer", "discovery_year"], ["Proposal", "proposer", "proposal_year"]]) {
    if (!entry[role] && !entry[date]) continue;
    const detail = document.createElement("dd");
    if (entry[role]) detail.append(namingLink(entry[role], role, entry[role], record.id));
    if (entry[date]) {
      if (entry[role]) detail.append(" · ");
      detail.append(namingLink(String(entry[date]), date, entry[date], record.id));
    }
    facts.append(textElement("dt", label), detail);
  }
  if (entry.meetings.length) {
    const detail = document.createElement("dd");
    for (const meeting of entry.meetings) {
      if (detail.childNodes.length) detail.append(" · ");
      detail.append(namingLink(meeting, "meetings", meeting, record.id));
    }
    facts.append(textElement("dt", entry.meetings.length > 1 ? "Meetings" : "Meeting"), detail);
  }
  if (facts.childNodes.length) {
    const hint = textElement("p", "Select a credit, year or meeting to find other matching names.");
    hint.className = "profile-note";
    evidence.append(facts, hint);
  }
  if (entry.discovery_year_zero) evidence.append(textElement("p", "The source gives zero for the discovery year. The year is unknown."));
  if (entry.proposal_year && entry.discovery_year && entry.proposal_year < entry.discovery_year) {
    evidence.append(textElement("p", "The proposed name predates the recorded discovery. Both years are shown as supplied by GEBCO."));
  }
  if (entry.notes) {
    const details = document.createElement("details");
    details.open = field === "notes";
    details.append(textElement("summary", "Gazetteer notes"), textElement("p", entry.notes));
    evidence.append(details);
  }
  if (!evidence.childNodes.length) {
    evidence.append(textElement("p", "The pinned gazetteer supplies no name history, discovery or proposal details for this record."));
  }
  const source = textElement("a", `GEBCO ${record.id}`);
  source.href = get("inventory-gazetteer").href;
  get("inventory-name-source").replaceChildren("Gazetteer account · ", source,
    ` · State ${record.state_id} · Version ${entry.version} · Updated ${entry.updated.slice(0, 10)}`);
}

function describeNeighbours(record) {
  function jump(id) {
    const other = recordsById.get(id);
    const link = textElement("a", `${displayName(other)} · ${id}`);
    link.href = `?feature=${id}#local-terrain`;
    return link;
  }
  get("inventory-nearby-note").textContent = `The five closest GEBCO locators to ${displayName(record)}. Distances and initial bearings are measured between reference points. Feature edges can be closer or overlap.`;
  get("inventory-nearest").replaceChildren(...record.nearest.map(([id, metres, bearing]) => {
    const item = document.createElement("li");
    const distance = metres < 1 ? "<1 m" : metres < 1000 ? `${metres} m` : `${number(metres / 1000, 1)} km`;
    item.append(jump(id), textElement("span", bearing === null ? "Same locator" : `${distance} · ${number(bearing, 1)}°`));
    return item;
  }));
  const same = recordsByName.get(record.name).filter((id) => id !== record.id);
  const namesakes = get("inventory-namesakes");
  namesakes.hidden = !same.length;
  namesakes.replaceChildren(textElement("strong", `Other records named “${record.name}” `));
  same.forEach((id, i) => {
    if (i) namesakes.append(" · ");
    namesakes.append(jump(id));
  });
}

function describeRecord(record, moveFocus, onChange, params) {
  const heading = get("inventory-record-name");
  heading.textContent = displayName(record);
  const shared = record.terrain.shared_extremum_cell;
  const sharedNote = get("inventory-shared-cell");
  sharedNote.hidden = !shared;
  sharedNote.replaceChildren();
  if (shared) {
    const { cell, distanceKm } = sharedCellLocation(record);
    const distance = distanceKm < 0.1 ? "<100 m" : `${number(distanceKm, 1)} km`;
    const depth = number(record.terrain.extremum.depth_m);
    const sampleLine = textElement("p", `Shared grid sample at ${coordinateLabel(cell, 6)} · Distance from this gazetteer locator ${distance} · `);
    const section = textElement("a", `View section through the ${depth} m sample`);
    section.href = `?feature=${record.id}&through=extremum#local-terrain`;
    sampleLine.append(section);
    sharedNote.append(sampleLine);
    for (const [label, ids, through] of [["Other locators", shared.other_locators, ""],
      ["Other measured highs or lows", shared.other_extrema, "&through=extremum"]]) {
      if (!ids.length) continue;
      const line = textElement("p", `${label} in the same cell · `);
      ids.forEach((id, i) => {
        if (i) line.append(" · ");
        const link = textElement("a", displayName(recordsById.get(id)));
        link.href = `?feature=${id}${through}#local-terrain`;
        line.append(link);
      });
      sharedNote.append(line);
    }
    const review = textElement("a", "Read the shared-cell outline review");
    review.href = "../research/seafloor-gazetteer-v1.md#outline-review-for-the-23-shared-cell-pairs";
    sharedNote.append(review);
  }
  get("inventory-record-kind").textContent = `GEBCO ${record.id} · ${coordinateLabel(record.locator)} · ${statusNames[record.coverage]}`;
  const [longitude, latitude] = record.locator;
  get("inventory-pin").setAttribute("cx", longitude + 180);
  get("inventory-pin").setAttribute("cy", 90 - latitude);
  get("inventory-map-title").textContent = `Gazetteer locator for ${displayName(record)} on world relief`;
  const sample = record.locator_sample;
  const metrics = [["Gazetteer locator", coordinateLabel(record.locator)],
    ["Depth at locator", sample.depth_m === null ? "No submerged grid reading" : `${number(sample.depth_m)} m`],
    ["Native grid cell", `${sample.row}, ${sample.column}`],
    ["Grid elevation and source-type code", `${sample.elevation_m === null ? "Unavailable" : `${number(sample.elevation_m)} m`} · ${sample.tid ?? "Unavailable"}`]];
  if (record.reference_line_km !== null) metrics.push(["Mapped reference-line length", `${number(record.reference_line_km, 1)} km`]);
  if (record.outline_area_km2 !== null) metrics.push(["Mapped outline area",
    record.outline_area_km2 === 0 ? "< 0.05 km²" : `${number(record.outline_area_km2, 1)} km²`]);
  if (record.outline_span_km != null) {
    metrics.push(["Mapped outline span × width", `${number(record.outline_span_km, 1)} × ${number(record.outline_width_km, 1)} km`]);
  }
  for (const [key, label, unit] of [["min_depth_m", "Reported minimum depth", "m"], ["max_depth_m", "Reported maximum depth", "m"],
    ["relief_m", "Reported relief", "m"], ["dimensions", "Reported dimensions", ""]]) {
    const value = record.reported[key];
    if (value !== null) metrics.push([label, unit ? `${number(value)} ${unit}` : value]);
  }
  for (const size of record.reported.sizes ?? []) metrics.push(reportedSize(size));
  if (record.type === "UNKNOWN") metrics.push(["Gazetteer type", "UNKNOWN"]);
  const mapped = record.mapped_survey;
  const mappedLink = get("inventory-mapped");
  mappedLink.hidden = !mapped;
  if (mapped) {
    const line = mapped.kind === "line";
    mappedLink.href = `${line ? "ridges" : "basins"}.html?type=seafloor-mapped&feature=${record.id}#seafloor-mapped-${line ? "survey" : "outline"}`;
    mappedLink.textContent = line ? "Open line sections" : mapped.limit ? "Open outline coverage" : "Open depth and slope map";
    if (line) metrics.push(["Sections with depths on both sides", `${mapped.paired_flanks} of ${mapped.sections}`]);
    else {
      metrics.push(["Distinct submerged cells in outline survey", number(mapped.wet_native_count)]);
      if (!mapped.limit) metrics.push(["Median depth inside mapped outline", `${number(mapped.median_depth_m)} m`]);
    }
  }
  get("inventory-metrics").replaceChildren(...metrics.flatMap(([term, value]) => [textElement("dt", term), textElement("dd", value)]));
  const limit = get("inventory-limit");
  const depthCheck = record.reported.depth_check;
  const notes = [record.geometry_issue && `Source geometry requires review. ${record.geometry_issue}.`,
    depthCheck === "reversed_depths" && "The reported minimum depth exceeds the reported maximum. The source values are shown unchanged.",
    depthCheck === "different_relief" && `The reported depth range spans ${number(record.reported.max_depth_m - record.reported.min_depth_m)} m. The gazetteer reports a different relief. Both values are retained.`,
    coverageChecks.unit(record) && "The source unit is ambiguous. Its original symbol is preserved without a conversion.",
    record.profile_limit && `Feature-specific survey — ${record.profile_limit}`,
    mapped?.limit && mapped.limit !== record.profile_limit && `Supplementary survey — ${mapped.limit}`].filter(Boolean);
  limit.hidden = !notes.length;
  limit.textContent = notes.join(" ");
  const profile = get("inventory-profile");
  profile.hidden = !record.atlas_type;
  if (record.atlas_type) {
    const query = record.atlas_type === "trench" ? `trench=${record.id}` : `type=${record.atlas_type}&feature=${record.id}`;
    const measured = record.status === "profiled";
    const pages = {
      basin: [`basins.html?feature=${record.id}`, "#basin-distribution"],
      bank: [`basins.html?type=bank&feature=${record.id}`, "#bank-distribution"],
      shoal: [`basins.html?type=shoal&feature=${record.id}${measured ? "&shallow=50" : ""}`, "#shoal-outline"],
      ridge: [`ridges.html?feature=${record.id}`, "#ridge-survey"],
      "fracture-zone": [`ridges.html?type=fracture-zone&feature=${record.id}`, "#fracture-survey"],
      valleys: [`ridges.html?type=valleys&feature=${record.id}`, "#valleys-survey"],
      "valleys-outline": [`basins.html?type=valleys&feature=${record.id}&floor=50`, "#valleys-outline"],
      rift: [`ridges.html?type=rift&feature=${record.id}`, "#rift-survey"],
      valley: [`ridges.html?type=valley&feature=${record.id}`, "#valley-survey"],
      "valley-outline": [`basins.html?type=valley&feature=${record.id}`, "#valley-outline"],
      escarpment: [`ridges.html?type=escarpment&feature=${record.id}`, "#escarpment-survey"],
      "escarpment-outline": [`basins.html?type=escarpment&feature=${record.id}`, "#escarpment-outline"],
      ridges: [`ridges.html?type=ridges&feature=${record.id}`, "#ridges-survey"],
      "ridges-outline": [`basins.html?type=ridges&feature=${record.id}&layer=slope`, "#ridges-outline"],
      levee: [`ridges.html?type=levee&feature=${record.id}`, "#levee-survey"],
      spur: [`ridges.html?type=spur&feature=${record.id}`, "#spur-survey"],
      "spur-outline": [`basins.html?type=spur&feature=${record.id}`, "#spur-outline"],
      rise: [`ridges.html?type=rise&feature=${record.id}`, "#rise-survey"],
      "rise-outline": [`basins.html?type=rise&feature=${record.id}`, "#rise-outline"],
      seamounts: [`ridges.html?type=seamounts&feature=${record.id}`, "#seamounts-survey"],
      "seamounts-outline": [`basins.html?type=seamounts&feature=${record.id}`, "#seamounts-outline"],
      terrace: [`ridges.html?type=terrace&feature=${record.id}`, "#terrace-survey"],
      "terrace-outline": [`basins.html?type=terrace&feature=${record.id}`, "#terrace-outline"],
      "sea-channel": [`ridges.html?type=sea-channel&feature=${record.id}`, "#sea-channel-survey"],
      channel: [`ridges.html?type=channel&feature=${record.id}`, "#channel-survey"],
      plateau: [`ridges.html?type=plateau&feature=${record.id}`, "#plateau-survey"],
      "plateau-outline": [`basins.html?type=plateau&feature=${record.id}&top=500`, "#plateau-outline"],
      "abyssal-plain": [`ridges.html?type=abyssal-plain&feature=${record.id}`, "#abyssal-plain-survey"],
      "abyssal-plain-outline": [`basins.html?type=abyssal-plain&feature=${record.id}&layer=slope`, "#abyssal-plain-outline"],
      reef: [`ridges.html?type=reef&feature=${record.id}`, "#reef-survey"],
      "reef-outline": [`basins.html?type=reef&feature=${record.id}${measured ? "&shallow=20" : ""}`, "#reef-outline"],
      banks: [`ridges.html?type=banks&feature=${record.id}`, "#banks-survey"],
      "banks-outline": [`basins.html?type=banks&feature=${record.id}${measured ? "&shallow=200" : ""}`, "#banks-outline"],
      reefs: [`ridges.html?type=reefs&feature=${record.id}`, "#reefs-survey"],
      "reefs-outline": [`basins.html?type=reefs&feature=${record.id}${measured ? "&shallow=20" : ""}`, "#reefs-outline"],
      hills: [`ridges.html?type=hills&feature=${record.id}`, "#hills-survey"],
      "hills-outline": [`basins.html?type=hills&feature=${record.id}&layer=relief`, "#hills-outline"],
      fan: [`ridges.html?type=fan&feature=${record.id}`, "#fan-survey"],
      "fan-outline": [`basins.html?type=fan&feature=${record.id}&layer=slope`, "#fan-outline"],
      hole: [`ridges.html?type=hole&feature=${record.id}`, "#hole-survey"],
      "hole-outline": [`basins.html?type=hole&feature=${record.id}&floor=50`, "#hole-outline"],
      gap: [`ridges.html?type=gap&feature=${record.id}`, "#gap-survey"],
      "gap-outline": [`basins.html?type=gap&feature=${record.id}&layer=passage`, "#gap-outline"],
      canyons: [`ridges.html?type=canyons&feature=${record.id}`, "#canyons-survey"],
      "canyons-outline": [`basins.html?type=canyons&feature=${record.id}&layer=slope`, "#canyons-outline"],
      shelf: [`ridges.html?type=shelf&feature=${record.id}`, "#shelf-survey"],
      "shelf-outline": [`basins.html?type=shelf&feature=${record.id}&top=200`, "#shelf-outline"],
      slope: [`ridges.html?type=slope&feature=${record.id}`, "#slope-survey"],
      "slope-outline": [`basins.html?type=slope&feature=${record.id}&layer=slope`, "#slope-outline"],
      knolls: [`ridges.html?type=knolls&feature=${record.id}`, "#knolls-survey"],
      "knolls-outline": [`basins.html?type=knolls&feature=${record.id}&layer=caps`, "#knolls-outline"],
      "seamount-chain": [`ridges.html?type=seamount-chain&feature=${record.id}`, "#seamount-chain-survey"],
      "seamount-chain-outline": [`basins.html?type=seamount-chain&feature=${record.id}&layer=relief`, "#seamount-chain-outline"],
      passage: [`ridges.html?type=passage&feature=${record.id}`, "#passage-survey"],
      "passage-corridor": [`basins.html?type=passage&feature=${record.id}&layer=passage`, "#passage-corridor"],
      saddle: [`basins.html?type=saddle&feature=${record.id}`, "#saddle-survey"],
      guyots: [`basins.html?type=guyots&feature=${record.id}${measured ? "&layer=caps" : ""}`, "#guyots-outline"],
      plain: [`basins.html?type=plain&feature=${record.id}${measured ? "&layer=slope&max=0.25" : ""}`, "#plain-outline"],
      "seamount-province": [`basins.html?type=seamount-province&feature=${record.id}${measured ? "&layer=relief" : ""}`, "#seamount-province-outline"],
      caldera: [`basins.html?type=caldera&feature=${record.id}`, "#caldera-outline"],
    };
    const special = pages[record.atlas_type];
    const coverageMap = ["reef-outline", "reefs-outline", "banks-outline", "shoal"].includes(record.atlas_type) && record.status === "profile_coverage_gap";
    profile.href = special ? special[0] + (measured || coverageMap ? special[1] : "")
      : `seafloor.html?${query}#${measured ? "trench-profile" : "trench-map"}`;
    const area = ["basin", "bank", "shoal", "saddle", "caldera", "guyots", "plain", "seamount-province", "passage-corridor"].includes(record.atlas_type) || record.atlas_type?.endsWith("-outline");
    profile.textContent = measured ? (record.atlas_type === "saddle" ? "Open saddle survey" : area ? "Open depth distribution" : "Open measured profile")
      : coverageMap ? "Open grid coverage map" : "Open atlas record";
  }
  get("inventory-gazetteer").href = `https://www.ngdc.noaa.gov/gazetteer/api/v1/feature/${record.id}`;
  describeNaming(record);
  describeNeighbours(record);
  get("inventory-record").hidden = false;
  localTerrain.show(record, displayName(record), onChange, params).then(() => {
    if (params && ["#inventory-naming", "#inventory-nearby", "#inventory-evidence"].includes(location.hash)) {
      get(location.hash.slice(1)).scrollIntoView();
    }
  });
  if (moveFocus) {
    const focus = get("inventory-field").value ? get("inventory-naming-title") : heading;
    focus.tabIndex = -1;
    focus.focus();
  }
}

function saveCsv(link, columns, rows) {
  if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
  const text = [columns, ...rows].map((row) => row.map((value) => {
    const cell = String(value ?? "");
    return /[",\r\n]/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell;
  }).join(",")).join("\n") + "\n";
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
}

function exportSizes(records) {
  const columns = ["gebco_id", "gebco_state_id", "specific_name", "generic_term", "quantity", "scope", "qualifier",
    "value", "range_to", "unit", "unit_unclear", "value_km", "range_to_km", "original_dimensions"];
  const rows = records.flatMap((r) => (r.reported.sizes ?? []).map((s) => [r.id, r.state_id, r.name, r.type,
    s.kind, s.scope, s.qualifier, s.value, s.range_to, s.unit, Boolean(s.unit_unclear),
    km(s.value, s.unit), km(s.range_to, s.unit), r.reported.dimensions]));
  saveCsv(get("inventory-sizes-csv"), columns, rows);
}

function exportCsv(records) {
  const columns = ["gebco_id", "gebco_state_id", "specific_name", "generic_term", "longitude", "latitude", "grid_row", "grid_column", "locator_elevation_m",
    "locator_depth_m", "gebco_tid", "mapped_line_km", "outline_area_km2", "outline_span_km", "outline_width_km", "geometry_issue", "reported_min_depth_m", "reported_max_depth_m",
    "reported_relief_m", "reported_dimensions", "profile_status", "profile_limit", "survey_scope", "mapped_survey", "mapped_limit",
    "mapped_sections", "mapped_paired_flanks", "outline_wet_native_cells", "outline_median_depth_m",
    "local_grid", "local_supported_positions", "local_distinct_cells", "local_ew_positions", "local_sn_positions",
    "local_min_depth_m", "local_depth_p10_m", "local_median_depth_m", "local_depth_p90_m", "local_max_depth_m",
    "bed_at_locator_m", "local_min_bed_elevation_m", "local_bed_elevation_p10_m", "local_median_bed_elevation_m",
    "local_bed_elevation_p90_m", "local_max_bed_elevation_m", "local_median_slope_deg", "local_slope_count",
    "local_extremum_status", "local_kind", "local_east_km", "local_north_km", "local_extremum_depth_m", "local_four_flank_relief_m",
    ...[25, 50, 100, 250, 500, 1000].flatMap((height) => [`local_ew_width_offset_${height}m_km`, `local_sn_width_offset_${height}m_km`]),
    "local_plane_offset_m", "local_patch_status", "local_patch_area_km2", "local_patch_volume_km3",
    "local_patch_span_km", "local_patch_width_km",
    "local_direct_source_cells",
    ...[10, 20, 50, 100, 200].flatMap((depth) => [`local_positions_shallower_than_${depth}m`,
      `local_ew_width_at_${depth}m_km`, `local_sn_width_at_${depth}m_km`]),
    "name_origin", "discoverer", "discoverer_id", "discovery_year", "discovery_year_zero", "proposer", "proposer_id",
    "proposal_year", "associated_meetings", "gazetteer_notes", "gazetteer_version", "gazetteer_updated",
    "nearest_gebco_id", "nearest_locator_distance_m", "nearest_locator_initial_bearing_deg",
    "reported_depth_check", "reported_dimension_count", "reported_unit_unclear", "local_only_measurement_class",
    "local_extremum_search_radius_km", "wider_basin_search_status", "wider_search_status",
    "shared_extremum_native_cell", "shared_cell_other_locators", "shared_cell_other_extrema",
    "shared_cell_longitude", "shared_cell_latitude", "shared_cell_approx_distance_from_locator_km"];
  const sharedLocationRow = (record) => {
    const location = sharedCellLocation(record);
    return location ? [...location.cell.map((value) => Number(value.toFixed(7))),
      Number(location.distanceKm.toFixed(3))] : [null, null, null];
  };
  const terrainRow = ({ terrain: t, mapped_survey: m }) => {
    const e = t.extremum;
    const empty = Array(5).fill(null);
    return [m?.kind, m?.limit, m?.sections, m?.paired_flanks, m?.wet_native_count, m?.median_depth_m,
      t.grid, t.positions, t.distinct_cells, ...t.section_counts, ...(t.depth_m ?? empty), t.bed_at_locator_m,
      ...(t.bed_elevation_m ?? empty), t.median_slope_deg, t.slope_count, e?.status, e?.kind,
      e?.position ? (e.position[0] - 48) / 2 : null, e?.position ? (48 - e.position[1]) / 2 : null, e?.depth_m, e?.relief_m,
      ...[25, 50, 100, 250, 500, 1000].flatMap((level) => {
        const pair = e?.widths?.find((width) => width.offset_m === level);
        return [pair?.ew?.[2], pair?.sn?.[2]];
      }), e?.plane_m, e?.patch?.status, e?.patch?.area_km2, e?.patch?.volume_km3, e?.patch?.span_km, e?.patch?.width_km,
      t.direct_cells,
      ...[10, 20, 50, 100, 200].flatMap((depth) => {
        const span = t.shallow_spans?.find((w) => w.level_m === depth);
        return [span?.positions_shallower, span?.ew?.[2], span?.sn?.[2]];
      })];
  };
  const rows = records.map((r) => [r.id, r.state_id, r.name, r.type, ...r.locator, r.locator_sample.row, r.locator_sample.column, r.locator_sample.elevation_m,
    r.locator_sample.depth_m, r.locator_sample.tid, r.reference_line_km, r.outline_area_km2, r.outline_span_km, r.outline_width_km, r.geometry_issue, r.reported.min_depth_m,
    r.reported.max_depth_m, r.reported.relief_m, r.reported.dimensions, r.status, r.profile_limit, r.coverage, ...terrainRow(r),
    r.naming.origin, r.naming.discoverer, r.naming.discoverer_id, r.naming.discovery_year, r.naming.discovery_year_zero,
    r.naming.proposer, r.naming.proposer_id, r.naming.proposal_year, r.naming.meetings.join(" | "), r.naming.notes,
    r.naming.version, r.naming.updated, ...r.nearest[0], r.reported.depth_check, r.reported.sizes?.length, coverageChecks.unit(r),
    localMeasurementClass(r), r.terrain.extremum?.status === "resolved" ? (r.terrain.extremum.core_radius_km ?? 4) : null,
    r.type === "Basin" ? r.terrain.wider_search_status : null, r.terrain.wider_search_status,
    r.terrain.shared_extremum_cell?.native_cell.join(":"), r.terrain.shared_extremum_cell?.other_locators.join("|"),
    r.terrain.shared_extremum_cell?.other_extrema.join("|"), ...sharedLocationRow(r)]);
  saveCsv(get("inventory-csv"), columns, rows);
}

async function load() {
  try {
    const response = await fetch("seafloor-inventory.json");
    if (!response.ok) throw new Error("Could not load inventory");
    const data = await response.json();
    if (data.schema !== "osw.seafloor-inventory.v1" || data.count !== data.records.length
      || data.sources.terrain.count !== data.count) throw new Error("Unexpected inventory schema");
    const records = data.records;
    const search = get("inventory-search");
    const field = get("inventory-field");
    const type = get("inventory-type");
    const coverage = get("inventory-coverage");
    const params = new URLSearchParams(location.search);
    if ([...field.options].some((o) => o.value === params.get("field"))) field.value = params.get("field");
    let entries;
    function indexField() {
      const key = field.value;
      get("inventory-query-label").textContent = key ? field.selectedOptions[0].text : "Name or GEBCO ID";
      entries = records.map((record) => {
        const value = key ? record.naming[key] : displayName(record);
        return { record, text: lookup(Array.isArray(value) ? value.join(" ") : String(value ?? "")) };
      });
    }
    indexField();
    const byType = new Map();
    for (const record of records) {
      recordsById.set(record.id, record);
      if (!recordsByName.has(record.name)) recordsByName.set(record.name, []);
      recordsByName.get(record.name).push(record.id);
      if (!byType.has(record.type)) byType.set(record.type, { specialist: 0, mapped: 0, local: 0, geometry: 0 });
      const counts = byType.get(record.type);
      counts[record.coverage] += 1;
      if (coverageChecks.geometry(record)) counts.geometry += 1;
    }
    const typeRows = get("inventory-type-rows");
    for (const [name, count] of Object.entries(data.types).sort(([a], [b]) => a.localeCompare(b))) {
      type.add(new Option(`${name} (${number(count)})`, name));
      const row = document.createElement("tr");
      const heading = document.createElement("th");
      const link = textElement("a", name);
      link.href = `?type=${encodeURIComponent(name)}`;
      heading.scope = "row";
      heading.append(link);
      const state = byType.get(name);
      row.append(heading, textElement("td", number(count)));
      for (const scope of ["geometry", "specialist", "mapped", "local"]) {
        const cell = textElement("td", "0");
        if (state[scope]) {
          const group = textElement("a", number(state[scope]));
          group.href = `${link.getAttribute("href")}&coverage=${scope}`;
          group.setAttribute("aria-label", `${state[scope]} ${name} · ${statusNames[scope]}`);
          cell.replaceChildren(group);
        }
        row.append(cell);
      }
      typeRows.append(row);
    }
    if (Object.hasOwn(data.types, params.get("type"))) type.value = params.get("type");
    const requested = params.get("coverage");
    if (Object.hasOwn(coverageChecks, requested)) coverage.value = requested;
    if (requested === "profiled") coverage.value = "specialist";
    search.value = params.get("q") || "";
    const feature = params.get("feature");
    let current = /^\d+$/.test(feature) ? Number(feature) : null;
    const problem = get("inventory-problem");
    let page = 0;
    let matches = [];
    const locationMap = createLocationMap({
      params, describe: displayName, coordinates: coordinateLabel, changed: updateAddress,
      choose(id) {
        const index = matches.findIndex((r) => r.id === id);
        if (index < 0) return;
        current = id;
        page = Math.floor(index / pageSize);
        renderResults();
        get("inventory-results").scrollTop = 0;
        describeRecord(matches[index], false, updateAddress);
        updateAddress();
      },
    });

    function updateAddress() {
      problem.hidden = true;
      const query = new URLSearchParams();
      if (field.value) query.set("field", field.value);
      if (type.value) query.set("type", type.value);
      if (coverage.value) query.set("coverage", coverage.value);
      if (search.value.trim()) query.set("q", search.value.trim());
      if (current !== null) query.set("feature", current);
      localTerrain.addParams(query);
      locationMap.addParams(query);
      history.replaceState(null, "", query.size ? `?${query}` : location.pathname);
    }

    function renderResults() {
      const pages = Math.ceil(matches.length / pageSize);
      const results = get("inventory-results");
      const items = matches.slice(page * pageSize, (page + 1) * pageSize).map((record) => {
        const item = document.createElement("li");
        const choice = textElement("button", displayName(record));
        choice.type = "button";
        choice.setAttribute("aria-pressed", String(record.id === current));
        choice.append(textElement("span", `${record.id} · ${coordinateLabel(record.locator)}`));
        choice.onclick = () => {
          current = record.id;
          for (const button of results.querySelectorAll("button")) button.setAttribute("aria-pressed", String(button === choice));
          describeRecord(record, true, updateAddress);
          locationMap.update(matches, current);
          updateAddress();
        };
        item.append(choice);
        return item;
      });
      results.replaceChildren(...items);
      get("inventory-pages").hidden = pages <= 1;
      get("inventory-page").textContent = `Page ${number(page + 1)} of ${number(pages)}`;
      get("inventory-previous").disabled = page === 0;
      get("inventory-next").disabled = page + 1 >= pages;
      locationMap.update(matches, current);
    }

    function filter(remember) {
      const term = lookup(search.value);
      const requestedId = !field.value && /^\d+$/.test(term) ? Number(term) : null;
      const exactMeeting = field.value === "meetings" && /^[a-z]+-\d+(\.\d+)?$/.test(term);
      matches = entries.filter(({ record, text }) => (!type.value || record.type === type.value)
        && (!coverage.value || coverageChecks[coverage.value](record))
        && (exactMeeting ? record.naming.meetings.some((meeting) => lookup(meeting) === term)
          : requestedId === null ? text && text.includes(term) : record.id === requestedId))
        .map(({ record }) => record);
      let index = matches.findIndex((record) => record.id === current);
      if (!remember && feature !== null && index < 0) {
        const excluded = records.find((record) => record.id === current);
        problem.hidden = false;
        if (excluded) {
          const open = textElement("a", "Show this record without filters");
          open.href = `?feature=${excluded.id}#local-terrain`;
          problem.replaceChildren(`${displayName(excluded)} (GEBCO ${current}) is outside these filters. `, open);
        } else {
          problem.textContent = "This GEBCO ID is absent from the pinned snapshot. Choose a result or search for another name or ID.";
        }
      } else if (index < 0 && matches.length) index = 0;
      current = matches[index]?.id ?? null;
      page = Math.floor(Math.max(index, 0) / pageSize);
      get("inventory-record").hidden = current === null;
      if (current !== null) describeRecord(matches[index], false, updateAddress, remember ? null : params);
      else localTerrain.clear();
      get("inventory-matches").textContent = `${number(matches.length)} of ${number(data.count)} records match.`;
      for (const [id, download] of [["inventory-csv", exportCsv], ["inventory-sizes-csv", exportSizes]]) {
        const link = get(id);
        if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
        link.href = "#";
        link.hidden = id === "inventory-sizes-csv" && !matches.some(coverageChecks.sizes);
        link.onclick = () => download(matches);
      }
      renderResults();
      if (remember) updateAddress();
    }

    search.addEventListener("input", () => filter(true));
    field.addEventListener("change", () => {
      search.value = "";
      indexField();
      filter(true);
      search.focus();
    });
    for (const control of [type, coverage]) control.addEventListener("change", () => filter(true));
    function changePage(delta) {
      page += delta;
      const first = matches[page * pageSize];
      current = first.id;
      renderResults();
      get("inventory-results").scrollTop = 0;
      describeRecord(first, false, updateAddress);
      updateAddress();
    }
    get("inventory-previous").onclick = () => changePage(-1);
    get("inventory-next").onclick = () => changePage(1);
    get("inventory-status").textContent = `${number(data.count)} GEBCO records · ${number(Object.keys(data.types).length)} feature types · ${number(data.sources.terrain.count)} local maps · ${number(data.coverage.specialist + data.coverage.mapped)} additional profiles · ${data.snapshot_date} snapshot`;
    get("inventory-types").open = location.hash === "#inventory-types";
    document.querySelector('[href="#inventory-types"]').onclick = () => { get("inventory-types").open = true; };
    filter(false);
    get("inventory").hidden = false;
    if (location.hash === "#inventory-types") get("inventory-types").scrollIntoView();
    if (location.hash === "#inventory-world") get("inventory-world").scrollIntoView();
    if (location.hash === "#local-terrain") {
      get(params.get("through") === "extremum" ? "local-terrain" : "inventory-record").scrollIntoView();
    }
  } catch (error) {
    get("inventory-status").textContent = "The seafloor inventory could not be loaded. Reload the page to try again.";
    console.error(error);
  }
}

load();
