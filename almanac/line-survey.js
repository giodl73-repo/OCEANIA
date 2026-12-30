"use strict";

const get = (id) => document.getElementById(id);
const number = (value, digits = 0) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value);
const measure = (value, unit, digits = 0) => value == null ? "Unavailable" : `${number(value, digits)}${["°", "%"].includes(unit) ? "" : " "}${unit}`;
const normalized = (value) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();
const requestedType = new URLSearchParams(location.search).get("type");
const supplementary = requestedType === "seafloor-mapped";
const fracture = requestedType === "fracture-zone" || supplementary;
const rift = requestedType === "rift";
const valleyGroup = requestedType === "valleys";
const valley = requestedType === "valley" || valleyGroup || rift;
const channelTerm = requestedType === "channel";
const channel = channelTerm || requestedType === "sea-channel";
const hole = requestedType === "hole";
const gap = requestedType === "gap";
const passage = requestedType === "passage";
const floorSurvey = valley || channel || hole || gap || passage;
const floorName = channel ? "channel" : hole ? "hole" : gap ? "gap" : passage ? "passage" : rift ? "rift" : "valley";
const escarpment = requestedType === "escarpment";
const slopeFace = requestedType === "slope";
const faceSurvey = escarpment || slopeFace;
const ridgeGroup = requestedType === "ridges";
const levee = requestedType === "levee";
const spur = requestedType === "spur" || ridgeGroup || levee;
const rise = requestedType === "rise";
const plateau = requestedType === "plateau";
const fan = requestedType === "fan";
const slopeSurvey = requestedType === "abyssal-plain" || fan;
const floorGradeSurvey = channel || gap || passage;
const gradeSurvey = floorGradeSurvey || fan;
const gradeAt = (station) => fan ? station.central_grade : station.floor_grade;
const gradeLabel = fan ? "Median-depth grade" : "Floor grade";
const reefGroup = requestedType === "reefs";
const bankGroup = requestedType === "banks";
const reef = requestedType === "reef" || reefGroup || bankGroup;
const elevationSurvey = rise || plateau;
const hillGroup = requestedType === "hills";
const knollGroup = requestedType === "knolls";
const canyonGroup = requestedType === "canyons";
const chain = requestedType === "seamount-chain";
const groupSurvey = requestedType === "seamounts" || hillGroup || knollGroup || canyonGroup || chain;
const resolvedFeatures = (station) => canyonGroup ? station.floors : station.highs;
const groupFeature = canyonGroup ? "floor" : "high";
const groupDepth = canyonGroup ? "Deepest" : "Shallowest";
const groupWidthDirection = canyonGroup ? "above" : "below";
const groupWidthKey = canyonGroup ? "above_floor_m" : "below_high_m";
const groupCount = canyonGroup ? "floors" : "highs";
const terrace = requestedType === "terrace";
const shelf = requestedType === "shelf";
const flankSurvey = fracture || faceSurvey;
const outlineSurvey = valley || hole || gap || passage || faceSurvey || spur || elevationSurvey || groupSurvey || terrace || shelf || slopeSurvey || reef;
const slug = flankSurvey || outlineSurvey || channel ? requestedType : "ridge";
const { plural, term, initial } = {
  ridge: { plural: "ridges", term: "Ridge", initial: 1990 },
  "fracture-zone": { plural: "fracture zones", term: "Fracture Zone", initial: 1966 },
  "seafloor-mapped": { plural: "reference lines", term: "Feature", initial: 1867 },
  valleys: { plural: "valley groups and sea valleys", term: "Valleys", initial: 6228 },
  rift: { plural: "rifts", term: "Rift", initial: 6077 },
  valley: { plural: "valleys", term: "Valley", initial: 890304 },
  hole: { plural: "holes", term: "Hole", initial: 2727 },
  gap: { plural: "gaps", term: "Gap", initial: 6744 },
  passage: { plural: "passages", term: "Passage", initial: 265 },
  "sea-channel": { plural: "sea channels", term: "Sea Channel", initial: 6676 },
  channel: { plural: "channels", term: "Channel", initial: 6175 },
  escarpment: { plural: "escarpments", term: "Escarpment", initial: 964 },
  slope: { plural: "slopes", term: "Slope", initial: 6215 },
  ridges: { plural: "ridge groups", term: "Ridges", initial: 6754 },
  levee: { plural: "levees", term: "Levee", initial: 349 },
  spur: { plural: "spurs", term: "Spur", initial: 1086 },
  rise: { plural: "rises", term: "Rise", initial: 1783 },
  plateau: { plural: "plateaus", term: "Plateau", initial: 2307 },
  "abyssal-plain": { plural: "abyssal plains", term: "Abyssal Plain", initial: 192 },
  fan: { plural: "fans", term: "Fan", initial: 1408 },
  reef: { plural: "reefs", term: "Reef", initial: 217 },
  banks: { plural: "bank groups", term: "Banks", initial: 112 },
  reefs: { plural: "reef groups", term: "Reefs", initial: 2480 },
  seamounts: { plural: "seamount groups", term: "Seamounts", initial: 434 },
  "seamount-chain": { plural: "seamount chains", term: "Seamount Chain", initial: 903 },
  hills: { plural: "hill groups", term: "Hills", initial: 2723 },
  knolls: { plural: "knoll groups", term: "Knolls", initial: 1382 },
  canyons: { plural: "canyon groups", term: "Canyons", initial: 890141 },
  terrace: { plural: "terraces", term: "Terrace", initial: 286 },
  shelf: { plural: "shelves", term: "Shelf", initial: 3405 },
}[slug];
const defaultMetric = slopeFace ? "drop" : fan ? "grade" : slopeSurvey ? "near" : terrace ? "gentle" : groupSurvey && !chain ? groupCount : flankSurvey ? "contrast" : "depth";
const crestWidthDrops = levee ? [25, 50, 100] : spur ? [100, 250] : [250, 500];
const floorWidths = channel || hole || passage ? [25, 50, 100] : [50, 100, 250];
const floorLabel = `${channel ? "Channel" : term} floor depth`;
const elevationWidths = [250, 500];
const reefDepths = bankGroup ? [50, 100, 200] : [10, 20, 50];
const groupWidths = canyonGroup || knollGroup ? [50, 100] : hillGroup ? [25, 75] : [250, 500];
const groupRelief = groupWidths[1];
const groupWidth = `width${groupRelief}`;
const statuses = {
  supported: floorSurvey ? `Supported ${floorName} floor` : "Supported crest",
  no_submerged_cell: "No submerged grid cell in the search corridor",
  crest_at_corridor_edge: "Shallowest cell reaches the crest corridor edge",
  floor_at_corridor_edge: "Deepest cell reaches the floor search boundary",
  insufficient_valley_relief: "Both flanks did not support 50 m of local relief",
  insufficient_channel_relief: "Both flanks did not support 25 m of local relief",
  insufficient_hole_relief: "Both flanks did not support 25 m of local relief",
  insufficient_gap_relief: "Both flanks did not support 50 m of local relief",
  insufficient_passage_relief: "Both flanks did not support 50 m of local relief",
  insufficient_bilateral_relief: `Both flanks did not support ${levee ? 25 : 100} m of local relief`,
  insufficient_flank_cells: "Too few submerged grid cells on one or both sides",
  insufficient_slope_cells: "The cut has limited submerged coverage",
  insufficient_rise_cells: "Too few submerged grid cells in at least one depth band",
  insufficient_group_cells: "Too few submerged grid cells in the search corridor",
  insufficient_plain_cells: "Too few central depth readings or complete slope intervals",
  insufficient_reef_cells: "Too few distinct submerged grid cells near the mapped line",
  insufficient_terrace_cells: "Too few submerged grid cells near the mapped line to estimate slope",
  insufficient_shelf_cells: "Too few distinct submerged grid cells for a central depth estimate",
  no_gentle_bench: "No gentle span reached the 3 km minimum near the mapped line",
  unresolved_terrace_shoulders: "The cut resolves a gentle span with incomplete bounding slope evidence",
};
const flankMetrics = {
  contrast: { unit: "m", vertical: "B minus A depth", signed: true, value: (station) => station.contrast_m },
  depth: { unit: "m", vertical: "Mapped trace depth", depth: true, value: (station) => station.trace_depth_m },
};
const metrics = reef ? {
  depth: { unit: "m", vertical: "Shallowest corridor depth", depth: true, value: (station) => station.shallowest_depth_m },
  ...Object.fromEntries(reefDepths.map((level) => [`width${level}`, { unit: "km", vertical: "Shallow width",
    value: (station) => station.widths.find((width) => width.depth_m === level)?.width_km }])),
} : slopeSurvey ? {
  near: { unit: "%", vertical: "Near-level slope samples", value: (station) => station.near_level_pct },
  depth: { unit: "m", vertical: "Central median depth", depth: true, value: (station) => station.central_depth_m },
  spread: { unit: "m", vertical: "Central depth spread", value: (station) => station.central_spread_m },
  slope: { unit: "°", vertical: "90th-percentile slope", value: (station) => station.slope_p90_deg },
  ...(fan ? { grade: { unit: "m/km", vertical: gradeLabel, signed: true,
    value: (station) => gradeAt(station)?.m_per_km } } : {}),
} : shelf ? {
  depth: { unit: "m", vertical: "Central median depth", depth: true, value: (station) => station.central_depth_m },
  transition: { unit: "m", vertical: "Transition depth", depth: true, value: (station) => station.transition?.depth_m },
  gentle: { unit: "km", vertical: "Sampled gentle span", value: (station) => station.transition?.gentle_span_km },
} : terrace ? {
  gentle: { unit: "km", vertical: "Sampled gentle span", value: (station) => station.gentle_span?.width_km },
  width: { unit: "km", vertical: "Bounded bench width", value: (station) => station.bench?.width_km },
  depth: { unit: "m", vertical: "Gentle span median depth", depth: true, value: (station) => station.gentle_span?.median_depth_m },
  grade: { unit: "°", vertical: "Gentle span slope", signed: true, value: (station) => station.gentle_span?.grade_deg },
} : groupSurvey ? {
  depth: { unit: "m", vertical: `${groupDepth} corridor depth`, depth: true,
    value: (station) => station.status === "supported" ? station[`${groupDepth.toLowerCase()}_depth_m`] : null },
  [groupCount]: { unit: "count", vertical: `Resolved ${groupCount} per cut`, value: (station) => station.status === "supported" ? resolvedFeatures(station).length : null },
  relief: { unit: "m", vertical: `Relief of ${groupDepth.toLowerCase()} resolved ${groupFeature}`, value: (station) => resolvedFeatures(station)[0]?.relief_m },
  [groupWidth]: { unit: "km", vertical: `Width of ${groupDepth.toLowerCase()} resolved ${groupFeature}`,
    value: (station) => resolvedFeatures(station)[0]?.widths.find((width) => width[groupWidthKey] === groupRelief)?.width_km },
  ...(chain ? { alongWidth: { unit: "km", vertical: "Along-chain width", value: (station) => station.chain_summit?.along_width_km },
    spacing: { unit: "km", vertical: "Along-chain summit spacing", value: (station) => station.chain_summit?.spacing_from_previous_km } } : {}),
} : elevationSurvey ? {
  depth: { unit: "m", vertical: "Central median depth", depth: true, value: (station) => station.central_depth_m },
  relief: { unit: "m", vertical: "Height above shallower flank", signed: true, value: (station) => station.local_relief_m },
  ...(plateau ? { spread: { unit: "m", vertical: "Central depth spread", value: (station) => station.central_spread_m } } : {}),
  ...Object.fromEntries(elevationWidths.map((drop) => [`width${drop}`, { unit: "km", vertical: "Width",
    value: (station) => station.widths.find((width) => width.below_central_m === drop)?.width_km }])),
} : faceSurvey ? {
  ...(slopeFace ? { drop: { unit: "m", vertical: "Depth increase on descent", value: (station) => station.slope?.depth_change_m },
    length: { unit: "km", vertical: "Descent length", value: (station) => station.slope?.length_km } } : {}),
  ...flankMetrics,
  slope: { unit: "°", vertical: slopeFace ? "Mean descent angle" : "Steepest 2 km slope", value: (station) => station.slope?.angle_deg },
} : fracture ? {
  ...flankMetrics,
  relief: { unit: "m", vertical: "Trough relief", value: (station) => station.trough?.relief_m },
  width100: { unit: "km", vertical: "Trough width", value: (station) => station.trough?.widths.find((width) => width.height_m === 100)?.width_km },
  width250: { unit: "km", vertical: "Trough width", value: (station) => station.trough?.widths.find((width) => width.height_m === 250)?.width_km },
} : floorSurvey ? {
  depth: { unit: "m", vertical: floorLabel, depth: true, value: (station) => station.status === "supported" ? station.floor_depth_m : null },
  relief: { unit: "m", vertical: "Local relief", value: (station) => station.local_relief_m },
  ...Object.fromEntries(floorWidths.map((height) => [`width${height}`, { unit: "km", vertical: "Width",
    value: (station) => station.widths.find((width) => width.height_m === height)?.width_km }])),
  ...(floorGradeSurvey ? { grade: { unit: "m/km", vertical: `Along-${floorName} floor grade`, signed: true,
    value: (station) => station.floor_grade?.m_per_km } } : {}),
} : {
  depth: { unit: "m", vertical: "Crest depth", depth: true, value: (station) => station.status === "supported" ? station.crest_depth_m : null },
  relief: { unit: "m", vertical: "Local relief", value: (station) => station.local_relief_m },
  ...Object.fromEntries(crestWidthDrops.map((drop) => [`width${drop}`, { unit: "km", vertical: "Width",
    value: (station) => station.widths.find((width) => width.below_crest_m === drop)?.width_km }])),
};

