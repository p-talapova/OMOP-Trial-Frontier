'use strict';

const $ = id => document.getElementById(id);
const show = (id, text) => { $(id).textContent = text; };
const data = JSON.parse($('data').textContent);
const format = new Intl.NumberFormat('en-US');
const fmt = n => format.format(n);
const euros = n => '€' + fmt(n);
const records = n => fmt(n) + (n === 1 ? ' record' : ' records');
const total = (rows, field) => rows.reduce((n, row) => n + row[field], 0);
const names = plan => plan.sites.join(' + ');
const budget = () => Number($('budget').value);
const limit = () => Number($('limit').value);
const modes = ['partial', 'harmonized'];
let mode, selected, current;

// Python orders plans by cost, descending reach, site count and sorted site IDs.
// The first plan at a new maximum wins exact ties. Keep every tied alternative.
function solve(key) {
  const feasible = [], efficient = [];
  let best = null;
  for (const plan of data[key].plans) {
    if (plan.cost > budget()) break;
    if (!plan.reach || plan.sites.length > limit()) continue;
    feasible.push(plan);
    if (!best || plan.reach > best.reach) best = plan;
    if (plan.reach === best.reach && plan.cost === best.cost) efficient.push(plan);
  }
  return {feasible, efficient, best};
}

function volumeFirst(sites) {
  const plan = {sites: [], cost: 0, reach: 0};
  const ranked = [...sites].sort((a, b) => b.yes - a.yes || a.cost - b.cost ||
    (a.site < b.site ? -1 : a.site > b.site ? 1 : 0));
  for (const site of ranked) {
    if (plan.sites.length === limit()) break;
    if (!site.reach || plan.cost + site.cost > budget()) continue;
    plan.sites.push(site.site);
    plan.cost += site.cost;
    plan.reach += site.reach;
  }
  return plan;
}

function compare(a, b) {
  for (const [id, plan] of [['before', a], ['after', b]]) {
    show(id, plan ? records(plan.reach) : 'No plan');
    show(id + 'Sites', plan ? names(plan) + ' · ' + euros(plan.cost) : 'No feasible combination');
  }
  if (!a || !b) {
    show('effect', b ? 'V2 enables a plan' : 'No feasible plan');
    show('expense', b ? 'V1 alone yields no feasible plan.' : 'Neither scenario meets both limits.');
    return;
  }
  const gain = b.reach - a.reach;
  const spend = b.cost - a.cost;
  show('effect', gain ? fmt(gain) + (gain === 1 ? ' more record' : ' more records') : 'Same reach');
  show('expense', spend ? euros(Math.abs(spend)) + (spend > 0 ? ' more' : ' less') +
    ' in activation costs' : 'Same activation cost');
}

function cheaperIndex(plan) {
  if (!plan) return -1;
  const cost = current.efficient.findLast(p => p.cost < plan.cost)?.cost;
  return current.efficient.findIndex(p => p.cost === cost);
}

function tradeoff(plan) {
  const {best, efficient} = current;
  if (!plan) {
    const start = data[mode].plans.find(p => p.reach && p.sites.length <= limit());
    return start ? 'The first feasible plan costs ' + euros(start.cost) + '.' :
      'No site has both a mapped Yes response and an available slot. Check the site audit.';
  }
  if (plan.reach < best.reach) {
    return 'This saves ' + euros(best.cost - plan.cost) + ' and covers ' +
      fmt(best.reach - plan.reach) + (best.reach - plan.reach === 1 ? ' fewer record' : ' fewer records') +
      ' than the maximum.';
  }
  const cheaper = efficient.findLast(p => p.cost < plan.cost);
  if (!cheaper) return 'This plan also has the lowest feasible activation cost.';
  return 'The next cheaper efficient plan saves ' + euros(plan.cost - cheaper.cost) +
    ' and covers ' + fmt(plan.reach - cheaper.reach) + ' fewer ' +
    (plan.reach - cheaper.reach === 1 ? 'record.' : 'records.');
}

