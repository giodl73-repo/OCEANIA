"use strict";

// One selection controls the raster, its two sections, the cursor and both downloads.
const localTerrain = (() => {
  const size = 97, mid = 48, cells = size * size, step = .5;
  const control = (id) => document.getElementById(`terrain-${id}`);
  const fmt = new Intl.NumberFormat("en", { maximumFractionDigits: 3 });
  const n = (v) => fmt.format(v === 0 ? 0 : v);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const axis = control("axis"), origin = control("origin"), layer = control("layer");
  const station = control("station"), level = control("width"), traces = control("traces");
  const packCache = new Map();
  const palettes = {
    relief: [[6, 25, 61], [10, 55, 102], [10, 100, 138], [12, 145, 159], [88, 195, 177], [187, 224, 181], [255, 224, 160]],
    slope: [[9, 40, 70], [22, 112, 142], [77, 193, 181], [255, 222, 148], [238, 130, 92], [173, 68, 95]],
  };
  const sourceColours = { 0: "#acb5b5", 10: "#628acf", 11: "#5ed4c5", 12: "#b5a3e7", 13: "#ee8b78", 14: "#e7b2e5",
    15: "#c4dc73", 16: "#7cbb6c", 17: "#457ba0", 40: "#e8b664", 41: "#ca8963", 42: "#d4cda4",
    43: "#ffcef4", 44: "#d1789b", 45: "#905a9d", 46: "#8b96ac", 47: "#abb383", 48: "#98a1e5",
    70: "#b8e3fb", 71: "#eef5fb", 72: "#7c799b" };
  const sourceNames = { 0: "Land", 10: "Single-beam sonar", 11: "Multibeam sonar", 12: "Seismic survey",
    13: "Isolated sounding", 14: "Electronic chart sounding", 15: "Bathymetric lidar", 16: "Optical sensing",
    17: "Mixed direct methods", 40: "Satellite gravity prediction", 41: "Algorithmic interpolation",
    42: "Chart contours", 43: "Electronic chart contours", 44: "Mixed data with gravity interpolation",
    45: "Airborne gravity prediction", 46: "Grounded iceberg estimate", 47: "Grounded Argo float",
    48: "Animal-borne recorder", 70: "Precompiled grid", 71: "Unspecified source", 72: "Steering point" };
  const limits = {
    incomplete_core: "The 4 km search area includes gaps in submerged coverage.",
    incomplete_flanks: "The four flanks lack enough continuous submerged readings.",
    edge: "The depth extreme reaches the edge of the 4 km search area.",
    low_relief: "The local height difference falls below 25 m on at least one flank.",
  };
  let active = null;

  function svg(tag, attrs, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function el(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  async function fetchPack(pack) {
    const file = `seafloor-terrain/${String(pack).padStart(2, "0")}.bin`;
    const response = await fetch(file);
    if (!response.ok) throw new Error(`Terrain request failed for ${file}`);
    const stream = response.body.pipeThrough(new DecompressionStream("deflate"));
    return new DataView(await new Response(stream).arrayBuffer());
  }

  async function unpack(record) {
    const pack = record.terrain.pack;
    if (!packCache.has(pack)) {
      if (packCache.size >= 2) packCache.delete(packCache.keys().next().value);
      packCache.set(pack, fetchPack(pack).catch((error) => { packCache.delete(pack); throw error; }));
    }
    const data = await packCache.get(pack);
    let at = 0;
    // The packed grids store delta-coded rows. Typed array assignment restores integer wraparound.
    function grid(addressGrid) {
      const values = addressGrid ? new Uint32Array(cells) : new Int16Array(cells);
      const bytes = values.BYTES_PER_ELEMENT;
      for (let i = 0; i < cells; i++, at += bytes) {
        const delta = addressGrid ? data.getUint32(at, true) : data.getInt16(at, true);
        values[i] = delta + (i % size ? values[i - 1] : 0);
      }
      return values;
    }
    while (at < data.byteLength) {
      const id = data.getUint32(at, true), hasBed = data.getUint8(at + 4);
      at += 5;
      if (id !== record.id) { at += cells * (7 + 2 * hasBed); continue; }
      const addresses = grid(true);
      const surface = grid(false);
      const tid = new Uint8Array(data.buffer, at, cells);
      at += cells;
      const bed = hasBed ? grid(false) : null;
      const centre = mid * size + mid, sample = record.locator_sample;
      if (addresses[centre] !== sample.row * 86400 + sample.column || surface[centre] !== sample.elevation_m
        || tid[centre] !== sample.tid || Boolean(bed) !== (record.terrain.grid === "bed")) throw new Error("Terrain registration mismatch");
      const z = Float64Array.from(bed ?? surface, (v, i) => bed ? (v === -32767 ? NaN : v)
        : v < 0 && v >= -12000 && tid[i] > 0 && tid[i] !== 127 ? v : NaN);
      const slope = new Float64Array(cells).fill(NaN);
      let supported = 0, grades = 0;
      for (let i = 0; i < cells; i++) {
        if (!Number.isFinite(z[i])) continue;
        supported++;
        if (i < size || i >= cells - size || i % size === 0 || i % size === size - 1) continue;
        const cross = [i, i - 1, i + 1, i - size, i + size];
        if (new Set(cross.map((p) => addresses[p])).size < 5) continue;
        slope[i] = Math.atan2(Math.hypot(z[i + 1] - z[i - 1], z[i + size] - z[i - size]), 1000) * 180 / Math.PI;
        if (Number.isFinite(slope[i])) grades++;
      }
      if (supported !== record.terrain.positions || grades !== record.terrain.slope_count) throw new Error("Terrain coverage mismatch");
      return { addresses, surface, tid, bed, z, slope };
    }
    throw new Error(`No window for GEBCO ${record.id}`);
  }

  function gradient(palette) {
    return Array.from({ length: 256 }, (_, i) => {
      const at = i / 255 * (palette.length - 1), left = Math.min(palette.length - 2, Math.floor(at));
      return palette[left].map((v, channel) => v + (palette[left + 1][channel] - v) * (at - left));
    });
  }

  function drawRaster() {
    const { name, record, z, slope, tid, bed } = active;
    const canvas = control("raster"), ctx = canvas.getContext("2d");
    const width = canvas.width, pixels = ctx.createImageData(width, width);
    const legend = control("legend");
    const { depth_m: depths, bed_elevation_m: elevations } = record.terrain;
    const source = layer.value === "source", grade = layer.value === "slope";
    const lo = grade ? 0 : bed ? elevations[0] : -depths[4];
    const hi = grade ? 20 : bed ? elevations[4] : -depths[0];
    const palette = grade ? palettes.slope : palettes.relief;
    const colours = gradient(palette);
    const gap = [125, 139, 145];
    legend.replaceChildren();
    canvas.setAttribute("aria-label", `${layer.selectedOptions[0].textContent} around ${name}, 48 km across, north up at the locator`);
    if (source) {
      for (const code of [...new Set(tid)].sort((a, b) => a - b)) {
        const item = el("span", `${code} ${sourceNames[code] ?? "No data"}`), dot = el("i", "");
        dot.className = "terrain-swatch";
        dot.style.background = sourceColours[code] ?? "#eee";
        item.prepend(dot);
        legend.append(item);
      }
    } else {
      const ramp = el("span", "");
      ramp.className = "terrain-gradient";
      ramp.style.background = `linear-gradient(90deg, ${palette.map((rgb) => `rgb(${rgb})`).join(",")})`;
      const metres = (value) => `${n(bed ? value : -value)} m`;
      legend.append(el("span", grade ? "0°" : metres(lo)), ramp, el("span", grade ? "≥20°" : metres(hi)));
    }
    const codes = {};
    if (source) {
      for (const code of new Set(tid)) {
        const rgb = parseInt((sourceColours[code] ?? "#eeeeee").slice(1), 16);
        codes[code] = [rgb >> 16, (rgb >> 8) & 255, rgb & 255];
      }
    }
    const span = Math.max(hi - lo, 1);
    const data = grade ? slope : z;
    // Interpolate colours for display only. Missing positions keep their own mask.
    const shade = layer.value === "relief";
    const scale = (size - 1) / (width - 1);
    const strength = Math.min(8, 7000 / Math.max(500, span));
    // Light the measured vertices before interpolation to avoid artificial seams between cells.
    const lightAt = new Float32Array(cells).fill(1);
    if (shade) {
      const difference = (i, before, after) => {
        const a = Number.isFinite(z[before]), b = Number.isFinite(z[after]);
        return a && b ? (z[after] - z[before]) / 1000 : a ? (z[i] - z[before]) / 500 : b ? (z[after] - z[i]) / 500 : 0;
      };
      for (let i = 0; i < cells; i++) {
        if (!Number.isFinite(z[i])) continue;
        const dx = difference(i, i % size === 0 ? -1 : i - 1, i % size === size - 1 ? -1 : i + 1);
        const dy = difference(i, i - size, i + size);
        const normal = Math.sqrt(1 + strength ** 2 * (dx * dx + dy * dy));
        const illumination = (.71 + strength * (.55 * dx + .44 * dy)) / normal;
        lightAt[i] = .5 + .71 * illumination;
      }
    }
    const step = 10 ** Math.floor(Math.log10(span / 9));
    const contour = [1, 2, 5, 10].find((k) => step * k >= span / 9) * step;
    for (let py = 0, pixel = 0; py < width; py++) {
      const y = py * scale, row = Math.min(size - 2, Math.floor(y)), v = y - row;
      for (let px = 0; px < width; px++, pixel += 4) {
        const x = px * scale, col = Math.min(size - 2, Math.floor(x)), u = x - col;
        const i = row * size + col, closest = Math.round(y) * size + Math.round(x);
        let rgb = gap, light = 1;
        if (source) rgb = codes[tid[closest]];
        else if (Number.isFinite(data[closest])) {
          let value = data[closest];
          const a = data[i], b = data[i + 1], c = data[i + size], d = data[i + size + 1];
          if (Number.isFinite(a + b + c + d)) {
            value = (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v;
            if (shade) {
              const dx = ((b - a) * (1 - v) + (d - c) * v) / 500;
              const dy = ((c - a) * (1 - u) + (d - b) * u) / 500;
              light = (lightAt[i] * (1 - u) + lightAt[i + 1] * u) * (1 - v)
                + (lightAt[i + size] * (1 - u) + lightAt[i + size + 1] * u) * v;
              const line = Math.abs(value / contour - Math.round(value / contour)) * contour;
              if (line < 23 * (Math.abs(dx) + Math.abs(dy))) light *= .84;
            }
          }
          rgb = colours[clamp(Math.round(255 * (value - lo) / span), 0, 255)];
        }
        for (let k = 0; k < 3; k++) pixels.data[pixel + k] = rgb[k] * light;
        pixels.data[pixel + 3] = 255;
      }
    }
    ctx.putImageData(pixels, 0, 0);
    const legendNote = source ? "Colours show GEBCO Type Identifier codes for the surface grid."
      : grade ? "Grey marks positions without a supported slope." : `${bed ? "Signed bed elevation" : "Depth"} in metres.${shade ? ` Shading and ${n(contour)} m contours show local relief.` : ""} Grey marks gaps.`;
    active.legendNote = legendNote;
  }

  function anchor() {
    return origin.value === "extremum" ? active.record.terrain.extremum.position : [mid, mid];
  }

  function mapIndex(i, direction = axis.value) {
    const [col, row] = anchor();
    return direction === "ew" ? row * size + i : (size - 1 - i) * size + col;
  }

  function patchEvidence() {
    if (active.patchEvidence) return active.patchEvidence;
    const { record, z, addresses, tid } = active;
    const point = record.terrain.extremum;
    const [col, row] = point.position;
    const start = row * size + col;
    const seen = new Set([start]), queue = [start];
    const sign = point.kind === "high" ? 1 : -1;
    let path = "";
    while (queue.length) {
      const i = queue.pop(), x = (i % size) * 5, y = Math.floor(i / size) * 5;
      for (const [delta, dx, dy, side] of [[-1, -2.5, -2.5, "v5"], [1, 2.5, -2.5, "v5"], [-size, -2.5, -2.5, "h5"], [size, -2.5, 2.5, "h5"]]) {
        const next = i + delta;
        if (seen.has(next)) continue;
        if (sign * (z[next] - z[start]) > -point.plane_m) {
          seen.add(next);
          queue.push(next);
        } else path += `M${x + dx} ${y + dy}${side}`;
      }
    }
    if (seen.size !== point.patch.positions) throw new Error("Local footprint disagrees with the grid");
    const nativeSources = new Map();
    for (const i of seen) nativeSources.set(addresses[i], tid[i]);
    const direct = [...nativeSources.values()].filter((code) => code >= 10 && code <= 17).length;
    active.patchEvidence = { path, positions: seen, direct, total: nativeSources.size };
    return active.patchEvidence;
  }

  function drawMap() {
    const map = control("map"), [x, y] = anchor();
    const point = active.record.terrain.extremum;
    const ew = axis.value === "ew";
    const route = ew ? `M0 ${y * 5}H480` : `M${x * 5} 0V480`;
    map.replaceChildren();
    const geom = active.record.local_traces;
    const marked = [];
    if (traces.checked && geom) {
      const feature = svg("g", { class: "terrain-traces", fill: "none", "stroke-linejoin": "round", "stroke-linecap": "round" });
      for (const kind of ["lines", "outlines"]) {
        if (!geom[kind]) continue;
        marked.push(kind === "lines" ? "reference line" : "outline");
        for (const path of geom[kind]) {
          const points = path.map(([east, north]) => `${240 + east * 10},${240 - north * 10}`).join(" ");
          feature.append(svg("polyline", { points, stroke: "#102f46", "stroke-width": 4.4, opacity: .86 }),
            svg("polyline", { points, stroke: "#ffb3e3", "stroke-width": 2.2 }));
        }
      }
      if (geom.points) {
        marked.push("source points");
        for (const [east, north] of geom.points) feature.append(svg("circle", { cx: 240 + east * 10, cy: 240 - north * 10,
          r: 4, stroke: "#112e41", "stroke-width": 1.5, fill: "#ffb3e3" }));
      }
      map.append(feature);
    }
    const visible = marked.length ? ` Pink shows gazetteer geometry (${marked.join(", ")}).` : "";
    const sharedPosition = active.record.terrain.shared_extremum_cell ? point?.position : null;
    let sharedLegend = "";
    if (sharedPosition) {
      const [column, row] = sharedPosition;
      const code = active.tid[row * size + column];
      sharedLegend = ` The blue diamond marks the shared ${n(point.depth_m)} m sample. GEBCO source: ${sourceNames[code] ?? "Unknown source type"} (TID ${code}).`;
    }
    control("map-note").textContent = `${active.legendNote} The gold ring marks the locator.${sharedLegend}${visible} Select a position along the white section line.`;
    if (origin.value === "extremum" && point.patch?.status === "closed") {
      map.append(svg("path", { d: patchEvidence().path, stroke: "#ffe290", fill: "none", "stroke-width": 1.8, class: "terrain-patch" }));
    }
    map.append(svg("path", { d: route, stroke: "#08263a", "stroke-width": 4, opacity: .85 }),
      svg("path", { d: route, stroke: "#fff", "stroke-width": 1.9, "stroke-dasharray": "7 4" }),
      svg("circle", { cx: 240, cy: 240, r: 8, fill: "none", stroke: "#09283b", "stroke-width": 6 }),
      svg("circle", { cx: 240, cy: 240, r: 8, fill: "none", stroke: "#ffda7d", "stroke-width": 3.8 }),
      svg("path", { d: "M22 443v9h100v-9", fill: "none", stroke: "#0c2d40", "stroke-width": 6 }),
      svg("path", { d: "M22 443v9h100v-9", fill: "none", stroke: "white", "stroke-width": 2.5 }),
      svg("text", { x: 72, y: 437, "text-anchor": "middle" }, "10 km"),
      svg("path", { d: "M449 18l-10 29 10-6 10 6Z", fill: "white", stroke: "#0c2d40", "stroke-width": 1.8 }),
      svg("text", { x: 449, y: 66, "text-anchor": "middle" }, "N"),
      svg("circle", { id: "terrain-map-cursor", r: 5, fill: "white", stroke: "#09283b", "stroke-width": 2.6 }));
    if (sharedPosition) {
      const [column, row] = sharedPosition;
      map.insertBefore(svg("path", { class: "terrain-shared-sample", d: `M${column * 5} ${row * 5 - 5}l5 5-5 5-5-5Z`,
        fill: "#69dcff", stroke: "#09283b", "stroke-width": 2 }), control("map-cursor"));
    }
  }

  function selectedWidth() {
    const t = active.record.terrain;
    return origin.value === "extremum" ? t.extremum.widths.find((w) => w.offset_m === Number(level.value))
      : t.shallow_spans?.find((w) => w.level_m === Number(level.value));
  }

  function configureWidths(params) {
    const t = active.record.terrain, point = t.extremum;
    const relative = origin.value === "extremum";
    const widths = relative ? point.widths : t.shallow_spans ?? [];
    const target = Number(params?.get(relative ? "offset" : "depth"));
    const height = (w) => relative ? w.offset_m : w.level_m;
    control("width-title").textContent = relative ? "Width reference" : "Width through the locator";
    level.replaceChildren(...widths.map((w) => new Option(relative
      ? `${n(w.offset_m)} m ${point.kind === "high" ? "below" : "above"} local ${point.kind}`
      : `At ${n(w.level_m)} m depth`, height(w))));
    const choice = widths.find((w) => height(w) === target) ?? widths.find((w) => relative && w.offset_m === point.plane_m)
      ?? widths.findLast((w) => w.ew && w.sn) ?? widths.findLast((w) => w.ew || w.sn) ?? widths.at(-1);
    if (choice) level.value = height(choice);
    control("width-label").hidden = !widths.length;
  }

  function drawChart() {
    const { name, bed, z, record } = active;
    const chart = control("chart"), through = origin.value === "extremum";
    const ew = axis.value === "ew", point = record.terrain.extremum;
    const title = `${ew ? "West to east" : "South to north"} through the ${through ? `local ${point.kind}` : "gazetteer locator"} at ${name}`;
    const values = Array.from({ length: size }, (_, i) => z[mapIndex(i)]);
    const valid = values.filter(Number.isFinite);
    const minimum = Math.min(...valid), maximum = Math.max(...valid);
    const spacing = Math.max(1, (maximum - minimum) / 5);
    const base = 10 ** Math.floor(Math.log10(spacing));
    const gap = base * [1, 2, 2.5, 5, 10].find((k) => base * k >= spacing);
    const low = Math.floor(minimum / gap) * gap;
    const high = Math.max(low + gap, Math.ceil(maximum / gap) * gap);
    const x = (i) => 64 + i * 366 / (size - 1);
    const y = (value) => 32 + (high - value) / (high - low) * 185;
    active.chart = { x, y };
    chart.replaceChildren(svg("title", { id: "terrain-chart-title" }, title),
      svg("text", { x: 14, y: 19 }, bed ? "Bed elevation (m)" : "Depth (m)"));
    for (let tick = low; tick <= high; tick += gap) {
      chart.append(svg("line", { x1: 64, y1: y(tick), x2: 430, y2: y(tick), class: "section-grid" }),
        svg("text", { x: 56, y: y(tick) + 5, "text-anchor": "end" }, n(bed ? tick : -tick)));
    }
    for (const [i, label] of [[0, ew ? "24 W" : "24 S"], [24, "12"], [48, "0 km"], [72, "12"], [96, ew ? "24 E" : "24 N"]]) {
      chart.append(svg("text", { x: x(i), y: 244, "text-anchor": i === 96 ? "end" : i === 0 ? "start" : "middle" }, label));
    }
    let path = "", begin;
    for (let i = 0; i <= size; i++) {
      if (Number.isFinite(values[i])) {
        if (!path) begin = i;
        path += `${path ? "L" : "M"}${x(i)} ${y(values[i])}`;
      } else if (path) {
        chart.append(svg("path", { d: `${path}L${x(i - 1)} 217H${x(begin)}Z`, fill: "#247584", opacity: .63 }),
          svg("path", { d: path + (begin === i - 1 ? "h0" : ""), class: "section-depth" }));
        path = "";
      }
    }
    const w = selectedWidth(), edges = w?.[axis.value];
    if (edges) {
      const height = y(through ? -point.depth_m + (point.kind === "high" ? -1 : 1) * w.offset_m : -w.level_m);
      const a = x(mid + edges[0] / step), b = x(mid + edges[1] / step);
      chart.append(svg("path", { class: "terrain-width", d: `M${a} ${height}H${b}M${a} ${height - 5}v10M${b} ${height - 5}v10`,
        fill: "none", stroke: "#ffd67a", "stroke-width": 3 }));
    }
    chart.append(svg("line", { id: "terrain-guide", y1: 30, y2: 218, stroke: "#fff", "stroke-dasharray": "4 3" }),
      svg("circle", { id: "terrain-dot", r: 4.5, fill: "#ffdd8c", stroke: "#123041", "stroke-width": 2 }));
    const missing = size - valid.length;
    control("section-note").textContent = `${through ? `Parallel cut through the local ${point.kind}.` : "Through the locator."} ${valid.length} of ${size} positions. Vertical scale enlarged.${missing ? " Gaps have no eligible reading." : ""}${edges ? ` Gold spans ${n(edges[2])} km.` : ""}`;
  }

  function drawCursor() {
    const { addresses, tid, bed, z, chart, surface } = active;
    const i = Number(station.value), p = mapIndex(i), position = i - mid;
    const row = Math.floor(addresses[p] / 86400), col = addresses[p] % 86400;
    const direction = axis.value === "ew" ? (position < 0 ? "W" : "E") : (position < 0 ? "S" : "N");
    const text = `${n(Math.abs(position) * step)} km${position ? ` ${direction}` : ""} · ${Number.isFinite(z[p])
      ? bed ? `${n(z[p])} m bed elevation` : `${n(-z[p])} m deep` : "No submerged reading"}`;
    control("readout").replaceChildren(el("strong", text),
      el("span", `Cell ${row}, ${col} · ${bed ? "Surface " : ""}TID ${tid[p]} ${sourceNames[tid[p]] ?? "No data"}${bed || !Number.isFinite(z[p]) ? ` · Surface ${n(surface[p])} m` : ""}`));
    station.setAttribute("aria-valuetext", text);
    const line = control("guide"), dot = control("dot"), marker = control("map-cursor");
    marker.setAttribute("cx", (p % size) * 5);
    marker.setAttribute("cy", Math.floor(p / size) * 5);
    line.setAttribute("x1", chart.x(i));
    line.setAttribute("x2", chart.x(i));
    dot.setAttribute("cx", chart.x(i));
    dot.setAttribute("cy", Number.isFinite(z[p]) ? chart.y(z[p]) : 0);
    dot.setAttribute("visibility", Number.isFinite(z[p]) ? "visible" : "hidden");
  }

  function drawFacts() {
    const { record, bed } = active;
    const t = record.terrain, point = t.extremum;
    const [min, p10, median, p90, max] = t.depth_m ?? t.bed_elevation_m;
    const stats = [[bed ? "Median bed elevation" : "Median local depth", `${n(median)} m`],
      ["Middle 80% range", `${n(p90 - p10)} m`], ["Median slope", t.median_slope_deg == null ? "Unavailable" : `${n(t.median_slope_deg)}°`]];
    control("facts").replaceChildren(...stats.map(([label, value]) => {
      const item = el("div", label);
      item.prepend(el("strong", value));
      return item;
    }));
    const evidence = control("relief");
    evidence.replaceChildren();
    const range = `${n(min)} to ${n(max)} m`;
    const width = (edge) => edge ? `${n(edge[2])} km` : "unresolved";
    if (origin.value === "locator" && t.shallow_spans) {
      const pair = selectedWidth();
      evidence.append(el("p", `${n(pair.positions_shallower)} of ${n(t.positions)} submerged positions are shallower than ${n(pair.level_m)} m. Width through the locator is ${width(pair.ew)} west–east and ${width(pair.sn)} south–north.`));
    }
    if (bed) {
      evidence.append(el("p", `The bed at the locator is ${n(t.bed_at_locator_m)} m relative to sea level. The surface grid has no submerged reading there.`));
    } else if (point.status === "resolved") {
      const [col, row] = point.position;
      const distance = Math.hypot(col - mid, row - mid) * step;
      const relation = point.kind === "high" ? "below" : "above";
      const place = distance ? `${n(Math.round(distance * 100) / 100)} km from the locator` : "at the locator";
      if (point.core_radius_km) {
        evidence.append(el("p", `This ${point.kind} is from an ${point.core_radius_km} km search around the locator after the 4 km search reached its edge.`));
      }
      const description = el("p", "");
      description.append(el("strong", `Local ${point.kind} · ${n(point.depth_m)} m deep`),
        `, ${place}. The smallest height difference across four flanks is ${n(point.relief_m)} m.`);
      evidence.append(description);
      const code = active.tid[row * size + col];
      evidence.append(el("p", `Source at the local ${point.kind}: GEBCO TID ${code} · ${sourceNames[code] ?? "Unknown source type"}.`));
      if (origin.value === "locator") {
        const jump = el("button", `Inspect this ${point.kind}`);
        jump.type = "button";
        jump.onclick = () => {
          origin.value = "extremum";
          origin.dispatchEvent(new Event("change"));
          origin.focus();
        };
        evidence.append(jump);
      } else {
        const pair = selectedWidth();
        if (pair) {
          evidence.append(el("p", `At ${pair.offset_m} m ${relation} the ${point.kind}, the west–east width is ${width(pair.ew)} and the south–north width is ${width(pair.sn)}.`));
        } else evidence.append(el("p", "No tested width has two crossings with enough grid support."));
        const patch = point.patch;
        if (patch?.status === "closed") {
          evidence.append(el("p", `The gold boundary encloses about ${n(patch.area_km2)} km² and ${n(patch.volume_km3)} km³ ${point.kind === "high" ? "above" : "below"} a plane ${point.plane_m} m ${relation} the ${point.kind}. The smallest enclosing rectangle measures ${n(patch.span_km)} × ${n(patch.width_km)} km.`));
          const { direct, total } = patchEvidence();
          evidence.append(el("p", `${n(direct)} of ${n(total)} distinct grid cells inside this contour have direct-source inputs (GEBCO TID 10–17).`));
        } else if (patch) {
          evidence.append(el("p", patch.status === "open" ? "The footprint reaches the window edge or a gap in coverage."
            : "The footprint has fewer than four distinct grid cells."));
        }
      }
    } else if (t.wider_search_status) {
      const widerLimit = limits[t.wider_search_status]?.replace("4 km search area", "8 km search area");
      evidence.append(el("p", `The 4 km search reached its edge. The 8 km retry did not resolve a four-sided local high or low. ${widerLimit ?? ""}`));
    } else if (limits[point.status]) {
      evidence.append(el("p", `${limits[point.status]} The grid does not resolve a four-sided local high or low here.`));
    }
    const note = bed ? "The GEBCO under-ice grid shows signed bed elevations. Water thickness cannot be inferred here."
      : "Local terrain can include neighbouring features. Its heights, widths and footprints describe this window only.";
    control("scope").textContent = `${bed ? "Bed elevations" : "Submerged depths"} range from ${range} across ${n(t.positions)} supported positions (${n(t.distinct_cells)} distinct cells) at 500 m spacing. ${note}`;
    control("sources").hidden = Boolean(bed);
    if (!bed) {
      const share = t.direct_cells / t.distinct_cells;
      const percent = share > 0 && share < .001 ? "<0.1" : share < 1 && share > .999 ? ">99.9" : n(Math.round(share * 1000) / 10);
      control("source-title").textContent = `Grid sources · ${percent}% of submerged cells use direct measurements`;
      control("source-list").replaceChildren(...Object.entries(t.source_cells).sort((a, b) => b[1] - a[1]).map(([code, count]) => {
        const text = el("span", `${n(count)} · ${sourceNames[code] ?? "Unclassified"} (TID ${code})`);
        const dot = el("i", "");
        dot.className = "terrain-swatch";
        dot.style.background = sourceColours[code] ?? "#eee";
        text.prepend(dot);
        return text;
      }));
    }
  }

  function addParams(params) {
    if (!active) return;
    if (layer.value !== "relief") params.set("layer", layer.value);
    if (axis.value !== "ew") params.set("axis", axis.value);
    if (!traces.checked && active.record.local_traces) params.set("geometry", "off");
    if (origin.value !== "locator") {
      params.set("through", origin.value);
      if (level.value) params.set("offset", level.value);
    } else if (level.value) params.set("depth", level.value);
    if (Number(station.value) !== defaultStation()) params.set("station", station.value);
  }

  function defaultStation() {
    const [col, row] = anchor();
    return axis.value === "ew" ? col : size - 1 - row;
  }

  function updateLink(remember) {
    const params = new URLSearchParams({ feature: active.record.id });
    addParams(params);
    control("link").href = `?${params}#local-terrain`;
    if (remember) active.changed();
  }

  function csv(link, whole) {
    const { record, surface, tid, z, addresses, slope, bed } = active;
    const closedPositions = whole && record.terrain.extremum?.patch?.status === "closed"
      ? patchEvidence().positions : null;
    const rows = [["gebco_id", "section", "through", "grid_east_km", "grid_north_km", "native_row", "native_column",
      "cell_longitude", "cell_latitude", "surface_elevation_m", "surface_tid", "submerged_depth_m", "bed_elevation_m", "slope_1km_deg"]];
    if (whole) rows[0].push("inside_closed_footprint");
    function append(i, cut) {
      const row = Math.floor(addresses[i] / 86400), col = addresses[i] % 86400;
      const depth = surface[i] < 0 && surface[i] >= -12000 && tid[i] > 0 && tid[i] !== 127 ? -surface[i] : "";
      rows.push([record.id, cut, whole ? "" : origin.value, (i % size - mid) * step, (mid - Math.floor(i / size)) * step,
        row, col, (-180 + (col + .5) / 240).toFixed(8), (-90 + (row + .5) / 240).toFixed(8), surface[i],
        tid[i], depth, bed && Number.isFinite(z[i]) ? bed[i] : "", Number.isFinite(slope[i]) ? slope[i].toFixed(5) : ""]);
      if (whole) rows.at(-1).push(closedPositions ? Number(closedPositions.has(i)) : "");
    }
    if (whole) {
      for (let i = 0; i < cells; i++) append(i, "");
    } else {
      for (const direction of ["ew", "sn"]) for (let i = 0; i < size; i++) append(mapIndex(i, direction), direction);
    }
    if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
    const body = rows.map((r) => r.join(",")).join("\n") + "\n";
    link.href = URL.createObjectURL(new Blob([body], { type: "text/csv;charset=utf-8" }));
    link.download = `gebco-${record.id}-${whole ? "terrain" : `${origin.value}-sections`}.csv`;
  }

  function clear() {
    active = null;
    control("view").hidden = true;
    for (const link of [control("csv"), control("grid-csv")]) {
      if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
      link.href = "#";
    }
  }

  function redraw(remember) {
    drawFacts();
    drawMap();
    drawChart();
    drawCursor();
    updateLink(remember);
  }

  async function show(record, name, changed, params) {
    clear();
    const selection = { record, name, changed };
    active = selection;
    const status = control("status");
    status.hidden = false;
    status.textContent = "Loading the local GEBCO terrain…";
    const point = record.terrain.extremum;
    const resolved = point?.status === "resolved";
    control("origin-label").hidden = !resolved;
    control("traces-label").hidden = !record.local_traces;
    origin.options[1].textContent = resolved ? `Local ${point.kind}` : "Local extreme";
    origin.value = resolved && params?.get("through") === "extremum" ? "extremum" : "locator";
    if (params) {
      if ([...layer.options].some((o) => o.value === params.get("layer"))) layer.value = params.get("layer");
      axis.value = params.get("axis") === "sn" ? "sn" : "ew";
      traces.checked = params.get("geometry") !== "off";
    }
    configureWidths(params);
    const at = Number(params?.get("station") ?? defaultStation());
    station.value = Number.isInteger(at) && at >= 0 && at < size ? at : defaultStation();
    try {
      const grid = await unpack(record);
      if (active !== selection) return;
      Object.assign(active, grid);
      drawRaster();
      redraw(false);
      status.hidden = true;
      control("view").hidden = false;
    } catch (error) {
      if (active !== selection) return;
      status.textContent = "The terrain grid could not be read. The gazetteer and other survey links remain available.";
      const retry = el("button", "Retry map");
      retry.type = "button";
      retry.onclick = () => show(record, name, changed, params);
      status.append(" ", retry);
      console.error(error);
    }
  }

  for (const select of [axis, origin, level]) select.addEventListener("change", () => {
    if (!active?.z) return;
    if (select === origin) configureWidths();
    if (select !== level) station.value = defaultStation();
    redraw(true);
  });
  layer.addEventListener("change", () => {
    if (!active?.z) return;
    drawRaster();
    drawMap();
    drawCursor();
    updateLink(true);
  });
  traces.addEventListener("change", () => {
    if (!active?.z) return;
    drawMap();
    drawCursor();
    updateLink(true);
  });
  station.addEventListener("input", () => {
    if (!active?.z) return;
    drawCursor();
    updateLink(true);
  });
  for (const plot of [control("chart"), control("map")]) {
    function move(event) {
      if (!active?.z) return;
      const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(plot.getScreenCTM().inverse());
      const i = plot === control("chart") ? (p.x - 64) / 366 * (size - 1) : (axis.value === "ew" ? p.x : 480 - p.y) / 5;
      station.value = clamp(Math.round(i), 0, size - 1);
      drawCursor();
      updateLink(true);
    }
    plot.addEventListener("click", move);
    plot.addEventListener("pointermove", (event) => { if (event.buttons === 1) move(event); });
  }
  control("csv").onclick = () => csv(control("csv"), false);
  control("grid-csv").onclick = () => csv(control("grid-csv"), true);
  return { show, clear, addParams };
})();