function configureFloorSurvey() {
  const name = floorName;
  const title = channelTerm ? "Channels" : channel ? "Sea channels" : hole ? "Submarine holes" : gap ? "Seafloor gaps" : passage ? "Submarine passages" : rift ? "Submarine rifts" : valleyGroup ? "Valley groups and sea valleys" : "Valleys";
  document.title = `${channel && !channelTerm ? "Sea Channels" : title} · Ocean States of the World`;
  get("main").classList.add("valley-survey");
  const labels = {
    "ridge-skip": `Skip to the ${name} atlas`, "ridge-page-title": title,
    "ridge-lead": channel ? "Follow a mapped deep-sea channel and compare the floor depth, width, relief, and grade along its route."
      : `Follow a mapped ${name} line and compare floor depth, width, and relief from one section to the next.`,
    "ridge-status": `Loading ${name} measurements…`, "ridge-selector-label": channel && !channelTerm ? "Sea channel" : term,
    "ridge-link": `Link to this ${name}`, "ridge-survey-title": `Along the ${name}`,
    "ridge-map-caption": floorGradeSurvey ? "Teal traces the mapped line. Cyan stations deepen from the previous cut, and pink stations get shallower. Gold marks the selected cut and floor, and a gold ring marks the previous cut used to calculate grade."
      : `Teal marks the gazetteer line. The dashed outline appears where available. Gold marks the selected cut and any supported ${name} floor.`,
    "ridge-cross-caption": "Zero marks the mapped line. The central shading marks the floor search. The outer bands show where the flank medians are measured when a floor is supported. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${name} (CSV)`, "ridge-table-label": `Browse the along-${name} measurements`,
    "ridge-download": `Download ${name} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${valleyGroup ? "valley-groups" : plural.replaceAll(" ", "-")}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${name} and survey stations`);
  get("ridge-map-extent").options[0].textContent = `Whole ${name}`;
  if (hole || gap || passage || valleyGroup) {
    get("ridge-area-atlas").textContent = gap ? "Gap passage maps" : passage ? "Passage corridor maps" : valleyGroup ? "Valley floor maps" : "Hole floor maps";
    get("ridge-area-atlas").href = `basins.html?type=${slug}`;
    get("ridge-area-atlas").hidden = false;
  }
  if (channel) {
    get("ridge-area-atlas").textContent = channelTerm ? "Sea-channel atlas" : "Channel records";
    get("ridge-area-atlas").href = channelTerm ? "ridges.html?type=sea-channel" : "ridges.html?type=channel";
    get("ridge-area-atlas").hidden = false;
  }
  const filter = get("ridge-coverage");
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = `With a supported ${name} floor`;
  filter.querySelector('[value="limited"]').textContent = "No supported floor in line survey";
  filter.querySelector('[value="gazetteer"]').textContent = "Gazetteer record without a mapped line";
  if (!rift) filter.add(channel ? new Option("With along-channel grade", "grade") : new Option(passage ? "With a corridor map" : "With a mapped outline", "outline"),
    filter.querySelector('[value="gazetteer"]'));
  if (gap || passage) filter.add(new Option(`With along-${name} grade`, "grade"), filter.querySelector('[value="gazetteer"]'));
  get("ridge-metric").replaceChildren(new Option(floorLabel, "depth"), new Option("Local relief", "relief"),
    ...floorWidths.map((height) => new Option(`Width ${height} m above floor`, `width${height}`)),
    ...(floorGradeSurvey ? [new Option(metrics.grade.vertical, "grade")] : []));
  tableHead(["Part", "Distance along line", "Floor depth", "Local relief", ...floorWidths.map((height) => `Width at ${height} m`),
    ...(floorGradeSurvey ? ["Floor grade from previous cut"] : []), "Coverage"]);
}

function tableHead(labels) {
  get("ridge-table-head").replaceChildren(...labels.map((text) => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = text;
    return cell;
  }));
}

function configure() {
  if (reef) return configureReef();
  if (shelf) return configureShelf();
  if (slopeSurvey) return configureSlopeSurvey();
  if (terrace) return configureTerrace();
  if (groupSurvey) return configureGroup();
  if (elevationSurvey) return configureElevationSurvey();
  if (spur) return configureSpur();
  if (faceSurvey) return configureFaceSurvey();
  if (floorSurvey) return configureFloorSurvey();
  if (!fracture) return;
  const title = supplementary ? "Seafloor reference lines" : "Fracture zones";
  const label = supplementary ? "reference line" : "fracture zone";
  document.title = `${title} · Ocean States of the World`;
  get("main").classList.add("fracture-survey");
  const labels = {
    "ridge-skip": `Skip to the ${label} atlas`, "ridge-page-title": title,
    "ridge-lead": "Follow a gazetteer trace and compare depth across its two sides, from one section to the next.",
    "ridge-status": `Loading ${label} measurements…`, "ridge-selector-label": supplementary ? "Named feature" : "Fracture zone",
    "ridge-link": `Link to this ${label}`, "ridge-survey-title": `Along the ${label}`,
    "ridge-map-caption": "Teal marks the gazetteer line. Cyan dots mark a deeper B side and pink dots mark a deeper A side. Gold marks the selected cut and any supported trough floor.",
    "ridge-cross-caption": "Zero marks the mapped line, with side A at negative offsets and side B at positive offsets. White dashes show the side medians. Trough relief uses distances from the trough floor. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${label} (CSV)`,
    "ridge-table-label": "Browse the measurements along the trace",
    "ridge-download": `Download ${label} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${supplementary ? "supplementary-mapped-surveys" : "fracture-zones"}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${label} and survey stations`);
  get("ridge-map-extent").options[0].textContent = "Whole trace";
  const filter = get("ridge-coverage");
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = "With depths on both sides";
  filter.querySelector('[value="limited"]').textContent = "No supported flank comparison";
  filter.add(new Option("At least one 250 m depth contrast", "contrast"), filter.querySelector('[value="gazetteer"]'));
  if (supplementary) {
    get("ridge-lead").textContent = "Compare depth on opposite sides of mapped lines across basins, banks and other features. A trough along a cut can belong to adjacent terrain.";
    get("ridge-area-atlas").textContent = "Seafloor outlines";
    get("ridge-area-atlas").href = "basins.html?type=seafloor-mapped";
    get("ridge-area-atlas").hidden = false;
    filter.querySelector('[value="gazetteer"]').remove();
  }
  get("ridge-metric").replaceChildren(...[["contrast", "B minus A depth"], ["depth", "Depth at mapped trace"],
    ["relief", "Local trough relief"], ["width100", "Trough width 100 m above floor"], ["width250", "Trough width 250 m above floor"]]
    .map(([value, text]) => new Option(text, value)));
  tableHead(["Part", "Distance along line", "Trace depth", "B minus A depth", "Trough relief",
    "Trough width at 100 m", "Trough width at 250 m", "Coverage"]);
}

function configureReef() {
  const title = bankGroup ? "Bank groups" : reefGroup ? "Reef groups" : "Reefs";
  const name = bankGroup ? "bank group" : reefGroup ? "reef group" : "reef";
  document.title = `${title} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${name} atlas`, "ridge-page-title": title,
    "ridge-lead": "Explore shallow seabed near mapped lines and see where the GEBCO grid supports depth or width measurements.",
    "ridge-status": "Loading reef measurements…", "ridge-selector-label": bankGroup ? "Bank group" : reefGroup ? "Reef group" : "Reef",
    "ridge-link": `Link to this ${name}`, "ridge-survey-title": "Along the mapped line",
    "ridge-map-caption": "Teal traces the mapped line. Gold marks the selected cut and the shallowest eligible cell found near the line.",
    "ridge-cross-caption": "Zero marks the mapped line. The central shading marks the shallowest-depth search. Gold lines show resolved spans around the mapped line at the selected reference depths. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${name} (CSV)`, "ridge-table-label": "Browse the cross-section measurements",
    "ridge-download": `Download ${name} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${bankGroup ? "bank-groups" : reefGroup ? "reef-groups" : "reefs"}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", "Mapped reef and survey stations");
  get("ridge-map-extent").options[0].textContent = "Whole line";
  get("ridge-area-atlas").textContent = bankGroup ? "Bank group outline maps" : reefGroup ? "Reef group outline maps" : "Reef outline maps";
  get("ridge-area-atlas").href = `basins.html?type=${slug}`;
  get("ridge-area-atlas").hidden = false;
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = "With supported cross-sections";
  filter.querySelector('[value="limited"]').textContent = "Insufficient cut coverage";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(new Option("Shallowest corridor depth", "depth"),
    ...reefDepths.map((level) => new Option(`Span at or shallower than ${level} m`, `width${level}`)));
  tableHead(["Part", "Distance along line", "Shallowest corridor depth", "Depth at mapped line", ...reefDepths.map((level) => `Span at ${level} m`), "Coverage"]);
}

function configureSlopeSurvey() {
  const name = fan ? "fan" : "plain";
  const label = fan ? "Fan" : "Abyssal plain";
  const title = fan ? "Submarine fans" : "Abyssal plains";
  document.title = `${fan ? "Submarine Fans" : "Abyssal Plains"} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${label.toLowerCase()} atlas`, "ridge-page-title": title,
    "ridge-lead": fan ? "Compare the grade along a mapped fan line with the slopes across it."
      : "Measure how level the deep seabed is along mapped lines and see where the floor becomes steeper.",
    "ridge-status": `Loading ${label.toLowerCase()} measurements…`, "ridge-selector-label": label,
    "ridge-link": `Link to this ${name}`, "ridge-survey-title": fan ? "Along the mapped fan line" : "Along the abyssal plain",
    "ridge-map-caption": fan
      ? "Teal traces the mapped line. Cyan stations deepen from the previous cut, and pink stations get shallower. A gold ring marks the previous cut used for the selected grade."
      : "Teal traces the mapped line. Gold marks the selected cut. In the selected-section view, gold shows where the cut is near-level.",
    "ridge-cross-caption": "Zero marks the mapped line. Shading shows the central measurement band. Gold marks the centres of 4 km intervals with an endpoint grade of 0.1° or less. The dashed line shows the median depth. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${name} (CSV)`, "ridge-table-label": `Browse the measurements along the ${name}`,
    "ridge-download": `Download ${label.toLowerCase()} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${plural.replaceAll(" ", "-")}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${label.toLowerCase()} and survey stations`);
  get("ridge-map-extent").options[0].textContent = "Whole line";
  get("ridge-area-atlas").textContent = `${label} slope maps`;
  get("ridge-area-atlas").href = `basins.html?type=${slug}`;
  get("ridge-area-atlas").hidden = false;
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = "With supported depth and slope";
  filter.querySelector('[value="limited"]').textContent = "Insufficient cut coverage";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(...Object.entries(metrics).map(([key, metric]) => new Option(metric.vertical, key)));
  tableHead(["Part", "Distance along line", "Median depth", "Middle 80% depth spread", "Near-level samples", "90th-percentile slope",
    ...(fan ? ["Median-depth grade from previous cut"] : []), "Coverage"]);
}

