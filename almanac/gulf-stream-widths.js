"use strict";
(() => {
  const documentPath = '../research/gulf-stream-published-width-definitions-scope-audit.json';
  const digest = '4e94e8b7f7a29deca11f3005b045d81966de99e967c82fd90f3ba2e4fac2060f';
  const status = document.getElementById('width-status');
  const cases = document.getElementById('width-cases');
  const retry = document.getElementById('retry-widths');
  const dateFormat = new Intl.DateTimeFormat('en', {dateStyle: 'medium', timeZone: 'UTC'});
  const numberFormat = new Intl.NumberFormat('en');
  const scaleKm = 350;
  const definitions = [
    {
      id: 'gulf-stream-richardson-1967-transport-width-statistics',
      title: 'Where transport reached zero',
      place: 'Off Cape Hatteras, North Carolina',
      source: 'Richardson and Knauss (1971)',
      edge: 'The authors integrated flow from the surface to the seabed and extended their smoothed transport curves to zero at the edges.',
      context: 'The shore-side edge was estimated by extrapolating the curve.',
    },
    {
      id: 'gulf-stream-lozier-1995-climatological-isopycnal-span',
      title: 'Between two pressure contours',
      place: 'Near 70° W in the western North Atlantic',
      source: 'Lozier, Owens, and Curry (1995)',
      edge: 'The authors traced water of the same density and measured the span between its 100 and 400 dbar pressure contours.',
      context: 'The archive was available through April 1990. The dates and seasonal weights of the samples used for this local span are unresolved.',
    },
  ];

  function append(tag, text, parent, className) {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    parent.append(element);
    return element;
  }

  function renderStudy(row, definition, parent) {
    const url = OSWPreview.sourceURL(row.source_url);
    if (!url || !Number.isFinite(row.approximate_width_km) || row.approximate_width_km <= 0 || row.approximate_width_km > scaleKm) {
      throw new Error('A study record has an invalid width or source');
    }
    const article = append('article', '', parent, 'width-case');
    article.dataset.studyId = row.id;
    append('h3', definition.title, article);
    append('strong', '≈' + numberFormat.format(row.approximate_width_km) + ' km', article, 'width-estimate');
    const track = append('div', '', article, 'width-track');
    track.style.setProperty('--estimate', 100 * row.approximate_width_km / scaleKm + '%');
    track.setAttribute('aria-hidden', 'true');
    const scale = append('div', '', article, 'width-scale');
    scale.setAttribute('aria-hidden', 'true');
    append('span', '0', scale);
    append('span', scaleKm + ' km', scale);
    const period = row.observed_period
      ? dateFormat.formatRange(new Date(row.observed_period.start), new Date(row.observed_period.end)) + ' · three complete crossings'
      : 'Historical hydrography archive';
    append('p', definition.place + ' · ' + period, article);
    append('p', definition.edge, article);
    if (Array.isArray(row.width_range_km) && row.width_range_km.length === 2) {
      append('p', row.width_range_km.map(value => numberFormat.format(value)).join('–') + ' km across the three completed crossings.', article);
    }
    const source = append('a', 'Read ' + definition.source, article);
    source.href = url;
    const details = append('details', '', article);
    append('summary', 'Study scope and source page', details);
    append('p', definition.context, details);
    append('p', row.source_locator, details);
  }

  async function load() {
    status.textContent = 'Loading the checked study records…';
    retry.hidden = true;
    cases.hidden = true;
    try {
      const audit = await OSWPreview.read(documentPath, digest);
      if (audit.schema !== 'osw.gulf-stream-published-width-definitions.v1' || audit.current_id !== 'gulf-stream') {
        throw new Error('Unexpected Gulf Stream scope audit');
      }
      const content = document.createDocumentFragment();
      for (const definition of definitions) {
        const row = audit.measurements.find(item => item.id === definition.id);
        if (!row) throw new Error('A study record is missing');
        renderStudy(row, definition, content);
      }
      cases.replaceChildren(content);
      cases.hidden = false;
      status.textContent = 'Reported widths on the same distance scale.';
    } catch (error) {
      status.textContent = 'Could not load the width comparison. ' + error.message;
      retry.hidden = false;
    }
  }

  retry.addEventListener('click', load);
  load();
})();
