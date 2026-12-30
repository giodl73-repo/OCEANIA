"use strict";

const get = (id) => document.getElementById(id);
const normalize = (value) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();
const number = (value, digits = 0) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value);
const measure = (value, unit, digits = 0) => value == null ? "Unavailable" : `${number(value, digits)} ${unit}`;
const volumeFormat = new Intl.NumberFormat("en", { maximumSignificantDigits: 3 });
const requestedType = new URLSearchParams(location.search).get("type");
const bank = requestedType === "bank";
const rise = requestedType === "rise";
const seamountGroup = requestedType === "seamounts";
const terrace = requestedType === "terrace";
const plateau = requestedType === "plateau";
const shelf = requestedType === "shelf";
const fan = requestedType === "fan";
const canyonGroup = requestedType === "canyons";
const ridgeGroup = requestedType === "ridges";
const supplementary = requestedType === "seafloor-mapped";
const slopeFace = requestedType === "slope" || ridgeGroup || supplementary;
const plain = requestedType === "plain";
const slopeSurvey = plain || requestedType === "abyssal-plain" || fan || canyonGroup || slopeFace;
const reefGroup = requestedType === "reefs";
const bankGroup = requestedType === "banks";
const reef = requestedType === "reef" || reefGroup || bankGroup;
const shoal = requestedType === "shoal";
const shallowSurvey = reef || shoal;
const showCoverage = shallowSurvey || supplementary;
const shallowPatches = reefGroup || bankGroup || shoal;
const hillGroup = requestedType === "hills";
const knollGroup = requestedType === "knolls";
const province = requestedType === "seamount-province";
const chain = requestedType === "seamount-chain" || province;
const guyotGroup = requestedType === "guyots";
const capGroup = knollGroup || guyotGroup;
const reliefSurvey = hillGroup || capGroup || chain;
const hole = requestedType === "hole";
const caldera = requestedType === "caldera";
const valleyGroup = requestedType === "valleys";
const depressionSurvey = hole || caldera || valleyGroup;
const gap = requestedType === "gap";
const passage = requestedType === "passage";
const saddleSurvey = requestedType === "saddle";
const hasSlopeLayer = terrace || plateau || shelf;
const lineAndOutline = rise || seamountGroup || hasSlopeLayer || slopeSurvey || shallowSurvey || reliefSurvey || depressionSurvey || gap || passage || saddleSurvey || ["valley", "escarpment", "spur"].includes(requestedType);
const slug = bank || lineAndOutline ? requestedType : "basin";
const { plural, term, distribution, initial } = {
  basin: { plural: "basins", term: "Basin", distribution: "#basin-distribution", initial: 6216 },
  bank: { plural: "banks", term: "Bank", distribution: "#bank-distribution", initial: 6202 },
  valleys: { plural: "valley groups", term: "Valleys", distribution: "#valleys-outline", initial: 888793 },
  valley: { plural: "valleys", term: "Valley", distribution: "#valley-outline", initial: 889211 },
  escarpment: { plural: "escarpments", term: "Escarpment", distribution: "#escarpment-outline", initial: 890302 },
  ridges: { plural: "ridge groups", term: "Ridges", distribution: "#ridges-outline", initial: 889633 },
  "seafloor-mapped": { plural: "seafloor features", term: "Seafloor", distribution: "#seafloor-mapped-outline", initial: 2245 },
  spur: { plural: "spurs", term: "Spur", distribution: "#spur-outline", initial: 2806 },
  rise: { plural: "rises", term: "Rise", distribution: "#rise-outline", initial: 6041 },
  seamounts: { plural: "seamount groups", term: "Seamounts", distribution: "#seamounts-outline", initial: 5681 },
  terrace: { plural: "terraces", term: "Terrace", distribution: "#terrace-outline", initial: 890392 },
  plateau: { plural: "plateaus", term: "Plateau", distribution: "#plateau-outline", initial: 1565 },
  shelf: { plural: "shelves", term: "Shelf", distribution: "#shelf-outline", initial: 6652 },
  "abyssal-plain": { plural: "abyssal plains", term: "Abyssal Plain", distribution: "#abyssal-plain-outline", initial: 2863 },
  plain: { plural: "plains", term: "Plain", distribution: "#plain-outline", initial: 6712 },
  fan: { plural: "fans", term: "Fan", distribution: "#fan-outline", initial: 318 },
  slope: { plural: "slopes", term: "Slope", distribution: "#slope-outline", initial: 888905 },
  canyons: { plural: "canyon groups", term: "Canyons", distribution: "#canyons-outline", initial: 888800 },
  reef: { plural: "reefs", term: "Reef", distribution: "#reef-outline", initial: 1194 },
  banks: { plural: "bank groups", term: "Banks", distribution: "#banks-outline", initial: 6184 },
  reefs: { plural: "reef groups", term: "Reefs", distribution: "#reefs-outline", initial: 890328 },
  shoal: { plural: "shoals", term: "Shoal", distribution: "#shoal-outline", initial: 6330 },
  hills: { plural: "hill groups", term: "Hills", distribution: "#hills-outline", initial: 6773 },
  guyots: { plural: "guyot groups", term: "Guyots", distribution: "#guyots-outline", initial: 6064 },
  knolls: { plural: "knoll groups", term: "Knolls", distribution: "#knolls-outline", initial: 888968 },
  "seamount-province": { plural: "seamount provinces", term: "Seamount Province", distribution: "#seamount-province-outline", initial: 445 },
  "seamount-chain": { plural: "seamount chains", term: "Seamount Chain", distribution: "#seamount-chain-outline", initial: 890116 },
  hole: { plural: "holes", term: "Hole", distribution: "#hole-outline", initial: 6081 },
  caldera: { plural: "calderas", term: "Caldera", distribution: "#caldera-outline", initial: 889160 },
  gap: { plural: "gaps", term: "Gap", distribution: "#gap-outline", initial: 890094 },
  passage: { plural: "passages", term: "Passage", distribution: "#passage-corridor", initial: 5181 },
  saddle: { plural: "saddles", term: "Saddle", distribution: "#saddle-survey", initial: 2935 },
}[slug];
const outlineLabel = province ? "Seamount province" : valleyGroup ? "Valley" : ridgeGroup ? "Ridge group" : bankGroup ? "Bank group" : guyotGroup ? "Guyot group" : chain ? "Seamount chain" : canyonGroup ? "Canyon group" : seamountGroup ? "Seamount group" : knollGroup ? "Knoll group" : hillGroup ? "Hill group"
  : reefGroup ? "Reef group" : term;
const outlineType = outlineLabel.toLowerCase();
const supported = (basin) => Boolean(basin.bathymetry && !basin.bathymetry.limit);
const colors = bank ? [[232, 247, 192], [184, 236, 173], [133, 226, 173], [88, 209, 178], [62, 189, 183],
  [48, 169, 186], [46, 145, 181], [51, 125, 174], [68, 109, 169], [89, 98, 166], [117, 103, 170],
  [140, 107, 173], [165, 120, 177], [192, 133, 175]] : [[171, 237, 216], [100, 216, 205], [64, 181, 192], [44, 152, 180], [41, 124, 170],
  [55, 103, 166], [81, 97, 166], [102, 91, 163], [136, 100, 175], [162, 116, 180], [184, 137, 182], [210, 153, 181]];
const color = (band) => colors[Math.min(colors.length - 1, bank ? band : Math.floor(band / 2))];
const bandFor = (depth, edges) => Math.min(edges.length - 2, edges.findLastIndex((edge) => edge <= depth));
const slopeColors = [[128, 145, 148, 165], [171, 237, 216, 255], [128, 103, 171, 255], [76, 177, 209, 255]];
const slopeBandColors = [slopeColors[0], [171, 237, 216, 255], [96, 201, 198, 255], [76, 157, 196, 255], [108, 118, 186, 255], [193, 140, 179, 255]];
const reliefColors = [slopeColors[0], [171, 237, 216, 255], [96, 201, 198, 255], [117, 120, 188, 255], [193, 140, 179, 255]];
const saddleColors = { deepens: "#fdbb82", shoals: "#b5fce7" };
const terrainBands = slopeSurvey ? { layer: "slope", option: slopeFace ? "margin-slope" : canyonGroup ? "canyon-slope" : fan ? "fan-slope" : "plain-slope", distributionKey: "slope_distribution", mask: "slope_band_u8",
  limits: "ceilings_deg", unit: "°", colors: slopeBandColors, title: "Seafloor slope distribution" }
  : reliefSurvey ? { layer: "relief", option: chain ? "chain-relief" : capGroup ? "knoll-relief" : "hill-relief", distributionKey: "relief_distribution", mask: "relief_band_u8",
    limits: "ceilings_m", unit: "m", colors: reliefColors, title: `Local relief across the ${outlineType}` } : null;

function surveyColors(counts) {
  if (!rise && !seamountGroup && !hasSlopeLayer && !terrainBands && !shallowSurvey && !depressionSurvey && !gap && !passage && !saddleSurvey) return color;
  const first = counts.findIndex(Boolean);
  const last = counts.findLastIndex(Boolean);
  const span = Math.max(1, last - first);
  return (band) => colors[Math.round((band - first) / span * (colors.length - 1))];
}