function configureShelf() {
  document.title = "Shelves · Ocean States of the World";
  const labels = {
    "ridge-skip": "Skip to the shelf atlas", "ridge-page-title": "Shelves",
    "ridge-lead": "Compare depth and gentle spans across named shelves and find where a cut shows sustained steepening into deeper water.",
    "ridge-status": "Loading shelf measurements…", "ridge-selector-label": "Shelf",
    "ridge-link": "Link to this shelf", "ridge-survey-title": "Along the mapped shelf line",
    "ridge-map-caption": "Teal marks the mapped line. On the selected cut, pink marks the sampled gentle span and gold marks the transition to steeper terrain.",
    "ridge-cross-caption": "Zero marks the mapped line. The shading shows the transition search. Pink traces the sampled gentle span. Gold marks the transition when it is resolved. A is left and B is right. The vertical scale is enlarged.",
    "ridge-along-caption": "Distances follow the mapped line. Transition depth is shown where the cut meets the steepening criteria.",
    "ridge-survey-csv": "Download all stations for this shelf (CSV)", "ridge-table-label": "Browse the measurements along the shelf",
    "ridge-download": "Download shelf measurements and source receipt (JSON)",
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = "../research/seafloor-gazetteer-v1.md#shelves";
  get("ridge-download").href = "shelf-data.json";
  get("ridge-map").setAttribute("aria-label", "Mapped shelf and survey stations");
  get("ridge-map-extent").options[0].textContent = "Whole line";
  get("ridge-area-atlas").textContent = "Shelf depth and slope maps";
  get("ridge-area-atlas").href = "basins.html?type=shelf";
  get("ridge-area-atlas").hidden = false;
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = "All shelves";
  filter.querySelector('[value="supported"]').textContent = "With a supported depth section";
  filter.add(new Option("With a slope transition", "transition"), gazetteer);
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(...Object.entries(metrics).map(([key, metric]) => new Option(metric.vertical, key)));
  tableHead(["Part", "Distance along line", "Central median depth", "Transition depth", "Sampled gentle span", "Coverage"]);
}

function configureTerrace() {
  document.title = "Terraces · Ocean States of the World";
  const labels = {
    "ridge-skip": "Skip to the terrace atlas", "ridge-page-title": "Terraces",
    "ridge-lead": "Follow gentle benches on the seafloor and measure their width, depth, and the steeper slopes around them.",
    "ridge-status": "Loading terrace measurements…", "ridge-selector-label": "Terrace",
    "ridge-link": "Link to this terrace", "ridge-survey-title": "Along the terrace",
    "ridge-map-caption": "Teal traces the mapped line. The selected-section view shows the gentle span and any resolved bounding slopes in the same colours as the cross-section.",
    "ridge-cross-caption": "Zero marks the mapped line. Gold marks the gentle span of a confirmed bench. A pale dashed line marks a gentle span where both bounding slopes are unresolved. Pink and cyan show the steep slope intervals. The vertical scale is enlarged.",
    "ridge-survey-csv": "Download all stations for this terrace (CSV)", "ridge-table-label": "Browse the along-terrace measurements",
    "ridge-download": "Download terrace measurements and source receipt (JSON)",
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = "../research/seafloor-gazetteer-v1.md#terraces";
  get("ridge-download").href = "terrace-data.json";
  get("ridge-map").setAttribute("aria-label", "Mapped terrace and survey stations");
  get("ridge-map-extent").options[0].textContent = "Whole terrace";
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = "All terraces";
  filter.querySelector('[value="supported"]').textContent = "With a bounded bench";
  filter.querySelector('[value="limited"]').textContent = "No bounded bench along mapped line";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(...Object.entries(metrics).map(([key, metric]) => new Option(metric.vertical, key)));
  tableHead(["Part", "Distance along line", "Median span depth", "Sampled gentle span", "Bounded bench width", "Span slope", "Coverage"]);
}

function configureGroup() {
  const label = chain ? "seamount chain" : canyonGroup ? "canyon group" : knollGroup ? "knoll group" : hillGroup ? "hill group" : "seamount group";
  const title = `${label[0].toUpperCase()}${label.slice(1)}s`;
  document.title = `${title} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${label} atlas`, "ridge-page-title": title,
    "ridge-lead": chain ? "Follow mapped seamount chains and compare the heights, widths, and spacing of the summits resolved by the survey."
      : canyonGroup ? "Compare the depths, widths, and spacing of separate canyon floors resolved on each cut."
      : knollGroup ? "Compare the depth, relief, and widths of highs in named knoll groups. Outline maps show local relief and closed summit caps."
      : hillGroup ? "Compare the relief and widths of seabed highs along mapped hill groups. The outline maps show where separate highs rise above nearby terrain."
      : "Follow the mapped lines of named seamount groups and compare shallow depths, separate highs, and their relief from cut to cut.",
    "ridge-status": `Loading ${label} measurements…`, "ridge-selector-label": title.slice(0, -1),
    "ridge-link": `Link to this ${label}`, "ridge-survey-title": `Along the ${label}`,
    "ridge-map-caption": chain ? "Teal traces the mapped line. Gold circles mark resolved chain summits. A diamond marks each high resolved on the selected cut."
      : `Teal traces the mapped line. Gold marks the selected cut, and diamonds mark the resolved ${groupCount} on that cut.`,
    "ridge-cross-caption": `Zero marks the mapped line. Shading marks the corridor searched for ${groupCount}. Gold shows the resolved ${groupCount} and their widths. The vertical scale is enlarged.`,
    "ridge-survey-csv": chain ? "Download all stations for this chain (CSV)" : "Download all stations for this group (CSV)",
    "ridge-table-label": chain ? "Browse the along-chain measurements" : "Browse the along-group measurements",
    "ridge-download": `Download ${label} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${plural.replaceAll(" ", "-")}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${label} and survey stations`);
  if (hillGroup || knollGroup || canyonGroup || chain) {
    get("ridge-area-atlas").textContent = chain ? "Seamount chain relief maps" : canyonGroup ? "Canyon group slope maps" : knollGroup ? "Knoll group maps" : "Hill group relief maps";
    get("ridge-area-atlas").href = `basins.html?type=${slug}`;
    get("ridge-area-atlas").hidden = false;
  }
  get("ridge-highs").querySelector("summary").textContent = `Browse the resolved ${groupCount} on this section`;
  groupWidths.forEach((height, i) => { get(`ridge-high-width-${i}`).textContent = `Width ${height} m ${groupWidthDirection} ${groupFeature}`; });
  get("ridge-map-extent").options[0].textContent = chain ? "Whole chain" : "Whole group";
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = "With supported cross-sections";
  filter.querySelector('[value="limited"]').textContent = "Insufficient cut coverage";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  if (!hillGroup && !knollGroup) filter.add(new Option(`With several ${groupCount} on one cut`, "multiple"), gazetteer);
  if (chain) filter.add(new Option("With resolved chain summits", "summits"), gazetteer);
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(new Option(metrics[groupCount].vertical, groupCount), new Option(metrics.depth.vertical, "depth"),
    new Option(metrics.relief.vertical, "relief"), new Option(`Width ${groupRelief} m ${groupWidthDirection} ${groupDepth.toLowerCase()} resolved ${groupFeature}`, groupWidth),
    ...(chain ? [new Option(metrics.alongWidth.vertical, "alongWidth"), new Option(metrics.spacing.vertical, "spacing")] : []));
  if (chain) get("ridge-metric").value = defaultMetric;
  tableHead(["Part", "Distance along line", metrics.depth.vertical, `Resolved ${groupCount}`, `Relief of ${groupDepth.toLowerCase()} ${groupFeature}`,
    `Width at ${groupRelief} m`, ...(canyonGroup ? ["Closest floor spacing"] : []),
    ...(chain ? ["Along-chain summit width", "Spacing from previous summit"] : []), "Coverage"]);
}

function configureElevationSurvey() {
  const title = plateau ? "Plateaus" : "Rises";
  document.title = `${title} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${slug} atlas`, "ridge-page-title": title,
    "ridge-lead": plateau ? "Follow the mapped lines of oceanic plateaus. Compare variation across the top with the depth and relief of the adjacent seabed."
      : "Follow broad elevations of the seafloor. Compare central depth with the surrounding flanks and measure how far the raised seabed extends across each section.",
    "ridge-status": `Loading ${slug} measurements…`, "ridge-selector-label": term,
    "ridge-link": `Link to this ${slug}`, "ridge-survey-title": `Along the ${slug}`,
    "ridge-map-caption": "Teal traces the mapped line. Gold marks the selected section. In the selected-section view, pink and cyan show the outer bands and gold shows the central band.",
    "ridge-cross-caption": "Zero marks the mapped line. The coloured bands show where the central and outer medians are measured. Dashed white lines show the medians. Gold shows the resolved widths. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${slug} (CSV)`, "ridge-table-label": `Browse the along-${slug} measurements`,
    "ridge-download": `Download ${slug} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${plural}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${slug} and survey stations`);
  get("ridge-map-extent").options[0].textContent = `Whole ${slug}`;
  get("ridge-area-atlas").hidden = !plateau;
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = "With central and flank depths";
  filter.querySelector('[value="limited"]').textContent = "No supported central and flank comparison";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  filter.add(new Option("With a resolved width", "width"), gazetteer);
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(new Option("Central median depth", "depth"), new Option("Height above shallower flank", "relief"),
    ...(plateau ? [new Option("Central depth spread", "spread")] : []),
    ...elevationWidths.map((drop) => new Option(`Width ${drop} m below central median`, `width${drop}`)));
  tableHead(["Part", "Distance along line", "Central median", "Height above shallower flank", ...elevationWidths.map((drop) => `Width at ${drop} m`),
    ...(plateau ? ["Central depth spread"] : []), "Coverage"]);
}

function configureSpur() {
  const name = levee ? "levee" : ridgeGroup ? "ridge group" : "spur";
  const title = levee ? "Submarine levees" : ridgeGroup ? "Ridge groups" : "Spurs";
  document.title = `${title} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${name} atlas`, "ridge-page-title": title,
    "ridge-lead": levee ? "Follow the mapped levee crests and compare their height and width from cut to cut." : ridgeGroup ? "Compare the crest depth, width, and relief at successive cuts across mapped ridge groups." : "See how crest depth, width, and the drop to each side vary along ridges that branch from larger seafloor features.",
    "ridge-status": `Loading ${name} measurements…`, "ridge-selector-label": levee ? "Levee" : ridgeGroup ? "Ridge group" : "Spur",
    "ridge-link": `Link to this ${name}`, "ridge-survey-title": `Along the ${name}`,
    "ridge-map-caption": "Teal traces the mapped line. Each dot is a sampled section. Gold marks the selected cut and its supported crest.",
    "ridge-cross-caption": "Zero marks the mapped line. A is at negative offsets and B is at positive offsets. The outer bands show where the side medians are measured relative to the crest. Gold marks the crest and the resolved widths. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${name} (CSV)`, "ridge-table-label": "Browse the crest measurements",
    "ridge-download": `Download ${name} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${levee ? "levees" : ridgeGroup ? "ridge-groups" : "spurs"}`;
  get("ridge-download").href = `${slug}-data.json`;
  if (ridgeGroup) {
    get("ridge-area-atlas").textContent = "Ridge group slope maps";
    get("ridge-area-atlas").href = "basins.html?type=ridges";
    get("ridge-area-atlas").hidden = false;
  }
  get("ridge-map").setAttribute("aria-label", `Mapped ${name} and survey stations`);
  get("ridge-map-extent").options[0].textContent = `Whole ${name}`;
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  gazetteer.textContent = "Gazetteer record without a mapped line";
  if (!levee) filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  else gazetteer.remove();
  get("ridge-metric").replaceChildren(new Option("Crest depth", "depth"), new Option("Local relief", "relief"),
    ...crestWidthDrops.map((drop) => new Option(`Width ${drop} m below crest`, `width${drop}`)));
  tableHead(["Part", "Distance along line", "Crest depth", "Local relief", ...crestWidthDrops.map((drop) => `Width at ${drop} m`), "Coverage"]);
}

