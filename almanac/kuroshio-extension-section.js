"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const sectionPath = '../research/source-data/zonal-current-depth-sections-v1/';
  const sections = {
    145: {
      longitude: 144.9599609375, south: 32, north: 37,
      pins: {
        '2022-01-15': '9be08f4e2ed29abfb00e54e322fe8d773ed5f8de80c5d545960c6c860832e5a4',
        '2022-07-15': '2529d8924320483dac94cf884ca9fa3a717d17bbf196dfa8d2f616d86a5eb204',
      },
    },
    150: {
      longitude: 150, south: 33, north: 38,
      pins: {
        '2022-01-15': 'c52f7184036aa5d15fd9fdb6f7234c5fb2d5b7d59be1e53b8406938919d3c72d',
        '2022-07-15': '7924a2f477c5b738f850624190c9fcabf4bbb8453d57db1a40d1776f1b1fe340',
      },
    },
    155: {
      longitude: 154.9599609375, south: 33, north: 38,
      pins: {
        '2022-01-15': '8d8004e928f4cd75461354bdf7f2eada727397ed21f7073100086911c5577929',
        '2022-07-15': '4061820a85e32efde649599cfab8514278c5d4e6c8fb63220d411d34f7481095',
      },
    },
    160: {
      longitude: 160, south: 34.52000045776367, north: 39.47999954223633,
      pins: {
        '2022-01-15': '6df2f2650dcf373d8b9dcf983ccd14ddb73ace3fbf25cad01c3f3a6c939fffde',
        '2022-07-15': '9e2166b7b88dac743d99853329b63bcecccc26a215b63bc8a9d66e34913d8c65',
      },
    },
  };
  const frames = new Map();
  const grids = new Map();
  const tracks = new Map();
  const dates = Array.from(document.querySelectorAll('[name="snapshot"]'));
  const canvas = $('velocity-chart');
  const ctx = canvas.getContext('2d');
  const latitudeChoice = $('latitude-sample');
  const depthChoice = $('depth-sample');
  const limit = $('depth-limit');
  const source = $('frame-source');
  const copySample = $('copy-sample');
  const sampleLink = $('sample-link');
  const sectionChoice = $('section-picker');
  const dateFormat = new Intl.DateTimeFormat('en', {dateStyle: 'long', timeZone: 'UTC'});
  const depthFormat = new Intl.NumberFormat('en');
  let active = null;
  let pending = 0;
  let lastDate = dates[0].value;
  let depthIndex = null;
  let sampleLatitude = 35;
  let sampleDepth = 300;

  const framePath = (section, date) => sectionPath + date + '-kuroshio-extension-section-' + section + 'e.json';
  const sameAxis = (left, right) => left.length === right.length && left.every((value, i) => value === right[i]);
  const increasing = axis => axis.length > 1 && axis.every((value, i) => Number.isFinite(value) && (i === 0 || value > axis[i - 1]));
  const closestIndex = (axis, value) => axis.reduce((best, item, i) => Math.abs(item - value) < Math.abs(axis[best] - value) ? i : best, 0);
  const edges = axis => [axis[0], ...axis.slice(1).map((value, i) => (axis[i] + value) / 2), axis.at(-1)];
  const sectionX = longitude => (longitude - 110) * 16;
  const sectionY = latitude => (45 - latitude) * 16;

  function validateFrame(record, section, date) {
    const {longitude: expectedLongitude, south, north} = sections[section];
    const latitude = record.columns.map(column => column.native_source_latitude_degrees_north);
    const depth = record.depth_levels_m;
    const longitude = record.actual_source_longitude_degrees_east;
    const values = record.columns.map(column => column.eastward_velocity_m_s);
    if (record.schema !== 'osw.zonal-current-depth-section.v1'
        || record.entity_id !== 'current:kuroshio-extension' || record.section_definition.id !== 'section-' + section + 'e'
        || record.section_definition.longitude_degrees_east !== Number(section)
        || record.snapshot_time_utc !== date + 'T00:00:00Z' || record.source_returned_timestamp_utc !== record.snapshot_time_utc
        || longitude !== expectedLongitude || !increasing(latitude) || !increasing(depth)
        || latitude[0] !== south || latitude.at(-1) !== north || depth[0] !== 0 || depth.at(-1) !== 5000
        || !values.every(column => column.length === depth.length && column.every(value => value === null || Number.isFinite(value)))) {
      throw new Error('Unexpected snapshot or sampling grid');
    }
    const firstGrid = grids.get(section);
    if (firstGrid && (!sameAxis(latitude, firstGrid.latitude) || !sameAxis(depth, firstGrid.depth))) {
      throw new Error('The two snapshots have different sampling grids');
    }
    if (!firstGrid) grids.set(section, {latitude, depth});
    return {longitude, south, north, latitude, depth, values, latitudeEdges: edges(latitude), depthEdges: edges(depth)};
  }

  function plotBox(width, height) {
    return {left: 58, top: 19, width: width - 73, height: height - 65};
  }

  function velocityColor(value) {
    const zero = [233, 239, 235];
    const end = value < 0 ? [22, 69, 125] : [181, 61, 24];
    const weight = Math.min(Math.abs(value) / 1.5, 1);
    return 'rgb(' + zero.map((base, i) => Math.round(base + weight * (end[i] - base))).join(',') + ')';
  }

  function depthTicks(max) {
    return max === 1500 ? [0, 250, 500, 750, 1000, 1250, 1500] : [0, 1000, 2000, 3000, 4000, 5000];
  }

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (width < 100 || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const plot = plotBox(width, height);
    ctx.fillStyle = active ? '#748481' : '#e9efeb';
    ctx.fillRect(plot.left, plot.top, plot.width, plot.height);
    if (!active) return;

    const max = Number(limit.value);
    const x = latitude => plot.left + (latitude - active.south) / (active.north - active.south) * plot.width;
    const y = depth => plot.top + depth / max * plot.height;
    const snap = coordinate => Math.round(coordinate * ratio) / ratio;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.left, plot.top, plot.width, plot.height);
    ctx.clip();
    active.values.forEach((column, i) => {
      const left = snap(x(active.latitudeEdges[i]));
      const right = snap(x(active.latitudeEdges[i + 1]));
      for (let j = 0; j < column.length && active.depthEdges[j] < max; j++) {
        const value = column[j];
        if (value === null) continue;
        const top = snap(y(active.depthEdges[j]));
        const bottom = snap(y(active.depthEdges[j + 1]));
        ctx.fillStyle = velocityColor(value);
        ctx.fillRect(left, top, right - left, bottom - top);
      }
    });
    ctx.restore();

    ctx.strokeStyle = '#344e5a';
    ctx.lineWidth = 1;
    ctx.strokeRect(plot.left, plot.top, plot.width, plot.height);
    ctx.font = '12px system-ui, sans-serif';
    ctx.fillStyle = '#274450';
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    for (const depth of depthTicks(max)) {
      ctx.fillText(depthFormat.format(depth), plot.left - 7, y(depth));
    }
    ctx.textAlign = 'center';
    const latitudeStep = width < 380 ? 2 : 1;
    for (let latitude = Math.ceil(active.south); latitude <= active.north; latitude += latitudeStep) {
      ctx.fillText(latitude + '° N', x(latitude), y(max) + 13);
    }
    ctx.fillText('Latitude along the section', plot.left + plot.width / 2, height - 8);
    ctx.save();
    ctx.translate(13, plot.top + plot.height / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillText('Depth (m)', 0, 0);
    ctx.restore();

    const markerX = x(active.latitude[Number(latitudeChoice.value)]);
    const markerY = y(active.depth[depthIndex]);
    ctx.beginPath();
    ctx.arc(markerX, markerY, 4.2, 0, Math.PI * 2);
    ctx.strokeStyle = '#fff';
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.strokeStyle = '#102f3e';
    ctx.lineWidth = 1.7;
    ctx.stroke();
  }

  function renderProbe() {
    if (!active) return;
    const column = Number(latitudeChoice.value);
    const latitude = active.latitude[column];
    const value = active.values[column][depthIndex];
    const position = latitude.toFixed(2) + '° N · ' + depthFormat.format(active.depth[depthIndex]) + ' m';
    const reading = value === null ? 'No model sample'
      : Math.abs(value).toFixed(3) + ' m/s' + (value > 0 ? ' eastward' : value < 0 ? ' westward' : '');
    $('velocity-sample').textContent = position + ' · ' + reading;
    $('sample-share-status').textContent = '';
    $('map-probe').setAttribute('cy', sectionY(latitude));
    draw();
    updateAddress();
  }

  function setDepthOptions() {
    const max = Number(limit.value);
    const depths = active.depth.filter(value => value <= max);
    depthIndex = closestIndex(depths, sampleDepth);
    depthChoice.replaceChildren(...depths.map((value, i) => new Option(depthFormat.format(value) + ' m', i)));
    depthChoice.value = String(depthIndex);
  }

  function buildTracks() {
    const namespace = 'http://www.w3.org/2000/svg';
    for (const [section, {longitude, south, north}] of Object.entries(sections)) {
      const x = sectionX(longitude);
      const link = document.createElementNS(namespace, 'a');
      link.setAttribute('class', 'section-track');
      link.setAttribute('href', '?section=' + section);
      link.setAttribute('aria-label', 'Show ' + section + '° E section');
      const hitArea = document.createElementNS(namespace, 'rect');
      hitArea.setAttribute('class', 'cut-target');
      hitArea.setAttribute('x', x - 14);
      hitArea.setAttribute('y', sectionY(north));
      hitArea.setAttribute('width', 28);
      hitArea.setAttribute('height', sectionY(south) - sectionY(north));
      const line = document.createElementNS(namespace, 'line');
      line.setAttribute('class', 'cut-line');
      line.setAttribute('x1', x);
      line.setAttribute('x2', x);
      line.setAttribute('y1', sectionY(north));
      line.setAttribute('y2', sectionY(south));
      const label = document.createElementNS(namespace, 'text');
      label.setAttribute('x', x);
      label.setAttribute('y', sectionY(north) - 10);
      label.setAttribute('text-anchor', 'middle');
      label.textContent = section + '° E';
      link.append(hitArea, line, label);
      link.addEventListener('click', event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        sectionChoice.value = section;
        load(lastDate);
        updateAddress();
      });
      $('section-tracks').append(link);
      tracks.set(section, link);
    }
  }

  function updateChartLabel() {
    const label = $('frame-status').textContent;
    canvas.setAttribute('aria-label', 'East–west velocity at ' + sectionChoice.value + '° E. ' + label + ' · Down to ' + depthFormat.format(Number(limit.value)) + ' metres');
  }

  async function load(date) {
    const section = sectionChoice.value;
    const path = framePath(section, date);
    lastDate = date;
    const request = ++pending;
    const label = dateFormat.format(new Date(date + 'T00:00:00Z'));
    active = null;
    source.hidden = true;
    copySample.disabled = true;
    sampleLink.hidden = true;
    $('sample-share-status').textContent = '';
    $('map-probe').setAttribute('visibility', 'hidden');
    for (const [longitude, track] of tracks) track.setAttribute('aria-current', String(longitude === section));
    $('retry-frame').hidden = true;
    $('section-figure').setAttribute('aria-busy', 'true');
    latitudeChoice.disabled = depthChoice.disabled = true;
    $('frame-status').textContent = 'Loading ' + label + ' at ' + section + '° E…';
    $('velocity-sample').textContent = 'Waiting for the model snapshot.';
    draw();
    try {
      if (!frames.has(path)) {
        const frame = OSWPreview.read(path, sections[section].pins[date]).then(record => validateFrame(record, section, date));
        frames.set(path, frame);
        frame.catch(() => frames.delete(path));
      }
      const frame = await frames.get(path);
      if (request !== pending) return;
      active = frame;
      latitudeChoice.replaceChildren(...frame.latitude.map((value, i) => new Option(value.toFixed(2) + '° N', i)));
      latitudeChoice.value = String(closestIndex(frame.latitude, sampleLatitude));
      setDepthOptions();
      latitudeChoice.disabled = depthChoice.disabled = false;
      $('frame-status').textContent = label + ' · 00:00 UTC · model grid column ' + frame.longitude.toFixed(3) + '° E';
      updateChartLabel();
      source.href = path;
      source.hidden = false;
      $('map-probe').setAttribute('cx', sectionX(frame.longitude));
      $('map-probe').setAttribute('visibility', 'visible');
      renderProbe();
      copySample.disabled = false;
      sampleLink.hidden = false;
    } catch (error) {
      if (request !== pending) return;
      $('frame-status').textContent = 'Could not load ' + label + ' at ' + section + '° E. ' + error.message;
      $('retry-frame').hidden = false;
    } finally {
      if (request === pending) $('section-figure').setAttribute('aria-busy', 'false');
    }
  }

  function updateAddress(write = true) {
    const url = new URL(location.href);
    url.searchParams.set('date', lastDate);
    url.searchParams.set('extent', limit.value);
    url.searchParams.set('section', sectionChoice.value);
    url.searchParams.set('lat', active ? active.latitude[Number(latitudeChoice.value)] : sampleLatitude);
    url.searchParams.set('depth', active ? active.depth[depthIndex] : sampleDepth);
    if (write) history.replaceState(null, '', url);
    sampleLink.href = url.href;
    for (const [section, track] of tracks) {
      const target = new URL(url);
      target.searchParams.set('section', section);
      track.setAttribute('href', target.href);
    }
  }

  sectionChoice.addEventListener('change', () => {
    load(lastDate);
    updateAddress();
  });
  dates.forEach(radio => radio.addEventListener('change', () => {
    load(radio.value);
    updateAddress();
  }));
  limit.addEventListener('change', () => {
    if (active) {
      setDepthOptions();
      updateChartLabel();
      renderProbe();
    } else updateAddress();
  });
  latitudeChoice.addEventListener('change', () => {
    sampleLatitude = active.latitude[Number(latitudeChoice.value)];
    renderProbe();
  });
  depthChoice.addEventListener('change', () => {
    depthIndex = Number(depthChoice.value);
    sampleDepth = active.depth[depthIndex];
    renderProbe();
  });
  copySample.addEventListener('click', async () => {
    const status = $('sample-share-status');
    try {
      await navigator.clipboard.writeText(sampleLink.href);
      status.textContent = 'Sample link copied.';
    } catch {
      status.textContent = 'Copy the Sample link from its link menu.';
    }
  });
  $('retry-frame').addEventListener('click', () => load(lastDate));
  canvas.addEventListener('click', event => {
    if (!active) return;
    const plot = plotBox(canvas.clientWidth, canvas.clientHeight);
    const relativeX = (event.offsetX - plot.left) / plot.width;
    const relativeY = (event.offsetY - plot.top) / plot.height;
    if (relativeX < 0 || relativeX > 1 || relativeY < 0 || relativeY > 1) return;
    const column = closestIndex(active.latitude, active.south + relativeX * (active.north - active.south));
    sampleLatitude = active.latitude[column];
    latitudeChoice.value = String(column);
    depthIndex = Math.min(closestIndex(active.depth, relativeY * Number(limit.value)), depthChoice.options.length - 1);
    sampleDepth = active.depth[depthIndex];
    depthChoice.value = String(depthIndex);
    renderProbe();
  });
  new ResizeObserver(draw).observe(canvas);
  const params = new URLSearchParams(location.search);
  function sampleParam(name, fallback) {
    const input = params.get(name);
    const value = Number(input);
    return input?.trim() && Number.isFinite(value) ? value : fallback;
  }
  sampleLatitude = sampleParam('lat', sampleLatitude);
  sampleDepth = sampleParam('depth', sampleDepth);
  if (params.get('extent') === '5000') limit.value = '5000';
  if (Object.hasOwn(sections, params.get('section'))) sectionChoice.value = params.get('section');
  const initial = dates.find(radio => radio.value === params.get('date')) || dates[0];
  initial.checked = true;
  buildTracks();
  load(initial.value);
  updateAddress(false);
})();