function configure() {
  if (lineAndOutline) {
    const geometryLabel = passage ? "corridor" : "outline";
    document.title = `${outlineLabel} ${passage ? "Corridors" : "Outlines"} · Ocean States of the World`;
    const labels = {
      "basin-skip": `Skip to the ${outlineType} map`, "basin-title": `${outlineLabel} ${geometryLabel}s`,
      "basin-lead": passage ? "Compare depth and connected routes in a survey corridor extending 5 km either side of each mapped line."
        : `Explore depth bands across the mapped outlines of named ${plural}.`,
      "basin-status": `Loading ${outlineType} ${geometryLabel}s…`, "basin-selector-label": outlineLabel,
      "basin-link": `Link to this ${outlineType} ${geometryLabel}`,
      "basin-download": `Download ${outlineType} measurements and source receipt (JSON)`,
    };
    for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
    if (rise) get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The ranges have different sizes. Colours run from the shallowest to the deepest band in the selected outline.";
    if (seamountGroup) {
      get("basin-lead").textContent = "Map the depths inside a seamount group and select a depth threshold to see where its shallower patches are separated.";
      get("basin-band-label").textContent = "Depth band or threshold";
    }
    if (hasSlopeLayer) {
      get("basin-lead").textContent = plateau
        ? "Compare the depth and slope of each mapped plateau, and see how much of its shallow surface is gently sloping."
        : shelf ? "Compare gently sloping seabed at several depths inside mapped shelf outlines."
          : "Map the depth and slope of the seabed within each terrace outline.";
      get("basin-band-label").textContent = "Map layer or depth band";
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The ranges have different sizes. The depth map uses the same colours.";
    }
    if (slopeSurvey) {
      get("basin-lead").textContent = slopeFace ? "Compare where the seabed is steep within the mapped outlines."
        : canyonGroup ? "Compare seabed depth and slope across the mapped outlines of named canyon groups."
        : fan ? "Compare seabed slopes and depths inside mapped submarine fans."
        : "Explore how level the seabed is inside each mapped plain. The same slope bands appear on the map and in the area chart.";
      get("basin-band-label").textContent = "Map layer or band";
      get("basin-line-atlas").textContent = `All ${plural}`;
      get("basin-line-atlas").href = `ridges.html?type=${slug}`;
    }
    if (shallowSurvey) {
      get("basin-lead").textContent = `Explore shallow depth bands within mapped ${outlineType} outlines and check how many distinct grid cells support each estimate.`;
      get("basin-band-label").textContent = "Depth band or threshold";
      get("basin-map-caption").textContent = "Gold marks the shallowest sampled grid cell. Grey marks positions without an eligible submerged reading.";
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The ranges have different sizes. The map uses the same depth colours.";
      if (reef) {
        get("basin-line-atlas").textContent = `All ${plural}`;
        get("basin-line-atlas").href = `ridges.html?type=${slug}`;
      }
    }
    if (reliefSurvey) {
      get("basin-lead").textContent = province ? "Compare regional relief and the spacing of grid-resolved highs inside seamount provinces." : chain ? "Explore depth, relief within 10 km of each sample, and the separation between resolved highs in mapped seamount chains."
        : guyotGroup ? "Map local relief and closed summit caps inside named guyot groups."
        : knollGroup ? "Map relief within 2 km of each sampled location and measure the size of closed summit caps."
        : "Explore the depth of named hill groups and map how much the seabed rises and falls within 2 km of each sampled location.";
      get("basin-band-label").textContent = "Map layer or band";
      get("basin-line-atlas").textContent = `All ${plural}`;
      get("basin-line-atlas").href = `ridges.html?type=${slug}`;
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The ranges have different sizes. The map uses the same depth colours.";
    }
    if (hole || valleyGroup) {
      get("basin-lead").textContent = "Find the deepest sampled cell in each depression and see how its connected floor widens at higher depth levels.";
      get("basin-band-label").textContent = "Map layer or depth band";
      get("basin-line-atlas").textContent = valleyGroup ? "Valley group and sea valley records" : "All submarine holes";
      get("basin-line-atlas").href = `ridges.html?type=${slug}`;
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The ranges have different sizes.";
    }
    if (caldera) {
      document.title = "Submarine Calderas · Ocean States of the World";
      get("basin-title").textContent = "Submarine calderas";
      get("basin-lead").textContent = "Explore measured floor depths and enclosed depressions inside mapped caldera outlines.";
      get("basin-link").textContent = "Link to this caldera";
      get("basin-band-label").textContent = "Map layer or depth band";
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth range. The map uses the same depth colours.";
    }
    if (gap) {
      get("basin-lead").textContent = "Compare depth across mapped gaps and see the deepest connected route the grid resolves between the ends of each outline.";
      get("basin-band-label").textContent = "Map layer or depth band";
      get("basin-line-atlas").textContent = "All seafloor gaps";
      get("basin-line-atlas").href = "ridges.html?type=gap";
    }
    if (passage) {
      get("basin-band-label").textContent = "Map layer or depth band";
      get("basin-line-atlas").textContent = "All submarine passages";
      get("basin-line-atlas").href = "ridges.html?type=passage";
    }
    if (saddleSurvey) {
      document.title = "Submarine Saddles · Ocean States of the World";
      get("basin-title").textContent = "Submarine saddles";
      get("basin-lead").textContent = "Explore named saddles and look for a dip through higher terrain where the seabed deepens in the perpendicular direction.";
      get("basin-link").textContent = "Link to this saddle";
      get("basin-chart-caption").textContent = "Bars show the share of sampled submerged area in each depth band. The map uses the same colours.";
    }
    if (shelf) {
      get("basin-line-atlas").textContent = "All shelves";
      get("basin-line-atlas").href = "ridges.html?type=shelf";
    }
    get("basin-line-atlas").hidden = guyotGroup || plain || province || !plateau && !terrainBands && !reef && !hole && !valleyGroup && !gap && !passage && !shelf;
    const filter = get("basin-coverage");
    filter.options[0].textContent = saddleSurvey || caldera || shoal || plain || province ? `All ${plural}` : passage ? "All survey corridors" : "All mapped outlines";
    if (shoal || guyotGroup || plain || province) filter.add(new Option("With a mapped outline", "outline"), 1);
    else if (saddleSurvey) {
      filter.add(new Option("With paired saddle sections", "saddle"), 1);
      filter.querySelector('[value="limited"]').remove();
    } else if (caldera) {
      filter.add(new Option("With an enclosed depression", "enclosed"), 1);
      filter.add(new Option("With a mapped outline", "outline"), 2);
    } else filter.querySelector('[value="gazetteer"]').remove();
    get("basin-method").href = `../research/seafloor-gazetteer-v1.md#${plural.replaceAll(" ", "-")}`;
    if (supplementary) {
      get("basin-lead").textContent = "Compare depth and slope across mapped ridges, provinces and other features. Small outlines show how many native grid cells support the measurements.";
      get("basin-selector-label").textContent = "Named feature";
      get("basin-line-atlas").textContent = "Seafloor reference lines";
      get("basin-method").href = "../research/seafloor-gazetteer-v1.md#supplementary-mapped-surveys";
    }
    get("basin-download").href = `${slug}-data.json`;
    get("basin-map").setAttribute("aria-label", `${outlineLabel} depth samples in an equal-area view`);
    return;
  }
  if (!bank) return;
  document.title = "Banks · Ocean States of the World";
  get("main").classList.add("bank-survey");
  const labels = {
    "basin-skip": "Skip to the bank atlas", "basin-title": "Banks",
    "basin-lead": "See where the shallower seabed lies within a mapped bank and how much area it covers.",
    "basin-status": "Loading bank measurements…", "basin-selector-label": "Bank", "basin-link": "Link to this bank",
    "basin-band-label": "Depth range to highlight",
    "basin-map-caption": "Equal-area view. Gold marks the shallowest sampled cell. Grey marks samples without an eligible submerged grid reading.",
    "basin-chart-caption": "Bars show the share of sampled submerged area in each depth range. The ranges have different intervals, and the map uses the same colours.",
    "basin-download": "Download bank measurements and source receipt (JSON)",
  };
  for (const [id, text] of Object.entries(labels)) get(id).textContent = text;
  get("basin-coverage").options[0].textContent = "All banks";
  get("basin-method").href = "../research/seafloor-gazetteer-v1.md#banks";
  get("basin-download").href = "bank-data.json";
  get("basin-map").setAttribute("aria-label", "Bank depth samples in an equal-area view");
}

function svg(tag, attributes = {}, content) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (content !== undefined) node.textContent = content;
  return node;
}

function facts(container, entries) {
  container.replaceChildren(...entries.map(([name, value]) => {
    const item = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = name;
    description.textContent = value;
    item.append(term, description);
    return item;
  }));
}

function decode(map, field = "depths_i16le") {
  const bytes = Uint8Array.from(atob(map[field]), (character) => character.charCodeAt(0));
  const view = new DataView(bytes.buffer);
  const [rows, columns] = map.shape;
  if (bytes.length !== rows * columns * 2) throw new Error("Survey map dimensions disagree with its cells");
  return Int16Array.from({ length: rows * columns }, (_, index) => view.getInt16(index * 2, true));
}

function bandLabel(band, edges) {
  return `${number(edges[band])}–${number(edges[band + 1])} m`;
}

function offerCsv(link, filename, rows) {
  if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
  link.download = filename;
  link.href = URL.createObjectURL(new Blob([`${rows.map((row) => row.join(",")).join("\n")}\n`], { type: "text/csv;charset=utf-8" }));
}