function configureFaceSurvey() {
  const name = term.toLowerCase();
  const title = slopeFace ? "Slopes" : "Escarpments";
  document.title = `${title} · Ocean States of the World`;
  const labels = {
    "ridge-skip": `Skip to the ${name} atlas`, "ridge-page-title": title,
    "ridge-lead": slopeFace ? "Compare the length, depth change, and steepness of sustained descents across a mapped slope."
      : "Follow a mapped seafloor edge and compare its depth step and steepness at successive cross-sections.",
    "ridge-status": `Loading ${name} measurements…`, "ridge-selector-label": term,
    "ridge-link": `Link to this ${name}`, "ridge-survey-title": slopeFace ? "Along the mapped slope" : "Along the escarpment",
    "ridge-map-caption": slopeFace ? "Teal traces the mapped line. Cyan dots have a deeper B side and pink dots have a deeper A side. Zoom to the section to see the downhill span in gold."
      : "Teal traces the mapped edge. Cyan dots have a deeper B side and pink dots have a deeper A side. Gold marks the selected cut and the middle of any supported slope interval.",
    "ridge-cross-caption": slopeFace ? "Zero marks the mapped line. Dashed white lines show the side medians. Gold traces the supported descent, with a dot at each end. The vertical scale is enlarged."
      : "Zero marks the mapped edge. A is at negative offsets and B is at positive offsets. Dashed white lines show each side’s median depth. Gold marks the steepest supported 2 km slope within the central band. The vertical scale is enlarged.",
    "ridge-survey-csv": `Download all stations for this ${name} (CSV)`, "ridge-table-label": slopeFace ? "Browse the slope measurements" : "Browse the along-edge measurements",
    "ridge-download": `Download ${name} measurements and source receipt (JSON)`,
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("ridge-method").href = `../research/seafloor-gazetteer-v1.md#${plural}`;
  get("ridge-download").href = `${slug}-data.json`;
  get("ridge-map").setAttribute("aria-label", `Mapped ${name} and survey stations`);
  get("ridge-map-extent").options[0].textContent = slopeFace ? "Whole line" : "Whole edge";
  if (slopeFace) {
    get("ridge-area-atlas").textContent = "Slope outline maps";
    get("ridge-area-atlas").href = "basins.html?type=slope";
    get("ridge-area-atlas").hidden = false;
  }
  const filter = get("ridge-coverage");
  const gazetteer = filter.querySelector('[value="gazetteer"]');
  filter.options[0].textContent = `All ${plural}`;
  filter.querySelector('[value="supported"]').textContent = slopeFace ? "With supported cross-sections" : "With depths on both sides";
  filter.querySelector('[value="limited"]').textContent = slopeFace ? "Limited cut coverage" : "No supported flank comparison";
  gazetteer.textContent = "Gazetteer record without a mapped line";
  filter.add(new Option(slopeFace ? "With a sustained descent" : "With a supported slope", "slope"), gazetteer);
  filter.add(new Option("With a mapped outline", "outline"), gazetteer);
  get("ridge-metric").replaceChildren(...Object.entries(metrics).map(([key, metric]) => new Option(metric.vertical, key)));
  tableHead(["Part", "Distance along line", "Trace depth", "B minus A depth", ...(slopeFace ? ["Mean descent angle", "Depth increase", "Descent length"]
    : ["Steepest 2 km slope", "Depth change over 2 km"]), "Coverage"]);
}

function svg(tag, attributes = {}, content) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (content !== undefined) element.textContent = content;
  return element;
}

function facts(container, entries) {
  container.replaceChildren(...entries.map(([label, value]) => {
    const cell = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    cell.append(term, description);
    return cell;
  }));
}