function drawChart(benchmark) {
  const {feasible, efficient, best} = current;
  const chosen = efficient[selected];
  const narrow = $('plot').clientWidth < 460;
  const width = narrow ? 340 : 620;
  const left = 42, right = width - 35, bottom = 220, top = 36;
  const maxX = Math.max(1, budget());
  const target = (best?.reach || 0) / 4;
  const scale = 10 ** Math.floor(Math.log10(Math.max(target, 1)));
  const tick = [1, 2, 2.5, 5, 10].map(n => n * scale).find(n => Number.isInteger(n) && n >= target);
  const maxY = 4 * tick;
  const x = p => left + (right - left) * p.cost / maxX;
  const y = p => bottom - (bottom - top) * p.reach / maxY;
  const label = (cx, cy, txt, align = 'middle', style = '') =>
    '<text x="' + cx + '" y="' + cy + '" text-anchor="' + align +
    '" class="' + style + '">' + txt + '</text>';
  const title = p => '<title>' + names(p) + ' · ' + euros(p.cost) + ' · ' + records(p.reach) + '</title>';
  const axis = n => n >= 1000000 ? '€' + fmt(+(n / 1000000).toPrecision(3)) + 'm' :
    n >= 1000 && n % 100 === 0 ? '€' + (n / 1000) + 'k' : euros(n);
  $('plot').setAttribute('viewBox', '0 0 ' + width + ' 260');
  let svg = '<title id="chartTitle">Reviewable records by activation cost</title>' +
    '<desc id="chartInfo">' + (chosen ? names(chosen) + ' reaches ' + records(chosen.reach) +
    ' at ' + euros(chosen.cost) + '. Select any efficient plan in the menu.' : 'No feasible plan.') + '</desc>';
  if (!chosen) {
    $('plot').innerHTML = svg + label(width / 2, 130, 'No feasible plan under these limits.');
    return;
  }
  svg += label(left, 17, 'Records', 'start');
  for (let i = 0; i <= 4; i++) {
    const cy = bottom - (bottom - top) * i / 4;
    svg += '<path d="M' + left + ' ' + cy + 'H' + right + '" stroke="#dce5e5"/>' +
           label(left - 9, cy + 4, fmt(i * maxY / 4), 'end');
    if (!narrow || i % 2 === 0) {
      svg += label(left + (right - left) * i / 4, 241, axis(Math.round(maxX * i / 4)));
    }
  }
  svg += label((left + right) / 2, 258, 'Activation cost');
  // Compress overplotted background marks only. Every plan remains in the computation.
  const pixels = new Set();
  for (const p of feasible) {
    const key = Math.round(x(p) / 3) + ',' + Math.round(y(p) / 3);
    if (pixels.has(key)) continue;
    pixels.add(key);
    svg += '<circle cx="' + x(p) + '" cy="' + y(p) + '" r="3.5" fill="#acbfc5" opacity=".8"/>';
  }
  svg += '<polyline points="' + efficient.map(p => x(p) + ',' + y(p)).join(' ') +
    '" fill="none" stroke="#007565" stroke-width="2"/>';
  efficient.forEach((p, i) => {
    if (i && p.cost === efficient[i-1].cost) return;
    svg += '<circle data-plan="' + i + '" cx="' + x(p) + '" cy="' + y(p) +
      '" r="5" stroke="white" stroke-width="1.4" fill="#007565">' + title(p) + '</circle>';
  });
  const bx = x(benchmark), by = y(benchmark);
  svg += '<path d="M' + bx + ' ' + (by-8) + 'l8 8 -8 8 -8 -8Z" stroke="#7c508d" ' +
    'stroke-width="2.5" fill="white" pointer-events="none">' + title(benchmark) + '</path>';
  const cx = x(chosen), cy = y(chosen);
  const same = benchmark.cost === chosen.cost && benchmark.reach === chosen.reach;
  svg += '<circle cx="' + cx + '" cy="' + cy + '" r="' + (same ? 5 : 7) +
    '" stroke="#653e17" stroke-width="2" fill="#ffc07a" pointer-events="none">' + title(chosen) + '</circle>';
  const atRight = cx > width * .65;
  const tag = narrow ? fmt(chosen.reach) : fmt(chosen.reach) + ' · ' + euros(chosen.cost);
  svg += label(cx + (atRight ? -9 : 9), cy - 13, tag, atRight ? 'end' : 'start', 'highlight');
  $('plot').innerHTML = svg;
}

function audit(sites, plan) {
  $('sites').replaceChildren();
  for (const s of sites) {
    const row = document.createElement('tr');
    const chosen = plan?.sites.includes(s.site);
    if (chosen) row.className = 'selected';
    const cells = [(chosen ? '✓ ' : '') + s.site, s.form.toUpperCase(), s.base, s.yes, s.no,
      s.unmapped, s.missing, s.unknown, s.conflict, s.cap, s.reach, euros(s.cost)];
    cells.forEach((value, i) => {
      const cell = document.createElement(i ? 'td' : 'th');
      if (!i) cell.scope = 'row';
      if (i === 5 && s.unmapped) cell.className = 'gap';
      cell.textContent = typeof value === 'number' ? fmt(value) : value;
      row.append(cell);
    });
    $('sites').append(row);
  }
  show('cohort', fmt(data.people) + ' synthetic people · ' + fmt(total(sites, 'base')) +
    ' in the base cohort · ' + (mode === 'partial' ? 'V1 only' : 'V1 + V2') + ' · ✓ Selected sites');
  show('quality', fmt(total(sites, 'unresolved')) + ' unresolved across the network · ' +
    ['unmapped', 'missing', 'unknown', 'conflict'].map(key => fmt(total(sites, key)) + ' ' +
    (key === 'conflict' ? 'conflicting' : key)).join(' · '));
}

