"use strict";

// The base is the atlas's 360° × 180° GEBCO image. All picks resolve to approved inventory IDs.
function createLocationMap({ params, describe, coordinates, choose, changed }) {
  const panel = document.getElementById("inventory-world");
  const control = (key) => document.getElementById(`location-${key}`);
  const canvas = control("canvas"), label = control("label"), extent = control("extent");
  const options = control("options"), cluster = control("neighbours");
  const scale = { world: 1, region: 4, near: 12 };
  const colours = { local: "#fff5c9", mapped: "#ffb9e6", specialist: "#70f5dd" };
  const relief = new Image();
  const initial = params.get("map");
  let open = Object.hasOwn(scale, initial) || location.hash === "#inventory-world";
  let matches = [], selected = -1, points = [], current = null, picking = false;
  if (Object.hasOwn(scale, initial)) extent.value = initial;
  panel.open = open;

  function nameAt(point) {
    label.hidden = !point;
    if (!point) return;
    const [x, y, i] = point;
    const title = describe(matches[i]);
    if (title !== label.textContent) label.textContent = title;
    const w = label.offsetWidth, h = label.offsetHeight;
    label.style.left = `${Math.max(4, Math.min(x - w / 2, canvas.clientWidth - w - 4))}px`;
    label.style.top = `${y > h + 17 ? y - h - 12 : y + 12}px`;
  }

  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!panel.open || !w || !h) return;
    if (!relief.src) relief.src = "../figures/osw-ocean-relief-gebco-2026.webp";
    const ratio = Math.min(2, devicePixelRatio);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d");
    ctx.scale(canvas.width / w, canvas.height / h);
    const focus = matches[selected];
    const zoom = focus ? scale[extent.value] : 1;
    const centre = zoom > 1 ? focus.locator[0] : 0;
    const north = Math.min(90, Math.max(-90 + 180 / zoom, (focus?.locator[1] || 0) + 90 / zoom));
    const left = w / 2 - (centre + 180) * w * zoom / 360;
    const top = (north - 90) * h * zoom / 180;
    if (relief.naturalWidth) {
      for (const shift of [-1, 0, 1]) ctx.drawImage(relief, left + shift * w * zoom, top, w * zoom, h * zoom);
    }
    ctx.fillStyle = "#06273b75";
    ctx.fillRect(0, 0, w, h);
    const xAt = (lon) => w / 2 + (((lon - centre + 540) % 360) - 180) * w * zoom / 360;
    const yAt = (lat) => (north - lat) * h * zoom / 180;
    const step = zoom === 1 ? 30 : zoom === 4 ? 10 : 5;
    ctx.beginPath();
    for (let lon = -180; lon < 180; lon += step) {
      const x = xAt(lon);
      ctx.moveTo(x, 0); ctx.lineTo(x, h);
    }
    for (let lat = -90; lat <= 90; lat += step) {
      const y = yAt(lat);
      ctx.moveTo(0, y); ctx.lineTo(w, y);
    }
    ctx.strokeStyle = "#dceef62e";
    ctx.lineWidth = .7;
    ctx.stroke();
    points = [];
    current = null;
    matches.forEach(({ locator: [lon, lat] }, i) => {
      const x = xAt(lon), y = yAt(lat);
      if (x < 0 || x > w || y < 0 || y > h) return;
      const point = [x, y, i];
      points.push(point);
      if (i === selected) current = point;
    });
    const radius = Math.max(1.25, Math.min(4.4, Math.sqrt(w * h / Math.max(1, points.length)) * .16));
    const dot = (x, y, r, colour, edge, border) => {
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 2 * Math.PI);
      ctx.fillStyle = colour;
      ctx.fill();
      ctx.lineWidth = border;
      ctx.strokeStyle = edge;
      ctx.stroke();
    };
    for (const [x, y, i] of points) dot(x, y, radius, colours[matches[i].coverage], "#082c44", radius > 2 ? 1.1 : .6);
    if (current) {
      const [x, y] = current;
      dot(x, y, 8, "#10364c", "white", 1.8);
      dot(x, y, 5, "#ffcb5c", "#0b3548", 1);
    }
    nameAt(current);
    const count = `${points.length.toLocaleString("en")} in view`;
    const selectedText = focus ? `${describe(focus)} · GEBCO ${focus.id} · ${coordinates(focus.locator)}` : "No selection";
    control("readout").textContent = `${selectedText} · ${count}`;
    canvas.setAttribute("aria-label", `${count} on a longitude–latitude map. ${selectedText}`);
  }

  function nearby(event, radius) {
    const box = canvas.getBoundingClientRect();
    const x = event.clientX - box.left, y = event.clientY - box.top;
    const distance = ([px, py]) => (x - px) ** 2 + (y - py) ** 2;
    return points.filter((point) => distance(point) <= radius ** 2).sort((a, b) => distance(a) - distance(b));
  }
  function pick(id) {
    picking = true;
    choose(id);
    picking = false;
  }
  canvas.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse") nameAt(nearby(event, 8)[0] || current);
  });
  canvas.addEventListener("pointerleave", () => nameAt(current));
  canvas.addEventListener("click", (event) => {
    const hits = nearby(event, event.pointerType === "touch" ? 16 : 10);
    cluster.hidden = hits.length < 2;
    if (!hits.length) return;
    options.replaceChildren(...hits.map(([, , i]) => new Option(`${describe(matches[i])} · ${matches[i].id}`, matches[i].id)));
    pick(matches[hits[0][2]].id);
  });
  options.onchange = () => pick(Number(options.value));
  control("prev").onclick = () => choose(matches[selected - 1].id);
  control("next").onclick = () => choose(matches[selected + 1].id);
  extent.onchange = () => { cluster.hidden = true; draw(); changed(); };
  panel.ontoggle = () => {
    if (open !== panel.open) {
      open = panel.open;
      changed();
    }
    if (open) draw();
  };
  relief.onload = draw;
  new ResizeObserver(draw).observe(canvas);

  return {
    update(results, id) {
      matches = results;
      selected = results.findIndex((r) => r.id === id);
      if (!picking) cluster.hidden = true;
      control("prev").disabled = selected <= 0;
      control("next").disabled = selected + 1 >= matches.length;
      control("record").hidden = selected < 0;
      extent.disabled = selected < 0;
      if (panel.open) draw();
    },
    addParams(query) {
      if (panel.open) query.set("map", extent.value);
    },
  };
}