function drawMap(map, cells, statistics, edges, highlight, bandColor, terrainColor, highs = [], showPassage = false) {
  const mapNode = get("basin-map");
  const [rows, columns] = map.shape;
  const cellCorners = map.coverage_cells?.flatMap((cell) => cell.outline) ?? [];
  const gridColumns = cellCorners.map(([col]) => col);
  const gridRows = cellCorners.map(([, row]) => row);
  const west = Math.min(0, ...gridColumns), east = Math.max(columns, ...gridColumns);
  const north = Math.min(0, ...gridRows), south = Math.max(rows, ...gridRows);
  const scale = Math.min(518 / (east - west), 298 / (south - north));
  const left = (560 - (east + west) * scale) / 2;
  const top = (326 - (south + north) * scale) / 2;
  const raster = document.createElement("canvas");
  raster.width = columns;
  raster.height = rows;
  const context = raster.getContext("2d");
  const pixels = context.createImageData(columns, rows);
  for (const [index, depth] of cells.entries()) {
    if (depth < -1) continue;
    const band = bandFor(depth, edges);
    const rgba = terrainColor ? terrainColor(index)
      : depth < 0 ? [128, 145, 148, 165] : [...bandColor(band), highlight == null || highlight.has(band) ? 255 : 76];
    pixels.data.set(rgba, index * 4);
  }
  context.putImageData(pixels, 0, 0);
  const x = (col) => left + col * scale;
  const y = (row) => top + row * scale;
  mapNode.replaceChildren(svg("image", { href: raster.toDataURL("image/png"), x: left, y: top, width: columns * scale,
    height: rows * scale, "image-rendering": "pixelated" }));
  for (const cell of map.coverage_cells ?? []) {
    const boundary = svg("polygon", { points: cell.outline.map(([column, row]) => `${x(column)},${y(row)}`).join(" "),
      fill: "none", stroke: "#a9cccc", "stroke-width": 1.1, "stroke-dasharray": "5 4", "pointer-events": "all",
      "data-native-cell": cell.native_cell.join(",") });
    boundary.append(svg("title", {}, `Native cell ${cell.native_cell.join(", ")} · elevation ${measure(cell.elevation_m, "m")} · source code ${cell.tid ?? "Unavailable"}`));
    mapNode.append(boundary);
  }
  const path = map.outline.map((ring) => ring.map(([column, row], i) => `${i === 0 ? "M" : "L"}${x(column)} ${y(row)}`).join(" ") + " Z").join(" ");
  mapNode.append(svg("path", { d: path, fill: "none", stroke: "#daefee", "stroke-width": 1.2 }));
  const witness = bank || shallowSurvey ? statistics.shallowest_sample : statistics.deepest_sample;
  if ((!terrainColor || depressionSurvey) && witness && !showPassage && !statistics.saddle) {
    const [witnessColumn, witnessRow] = witness.map_cell;
    const marker = svg("circle", { cx: x(witnessColumn + .5), cy: y(witnessRow + .5), r: 5.4, fill: "#ffd083", stroke: "#123543", "stroke-width": 1.6 });
    marker.append(svg("title", {}, `${bank || shallowSurvey ? "Shallowest" : "Deepest"} sampled cell · ${measure(witness.depth_m, "m")} · source code ${witness.tid}`));
    mapNode.append(marker);
  }
  if (highs.length && statistics.nearest_high_pair) {
    const [[aCol, aRow], [bCol, bRow]] = statistics.nearest_high_pair.map((i) => highs[i].map_cell);
    const pair = svg("line", { x1: x(aCol + .5), y1: y(aRow + .5), x2: x(bCol + .5), y2: y(bRow + .5), stroke: "#ffd083",
      "stroke-dasharray": "3 2", "stroke-width": 2, "data-high-pair": "closest" });
    pair.append(svg("title", {}, `Closest resolved highs · ${measure(statistics.nearest_high_spacing_km, "km", 2)}`));
    mapNode.append(pair);
  }
  for (const high of highs) {
    const [column, row] = high.map_cell;
    const marker = svg("circle", { cx: x(column + .5), cy: y(row + .5), r: 4, fill: "#ffd083", stroke: "#123543",
      "stroke-width": 1.1, "data-high": high.depth_m });
    marker.append(svg("title", {}, `${measure(high.depth_m, "m")} deep · ${measure(high.relief_m, "m", 1)} above the surrounding median · source code ${high.tid}`));
    mapNode.append(marker);
  }
  for (const line of map.reference_lines ?? []) {
    const points = line.map(([col, row]) => `${x(col)},${y(row)}`).join(" ");
    const reference = svg("polyline", { points, fill: "none", stroke: "#eff9f8", "stroke-width": 1.2,
      "stroke-dasharray": "3 3", [saddleSurvey ? "data-saddle-reference" : "data-passage-reference"]: "line" });
    reference.append(svg("title", {}, "Gazetteer reference line"));
    mapNode.append(reference);
  }
  if (statistics.saddle) {
    for (const axis of statistics.saddle.axes) {
      const points = axis.samples.map(([, col, row]) => `${x(col + .5)},${y(row + .5)}`).join(" ");
      const line = { points, fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round" };
      mapNode.append(svg("polyline", { ...line, stroke: "#123543", "stroke-width": 5.5 }),
        svg("polyline", { ...line, stroke: saddleColors[axis.direction], "stroke-width": 2.8, "data-saddle-axis": axis.direction }));
    }
    const [col, row] = statistics.saddle.map_cell;
    const marker = svg("circle", { cx: x(col + .5), cy: y(row + .5), r: 5.4, fill: "#fff5da", stroke: "#123543",
      "stroke-width": 1.6, "data-saddle-depth": statistics.saddle.depth_m });
    marker.append(svg("title", {}, `Saddle candidate · ${measure(statistics.saddle.depth_m, "m")} deep · source code ${statistics.saddle.tid}`));
    mapNode.append(marker);
  }
  if (showPassage) {
    const points = map.passage.cells.map(([col, row]) => `${x(col + .5)},${y(row + .5)}`).join(" ");
    const route = { points, fill: "none", "stroke-linejoin": "round", "stroke-linecap": "round" };
    mapNode.append(svg("polyline", { ...route, stroke: "#123543", "stroke-width": 5.5 }),
      svg("polyline", { ...route, stroke: "#aff9e3", "stroke-width": 2.8, "data-passage": "route" }));
    for (const [col, row] of [map.passage.cells[0], map.passage.cells.at(-1)]) {
      mapNode.append(svg("circle", { cx: x(col + .5), cy: y(row + .5), r: 4.2, fill: "#aff9e3", stroke: "#123543", "stroke-width": 1.3 }));
    }
    const [col, row] = map.passage.limiting_cell;
    const marker = svg("circle", { cx: x(col + .5), cy: y(row + .5), r: 5.4, fill: "#ffd083", stroke: "#123543",
      "stroke-width": 1.6, "data-passage-limit": statistics.passage.minimum_depth_m });
    marker.append(svg("title", {}, `Limiting depth · ${measure(statistics.passage.minimum_depth_m, "m")} · source code ${statistics.passage.tid}`));
    mapNode.append(marker);
  }
  const distance = [.01, .025, .05, .1, .25, .5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
    .filter((km) => km / statistics.spacing_km * scale <= 132).at(-1);
  const end = 24 + distance / statistics.spacing_km * scale;
  mapNode.append(svg("path", { d: `M24 330v5H${end}v-5`, fill: "none", stroke: "#f5fbfb", "stroke-width": 1.6 }),
    svg("text", { x: 24, y: 352 }, distance < .5 || (shallowSurvey && distance < 1) ? measure(distance * 1000, "m") : measure(distance, "km", 1)));
  return { left, top, scale };
}

function drawHistogram(statistics, edges, highlight, bandColor) {
  const histogram = get("basin-histogram");
  const counts = statistics.band_counts;
  const first = Math.max(0, counts.findIndex(Boolean) - 1);
  const last = Math.min(counts.length - 1, counts.findLastIndex(Boolean) + 1);
  const count = last - first + 1;
  const maximum = Math.max(...counts) / statistics.wet_count * 100;
  const tick = [2, 5, 10, 20, 25].find((size) => maximum / size <= 4) ?? 25;
  const ceiling = Math.ceil(maximum / tick) * tick;
  const x = (band) => 81 + (band - first) / count * 456;
  const y = (percent) => 292 - percent / ceiling * 256;
  histogram.replaceChildren();
  for (let percent = 0; percent <= ceiling; percent += tick) {
    histogram.append(svg("line", { x1: 81, x2: 537, y1: y(percent), y2: y(percent), class: "basin-grid" }),
      svg("text", { x: 73, y: y(percent) + 4, "text-anchor": "end" }, `${percent}%`));
  }
  for (let band = first; band <= last; band++) {
    if (!counts[band]) continue;
    const percent = counts[band] / statistics.wet_count * 100;
    const bar = svg("rect", { x: x(band) + 2, width: 456 / count - 4, y: y(percent), height: 292 - y(percent),
      fill: `rgb(${bandColor(band).join(" ")})`, opacity: highlight == null || highlight.has(band) ? 1 : .34, "data-band": band,
      stroke: highlight?.has(band) ? "#ffd083" : "none", "stroke-width": 2 });
    bar.append(svg("title", {}, `${bandLabel(band, edges)} · ${number(percent, 1)}% of sampled submerged area`));
    histogram.append(bar);
  }
  const every = Math.max(1, Math.ceil(count / 5));
  for (let band = first; band <= last + 1; band += every) {
    histogram.append(svg("text", { x: x(band), y: 316, "text-anchor": band === last + 1 ? "end" : "middle" }, number(edges[band])));
  }
  histogram.append(svg("text", { x: 309, y: 347, "text-anchor": "middle" }, bank || shallowSurvey || rise || hasSlopeLayer || reliefSurvey ? "Depth-range boundaries (m)" : "Depth below sea level (m)"),
    svg("text", { x: 22, y: 164, "text-anchor": "middle", transform: "rotate(-90 22 164)" }, "Sampled seabed area"));
}

function drawSaddleSections(saddle) {
  const chart = get("basin-histogram");
  const depths = saddle.axes.flatMap((axis) => axis.samples.map((sample) => sample[5]));
  const minimum = Math.min(...depths), maximum = Math.max(...depths);
  const tick = [25, 50, 100, 200, 250, 500, 1000, 2000].find((size) => (maximum - minimum) / size <= 4) ?? 4000;
  const shallow = Math.floor(minimum / tick) * tick, deep = Math.ceil(maximum / tick) * tick;
  const reach = saddle.arm_band_km[1];
  const x = (offset) => 303 + (offset / reach) * 222;
  const y = (depth) => 38 + (depth - shallow) / (deep - shallow) * 254;
  chart.replaceChildren();
  for (let depth = shallow; depth <= deep; depth += tick) {
    chart.append(svg("line", { x1: 81, x2: 525, y1: y(depth), y2: y(depth), class: "basin-grid" }),
      svg("text", { x: 73, y: y(depth) + 4, "text-anchor": "end" }, number(depth)));
  }
  for (const offset of [-reach, -reach / 2, 0, reach / 2, reach]) {
    chart.append(svg("text", { x: x(offset), y: 316, "text-anchor": "middle" }, number(offset, 2)));
  }
  chart.append(svg("line", { x1: x(0), x2: x(0), y1: y(shallow), y2: y(deep), stroke: "#d8ecee", "stroke-dasharray": "4 4", opacity: .6 }));
  for (const axis of saddle.axes) {
    const points = axis.samples.map(([offset, , , , , depth]) => `${x(offset)},${y(depth)}`).join(" ");
    chart.append(svg("polyline", { points, fill: "none", stroke: saddleColors[axis.direction], "stroke-width": 2.7,
      "stroke-linecap": "round", "stroke-linejoin": "round", "data-saddle-profile": axis.direction }));
  }
  chart.append(svg("circle", { cx: x(0), cy: y(saddle.depth_m), r: 4, fill: "#fff5da", stroke: "#123543", "stroke-width": 1.5 }),
    svg("text", { x: 303, y: 347, "text-anchor": "middle" }, "Distance from the crossing (km)"),
    svg("text", { x: 22, y: 164, "text-anchor": "middle", transform: "rotate(-90 22 164)" }, "Depth below sea level (m)"));
}

function drawTerrainChart(distribution, cutoffBin, above = false) {
  const chart = get("basin-histogram");
  const { counts, sample_count: total } = distribution;
  const limits = distribution[terrainBands.limits];
  const unit = slopeSurvey ? "°" : " m";
  const labels = [`0–${limits[0]}${unit}`, ...limits.slice(1).map((limit, i) => `${limits[i]}–${limit}${unit}`), `Over ${limits.at(-1)}${unit}`];
  chart.replaceChildren();
  for (let i = 0; i < counts.length; i++) {
    const percent = 100 * counts[i] / total;
    const y = 33 + i * 57;
    const color = terrainBands.colors[i + 1].slice(0, 3);
    const bar = svg("rect", { x: 129, y, width: percent * 3.7, height: 30, fill: `rgb(${color.join(" ")})`,
      opacity: cutoffBin && (above ? i + 1 <= cutoffBin : i + 1 > cutoffBin) ? .36 : 1, [`data-${terrainBands.layer}-limit`]: limits[i] ?? "all" });
    bar.append(svg("title", {}, `${labels[i]} · ${number(percent, 1)}%`));
    chart.append(svg("text", { x: 117, y: y + 20, "text-anchor": "end" }, labels[i]), bar,
      svg("text", { x: 138 + percent * 3.7, y: y + 20 }, `${number(percent, 1)}%`));
  }
  chart.append(svg("text", { x: 315, y: 342, "text-anchor": "middle" }, `Share of positions with a ${terrainBands.layer} estimate`));
}

async function load() {
  configure();
  const response = await fetch(`${slug}-data.json`);
  if (!response.ok) throw new Error("Area survey data request failed");
  const index = await response.json();
  if (index.schema !== `osw.${slug}-gazetteer.v1`) throw new Error("Unsupported area survey data");
  const original = new URLSearchParams(location.search);
  const search = get("basin-search"), filter = get("basin-coverage"), chooser = get("basin-select"), bands = get("basin-band");
  const include = { all: () => true, measured: supported, limited: (basin) => Boolean(basin.bathymetry?.limit),
    outline: (basin) => Boolean(basin.bathymetry),
    saddle: (basin) => Boolean(basin.bathymetry?.saddle),
    enclosed: (basin) => Boolean(basin.bathymetry?.enclosures?.length),
    gazetteer: (basin) => !basin.bathymetry };
  const features = lineAndOutline && !shoal && !saddleSurvey && !caldera && !guyotGroup && !plain && !province ? index.features.filter((feature) => feature.bathymetry) : index.features;
  const list = new Map(features.map((basin) => [String(basin.id), basin]));
  const edges = index.band_edges_m ?? Array.from({ length: 12000 / index.band_m + 1 }, (_, edge) => edge * index.band_m);
  if (Array.from(filter.options).some((option) => option.value === original.get("coverage"))) filter.value = original.get("coverage");
  const mapCaption = get("basin-map-caption");
  const depthCaption = mapCaption.textContent;
  const chartCaption = get("basin-chart-caption");
  const depthChartCaption = chartCaption.textContent;
  const chart = get("basin-histogram");
  const depthChartLabel = chart.getAttribute("aria-label");
  let active, map, cells, frame, slopeClasses, enclosureLabels;

  function link(remember) {
    const query = new URLSearchParams({ feature: active.id });
    if (slug !== "basin") query.set("type", slug);
    if (filter.value !== "all") query.set("coverage", filter.value);
    if (supported(active) && bands.value !== "") {
      if (terrainBands && bands.value.startsWith(terrainBands.option)) {
        query.set("layer", terrainBands.layer);
        const value = bands.value.slice(terrainBands.option.length + 1);
        if (value.startsWith("above-")) query.set("min", value.slice(6));
        else if (value) query.set("max", value);
      } else if (["slope", "passage", "caps"].includes(bands.value)) query.set("layer", bands.value);
      else if (bands.value.startsWith("top-")) query.set("top", bands.value.slice(4));
      else if (bands.value.startsWith("floor-")) query.set("floor", bands.value.slice(6));
      else if (bands.value.startsWith("enclosure-")) query.set("enclosure", bands.value.slice(10));
      else if (bands.value.startsWith("under-")) query.set("shallow", bands.value.slice(6));
      else query.set("band", edges[Number(bands.value)]);
    }
    if (caldera && supported(active) && bands.value === "") query.set("layer", "depth");
    const address = `?${query}${supported(active) || (showCoverage && active.bathymetry) ? distribution : ""}`;
    get("basin-link").href = address;
    if (remember) history.replaceState(null, "", address);
  }

  function selectBand(remember) {
    const statistics = active.bathymetry;
    const showSlope = bands.value === "slope";
    const showPassage = bands.value === "passage";
    const showSaddle = statistics.saddle && bands.value === "";
    const showCaps = bands.value === "caps";
    const showTerrainBands = terrainBands && bands.value.startsWith(terrainBands.option);
    const terrainDistribution = showTerrainBands ? statistics[terrainBands.distributionKey] : null;
    const terrainChoice = showTerrainBands ? bands.value.slice(terrainBands.option.length + 1) : "";
    const above = terrainChoice.startsWith("above-");
    const cutoff = terrainChoice ? Number(above ? terrainChoice.slice(6) : terrainChoice) : null;
    const terrainBin = cutoff == null ? 0 : terrainDistribution[terrainBands.limits].indexOf(cutoff) + 1;
    const topLevel = bands.value.startsWith("top-") && statistics.top_levels.find((level) => level.below_reference_m === Number(bands.value.slice(4)));
    const floorLevel = bands.value.startsWith("floor-") && statistics.floor_levels.find((level) => level.height_m === Number(bands.value.slice(6)));
    const enclosureIndex = bands.value.startsWith("enclosure-") ? Number(bands.value.slice(10)) : 0;
    const enclosure = enclosureIndex ? statistics.enclosures[enclosureIndex - 1] : null;
    const showTerrain = showSlope || Boolean(topLevel) || showTerrainBands || showCaps;
    const threshold = bands.value.startsWith("under-") ? Number(bands.value.slice(6)) : null;
    const band = bands.value === "" || threshold != null || showTerrain || floorLevel || enclosure || showPassage ? null : Number(bands.value);
    const highlight = threshold != null ? new Set(statistics.band_counts.flatMap((_, i) => edges[i + 1] <= threshold ? [i] : []))
      : band == null ? null : new Set([band]);
    const bandColor = surveyColors(statistics.band_counts);
    let terrain = showSlope ? slopeClasses : null;
    if (topLevel) {
      const largest = atob(map.largest_top_patch_u8[topLevel.below_reference_m]);
      if (largest.length !== cells.length) throw new Error("Top patch dimensions disagree with depth map");
      terrain = Uint8Array.from(slopeClasses, (value, i) => {
        if (value === 1 && cells[i] <= topLevel.depth_m) return largest.charCodeAt(i) ? 1 : 3;
        return value ? 2 : 0;
      });
    }
    const floorMask = floorLevel ? atob(map.floor_patches_u8[floorLevel.height_m]) : null;
    const capMask = showCaps ? atob(map.summit_cap_u8) : null;
    if (floorMask && floorMask.length !== cells.length) throw new Error("Floor patch dimensions disagree with depth map");
    if (capMask && capMask.length !== cells.length) throw new Error("Summit cap dimensions disagree with depth map");
    const terrainColor = floorMask || capMask || enclosure ? (i) => {
      if (enclosure ? enclosureLabels[i] === enclosureIndex : (floorMask ?? capMask).charCodeAt(i)) return [128, 235, 218, 255];
      return cells[i] < 0 ? slopeColors[0] : [...bandColor(bandFor(cells[i], edges)), 125];
    } : showTerrainBands ? (i) => {
      const band = slopeClasses[i];
      const rgba = terrainBands.colors[band];
      return terrainBin && band && (above ? band <= terrainBin : band > terrainBin) ? [...rgba.slice(0, 3), 76] : rgba;
    } : terrain ? (i) => slopeColors[terrain[i]] : null;
    frame = drawMap(map, cells, enclosure ? { ...statistics, deepest_sample: enclosure.floor } : statistics, edges, highlight, bandColor, terrainColor,
      reliefSurvey && (showTerrainBands || showCaps) ? statistics.resolved_highs : [], showPassage);
    if (enclosure) {
      const [col, row] = enclosure.limiting_cell;
      const [endCol, endRow] = enclosure.boundary_cell;
      const x = (column) => frame.left + (column + .5) * frame.scale;
      const y = (mapRow) => frame.top + (mapRow + .5) * frame.scale;
      const limit = svg("circle", { cx: x(col), cy: y(row), r: 4.8, fill: "#ffc0db", stroke: "#123543", "stroke-width": 1.3,
        "data-enclosure-limit": enclosure.boundary_depth_m });
      limit.append(svg("title", {}, `Depth that connects the floor to an edge · ${measure(enclosure.boundary_depth_m, "m")}`));
      get("basin-map").append(limit, svg("circle", { cx: x(endCol), cy: y(endRow), r: 6.5, fill: "none", stroke: "#fff5da", "stroke-width": 1.4 }));
    }
    const patchOutlines = map.shallow_patch_outlines?.[threshold];
    if (patchOutlines?.length) {
      const path = patchOutlines.map((ring) => ring.map(([col, row], i) =>
        `${i ? "L" : "M"}${frame.left + col * frame.scale} ${frame.top + row * frame.scale}`).join(" ") + " Z").join(" ");
      get("basin-map").append(svg("path", { d: path, fill: "none", stroke: "#123543", "stroke-width": 4 }),
        svg("path", { d: path, fill: "none", stroke: "#ffd083", "stroke-width": 1.6, "data-shallow-patches": threshold }));
    }
    if (showSaddle) drawSaddleSections(statistics.saddle);
    else if (showTerrainBands) drawTerrainChart(terrainDistribution, terrainBin, above);
    else drawHistogram(statistics, edges, highlight, bandColor);
    let note = "All depth bands shown.";
    if (showTerrainBands) {
      const count = (above ? terrainDistribution.counts.slice(terrainBin) : terrainDistribution.counts.slice(0, terrainBin || 1)).reduce((sum, value) => sum + value, 0);
      const percent = count / terrainDistribution.sample_count * 100;
      const limit = cutoff ?? terrainDistribution[terrainBands.limits][0];
      const scale = slopeSurvey ? `Slope estimates span ${measure(terrainDistribution.span_km, "km", canyonGroup || slopeFace ? 2 : 1)}.`
        : `Local relief uses the middle 80% of sampled depths within ${measure(terrainDistribution.radius_km, "km", 1)}.`;
      note = `${number(percent, 1)}% of the ${number(terrainDistribution.sample_count)} positions with a ${terrainBands.layer} estimate are ${above ? "above" : "at or below"} ${measure(limit, terrainBands.unit, 2)}. ${scale}`;
      if (slopeFace && !cutoff) note = `The map shows estimated slope at ${number(terrainDistribution.sample_count)} positions. ${scale}`;
      if (reliefSurvey && cutoff == null) note = `The map shows local relief at ${number(terrainDistribution.sample_count)} positions. ${scale}`;
    } else if (showCaps) {
      const closed = statistics.resolved_highs.filter((high) => high.cap.closed);
      const largest = closed.reduce((best, high) => high.cap.area_in_outline_km2 > best.cap.area_in_outline_km2 ? high : best);
      note = `The map shows ${number(closed.length)} closed ${closed.length === 1 ? "cap" : "caps"} at ${measure(statistics.cap_drop_m, "m")} below each high. The largest covers about ${measure(largest.cap.area_in_outline_km2, "km²", 2)} and fits within ${number(largest.cap.length_km, 2)} × ${measure(largest.cap.width_km, "km", 2)}.`;
      if ((fan || canyonGroup) && cutoff == null) note = `The map shows estimated slope at ${number(terrainDistribution.sample_count)} positions. ${scale}`;
    } else if (floorLevel) {
      const area = measure(floorLevel.area_in_outline_km2, "km²", 2);
      note = `At ${measure(floorLevel.height_m, "m")} above the deepest sampled cell, the connected patch covers about ${area} inside the outline.`;
      if (floorLevel.closed) note += ` Its bounding rectangle is ${number(floorLevel.length_km, 2)} × ${measure(floorLevel.width_km, "km", 2)}.`;
      if (floorLevel.touches_outline) note += " The patch reaches the outline edge.";
      if (floorLevel.touches_missing_depth) note += " The patch reaches a gap in depth data.";
      if (floorLevel.native_cell_count < 4) note += " The patch has fewer than four distinct grid cells.";
    } else if (enclosure) {
      const edge = enclosure.connects_to_outline && enclosure.connects_to_coverage_gap ? "the outline edge and a gap in submerged readings"
        : enclosure.connects_to_outline ? "the outline edge" : "a gap in submerged readings";
      note = `This floor is ${measure(enclosure.floor.depth_m, "m")} deep. It first connects to ${edge} at ${measure(enclosure.boundary_depth_m, "m")} depth, ${measure(enclosure.height_above_floor_m, "m")} above the floor.`;
      note += ` The enclosed area is about ${measure(enclosure.area_km2, "km²", 2)} and spans ${number(enclosure.length_km, 2)} × ${measure(enclosure.width_km, "km", 2)}. Estimated volume below the connection depth is ${measure(enclosure.volume_km3, "km³", 4)}.`;
    } else if (topLevel) {
      const slope = statistics.slope_coverage;
      note = `About ${measure(topLevel.estimated_area_km2, "km²")} lies at depths of ${measure(topLevel.depth_m, "m")} or less and slopes of ${slope.threshold_deg}° or less. This is ${number(topLevel.pct_of_slope_samples, 1)}% of positions with a slope estimate.`;
      if (topLevel.largest_patch_area_km2) note += ` The largest connected patch covers about ${measure(topLevel.largest_patch_area_km2, "km²")}.`;
      note += ` Slope estimates use a ${measure(slope.span_km, "km", 1)} span.`;
    } else if (showSlope) {
      const slope = statistics.slope_coverage;
      note = `${number(slope.gentle_pct, 1)}% of the ${number(slope.supported_count)} positions with a slope estimate are at or below ${slope.threshold_deg}°. Each estimate uses a ${measure(slope.span_km, "km", 1)} span along two perpendicular axes.`;
    } else if (threshold != null) {
      const shallow = statistics.shallow_thresholds.find((row) => row.depth_m === threshold);
      const areaDigits = shoal ? 2 : reef ? (shallow.estimated_area_km2 < 10 ? 2 : 0) : 1;
      note = shallow.count ? `Depths shallower than ${measure(threshold, "m")} cover an estimated ${measure(shallow.estimated_area_km2, "km²", areaDigits)}, or ${number(shallow.wet_area_pct, 1)}% of the sampled submerged area.`
        : `0 of ${number(statistics.wet_count)} submerged samples are shallower than ${measure(threshold, "m")}.`;
      if (seamountGroup && shallow.count) {
        note += ` ${number(shallow.patch_count)} ${shallow.patch_count === 1 ? "patch meets" : "patches meet"} the four-sample minimum.`;
        if (shallow.patch_count) note += ` The largest covers about ${measure(shallow.largest_patch_area_km2, "km²", 1)}.`;
      }
      if (shallowPatches && shallow.largest_patch) {
        const patch = shallow.largest_patch;
        if (reefGroup || bankGroup) note += ` ${number(shallow.patch_count)} ${shallow.patch_count === 1 ? "patch meets" : "patches meet"} the four-cell minimum. The largest covers about ${measure(patch.area_km2, "km²", 2)} inside the outline.`;
        note += patch.closed ? ` The largest connected patch fits within ${number(patch.length_km, 2)} × ${measure(patch.width_km, "km", 2)}.`
          : ` The largest connected patch reaches ${patch.touches_outline && patch.touches_missing_depth ? "the outline edge and a gap in depth data"
            : patch.touches_outline ? "the outline edge" : patch.touches_missing_depth ? "a gap in depth data" : "the outline edge or a gap in depth data"}.`;
      }
    } else if (showPassage) {
      note = `Every step on this route is at least ${measure(statistics.passage.minimum_depth_m, "m")} deep. The route spans ${measure(statistics.passage.length_km, "km", 2)} along sampled grid steps.`;
    } else if (band != null) {
      const percent = statistics.band_counts[band] / statistics.wet_count * 100;
      note = `${bandLabel(band, edges)} accounts for ${number(percent, 1)}% of the sampled submerged area.`;
    }
    if (hasSlopeLayer) {
      get("basin-distribution-title").textContent = topLevel ? "Shallow, gently sloping surface" : showSlope ? "Seafloor slope and depth" : "Seabed area by depth";
      const missing = "Grey marks positions where the estimate lacks five distinct submerged readings.";
      mapCaption.textContent = topLevel ? `Mint marks the largest connected patch. Cyan marks the remaining shallow, gentle seabed and purple marks other seabed with a slope estimate. ${missing}`
        : showSlope ? `Mint marks slopes at or below ${statistics.slope_coverage.threshold_deg}°. Purple marks steeper slopes. ${missing}` : depthCaption;
      chartCaption.textContent = showTerrain ? "The chart shows the share of sampled submerged area in each depth range." : depthChartCaption;
    }
    if (terrainBands) {
      get("basin-distribution-title").textContent = showCaps ? "Closed summit caps" : showTerrainBands ? terrainBands.title : "Seabed area by depth";
      chart.setAttribute("aria-label", showTerrainBands ? `Share of surveyed locations in each ${terrainBands.layer} range` : depthChartLabel);
      mapCaption.textContent = showTerrainBands
        ? `Mint marks the lowest ${terrainBands.layer} band. Colours run toward purple and pink as ${terrainBands.layer} increases. Grey marks positions without an estimate.` : depthCaption;
      if (showCaps) mapCaption.textContent = "Mint shows closed summit caps over muted depth bands. Gold marks all resolved highs.";
      if (reliefSurvey && showTerrainBands && statistics.resolved_highs.length) mapCaption.textContent += " Gold marks the resolved highs.";
      if (reliefSurvey && (showTerrainBands || showCaps) && statistics.nearest_high_pair) mapCaption.textContent += " A dashed line joins the closest pair.";
      chartCaption.textContent = showTerrainBands ? `Select a bar to highlight that ${terrainBands.layer} range and every lower range on the map.` : depthChartCaption;
    }
    if (shallowSurvey) mapCaption.textContent = patchOutlines?.length ? `${depthCaption} Gold outlines mark the connected shallow patches.` : depthCaption;
    if (depressionSurvey) {
      get("basin-distribution-title").textContent = enclosure ? "Enclosed caldera floor" : floorLevel ? "Connected depression floor" : "Seabed area by depth";
      mapCaption.textContent = enclosure ? "Mint marks the enclosed floor and gold marks its deepest cell. Pink marks the limiting cell, and a white ring marks the edge it connects to."
        : floorLevel ? "Mint shows the patch connected to the deepest sampled cell, marked in gold. Muted colours show the surrounding depth bands." : depthCaption;
    }
    if (gap || passage) {
      get("basin-distribution-title").textContent = showPassage ? "Deepest connected route" : "Seabed area by depth";
      mapCaption.textContent = showPassage ? `Mint traces a connected grid route between the two ${passage ? "end zones" : "end bands"}. Gold marks the shallowest cell along that route.` : depthCaption;
      if (passage) mapCaption.textContent += " White marks the corridor boundary. The dashed line traces the gazetteer reference.";
    }
    if (saddleSurvey) {
      get("basin-distribution-title").textContent = showSaddle ? "Saddle map and perpendicular sections" : "Seabed area by depth";
      if (showSaddle) note = `The sections cross at ${measure(statistics.saddle.depth_m, "m")}. The four arms each show at least ${measure(statistics.saddle.minimum_relief_m, "m", 1)} of relief.`;
      const boundary = statistics.corridor_half_width_km ? "The dashed line traces the gazetteer, and the white line bounds the survey corridor." : "The white line traces the gazetteer outline.";
      mapCaption.textContent = statistics.saddle ? `Orange and mint trace the paired sections. The pale dot marks where they cross. ${boundary}` : `${depthCaption} ${boundary}`;
      chartCaption.textContent = showSaddle ? "Orange deepens away from the crossing. Mint shoals toward the two shoulders." : depthChartCaption;
      chart.setAttribute("aria-label", showSaddle ? "Perpendicular depth sections across a grid-scale saddle candidate" : depthChartLabel);
    }
    get("basin-band-note").textContent = note;
    for (const row of get("basin-rows").children) row.classList.toggle("selected-band", Boolean(highlight?.has(Number(row.dataset.band))));
    link(remember);
  }

  function selectBasin(id, requestedBand, remember) {
    active = list.get(String(id));
    chooser.value = id;
    get("basin-record").hidden = false;
    get("basin-name").textContent = active.name;
    get("basin-gazetteer").href = active.source_url;
    get("basin-inventory").href = `seafloor-inventory.html?type=${encodeURIComponent(active.type)}&feature=${active.id}`;
    const line = get("basin-line-survey");
    line.hidden = !lineAndOutline || !active.parts?.length;
    if (!line.hidden) {
      line.href = `ridges.html?type=${slug}&feature=${active.id}#${slug}-survey`;
      line.textContent = `Open the ${outlineType} sections`;
    }
    const statistics = active.bathymetry;
    const coverageMap = showCoverage && Boolean(statistics?.limit);
    const outlineArea = saddleSurvey || caldera ? statistics?.survey_area_km2 : passage ? statistics?.corridor_area_km2 : showCoverage ? statistics?.outline_area_km2 : active.outline_area_km2;
    const summary = [];
    if (supplementary) summary.push(["Gazetteer feature term", active.type]);
    if (outlineArea != null) summary.push([passage || statistics?.corridor_half_width_km ? "Survey corridor area" : "Gazetteer outline area", measure(outlineArea, "km²", showCoverage && outlineArea < 1 ? 4 : 1)]);
    if (active.reference_line_km != null) summary.push(["Mapped line length", measure(active.reference_line_km, "km", 1)]);
    if (active.reported.dimensions) summary.push(["Reported dimensions", active.reported.dimensions]);
    if ((shallowSurvey || caldera) && active.reported.min_depth_m != null && active.reported.max_depth_m != null) summary.push(["Gazetteer-reported depths",
      `${number(active.reported.min_depth_m)}–${measure(active.reported.max_depth_m, "m")}`]);
    else if (shoal && active.reported.min_depth_m != null) summary.push(["Gazetteer-reported minimum depth", measure(active.reported.min_depth_m, "m")]);
    else if (caldera && active.reported.max_depth_m != null) summary.push(["Gazetteer-reported maximum depth", measure(active.reported.max_depth_m, "m")]);
    if (showCoverage && statistics) summary.push(["Distinct submerged GEBCO cells", number(statistics.wet_native_count)]);
    if ((shoal || saddleSurvey || caldera || guyotGroup || plain || province) && !statistics) summary.push(["Gazetteer locator (latitude, longitude)", `${number(active.locator[1], 5)}°, ${number(active.locator[0], 5)}°`]);
    const measured = supported(active);
    const terrainDownload = get("basin-slope-csv");
    const highsDownload = get("basin-highs-csv");
    highsDownload.hidden = caldera ? !statistics?.enclosures?.length : !(capGroup || chain) || !statistics?.resolved_highs?.length;
    const terrainDistribution = terrainBands && statistics?.[terrainBands.distributionKey];
    const shelfAreas = shelf && statistics?.slope_coverage?.supported_count;
    terrainDownload.hidden = !terrainDistribution?.sample_count && !statistics?.floor_levels?.length && !statistics?.passage && !(shallowPatches && measured) && !shelfAreas && !statistics?.saddle;
    if (measured) {
      summary.push(["Median seabed depth", measure(statistics.depth_p50_m, "m")],
        ["Middle 80% of sampled seabed", `${number(statistics.depth_p10_m)}–${measure(statistics.depth_p90_m, "m")}`]);
      if (plateau) summary.push(["Shallow reference depth (10th percentile)", measure(statistics.depth_p10_m, "m")]);
      if (shelfAreas) summary.push(["Gentle seabed within 200 m of the surface",
        `≈ ${measure(statistics.top_levels.find((level) => level.depth_m === 200).estimated_area_km2, "km²")}`]);
      if (slopeSurvey && terrainDistribution.sample_count) summary.push([canyonGroup ? "Median slope at supported positions" : "Median slope across the outline",
        measure(terrainDistribution.median_deg, "°", 3)]);
      if (plain && terrainDistribution.sample_count) {
        const level = terrainDistribution.counts[0] + terrainDistribution.counts[1];
        summary.push(["Estimated area sloping 0.25° or less", measure(outlineArea * level / statistics.sample_count, "km²", 1)]);
      }
      if (slopeFace && terrainDistribution.sample_count) {
        const steep = terrainDistribution.counts.slice(terrainDistribution.ceilings_deg.indexOf(2) + 1).reduce((sum, count) => sum + count, 0);
        summary.push(["Estimated seabed area above 2°", measure(outlineArea * steep / statistics.sample_count, "km²", 1)],
          ["Seabed positions with a slope estimate", `${number(terrainDistribution.sample_count)} of ${number(statistics.wet_count)}`]);
      }
      if (reliefSurvey && terrainDistribution.sample_count) {
        summary.push(["Median local relief", measure(terrainDistribution.median_m, "m")], ["Resolved highs", number(statistics.resolved_highs.length)]);
        if (statistics.nearest_high_spacing_km != null) summary.push(["Closest spacing between highs", measure(statistics.nearest_high_spacing_km, "km", capGroup || chain ? 2 : 1)]);
      }
      if (reliefSurvey && !terrainDistribution.sample_count) summary.push(["Local relief coverage", "Too few surrounding grid cells"]);
      if (capGroup) summary.push(["Closed summit caps", number(statistics.closed_cap_count)]);
      if (statistics.passage) summary.push(["Limiting depth on connected route", measure(statistics.passage.minimum_depth_m, "m")]);
      if (statistics.passage_limit) summary.push(["Connected route coverage", statistics.passage_limit]);
      if (caldera) summary.push(["Enclosed depressions", number(statistics.enclosures.length)]);
      if (statistics.saddle) {
        summary.push(["Saddle candidate depth", measure(statistics.saddle.depth_m, "m")],
          ["Smallest relief across the four arms", measure(statistics.saddle.minimum_relief_m, "m", 1)]);
        for (const axis of statistics.saddle.axes) {
          for (const width of axis.widths) {
            const label = axis.direction === "shoals" ? `Dip width ${width.offset_m} m above the crossing` : `Crest width ${width.offset_m} m below the crossing`;
            summary.push([label, measure(width.width_km, "km", 2)]);
          }
        }
        terrainDownload.textContent = "Download paired saddle sections (CSV)";
        offerCsv(terrainDownload, `saddle-${id}-sections.csv`, [
          ["direction_from_crossing", "grid_bearing_deg", "offset_km", "column", "row", "native_row", "native_column", "depth_m", "tid"],
          ...statistics.saddle.axes.flatMap((axis) => axis.samples.map((sample) => [axis.direction, axis.bearing_deg, ...sample])),
        ]);
      }
      if (bank || shallowSurvey) summary.push(["Shallowest sampled cell", measure(statistics.shallowest_sample.depth_m, "m")],
        ...statistics.shallow_thresholds.map((row) => [`Area shallower than ${measure(row.depth_m, "m")}`,
          row.count ? `≈ ${measure(row.estimated_area_km2, "km²", shoal ? 2 : reef ? (row.estimated_area_km2 < 10 ? 2 : 0) : 1)}`
            : shallowSurvey ? "0 sampled positions" : "0 sampled cells"]));
      else {
        summary.push(["Deepest sampled cell", measure(statistics.deepest_sample.depth_m, "m")]);
        if (!lineAndOutline) summary.push(["Volume below 3,000 m", `≈ ${volumeFormat.format(statistics.volume_below_3000m_km3)} km³`]);
      }
    }
    if (statistics?.limit) summary.push(["Submerged readings", `${number(statistics.wet_count)} of ${number(statistics.sample_count)}`]);
    facts(get("basin-facts"), summary);
    const enclosureLimit = caldera && measured && !statistics.enclosures.length
      ? "The grid did not resolve an enclosed depression with at least 25 m of relief and four distinct submerged cells inside this outline." : null;
    get("basin-limit").hidden = measured && !statistics.shallow_limit && !statistics.saddle_limit && !enclosureLimit;
    get("basin-limit").textContent = statistics?.limit ?? statistics?.shallow_limit ?? statistics?.saddle_limit
      ?? enclosureLimit
      ?? (saddleSurvey ? "The gazetteer gives a locator for this saddle." : "This gazetteer record has no mapped outline for the area survey.");
    const panel = get("basin-distribution");
    panel.hidden = !measured && !coverageMap;
    panel.classList.toggle("grid-coverage-only", coverageMap);
    for (const element of [get("basin-band-controls"), get("basin-band-note"), get("basin-histogram-figure"), get("basin-depth-table"), get("basin-csv")]) {
      element.hidden = coverageMap;
    }
    if (showCoverage && statistics) {
      get("basin-distribution-title").textContent = coverageMap ? `Grid coverage inside the ${outlineType} outline` : "Seabed area by depth";
      const spacing = shallowPatches || statistics.spacing_km < 1 ? measure(statistics.spacing_km * 1000, "m") : measure(statistics.spacing_km, "km", 2);
      get("basin-sampling").textContent = statistics.sample_count
        ? `${number(statistics.wet_count)} of ${number(statistics.sample_count)} equal-area positions ${statistics.wet_count === 1 ? "has" : "have"} an eligible submerged reading, from ${number(statistics.wet_native_count)} distinct native ${statistics.wet_native_count === 1 ? "cell" : "cells"}. Position spacing is ${spacing}.`
        : `No sample centre on the ${measure(statistics.spacing_km * 1000, "m")} lattice falls within this outline.`;
    }
    if (!measured) {
      if (coverageMap) {
        map = index.maps[id];
        cells = decode(map);
        frame = drawMap(map, cells, statistics, edges, null, color, (i) => cells[i] > 0 ? [128, 220, 220, 255] : slopeColors[0]);
        mapCaption.textContent = statistics.sample_count
          ? `Teal shows positions with an eligible submerged grid reading. Grey shows positions without one. The white line traces the mapped ${outlineType} outline.`
          : `The white line traces the mapped ${outlineType} outline.`;
        if (map.coverage_cells?.length) {
          mapCaption.textContent += " Dashed edges show the native GEBCO cells referenced by the sample positions.";
          terrainDownload.hidden = false;
          terrainDownload.textContent = "Download native grid cells (CSV)";
          offerCsv(terrainDownload, `${slug}-${id}-native-cells.csv`, [["row", "column", "elevation_m", "tid"],
            ...map.coverage_cells.map((cell) => [...cell.native_cell, cell.elevation_m, cell.tid])]);
        }
      }
      link(remember);
      return;
    }
    map = index.maps[id];
    cells = decode(map);
    enclosureLabels = map.enclosure_labels_i16le ? decode(map, "enclosure_labels_i16le") : null;
    const encodedSlopes = terrainBands ? map[terrainBands.mask] : hasSlopeLayer ? map.slope_class_u8 : null;
    slopeClasses = encodedSlopes ? Uint8Array.from(atob(encodedSlopes), (byte) => byte.charCodeAt(0)) : null;
    if (slopeClasses && slopeClasses.length !== cells.length) throw new Error("Slope map dimensions disagree with its cells");
    const nonzero = statistics.band_counts.map((count, band) => ({ count, band })).filter(({ count }) => count);
    bands.replaceChildren(new Option("All depth bands", ""),
      ...(statistics.passage ? [new Option("Deepest connected route", "passage")] : []),
      ...(statistics.enclosures ?? []).map((entry, i) => new Option(`Enclosed floor ${i + 1} · ${measure(entry.floor.depth_m, "m")} deep`, `enclosure-${i + 1}`)),
      ...(statistics.closed_cap_count ? [new Option(`Closed caps ${statistics.cap_drop_m} m below highs`, "caps")] : []),
      ...(statistics.slope_coverage?.supported_count ? [new Option("Seafloor slope", "slope")] : []),
      ...(terrainDistribution?.sample_count ? [new Option(`All ${terrainBands.layer} bands`, terrainBands.option),
        ...terrainDistribution[terrainBands.limits].map((limit) => new Option(`Highlight ${terrainBands.layer} at or below ${measure(limit, terrainBands.unit, 2)}`,
          `${terrainBands.option}-${limit}`)),
        ...(slopeFace ? [2, 5].map((limit) => new Option(`Highlight slope above ${measure(limit, "°")}`, `${terrainBands.option}-above-${limit}`)) : [])] : []),
      ...(statistics.slope_coverage?.supported_count ? (statistics.top_levels ?? []).map(({ below_reference_m }) =>
        new Option(shelf ? `Gentle seabed to ${below_reference_m} m depth` : `Gentle top down to ${below_reference_m} m below reference`, `top-${below_reference_m}`)) : []),
      ...(statistics.floor_levels ?? []).map(({ height_m }) => new Option(`Floor up to ${height_m} m above deepest cell`, `floor-${height_m}`)),
      ...(statistics.shallow_thresholds ?? []).map(({ depth_m }) => new Option(`Shallower than ${measure(depth_m, "m")}`, `under-${depth_m}`)),
      ...nonzero.map(({ band }) => new Option(bandLabel(band, edges), band)));
    const choice = requestedBand === "caps" && !statistics.closed_cap_count && terrainDistribution?.sample_count ? terrainBands.option : requestedBand;
    const requested = choice === "depth" ? "" : ["slope", "passage", "caps"].includes(choice) || choice?.startsWith("under-") || choice?.startsWith("top-") || choice?.startsWith("floor-") || choice?.startsWith("enclosure-") ||
      (terrainBands && choice?.startsWith(terrainBands.option)) ? choice
      : String(choice == null ? -1 : edges.indexOf(Number(choice)));
    bands.value = Array.from(bands.options).some((option) => option.value === requested) ? requested
      : caldera ? (statistics.enclosures.length ? "enclosure-1" : "floor-100") : "";
    const rows = nonzero.map(({ count, band }) => [band, count, count / statistics.wet_count * 100,
      outlineArea * count / statistics.sample_count]);
    get("basin-rows").replaceChildren(...rows.map(([band, count, share, area]) => {
      const row = document.createElement("tr");
      row.dataset.band = band;
      for (const value of [bandLabel(band, edges), number(count), `${number(share, 1)}%`, measure(area, "km²", shallowSurvey && area < 10 ? 2 : 1)]) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    }));
    if (!showCoverage) {
      const preciseSpacing = gap || passage || canyonGroup || capGroup || chain || saddleSurvey || slopeFace || caldera;
      const spacing = preciseSpacing && statistics.spacing_km < 1 ? measure(statistics.spacing_km * 1000, "m")
        : measure(statistics.spacing_km, "km", caldera ? 3 : preciseSpacing ? 2 : 1);
      get("basin-sampling").textContent = `${number(statistics.wet_count)} of ${number(statistics.sample_count)} positions have a submerged GEBCO 2026 reading. Equal-area spacing is ${spacing}.`;
    }
    offerCsv(get("basin-csv"), `${slug}-${id}-depth-bands.csv`, [
      ["shallower_depth_m", "deeper_depth_m", "submerged_samples", "pct_of_submerged_samples", "estimated_area_km2"],
      ...rows.map(([band, count, share, area]) => [edges[band], edges[band + 1], count, share.toFixed(4), area.toFixed(3)]),
    ]);
    if (terrainDistribution?.sample_count) {
      const { sample_count: total, counts } = terrainDistribution;
      const limits = terrainDistribution[terrainBands.limits];
      const unit = slopeSurvey ? "deg" : "m";
      const metric = terrainBands.layer;
      terrainDownload.textContent = `Download ${metric} bands (CSV)`;
      offerCsv(terrainDownload, `${slug}-${id}-${metric}-bands.csv`, [
        [`lower_${metric}_${unit}`, `upper_${metric}_${unit}`, `${metric}_samples`, `pct_of_${metric}_samples`, "estimated_area_km2", slopeSurvey ? "slope_span_km" : "relief_radius_km"],
        ...counts.map((count, i) => [limits[i - 1] ?? 0, limits[i] ?? "", count, (100 * count / total).toFixed(4),
          (outlineArea * count / statistics.sample_count).toFixed(3), terrainDistribution.span_km ?? terrainDistribution.radius_km]),
      ]);
    }
    if (caldera && !highsDownload.hidden) {
      highsDownload.textContent = "Download enclosed floors (CSV)";
      offerCsv(highsDownload, `caldera-${id}-enclosures.csv`, [
        ["floor", "floor_depth_m", "connection_depth_m", "relief_m", "area_km2", "volume_km3", "length_km", "width_km",
          "distinct_native_cells", "floor_native_row", "floor_native_column", "floor_tid", "limiting_native_row",
          "limiting_native_column", "limiting_tid", "connects_to_outline", "connects_to_coverage_gap"],
        ...statistics.enclosures.map((entry, i) => [i + 1, entry.floor.depth_m, entry.boundary_depth_m, entry.height_above_floor_m,
          entry.area_km2, entry.volume_km3, entry.length_km, entry.width_km, entry.native_cell_count, ...entry.floor.native_cell, entry.floor.tid,
          ...entry.limiting_native_cell, entry.tid, entry.connects_to_outline, entry.connects_to_coverage_gap]),
      ]);
    } else if (chain && !highsDownload.hidden) {
      highsDownload.textContent = "Download mapped highs (CSV)";
      offerCsv(highsDownload, `${slug}-${id}-highs.csv`, [
        ["map_column", "map_row", "native_row", "native_column", "tid", "depth_m", "local_relief_m"],
        ...statistics.resolved_highs.map(({ map_cell, native_cell, tid, depth_m, relief_m }) => [...map_cell, ...native_cell, tid, depth_m, relief_m]),
      ]);
    } else if (!highsDownload.hidden) {
      offerCsv(highsDownload, `${slug}-${id}-highs.csv`, [
        ["map_column", "map_row", "native_row", "native_column", "tid", "depth_m", "local_relief_m", "cap_depth_m",
          "cap_native_cell_count", "cap_area_in_outline_km2", "cap_length_km", "cap_width_km", "closed_cap",
          "touches_outline", "touches_missing_depth", "includes_other_high"],
        ...statistics.resolved_highs.map(({ map_cell, native_cell, tid, depth_m, relief_m, cap }) =>
          [...map_cell, ...native_cell, tid, depth_m, relief_m, cap.depth_m, cap.native_cell_count, cap.area_in_outline_km2,
            cap.length_km, cap.width_km, cap.closed, cap.touches_outline, cap.touches_missing_depth, cap.includes_other_high]),
      ]);
    }
    if (statistics.floor_levels?.length) {
      terrainDownload.textContent = "Download floor patches (CSV)";
      offerCsv(terrainDownload, `${slug}-${id}-floor-patches.csv`, [
        ["height_above_deepest_cell_m", "minimum_depth_m", "sample_positions", "distinct_native_cells", "area_in_outline_km2",
          "length_km", "width_km", "closed", "touches_outline", "touches_missing_depth"],
        ...statistics.floor_levels.map((level) => [level.height_m, level.depth_m, level.sample_count, level.native_cell_count,
          level.area_in_outline_km2, level.length_km, level.width_km, level.closed, level.touches_outline, level.touches_missing_depth]),
      ]);
    }
    if (statistics.passage) {
      terrainDownload.textContent = "Download connected route (CSV)";
      offerCsv(terrainDownload, `gap-${id}-connected-route.csv`, [["map_column", "map_row", "depth_m", "native_row", "native_column", "tid", "route_distance_km"],
        ...map.passage.cells.map((cell, i) => [...cell, (i * statistics.spacing_km).toFixed(2)])]);
    }
    if (shelfAreas) {
      terrainDownload.textContent = "Download gentle-area estimates (CSV)";
      offerCsv(terrainDownload, `shelf-${id}-gentle-areas.csv`, [
        ["depth_limit_m", "slope_limit_deg", "sample_positions", "pct_of_slope_samples", "area_km2", "largest_patch_area_km2", "slope_span_km"],
        ...statistics.top_levels.map((level) => [level.depth_m, statistics.slope_coverage.threshold_deg, level.count,
          level.pct_of_slope_samples, level.estimated_area_km2, level.largest_patch_area_km2, statistics.slope_coverage.span_km]),
      ]);
    }
    if (shallowPatches) {
      terrainDownload.textContent = "Download shallow areas (CSV)";
      const boundaryFields = reefGroup || bankGroup ? ["touches_outline", "touches_missing_depth"] : [];
      offerCsv(terrainDownload, `${slug}-${id}-shallow-areas.csv`, [
        ["shallower_than_m", "sample_positions", "pct_of_submerged_samples", "area_in_outline_km2", "resolved_patches",
          "largest_patch_closed", "largest_patch_area_km2", "largest_patch_length_km", "largest_patch_width_km", ...boundaryFields],
        ...statistics.shallow_thresholds.map((level) => {
          const patch = level.largest_patch;
          return [level.depth_m, level.count, level.wet_area_pct, level.estimated_area_km2, level.patch_count,
            patch?.closed, patch?.area_km2, patch?.length_km, patch?.width_km, ...boundaryFields.map((field) => patch?.[field])];
        }),
      ]);
    }
    selectBand(remember);
  }

  function refresh(wanted, band = null, remember = true) {
    const term = normalize(search.value);
    const matches = features.filter((basin) => include[filter.value](basin)
      && (String(basin.id) === term || normalize(basin.name).includes(term)));
    chooser.replaceChildren(...matches.map((basin) => new Option(basin.name, basin.id)));
    chooser.disabled = !matches.length;
    get("basin-matches").textContent = `${number(matches.length)} of ${number(list.size)} ${plural} match.`;
    if (matches.length) {
      const selected = matches.find((basin) => String(basin.id) === String(wanted));
      selectBasin(selected?.id ?? matches[0].id, selected ? band : null, remember);
    } else {
      get("basin-record").hidden = true;
      get("basin-distribution").hidden = true;
    }
  }

  chooser.addEventListener("change", () => selectBasin(chooser.value, (depressionSurvey && bands.value.startsWith("floor-")) || ["passage", "caps"].includes(bands.value) ? bands.value : null, true));
  search.addEventListener("input", () => refresh(chooser.value));
  filter.addEventListener("change", () => refresh(chooser.value));
  bands.addEventListener("change", () => selectBand(true));
  chart.addEventListener("click", (event) => {
    const attribute = terrainBands ? `data-${terrainBands.layer}-limit` : null;
    const terrainBar = attribute && event.target.closest(`[${attribute}]`);
    if (terrainBar) {
      const limit = terrainBar.getAttribute(attribute);
      const value = `${terrainBands.option}-${limit}`;
      bands.value = limit === "all" || bands.value === value ? terrainBands.option : value;
      selectBand(true);
      return;
    }
    const item = event.target.closest("[data-band]");
    if (item) {
      bands.value = bands.value === item.dataset.band ? "" : item.dataset.band;
      selectBand(true);
    }
  });
  const mapNode = get("basin-map");
  mapNode.addEventListener("click", (event) => {
    if ((showCoverage && !supported(active)) || ["slope", "passage", "caps"].includes(bands.value) || bands.value.startsWith("top-") || bands.value.startsWith("floor-")
      || bands.value.startsWith("enclosure-") || (terrainBands && bands.value.startsWith(terrainBands.option))) return;
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(mapNode.getScreenCTM().inverse());
    const row = Math.floor((point.y - frame.top) / frame.scale);
    const column = Math.floor((point.x - frame.left) / frame.scale);
    const [rows, columns] = map.shape;
    if (row < 0 || row >= rows || column < 0 || column >= columns) return;
    const value = cells[row * columns + column];
    if (value >= 0) {
      const band = String(bandFor(value, edges));
      bands.value = bands.value === band ? "" : band;
      selectBand(true);
    }
  });
  const defaultBand = original.has("feature") ? null : capGroup ? "caps" : terrainBands ? terrainBands.option : shelf ? "top-200" : plateau ? "top-500" : terrace ? "slope"
    : seamountGroup ? "under-2000" : bankGroup ? "under-200" : reef ? "under-20" : shoal ? "under-50" : hole || valleyGroup ? "floor-50" : gap || passage ? "passage" : null;
  const terrainBand = terrainBands && original.get("layer") === terrainBands.layer
    ? `${terrainBands.option}${slopeFace && original.has("min") ? `-above-${original.get("min")}` : original.has("max") ? `-${original.get("max")}` : ""}` : null;
  const requestedBand = terrainBand ?? ((plateau || shelf) && original.has("top") ? `top-${original.get("top")}` : hasSlopeLayer && original.get("layer") === "slope" ? "slope"
    : (gap || passage) && original.get("layer") === "passage" ? "passage" : capGroup && original.get("layer") === "caps" ? "caps" : depressionSurvey && original.has("floor") ? `floor-${original.get("floor")}`
      : caldera && original.has("enclosure") ? `enclosure-${original.get("enclosure")}` : caldera && original.get("layer") === "depth" ? "depth"
      : (bank || seamountGroup || shallowSurvey) && original.has("shallow") ? `under-${original.get("shallow")}` : original.get("band") ?? defaultBand);
  refresh(original.get("feature") ?? initial, requestedBand, false);
  const surveyed = features.filter((basin) => basin.bathymetry).length;
  const measured = features.filter(supported).length;
  const paired = features.filter((feature) => feature.bathymetry?.saddle).length;
  get("basin-status").textContent = caldera ? `${number(list.size)} named calderas · ${number(surveyed)} mapped outlines · ${number(measured)} depth distributions`
    : saddleSurvey ? `${number(list.size)} named saddles · ${number(surveyed)} mapped surveys · ${number(paired)} with paired sections`
    : lineAndOutline && !shoal ? `${number(surveyed)} ${outlineType} ${passage ? "corridors" : "outlines"} surveyed · ${number(measured)} depth ${measured === 1 ? "distribution" : "distributions"}`
    : `${number(list.size)} named GEBCO ${plural} · ${number(surveyed)} mapped outlines surveyed · ${number(measured)} depth distributions`;
  get("basin-atlas").hidden = false;
  if (location.hash === distribution && active && (supported(active) || (showCoverage && active.bathymetry))) get("basin-distribution").scrollIntoView();
}

load().catch((error) => {
  get("basin-status").textContent = "The survey data could not be loaded. Reload the page to try again.";
  console.error(error);
});