function display() {
  const {efficient, best} = current;
  const p = efficient[selected];
  const sites = data[mode].sites;
  const ref = volumeFirst(sites);
  show('status', !p ? 'No feasible plan' : p.reach === best.reach ? 'Maximum reach' : 'Selected trade-off');
  show('number', p ? fmt(p.reach) : '—');
  $('unit').hidden = !p;
  show('unit', p?.reach === 1 ? 'record\nin 90 days' : 'records\nin 90 days');
  show('chosen', p ? (p.sites.length === 1 ? 'Site ' : 'Sites ') + names(p) : 'No sites selected');
  show('spent', p ? euros(p.cost) : '—');
  show('trade', tradeoff(p));
  show('baseline', p ? 'Ranking by Yes responses selects ' + names(ref) + ' for ' +
    euros(ref.cost) + ' and covers ' + records(ref.reach) + '.' : 'No volume-first plan is available.');
  $('plan').value = String(selected);
  $('best').hidden = !p || p === best;
  $('cheaper').hidden = cheaperIndex(p) < 0;
  audit(sites, p);
  drawChart(ref);
}

function update() {
  const a = solve('partial'), b = solve('harmonized');
  current = mode === 'partial' ? a : b;
  const {feasible, efficient, best} = current;
  selected = efficient.indexOf(best);
  show('budgetText', euros(budget()));
  $('budget').setAttribute('aria-valuetext', euros(budget()));
  show('limitText', fmt(limit()));
  for (const key of modes) $(key).setAttribute('aria-pressed', String(mode === key));
  show('count', fmt(feasible.length) + ' feasible plans · ' + fmt(efficient.length) +
    ' on the Pareto frontier' + (best ? ' · Select a green point or use the menu.' : ''));
  $('plan').replaceChildren();
  // Higher reach first. Preserve the deterministic order within objective ties.
  for (let i = efficient.length - 1; i >= 0;) {
    let start = i;
    while (start && efficient[start - 1].cost === efficient[i].cost) start--;
    for (let j = start; j <= i; j++) {
      const p = efficient[j];
      $('plan').add(new Option(names(p) + ' · ' + records(p.reach) + ' · ' + euros(p.cost), String(j)));
    }
    i = start - 1;
  }
  $('plan').disabled = $('export').disabled = !best;
  if (!best) $('plan').add(new Option('No feasible plan', '-1'));
  compare(a.best, b.best);
  display();
}

function reset() {
  mode = 'harmonized';
  const sites = data.harmonized.sites;
  $('budget').max = Math.max(data.budget, total(sites, 'cost'));
  $('budget').step = data.budget % 1000 === 0 && sites.every(s => s.cost % 1000 === 0) ? 1000 : 1;
  $('budget').value = data.budget;
  $('limit').max = sites.length;
  $('limit').value = Math.min(data.limit, sites.length);
  update();
}

// Site IDs and response categories are validated before serialization in Python.
function exportRows(kind) {
  const chosen = current.efficient[selected];
  const meta = {seed: data.seed, cutoff: data.cutoff, mappings: mode, budget_eur: budget(), max_sites: limit()};
  if (kind === 'plans') {
    return current.efficient.map(p => ({...meta, sites: p.sites.join('+'), cost_eur: p.cost,
      reach: p.reach, selected: Number(p === chosen), recommended: Number(p === current.best)}));
  }
  return data[mode].sites.map(s => ({...meta, ...s, selected: Number(!!chosen?.sites.includes(s.site))}));
}

function download(kind) {
  const rows = exportRows(kind);
  if (!rows.length) return;
  const fields = Object.keys(rows[0]);
  const csv = [fields.join(','), ...rows.map(row => fields.map(key => row[key]).join(','))].join('\r\n') + '\r\n';
  const url = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = ['trial', kind, mode, budget(), limit(), data.seed].join('-') + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

$('budget').oninput = $('limit').oninput = update;
for (const key of modes) $(key).onclick = () => { mode = key; update(); };
$('plan').onchange = () => { selected = Number($('plan').value); display(); };
$('plot').onclick = event => {
  const idx = event.target.dataset.plan;
  if (idx !== undefined) { selected = Number(idx); display(); }
};
$('cheaper').onclick = () => {
  const cheaper = cheaperIndex(current.efficient[selected]);
  if (cheaper >= 0) { selected = cheaper; display(); }
};
$('best').onclick = () => { selected = current.efficient.indexOf(current.best); display(); };
$('reset').onclick = reset;
$('export').onclick = () => download('plans');
$('exportSites').onclick = () => download('sites');
if (typeof ResizeObserver !== 'undefined') {
  new ResizeObserver(() => drawChart(volumeFirst(data[mode].sites))).observe($('plot'));
}
show('seed', 'Cutoff ' + data.cutoff + ' · Seed ' + data.seed + ' · Offline');
reset();