function csv(link, name, headers, rows) {
  if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
  const body = [headers, ...rows].map((row) => row.map((value) => {
    const cell = String(value ?? "");
    return /[",\r\n]/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell;
  }).join(",")).join("\n") + "\n";
  link.href = URL.createObjectURL(new Blob([body], { type: "text/csv;charset=utf-8" }));
  link.download = name;
}

function domain(values, minimumRange, signed) {
  const valid = values.filter((value) => value != null);
  if (!valid.length) return null;
  const min = Math.min(...valid, ...(signed ? [0] : []));
  const max = Math.max(...valid, ...(signed ? [0] : []));
  const raw = Math.max(max - min, minimumRange) / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((unit) => unit * power >= raw) * power;
  const lower = Math.floor((min - .3 * step) / step) * step;
  const bottom = signed ? lower : Math.max(0, lower);
  const top = Math.max(bottom + step, Math.ceil((max + .3 * step) / step) * step);
  return { bottom, top, step };
}

function axes(chart, values, options) {
  chart.replaceChildren();
  const range = domain(values, options.unit === "m" ? 50 : options.unit === "count" ? 4 : 1, options.signed);
  if (!range) {
    chart.append(svg("text", { x: 300, y: 132, "text-anchor": "middle" }, "No supported measurements for this view"));
    return null;
  }
  const { bottom, top, step } = range;
  const { min, max, unit, vertical, depth, label } = options;
  const x = (value) => 83 + (value - min) / (max - min) * 495;
  const y = (value) => 20 + (depth ? (value - bottom) : (top - value)) / (top - bottom) * 184;
  for (let value = bottom; value <= top + step / 10; value += step) {
    chart.append(svg("line", { x1: x(min), x2: x(max), y1: y(value), y2: y(value), class: options.signed && value === 0 ? "survey-zero" : "ridge-grid" }),
      svg("text", { x: 74, y: y(value) + 5, "text-anchor": "end" }, number(value, 2)));
  }
  for (let index = 0; index <= 4; index++) {
    const distance = min + (max - min) * index / 4;
    chart.append(svg("text", { x: x(distance), y: 225, "text-anchor": index === 4 ? "end" : "middle" }, number(distance, 1)));
  }
  chart.append(svg("text", { x: 330, y: 253, "text-anchor": "middle" }, label),
    svg("text", { x: 17, y: 112, "text-anchor": "middle", transform: "rotate(-90 17 112)" }, `${vertical} (${unit})`));
  return { x, y };
}

function trace(chart, values, x, y) {
  let started = false;
  const path = values.map(([distance, value]) => {
    if (value == null) {
      started = false;
      return "";
    }
    const operation = started ? "L" : "M";
    started = true;
    return `${operation}${x(distance)} ${y(value)}`;
  }).join(" ");
  if (path.trim()) chart.append(svg("path", { d: path, class: "ridge-trace" }));
}

function drawAlong(ridge, active, total) {
  const chart = get("ridge-along");
  const key = get("ridge-metric").value;
  const metric = metrics[key];
  if (chain) get("ridge-along-caption").textContent = key === "depth"
    ? "The trace shows the shallowest sampled depth across each cut. Gold circles mark resolved chain summits. A gold bracket shows the selected summit's width along the line."
    : key === "spacing" ? "Spacing follows the mapped line between consecutive resolved summits within a supported line part."
      : "Distances follow the mapped line. Gaps mark unsupported measurements or separate line parts.";
  if (shelf) get("ridge-along-caption").textContent = key === "transition"
    ? "Distances follow the mapped line. Gaps mark cuts without a resolved transition."
    : key === "gentle" ? "Each span is measured along a cut on the gentler side of a resolved transition."
      : "The median uses submerged grid depths within 30 km of the mapped line.";
  if (gradeSurvey) {
    const gradeCaption = fan
      ? "Each point shows the change in central median depth per kilometre from the previous cut. Positive values indicate deepening in the direction of the mapped line. The shaded interval supplies the selected grade."
      : "Each point shows the average floor grade from the previous cut in the same mapped line part. Positive values mean the floor deepens along the mapped direction. The shaded interval supplies the selected grade.";
    get("ridge-along-caption").textContent = key === "grade" ? gradeCaption
      : "Distances follow the mapped line. Gaps mark unsupported measurements or separate line parts.";
  }
  const all = ridge.parts.flatMap(({ stations }) => stations);
  const scale = axes(chart, all.map(metric.value), { min: 0, max: total, ...metric, label: "Distance along mapped line (km)" });
  if (!scale) return;
  const { x, y } = scale;
  const grade = gradeAt(active);
  if (gradeSurvey && key === "grade" && grade) {
    const previous = all[grade.from_section_index];
    chart.prepend(svg("rect", { x: x(previous.distance_km), width: x(active.distance_km) - x(previous.distance_km),
      y: 20, height: 184, fill: "#ffd083", opacity: .18, class: "survey-grade-span" }));
  }
  for (const { stations } of ridge.parts) {
    trace(chart, stations.map((station) => [station.distance_km, metric.value(station)]), x, y);
    for (const station of stations) {
      const value = metric.value(station);
      if (value == null) continue;
      const isSummit = chain && key === "depth" && station.chain_summit;
      const dot = svg("circle", { cx: x(station.distance_km), cy: y(value), r: station === active ? 5.7 : isSummit ? 4.3 : 3.6,
        class: station === active || isSummit ? "ridge-active" : "ridge-point", "data-station": station.section_index,
        ...(isSummit ? { "data-chain-summit": station.section_index } : {}) });
      dot.append(svg("title", {}, `${number(station.distance_km, 1)} km · ${metric.unit === "count" ? number(value) : measure(value, metric.unit, 2)}`));
      chart.append(dot);
    }
  }
  if (chain && key === "depth" && active.chain_summit) {
    const summit = active.chain_summit;
    const partStart = active.distance_km - active.part_distance_km;
    const level = y(summit.depth_m + groupRelief);
    const left = x(partStart + summit.start_km), right = x(partStart + summit.end_km);
    chart.append(svg("path", { d: `M${left} ${level - 3}v6 M${left} ${level}H${right} M${right} ${level - 3}v6`,
      fill: "none", stroke: "#ffd083", "stroke-width": 1.7, "data-chain-span": "along" }));
  }
}

function stationMarker(station) {
  if (reef) return station.shallowest_index;
  if (shelf) return station.transition?.sample_index;
  if (elevationSurvey || groupSurvey || terrace || slopeSurvey) return null;
  if (faceSurvey) return station.slope ? Math.round((station.slope.start_index + station.slope.end_index) / 2) : null;
  if (fracture) return station.trough?.floor_index;
  if (station.status !== "supported") return null;
  return floorSurvey ? station.floor_index : station.crest_index;
}

function terraceSpans(station) {
  const span = station.gentle_span;
  if (!span) return [];
  const spans = [[span.start_index, span.end_index, station.bench ? "#ffd083" : "#dbefee", "Gentle span"]];
  for (const [i, shoulder] of (station.bench?.shoulders ?? []).entries()) {
    spans.push([shoulder.start_index, shoulder.end_index, i === 0 ? "#ffc0db" : "#83e6ec", i === 0 ? "A-side slope" : "B-side slope"]);
  }
  return spans;
}

function drawCross(station, cut, index) {
  const chart = get("ridge-cross");
  const half = index.half_cut_km;
  const offsets = cut.map((_, offset) => -half + offset * index.step_km);
  const scale = axes(chart, cut.map((row) => row[2]), { min: -half, max: half, unit: "m", vertical: "Depth", depth: true,
    label: "Offset from mapped line (km)" });
  if (!scale) return;
  const { x, y } = scale;
  const marker = stationMarker(station);
  if (flankSurvey || elevationSurvey || ((floorSurvey || spur) && marker != null)) {
    const [near, far] = station.flank_band_km;
    const center = flankSurvey || elevationSurvey ? 0 : offsets[marker];
    const depths = floorSurvey ? station.flank_relief_m.map((rise) => station.floor_depth_m - rise)
      : spur ? station.flank_relief_m.map((drop) => station.crest_depth_m + drop) : station.flank_depths_m;
    for (const [from, to, depth, shade] of [[-far, -near, depths[0], "#5b415c"], [near, far, depths[1], "#285b62"]]) {
      chart.prepend(svg("rect", { x: x(center + from), width: x(center + to) - x(center + from), y: 20, height: 184, fill: shade }));
      if (depth != null) chart.append(svg("line", { x1: x(center + from), x2: x(center + to), y1: y(depth), y2: y(depth), class: "survey-flank-median" }));
    }
  }
  if (!fracture) {
    const corridor = reef || groupSurvey || shelf ? station.search_corridor_km : terrace ? station.bench_corridor_km : elevationSurvey || slopeSurvey ? station.central_band_km
      : faceSurvey ? station.slope_corridor_km : floorSurvey ? station.floor_corridor_km : station.crest_corridor_km;
    chart.prepend(svg("rect", { x: x(-corridor), width: x(corridor) - x(-corridor), y: 20, height: 184, fill: elevationSurvey ? "#63563d" : "#27545e" }));
    if ((elevationSurvey || slopeSurvey) && station.central_depth_m != null) chart.append(svg("line", { x1: x(-corridor), x2: x(corridor),
      y1: y(station.central_depth_m), y2: y(station.central_depth_m), class: "survey-flank-median" }));
  }
  chart.append(svg("line", { x1: x(0), x2: x(0), y1: 20, y2: 204, stroke: "#bdced0", "stroke-dasharray": "3 3" }));
  trace(chart, cut.map((row, offset) => [offsets[offset], row[2]]), x, y);
  if (slopeSurvey) for (const [start, end] of station.near_level_intervals) {
    if (start === end) chart.append(svg("circle", { cx: x(offsets[start]), cy: 27, r: 1.7, fill: "#ffd083", "data-near-level": "sample" }));
    else chart.append(svg("rect", { x: x(offsets[start]), y: 25.4, width: x(offsets[end]) - x(offsets[start]), height: 3.2,
      rx: 1.6, fill: "#ffd083", "data-near-level": "span" }));
  }
  if (terrace) for (const [start, end, color, label] of terraceSpans(station)) {
    const points = cut.slice(start, end + 1).map((row, position) => `${x(offsets[start + position])},${y(row[2])}`);
    chart.append(svg("polyline", { points: points.join(" "), fill: "none", stroke: color, "stroke-width": 3.5,
      "stroke-linecap": "round", "stroke-dasharray": station.bench ? "none" : "4 3", "data-terrace": label }));
  }
  if (shelf && station.transition) {
    const { gentle_start_index: start, gentle_end_index: end } = station.transition;
    const points = cut.slice(start, end + 1).map((row, i) => `${x(offsets[start + i])},${y(row[2])}`).join(" ");
    chart.append(svg("polyline", { points, fill: "none", stroke: "#ffc0db", "stroke-width": 3.5,
      "stroke-linecap": "round", "data-shelf-span": "gentle" }));
  }
  const widths = groupSurvey ? resolvedFeatures(station).flatMap((feature) => feature.widths) : fracture ? station.trough?.widths ?? [] : station.widths ?? [];
  for (const width of widths) chart.append(svg("line", { x1: x(width.start_km), x2: x(width.end_km),
    y1: y(width.depth_m), y2: y(width.depth_m), class: "ridge-width" }));
  if (groupSurvey) for (const feature of resolvedFeatures(station)) {
    const dot = svg("circle", { cx: x(offsets[feature.sample_index]), cy: y(feature.depth_m), r: 5, class: "ridge-active", [`data-${groupFeature}`]: feature.sample_index });
    dot.append(svg("title", {}, `${measure(feature.depth_m, "m")} deep · ${measure(feature.relief_m, "m", 1)} local relief`));
    chart.append(dot);
  }
  if (station.slope) {
    const { start_index: start, end_index: end } = station.slope;
    const points = cut.slice(start, end + 1).map((row, index) => `${x(offsets[start + index])},${y(row[2])}`);
    const highlight = svg("polyline", { points: points.join(" "), class: "survey-slope" });
    highlight.append(svg("title", {}, `${measure(station.slope.angle_deg, "°", 2)} over ${measure(station.slope.length_km ?? 2, "km")}`));
    chart.append(highlight);
    if (slopeFace) for (const position of [start, end]) {
      chart.append(svg("circle", { cx: x(offsets[position]), cy: y(cut[position][2]), r: 3.7, fill: "#ffd083", stroke: "#123543", "data-slope-end": position }));
    }
  } else if (marker != null) chart.append(svg("circle", { cx: x(offsets[marker]), cy: y(cut[marker][2]), r: 6, class: "ridge-active",
    ...(shelf ? { "data-shelf-transition": marker } : {}) }));
}

function near(longitude, anchor) {
  return anchor + ((longitude - anchor + 180) % 360 + 360) % 360 - 180;
}

function cellPosition([row, column]) {
  return [-180 + (column + .5) / 240, -90 + (row + .5) / 240];
}

function drawMapSpans(chart, project, cut, spans) {
  for (const [first, last, color, name] of spans) {
    const points = cut.slice(first, last + 1).map((cell) => project(cellPosition(cell)).join(",")).join(" ");
    const band = svg("polyline", { points, fill: "none", stroke: color, "stroke-width": 4.5,
      "stroke-linecap": "round", "vector-effect": "non-scaling-stroke", "data-band": name });
    band.append(svg("title", {}, name));
    chart.append(band);
  }
}

function elevationSpans(active, index) {
  const [near, far] = active.flank_band_km;
  const central = active.central_band_km;
  const toIndex = (offset) => (offset + index.half_cut_km) / index.step_km;
  return [[-far, -near, "#ffc0db", "A-side band"], [-central, central, "#ffd083", "Central band"],
    [near, far, "#83e6ec", "B-side band"]].map(([start, end, color, name]) => [toIndex(start), toIndex(end), color, name]);
}

function drawMap(ridge, stations, active, crestCell, cut, index) {
  const chart = get("ridge-map");
  const local = get("ridge-map-extent").value === "section";
  const anchor = local ? active.axis_point[0] : ridge.locator[0];
  const project = ([longitude, latitude]) => [near(longitude, anchor), -latitude];
  const lines = ridge.geometry.flatMap((geometry) => geometry.type === "MultiLineString" ? geometry.coordinates
    : geometry.type === "LineString" ? [geometry.coordinates] : []);
  const projected = lines.map((line) => {
    let previous = anchor;
    return line.map(([longitude, latitude]) => {
      previous = near(longitude, previous);
      return [previous, -latitude];
    });
  });
  const outlines = outlineSurvey ? ridge.geometry.flatMap((geometry) => geometry.type === "MultiPolygon" ? geometry.coordinates.flat()
    : geometry.type === "Polygon" ? geometry.coordinates : []).map((ring) => ring.map(project)) : [];
  const bounds = local ? active.ends.map(project) : [...projected.flat(), ...outlines.flat(), ...active.ends.map(project)];
  const xs = bounds.map(([x]) => x);
  const ys = bounds.map(([, y]) => y);
  const west = Math.min(...xs), east = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys);
  const width = Math.max(outlineSurvey || channel ? .5 : 2, (east - west) * 1.23, (bottom - top) * 2.6);
  const height = width * 286 / 600;
  chart.setAttribute("viewBox", `${(west + east - width) / 2} ${(top + bottom - height) / 2} ${width} ${height}`);
  chart.replaceChildren(...[-540, -180, 180].map((x) => svg("image", { href: "../figures/osw-ocean-relief-gebco-2026.webp", x,
    y: -90, width: 360, height: 180 })));
  for (const ring of outlines) chart.append(svg("polyline", { points: ring.map((point) => point.join(",")).join(" "),
    fill: "none", stroke: "#e7fbf7", "stroke-width": 1.2, "stroke-dasharray": "5 3", "vector-effect": "non-scaling-stroke" }));
  for (const line of projected) chart.append(svg("polyline", { points: line.map((point) => point.join(",")).join(" "),
    fill: "none", stroke: "#a3eee4", "stroke-width": 2, "vector-effect": "non-scaling-stroke" }));
  chart.append(svg("polyline", { points: active.ends.map(project).map((point) => point.join(",")).join(" "),
    fill: "none", stroke: local && (elevationSurvey || terrace || shelf || slopeSurvey || slopeFace) ? "#c1d8db" : "#ffd083", "stroke-width": 2.5, "vector-effect": "non-scaling-stroke" }));
  if (local && elevationSurvey) drawMapSpans(chart, project, cut, elevationSpans(active, index));
  if (local && terrace) drawMapSpans(chart, project, cut, terraceSpans(active));
  if (local && shelf && active.transition) {
    const { gentle_start_index: start, gentle_end_index: end } = active.transition;
    drawMapSpans(chart, project, cut, [[start, end, "#ffc0db", "Sampled gentle span"]]);
  }
  if (local && slopeSurvey) drawMapSpans(chart, project, cut, active.near_level_intervals.filter(([start, end]) => start < end)
    .map(([start, end]) => [start, end, "#ffd083", "Near-level span"]));
  if (local && slopeFace && active.slope) drawMapSpans(chart, project, cut,
    [[active.slope.start_index, active.slope.end_index, "#ffd083", "Sustained descent"]]);
  if (local && (flankSurvey || spur || elevationSurvey || terrace || shelf)) for (const [index, endpoint] of active.ends.entries()) {
    const [x, y] = project(endpoint);
    chart.append(svg("text", { x, y: y - width * .017, fill: "#ffd083", "font-size": width * .028,
      "font-family": "system-ui, sans-serif", "font-weight": 650, "text-anchor": "middle" }, index ? "B" : "A"));
  }
  for (const station of stations) {
    const [cx, cy] = project(station.axis_point);
    const change = gradeSurvey ? gradeAt(station)?.m_per_km : station.contrast_m;
    const color = (flankSurvey || gradeSurvey) && change ? (change > 0 ? "#83e6ec" : "#ffc0db")
      : (station.status === "supported" ? "#e7fbf7" : "#84a2a4");
    if (gradeSurvey && station.section_index === gradeAt(active)?.from_section_index) {
      chart.append(svg("circle", { cx, cy, r: width * .009, fill: "none", stroke: "#ffd083", "stroke-width": 2,
        "vector-effect": "non-scaling-stroke", "data-grade-from": station.section_index }));
    }
    chart.append(svg("circle", { cx, cy, r: width * (station === active ? .010 : .0055), fill: station === active ? "#ffd083" : color,
      stroke: "#123543", "stroke-width": 1,
      "vector-effect": "non-scaling-stroke", "data-station": station.section_index }));
  }
  if (chain && !local) for (const station of stations) {
    const summit = station.chain_summit;
    if (!summit) continue;
    const [cx, cy] = project(cellPosition(summit.native_cell));
    const marker = svg("circle", { cx, cy, r: width * .009, fill: "#ffd083", stroke: "#123543", "stroke-width": 1.4,
      "vector-effect": "non-scaling-stroke", "data-station": station.section_index, "data-chain-summit": station.section_index });
    marker.append(svg("title", {}, `Chain summit at ${measure(station.distance_km, "km", 1)} along the line · ${measure(summit.depth_m, "m")} deep`));
    chart.append(marker);
  }
  const markedCells = groupSurvey ? resolvedFeatures(active).map((feature) => cut[feature.sample_index]) : crestCell ? [crestCell] : [];
  for (const cell of markedCells) {
    const [x, y] = project(cellPosition(cell));
    const radius = width * .0105;
    chart.append(svg("path", { d: `M${x} ${y - radius}l${radius} ${radius} ${-radius} ${radius} ${-radius} ${-radius}Z`,
      fill: "#ffd083", stroke: "#123543", "stroke-width": 1.5, "vector-effect": "non-scaling-stroke" }));
  }
}

function surveyRows(ridge) {
  return ridge.parts.flatMap((part, index) => part.stations.map((station) => [index + 1, station]));
}

function showResolvedFeatures(station, cut, offset) {
  const features = resolvedFeatures(station);
  get("ridge-highs").hidden = !features.length;
  get("ridge-high-rows").replaceChildren(...features.map((feature) => {
    const row = document.createElement("tr");
    for (const value of [measure(offset(feature.sample_index), "km", 1), measure(feature.depth_m, "m"), measure(feature.relief_m, "m", 1),
      ...groupWidths.map((height) => measure(feature.widths.find((width) => width[groupWidthKey] === height)?.width_km, "km", 2)),
      cut[feature.sample_index][3]]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    return row;
  }));
}

async function load() {
  configure();
  const responses = await Promise.all([fetch(`${slug}-data.json`), fetch(`${slug}-sections.json`)]);
  if (responses.some((response) => !response.ok)) throw new Error("Survey data request failed");
  const [index, sections] = await Promise.all(responses.map((response) => response.json()));
  if (index.schema !== `osw.${slug}-gazetteer.v1` || sections.schema !== `osw.${slug}-sections.v1`) throw new Error("Unsupported survey dataset");
  if (supplementary) index.features = index.features.filter((feature) => feature.parts.length);
  const ridges = new Map(index.features.map((ridge) => [String(ridge.id), ridge]));
  const original = new URL(location.href).searchParams;
  const search = get("ridge-search"), filter = get("ridge-coverage"), chooser = get("ridge-select"), stationChooser = get("ridge-station");
  const eligible = { all: () => true, surveyed: (ridge) => ridge.parts.length,
    supported: (ridge) => ridge.coverage.supported, limited: (ridge) => ridge.profile_limit, gazetteer: (ridge) => !ridge.parts.length,
    outline: (feature) => Boolean(feature.bathymetry), slope: (feature) => surveyRows(feature).some(([, station]) => station.slope),
    width: (feature) => surveyRows(feature).some(([, station]) => station.widths?.length),
    transition: (feature) => surveyRows(feature).some(([, station]) => station.transition),
    summits: (feature) => surveyRows(feature).some(([, station]) => station.chain_summit),
    multiple: (feature) => surveyRows(feature).some(([, station]) => resolvedFeatures(station)?.length > 1),
    grade: (feature) => surveyRows(feature).some(([, station]) => station.floor_grade),
    contrast: (feature) => surveyRows(feature).some(([, station]) => Math.abs(station.contrast_m ?? 0) >= 250) };
  if ([...filter.options].some(({ value }) => value === original.get("coverage"))) filter.value = original.get("coverage");
  if (Object.hasOwn(metrics, original.get("metric"))) get("ridge-metric").value = original.get("metric");
  let activeRidge, activeStations;
  const offset = (indexAt) => indexAt == null ? null : indexAt * index.step_km - index.half_cut_km;

  function address() {
    const query = new URLSearchParams({ feature: activeRidge.id });
    if (slug !== "ridge") query.set("type", slug);
    if (activeStations.length) query.set("station", stationChooser.value);
    if (filter.value !== "all") query.set("coverage", filter.value);
    if (get("ridge-metric").value !== defaultMetric) query.set("metric", get("ridge-metric").value);
    return `?${query}`;
  }

  function selectStation(value, remember) {
    const station = activeStations[Number(value)] ?? activeStations[0];
    stationChooser.value = station.section_index;
    const cut = sections.cuts[activeRidge.id][station.section_index];
    const good = station.status === "supported";
    const transition = station.transition;
    const descent = slopeFace ? station.slope : null;
    const reference = floorSurvey ? "floor" : "crest";
    const corridor = floorSurvey ? station.floor_corridor_km : station.crest_corridor_km;
    get("ridge-section-status").textContent = reef
      ? `${number(station.submerged_cell_count)} distinct submerged GEBCO cells fall within ${measure(station.search_corridor_km, "km", 1)} of the mapped line. Each width needs two depth crossings and at least three distinct submerged cells between them.`
      : slopeSurvey
      ? `${good ? `The central band has ${number(station.slope_count)} supported slope estimates` : statuses[station.status]}. Near-level estimates are at or below 0.1° across ${measure(station.slope_span_km, "km")}.`
      : shelf
      ? !good ? statuses[station.status] : transition
        ? `The cut steepens towards side ${transition.deepens_towards}. The pink span follows sampled gentle terrain before the transition.${transition.reaches_coverage_edge ? " It reaches the edge of usable slope samples." : ""}`
        : `The cut supports a central median depth. No transition met the slope criteria within ${station.search_corridor_km} km of the mapped line.`
      : terrace
      ? `${good ? "The bench is bounded by steeper slopes" : statuses[station.status]}.${station.gentle_span?.coverage_edge ? " The gentle span reaches the edge of usable slope samples." : ""}`
      : groupSurvey
      ? `${good ? "Depths are available across the search corridor" : statuses[station.status]}. The search extends ${station.search_corridor_km} km from the mapped line on each side. Resolved ${groupCount} have at least ${groupRelief} m of relief ${canyonGroup ? "below" : "above"} both side medians.`
      : elevationSurvey
      ? `${good ? "Central and flank medians are available" : statuses[station.status]}. The central band extends ${station.central_band_km} km on each side of the line. The flank bands are ${station.flank_band_km.join("–")} km from the line.`
      : slopeFace
      ? descent ? `Gold marks a continuous descent toward side ${descent.deepens_towards}.` : "This cut has no descent that meets the survey criteria."
      : flankSurvey
      ? `${good ? "Both flank depths are available" : statuses[station.status]}. The side medians use cells ${station.flank_band_km.join("–")} km from the mapped line.`
      : `${statuses[station.status]}. The ${reference} search extends ${corridor} km on each side of the line. Flank relief uses cells ${station.flank_band_km.join("–")} km from the ${reference}.`;
    const first = reef ? [["Shallowest corridor depth", measure(station.shallowest_depth_m, "m")], ["Depth at mapped line", measure(station.trace_depth_m, "m")],
      ...reefDepths.map((level) => [`Span at or shallower than ${level} m`, measure(metrics[`width${level}`].value(station), "km", 2)])]
      : slopeSurvey ? [["Central median depth", measure(station.central_depth_m, "m")],
      ["Middle 80% depth spread", measure(station.central_spread_m, "m")],
      ["Near-level samples", measure(station.near_level_pct, "%", 1)],
      ["Longest near-level span", measure(station.longest_near_level_km, "km")],
      ["90th-percentile slope", measure(station.slope_p90_deg, "°", 3)]]
      : shelf ? [["Central median depth", measure(station.central_depth_m, "m", 1)],
      ...(transition ? [["Transition depth", measure(transition.depth_m, "m")], ["Sampled gentle span", measure(transition.gentle_span_km, "km")],
        ["Median slope before transition", measure(transition.inner_grade_deg, "°", 3)], ["Median slope beyond transition", measure(transition.outer_grade_deg, "°", 3)]] : [])]
      : terrace ? [["Gentle span median depth", measure(metrics.depth.value(station), "m", 1)],
      [station.bench ? "Bounded bench width" : "Sampled gentle span", measure(metrics.gentle.value(station), "km", 1)],
      ["Span slope A to B", measure(metrics.grade.value(station), "°", 2)],
      ...((station.bench?.shoulders ?? []).map((side, i) => [`${i === 0 ? "A" : "B"}-side slope`, measure(side.grade_deg, "°", 2)]))]
      : groupSurvey ? [[metrics.depth.vertical, measure(metrics.depth.value(station), "m")],
      [`Resolved ${groupCount}`, good ? number(resolvedFeatures(station).length) : "Unavailable"],
      [`${groupDepth} resolved ${groupFeature}`, measure(resolvedFeatures(station)[0]?.depth_m, "m")],
      [`Relief of ${groupDepth.toLowerCase()} ${groupFeature}`, measure(metrics.relief.value(station), "m", 1)],
      [`Width ${groupRelief} m ${groupWidthDirection} ${groupDepth.toLowerCase()} ${groupFeature}`, measure(metrics[groupWidth].value(station), "km", 2)],
      ...(station.nearest_floor_spacing_km == null ? [] : [["Closest spacing between floors", measure(station.nearest_floor_spacing_km, "km", 2)]])]
      : elevationSurvey ? [["Central median depth", measure(station.central_depth_m, "m", 1)],
      ["A-side median", measure(station.flank_depths_m[0], "m", 1)], ["B-side median", measure(station.flank_depths_m[1], "m", 1)],
      ["Height above shallower flank", measure(station.local_relief_m, "m", 1)],
      ...elevationWidths.map((drop) => [`Width ${drop} m below central median`, measure(metrics[`width${drop}`].value(station), "km", 2)]),
      ...(plateau ? [["Middle 80% depth spread in central band", measure(station.central_spread_m, "m")]] : [])]
      : flankSurvey ? [["Depth at mapped trace", measure(station.trace_depth_m, "m")],
      ["A-side median", measure(station.flank_depths_m[0], "m", 1)], ["B-side median", measure(station.flank_depths_m[1], "m", 1)],
      ["B minus A depth", measure(station.contrast_m, "m", 1)]] : floorSurvey && good ? [[floorLabel, measure(station.floor_depth_m, "m")],
      ["Floor offset from line", measure(-index.half_cut_km + station.floor_index * index.step_km, "km", 1)],
      ["Floor grid cell and source code", `${cut[station.floor_index].slice(0, 2).join(", ")} · ${cut[station.floor_index][3]}`],
      ["Local relief", measure(station.local_relief_m, "m", 1)],
      ...floorWidths.map((height) => [`Width ${height} m above floor`, measure(metrics[`width${height}`].value(station), "km", 2)])]
      : good ? [["Crest depth", measure(station.crest_depth_m, "m")],
      ["Crest offset from line", measure(-index.half_cut_km + station.crest_index * index.step_km, "km", 1)],
      ["Crest grid cell and source code", `${cut[station.crest_index].slice(0, 2).join(", ")} · ${cut[station.crest_index][3]}`],
      ["Local relief", measure(station.local_relief_m, "m")],
      ...crestWidthDrops.map((drop) => [`Width ${drop} m below crest`, measure(metrics[`width${drop}`].value(station), "km", 2)])] : [];
    if (spur && good) first.push(["Drop to A / B medians", `${station.flank_relief_m.map((drop) => number(drop, 1)).join(" / ")} m`]);
    const grade = gradeAt(station);
    if (gradeSurvey && grade) {
      first.push([`${gradeLabel} from previous cut`, measure(grade.m_per_km, "m/km", 2)]);
      get("ridge-section-status").textContent += ` ${fan ? "Central median depth" : "Floor depth"} changed by ${measure(grade.depth_change_m, "m")} over ${measure(grade.distance_km, "km", 2)} of mapped line.`;
    }
    if (descent) {
      first.push(["Depth increase on descent", measure(descent.depth_change_m, "m")],
        ["Horizontal descent length", measure(descent.length_km, "km")],
        ["Mean descent angle", measure(descent.angle_deg, "°", 2)],
        ["Shallow and deep endpoints", `${number(descent.shallow_depth_m)}–${measure(descent.deep_depth_m, "m")}`]);
      if (descent.reaches_search_edge) get("ridge-section-status").textContent += ` The span reaches the ${measure(station.slope_corridor_km, "km")} search limit.`;
      if (descent.reaches_coverage_edge) get("ridge-section-status").textContent += " The span reaches the end of supported slope samples.";
    } else if (escarpment) {
      const slope = station.slope;
      first.push(["Steepest 2 km slope", measure(slope?.angle_deg, "°", 2)]);
      if (slope) first.push(["Depth change over 2 km", measure(slope.depth_change_m, "m")],
        ["Slope interval from mapped line", `${number(offset(slope.start_index), 1)} to ${number(offset(slope.end_index), 1)} km`],
        ["GEBCO source codes in interval", [...new Set(cut.slice(slope.start_index, slope.end_index + 1).map((cell) => cell[3]))].join(", ")]);
      else if (good) get("ridge-section-status").textContent += " This cut has no 2 km interval that meets the slope criteria.";
    }
    if (fracture && station.trough) first.push(["Trough floor depth", measure(station.trough.floor_depth_m, "m")],
      ["Local trough relief", measure(station.trough.relief_m, "m", 1)], ["Width 100 m above floor", measure(metrics.width100.value(station), "km", 2)],
      ["Width 250 m above floor", measure(metrics.width250.value(station), "km", 2)]);
    const marker = stationMarker(station);
    if (chain && station.chain_summit) {
      const summit = station.chain_summit;
      first.push(["Along-chain relief", measure(summit.along_relief_m, "m")],
        ["Along-chain width 500 m below summit", measure(summit.along_width_km, "km", 2)]);
      if (summit.spacing_from_previous_km != null) first.push(["Spacing from previous summit", measure(summit.spacing_from_previous_km, "km", 2)]);
    }
    facts(get("ridge-stats"), first);
    if (groupSurvey) showResolvedFeatures(station, cut, offset);
    drawMap(activeRidge, activeStations, station, marker == null ? null : cut[marker], cut, index);
    drawAlong(activeRidge, station, activeRidge.parts.reduce((sum, part) => sum + part.length_km, 0));
    drawCross(station, cut, index);
    csv(get("ridge-section-csv"), `${slug}-${activeRidge.id}-section-${station.section_index + 1}.csv`,
      ["offset_km", "native_row", "native_column", "cell_longitude", "cell_latitude", "depth_m", "tid"],
      cut.map(([row, col, depth, tid], offset) => [offset * index.step_km - index.half_cut_km, row, col,
        (-180 + (col + .5) / 240).toFixed(8), (-90 + (row + .5) / 240).toFixed(8), depth, tid]));
    get("ridge-link").href = address();
    if (remember) history.replaceState(null, "", address());
  }

  function selectRidge(id, requestedStation, remember) {
    activeRidge = ridges.get(String(id));
    const rows = surveyRows(activeRidge);
    activeStations = rows.map(([, station]) => station);
    chooser.value = id;
    get("ridge-record").hidden = false;
    get("ridge-name").textContent = activeRidge.name;
    const summaries = [["Mapped reference-line length", measure(activeRidge.reference_line_km, "km", 1)]];
    if (rows.length) summaries.push([reef || shelf ? "Sections with supported depths" : slopeSurvey ? "Sections with supported depth and slope" : terrace ? "Sections with a bounded bench"
      : groupSurvey ? "Sections with supported depths" : elevationSurvey ? "Sections with central and flank depths"
      : slopeFace ? "Sections with supported measurements" : flankSurvey ? "Sections with depths on both sides" : `Sections with a supported ${floorSurvey ? "floor" : "crest"}`,
      `${number(activeRidge.coverage.supported ?? 0)} of ${number(rows.length)}`]);
    if (channel) {
      summaries.push(["Gazetteer feature term", activeRidge.type]);
      if (rows.length) summaries.push(["Intervals with an along-channel grade", number(activeStations.filter(gradeAt).length)]);
      if (channelTerm) {
        let span = 0, longest = 0;
        for (const station of activeStations) {
          const grade = gradeAt(station);
          span = grade ? span + grade.distance_km : 0;
          longest = Math.max(longest, span);
        }
        if (longest) summaries.push(["Longest run of supported cuts", measure(longest, "km", 1)]);
      }
    }
    if ((gap || passage) && rows.length) summaries.push([`Intervals with an along-${floorName} floor grade`, number(activeStations.filter(gradeAt).length)]);
    if (passage && activeRidge.bathymetry?.passage) summaries.push(["Limiting depth in the survey corridor", measure(activeRidge.bathymetry.passage.minimum_depth_m, "m")]);
    if (fan && rows.length) summaries.push(["Intervals with a median-depth grade", number(activeStations.filter(gradeAt).length)]);
    if (groupSurvey && rows.length) summaries.push([hillGroup || knollGroup ? "Cuts with resolved highs" : `Cuts with more than one resolved ${groupFeature}`,
      number(activeStations.filter((station) => resolvedFeatures(station).length >= (hillGroup || knollGroup ? 1 : 2)).length)]);
    if (chain && rows.length) summaries.push(["Resolved summits along the chain", number(activeStations.filter((station) => station.chain_summit).length)]);
    if (terrace && rows.length) summaries.push(["Sections with a gentle span", number(activeStations.filter((station) => station.gentle_span).length)]);
    if (shelf && rows.length) summaries.push(["Sections with a slope transition", number(activeStations.filter((station) => station.transition).length)]);
    const contrasts = flankSurvey ? activeStations.map((station) => station.contrast_m).filter((value) => value != null) : [];
    if (contrasts.length) summaries.push([escarpment ? "Largest depth step between sides" : "Largest absolute depth contrast",
      measure(Math.max(...contrasts.map(Math.abs)), "m", 1)]);
    const slopes = faceSurvey ? activeStations.filter((station) => station.slope) : [];
    const largestDrop = (stations) => stations.reduce((best, station) => !best || station.slope.depth_change_m > best.slope.depth_change_m ? station : best, null);
    const steepest = largestDrop(slopes);
    const completeDescent = slopeFace ? largestDrop(slopes.filter(({ slope }) => !slope.reaches_search_edge && !slope.reaches_coverage_edge)) : null;
    if (slopeFace && rows.length) {
      summaries.push(["Cuts with a sustained descent", number(slopes.length)]);
      if (steepest) summaries.push(["Largest measured depth increase", measure(steepest.slope.depth_change_m, "m")]);
    } else if (steepest) summaries.push(["Steepest sampled 2 km slope", measure(steepest.slope.angle_deg, "°", 2)]);
    const area = reef ? activeRidge.bathymetry?.outline_area_km2 : activeRidge.outline_area_km2;
    if (area != null) summaries.push(["Gazetteer outline area", measure(area, "km²", reef && area < 1 ? 4 : 1)]);
    if (activeRidge.reported.dimensions) summaries.push(["Reported dimensions", activeRidge.reported.dimensions]);
    if (slopeFace || supplementary) summaries.push(["Gazetteer feature term", activeRidge.type]);
    if (reefGroup && rows.length) {
      const depths = activeStations.map((station) => station.trace_depth_m).filter((value) => value != null);
      if (depths.length) summaries.push(["Depth range at sampled stations on the line", `${number(Math.min(...depths))}–${measure(Math.max(...depths), "m")}`]);
      summaries.push(["Cuts with a supported shallow span", number(activeStations.filter((station) => station.widths.length).length)]);
    }
    facts(get("ridge-facts"), summaries);
    get("ridge-limit").hidden = rows.length > 0 && !activeRidge.profile_limit;
    get("ridge-limit").textContent = activeRidge.profile_limit ?? "This record has no mapped reference line for the survey.";
    const outline = get("ridge-outline-survey");
    outline.hidden = !outlineSurvey || !activeRidge.bathymetry;
    if (!outline.hidden) {
      const layer = plateau ? "&top=500" : shelf ? "&top=200" : slopeSurvey || canyonGroup || slopeFace || ridgeGroup ? "&layer=slope" : knollGroup ? "&layer=caps"
        : hillGroup || chain ? "&layer=relief" : hole || valleyGroup ? "&floor=50" : gap || passage ? "&layer=passage" : reef && !activeRidge.bathymetry.limit ? (bankGroup ? "&shallow=100" : "&shallow=20") : "";
      outline.href = `basins.html?type=${slug}&feature=${activeRidge.id}${layer}#${slug}-${passage ? "corridor" : "outline"}`;
      if (passage) outline.textContent = "Open the survey corridor map";
    }
    if (!rows.length && !outline.hidden) get("ridge-limit").textContent = activeRidge.bathymetry.limit ?? "The mapped outline supports a separate depth distribution.";
    get("ridge-gazetteer").href = activeRidge.source_url;
    get("ridge-inventory").href = `seafloor-inventory.html?${new URLSearchParams({ type: activeRidge.type, feature: activeRidge.id })}`;
    get("ridge-survey").hidden = !rows.length;
    if (!rows.length) {
      get("ridge-link").href = address();
      if (remember) history.replaceState(null, "", address());
      return;
    }
    stationChooser.replaceChildren(...rows.map(([part, station]) => new Option(
      `${number(station.distance_km, 1)} km${activeRidge.parts.length > 1 ? ` · part ${part}` : ""}`, station.section_index)));
    get("ridge-rows").replaceChildren(...rows.map(([part, station]) => {
      const row = document.createElement("tr");
      const values = reef ? [part, measure(station.distance_km, "km", 1), measure(station.shallowest_depth_m, "m"), measure(station.trace_depth_m, "m"),
        ...reefDepths.map((level) => measure(metrics[`width${level}`].value(station), "km", 2)), station.status === "supported" ? "Supported depths" : statuses[station.status]]
        : slopeSurvey ? [part, measure(station.distance_km, "km", 1), measure(station.central_depth_m, "m"),
        measure(station.central_spread_m, "m"), measure(station.near_level_pct, "%", 1), measure(station.slope_p90_deg, "°", 3),
        ...(fan ? [measure(gradeAt(station)?.m_per_km, "m/km", 2)] : []),
        station.status === "supported" ? "Supported depth and slope" : statuses[station.status]]
        : shelf ? [part, measure(station.distance_km, "km", 1), measure(station.central_depth_m, "m", 1),
        measure(station.transition?.depth_m, "m"), measure(station.transition?.gentle_span_km, "km"),
        station.transition ? "Slope transition resolved" : station.status === "supported" ? "Central depth supported" : statuses[station.status]]
        : terrace ? [part, measure(station.distance_km, "km", 1), measure(metrics.depth.value(station), "m", 1),
        measure(metrics.gentle.value(station), "km", 1), measure(metrics.width.value(station), "km", 1), measure(metrics.grade.value(station), "°", 2),
        station.bench ? "Bounded bench" : station.gentle_span ? "Gentle span" : statuses[station.status]]
        : groupSurvey ? [part, measure(station.distance_km, "km", 1), measure(metrics.depth.value(station), "m"),
        metrics[groupCount].value(station) ?? "Unavailable", measure(metrics.relief.value(station), "m", 1), measure(metrics[groupWidth].value(station), "km", 2),
        ...(canyonGroup ? [measure(station.nearest_floor_spacing_km, "km", 2)] : []),
        ...(chain ? [measure(station.chain_summit?.along_width_km, "km", 2), measure(station.chain_summit?.spacing_from_previous_km, "km", 2)] : []),
        station.status === "supported" ? "Supported depths" : statuses[station.status]]
        : elevationSurvey ? [part, measure(station.distance_km, "km", 1), measure(station.central_depth_m, "m", 1),
        measure(station.local_relief_m, "m", 1), ...elevationWidths.map((drop) => measure(metrics[`width${drop}`].value(station), "km", 2)),
        ...(plateau ? [measure(station.central_spread_m, "m")] : []),
        station.status === "supported" ? "All three bands" : statuses[station.status]]
        : faceSurvey ? [part, measure(station.distance_km, "km", 1), measure(station.trace_depth_m, "m"),
        measure(station.contrast_m, "m", 1), measure(station.slope?.angle_deg, "°", 2), measure(station.slope?.depth_change_m, "m"),
        ...(slopeFace ? [measure(station.slope?.length_km, "km")] : []),
        station.slope ? (station.contrast_m == null ? "Slope" : "Slope and flanks") : station.status === "supported" ? "Both flanks" : statuses[station.status]]
        : fracture ? [part, measure(station.distance_km, "km", 1), measure(station.trace_depth_m, "m"),
        measure(station.contrast_m, "m", 1), measure(station.trough?.relief_m, "m", 1), measure(metrics.width100.value(station), "km", 2),
        measure(metrics.width250.value(station), "km", 2), station.status === "supported" ? "Both flanks" : statuses[station.status]]
        : floorSurvey ? [part, measure(station.distance_km, "km", 1), measure(metrics.depth.value(station), "m"),
          measure(station.local_relief_m, "m", 1), ...floorWidths.map((height) => measure(metrics[`width${height}`].value(station), "km", 2)),
          ...(floorGradeSurvey ? [measure(station.floor_grade?.m_per_km, "m/km", 2)] : []),
          statuses[station.status]] : [part, measure(station.distance_km, "km", 1), measure(metrics.depth.value(station), "m"),
        measure(station.local_relief_m, "m"), ...crestWidthDrops.map((drop) => measure(metrics[`width${drop}`].value(station), "km", 2)),
        statuses[station.status]];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    }));
    const header = ["part", "distance_km", "distance_in_part_km", "axis_longitude", "axis_latitude", "bearing_deg"];
    if (reef) header.push("search_half_width_km", "distinct_submerged_cells", "shallowest_corridor_depth_m", "trace_depth_m",
      ...reefDepths.map((level) => `width_at_${level}m_km`), "coverage");
    else if (slopeSurvey) header.push("central_band_km", "slope_span_km", "central_median_m", "central_p90_minus_p10_m", "supported_slope_samples",
      "pct_slope_at_or_below_0_1deg", "slope_p90_deg", "longest_near_level_km",
      ...(fan ? ["grade_from_section_index", "grade_distance_km", "central_depth_change_m", "central_grade_m_per_km"] : []), "coverage");
    else if (shelf) header.push("central_band_km", "central_distinct_submerged_cells", "central_median_depth_m", "transition_search_km",
      "transition_offset_km", "transition_depth_m", "deepens_towards", "inner_slope_deg", "outer_slope_deg", "gentle_span_km",
      "gentle_start_km", "gentle_end_km", "gentle_span_reaches_coverage_edge", "native_row", "native_column", "tid", "coverage");
    else if (terrace) header.push("search_corridor_km", "gentle_start_km", "gentle_end_km", "gentle_span_km", "gentle_depth_m", "gentle_slope_deg",
      "gentle_span_reaches_coverage_edge", "bench_width_km", "a_shoulder_slope_deg", "b_shoulder_slope_deg", "coverage");
    else if (groupSurvey) {
      const feature = `${groupDepth.toLowerCase()}_${groupFeature}`;
      header.push("search_corridor_km", "flank_band_near_km", "flank_band_far_km", `${groupDepth.toLowerCase()}_corridor_depth_m`,
        `resolved_${groupCount}`, `${feature}_depth_m`, `${feature}_relief_m`, `${feature}_width_${groupRelief}m_km`,
        ...(canyonGroup ? ["nearest_floor_spacing_km"] : []),
        ...(chain ? ["chain_summit_depth_m", "along_chain_relief_m", "along_chain_width_500m_km", "spacing_from_previous_summit_km",
          "summit_native_row", "summit_native_column", "summit_tid"] : []), "coverage");
    }
    else if (elevationSurvey) header.push("central_band_km", "flank_band_near_km", "flank_band_far_km", "trace_depth_m", "central_median_m",
      "a_flank_median_m", "b_flank_median_m", "height_above_shallower_flank_m", ...elevationWidths.map((drop) => `width_${drop}m_km`),
      ...(plateau ? ["central_p90_minus_p10_m"] : []), "coverage");
    else if (faceSurvey) header.push("flank_band_near_km", "flank_band_far_km", "trace_depth_m", "a_flank_median_m", "b_flank_median_m",
      "b_minus_a_depth_m", "slope_corridor_km", "slope_start_km", "slope_end_km", "slope_depth_change_m", "slope_angle_deg",
      ...(slopeFace ? ["descent_length_km", "shallow_endpoint_m", "deep_endpoint_m", "deepens_towards", "reaches_search_edge", "reaches_coverage_edge"] : []), "coverage");
    else if (fracture) header.push("flank_band_near_km", "flank_band_far_km", "trace_depth_m", "a_flank_median_m", "b_flank_median_m",
      "b_minus_a_depth_m", "trough_floor_depth_m", "trough_relief_m", "trough_width_100m_km", "trough_width_250m_km", "coverage");
    else if (floorSurvey) header.push("floor_search_half_width_km", "flank_band_near_km", "flank_band_far_km", "floor_depth_m",
      "local_relief_m", "a_side_rise_m", "b_side_rise_m", ...floorWidths.map((height) => `width_${height}m_km`),
      ...(floorGradeSurvey ? ["grade_from_section_index", "grade_distance_km", "floor_depth_change_m", "floor_grade_m_per_km"] : []), "coverage");
    else header.push("crest_search_half_width_km", "flank_band_near_km", "flank_band_far_km", "crest_depth_m", "local_relief_m", "a_side_drop_m",
      "b_side_drop_m", ...crestWidthDrops.map((drop) => `width_${drop}m_km`), "coverage");
    csv(get("ridge-survey-csv"), `${slug}-${id}-stations.csv`, header, rows.map(([part, station]) => {
      const common = [part, station.distance_km, station.part_distance_km, ...station.axis_point, station.bearing_deg];
      if (reef) return [...common, station.search_corridor_km, station.submerged_cell_count, station.shallowest_depth_m, station.trace_depth_m,
        ...reefDepths.map((level) => metrics[`width${level}`].value(station)), station.status];
      if (slopeSurvey) {
        const grade = gradeAt(station);
        return [...common, station.central_band_km, station.slope_span_km, station.central_depth_m, station.central_spread_m,
          station.slope_count, station.near_level_pct, station.slope_p90_deg, station.longest_near_level_km,
          ...(fan ? [grade?.from_section_index, grade?.distance_km, grade?.depth_change_m, grade?.m_per_km] : []), station.status];
      }
      if (shelf) {
        const transition = station.transition;
        const [row, col, , tid] = transition ? sections.cuts[id][station.section_index][transition.sample_index] : [];
        return [...common, station.central_band_km, station.submerged_cell_count, station.central_depth_m, station.search_corridor_km,
          offset(transition?.sample_index), transition?.depth_m, transition?.deepens_towards, transition?.inner_grade_deg, transition?.outer_grade_deg,
          transition?.gentle_span_km, offset(transition?.gentle_start_index), offset(transition?.gentle_end_index),
          transition?.reaches_coverage_edge, row, col, tid, station.status];
      }
      if (terrace) return [...common, station.bench_corridor_km, offset(station.gentle_span?.start_index), offset(station.gentle_span?.end_index),
        metrics.gentle.value(station), metrics.depth.value(station), metrics.grade.value(station), station.gentle_span?.coverage_edge,
        metrics.width.value(station), station.bench?.shoulders[0].grade_deg, station.bench?.shoulders[1].grade_deg, station.status];
      if (groupSurvey) {
        const summit = station.chain_summit;
        return [...common, station.search_corridor_km, ...station.flank_band_km, metrics.depth.value(station),
          metrics[groupCount].value(station), resolvedFeatures(station)[0]?.depth_m, metrics.relief.value(station), metrics[groupWidth].value(station),
          ...(canyonGroup ? [station.nearest_floor_spacing_km] : []),
          ...(chain ? [summit?.depth_m, summit?.along_relief_m, summit?.along_width_km, summit?.spacing_from_previous_km,
            ...(summit?.native_cell ?? [null, null]), summit?.tid] : []), station.status];
      }
      if (elevationSurvey) return [...common, station.central_band_km, ...station.flank_band_km, station.trace_depth_m, station.central_depth_m,
        ...station.flank_depths_m, station.local_relief_m, ...elevationWidths.map((drop) => metrics[`width${drop}`].value(station)),
        ...(plateau ? [station.central_spread_m] : []), station.status];
      if (faceSurvey) return [...common, ...station.flank_band_km, station.trace_depth_m, ...station.flank_depths_m, station.contrast_m,
        station.slope_corridor_km, offset(station.slope?.start_index), offset(station.slope?.end_index), station.slope?.depth_change_m,
        station.slope?.angle_deg, ...(slopeFace ? [station.slope?.length_km, station.slope?.shallow_depth_m, station.slope?.deep_depth_m,
          station.slope?.deepens_towards, station.slope?.reaches_search_edge, station.slope?.reaches_coverage_edge] : []), station.status];
      if (floorSurvey) return [...common, station.floor_corridor_km, ...station.flank_band_km, metrics.depth.value(station), station.local_relief_m,
        ...station.flank_relief_m, ...floorWidths.map((height) => metrics[`width${height}`].value(station)),
        ...(floorGradeSurvey ? [station.floor_grade?.from_section_index, station.floor_grade?.distance_km, station.floor_grade?.depth_change_m,
          station.floor_grade?.m_per_km] : []), station.status];
      return fracture ? [...common, ...station.flank_band_km, station.trace_depth_m, ...station.flank_depths_m, station.contrast_m,
        station.trough?.floor_depth_m, station.trough?.relief_m, metrics.width100.value(station), metrics.width250.value(station), station.status]
        : [...common, station.crest_corridor_km, ...station.flank_band_km, metrics.depth.value(station), station.local_relief_m,
          ...station.flank_relief_m, ...crestWidthDrops.map((drop) => metrics[`width${drop}`].value(station)), station.status];
    }));
    if (canyonGroup) {
      const floors = rows.flatMap(([part, station]) => station.floors.map((floor) => {
        const [row, col, , tid] = sections.cuts[id][station.section_index][floor.sample_index];
        return [part, station.section_index, station.distance_km, offset(floor.sample_index), floor.depth_m, floor.relief_m,
          ...groupWidths.map((height) => floor.widths.find((width) => width.above_floor_m === height)?.width_km), row, col, tid];
      }));
      const download = get("ridge-group-floor-csv");
      download.hidden = !floors.length;
      if (floors.length) csv(download, `${slug}-${id}-floors.csv`,
        ["part", "section_index", "distance_km", "floor_offset_km", "floor_depth_m", "local_relief_m",
          ...groupWidths.map((height) => `width_${height}m_above_floor_km`), "native_row", "native_column", "tid"], floors);
    }
    const withFeatures = groupSurvey ? activeStations.reduce((best, station) =>
      resolvedFeatures(station).length > (best ? resolvedFeatures(best).length : 0) ? station : best, null) : null;
    const widestBench = terrace ? activeStations.reduce((best, station) =>
      (station.bench?.width_km ?? 0) > (best?.bench.width_km ?? 0) ? station : best, null) : null;
    const firstGrade = channel || passage ? activeStations.find((station) => station.floor_grade && station.widths.length === floorWidths.length)
      ?? activeStations.find(gradeAt) : fan ? activeStations.find(gradeAt) : null;
    const firstReefWidth = reef ? activeStations.find((station) => station.widths.length) : null;
    const firstTransition = shelf ? activeStations.find((station) => station.transition) : null;
    const firstSummit = chain ? activeStations.find((station) => station.chain_summit) : null;
    const fallback = completeDescent ?? steepest ?? firstSummit ?? withFeatures ?? widestBench ?? firstGrade ?? firstReefWidth ?? firstTransition
      ?? activeStations.find((station) => station.status === "supported") ?? activeStations[0];
    selectStation(requestedStation ?? fallback.section_index, remember);
  }

  function filterRidges(wanted, station, remember = false) {
    const term = normalized(search.value);
    const matches = index.features.filter((ridge) => eligible[filter.value](ridge)
      && (String(ridge.id) === term || normalized(ridge.name).includes(term)));
    chooser.replaceChildren(...matches.map((ridge) => new Option(ridge.name, ridge.id)));
    chooser.disabled = !matches.length;
    get("ridge-matches").textContent = `${number(matches.length)} of ${number(ridges.size)} ${plural} match.`;
    if (matches.length) {
      const selected = matches.find((ridge) => String(ridge.id) === String(wanted));
      selectRidge(selected?.id ?? matches[0].id, selected ? station : null, remember);
    } else {
      get("ridge-record").hidden = true;
      get("ridge-survey").hidden = true;
    }
  }

  chooser.addEventListener("change", () => selectRidge(chooser.value, null, true));
  search.addEventListener("input", () => filterRidges(chooser.value, null, true));
  filter.addEventListener("change", () => filterRidges(chooser.value, null, true));
  stationChooser.addEventListener("change", () => selectStation(stationChooser.value, true));
  get("ridge-metric").addEventListener("change", () => selectStation(stationChooser.value, true));
  get("ridge-map-extent").addEventListener("change", () => selectStation(stationChooser.value, false));
  for (const id of ["ridge-map", "ridge-along"]) get(id).addEventListener("click", (event) => {
    const station = event.target.closest("[data-station]");
    if (station) selectStation(station.dataset.station, true);
  });
  filterRidges(original.get("feature") ?? initial, original.get("station"));
  const surveyed = index.features.filter((ridge) => ridge.parts.length).length;
  const supported = index.features.filter((ridge) => ridge.coverage.supported).length;
  const support = reef || groupSurvey || shelf ? "with supported depths" : slopeSurvey ? "with supported depth and slope" : terrace ? "with a bounded bench" : elevationSurvey ? "with central and flank depths"
    : slopeFace ? "with supported descents" : flankSurvey ? "with depths on both sides" : `with supported ${floorSurvey ? "floors" : "crests"}`;
  get("ridge-status").textContent = `${number(ridges.size)} named GEBCO ${plural} · ${number(surveyed)} surveyed · ${number(supported)} ${support}`;
  get("ridge-atlas").hidden = false;
  const surveyAnchor = fracture && !supplementary ? "#fracture-survey" : `#${slug}-survey`;
  if (["#ridge-survey", surveyAnchor].includes(location.hash) && activeStations?.length) get("ridge-survey").scrollIntoView();
}

load().catch((error) => {
  get("ridge-status").textContent = "The survey data could not be loaded. Reload the page to try again.";
  console.error(error);
});
