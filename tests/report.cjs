// Exercise the generated report offline, using only built-in Node.js modules.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('build/TrialFrontier.html', 'utf8');
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
assert.equal(scripts.length, 2);
const data = JSON.parse(scripts[0]);

function element() {
  return {
    dataset: {}, children: [], clientWidth: 620,
    add(x) { this.children.push(x); },
    append(x) { this.children.push(x); },
    replaceChildren() { this.children = []; },
    setAttribute(k, v) { this[k] = v; }
  };
}

function loadReport(payload) {
  const ids = Object.fromEntries([...html.matchAll(/\sid="(\w+)"/g)].map(m => [m[1], element()]));
  ids.data.textContent = JSON.stringify(payload);
  const sandbox = {
    document: {getElementById: id => ids[id], createElement: element},
    Option: function(label, value) { this.label = label; this.value = value; }
  };
  vm.runInNewContext(scripts[1], sandbox);
  return {ids, rows: kind => Array.from(sandbox.exportRows(kind))};
}

const {ids, rows} = loadReport(data);
assert.equal(ids.number.textContent, '343');
assert.equal(ids.sites.children.length, 8);
assert.equal(ids.plan.children.length, 23);
assert.equal(ids.effect.textContent, '38 more records');
ids.cheaper.onclick();
assert.equal(ids.number.textContent, '315');
assert.equal(ids.after.textContent, '343 records');
assert.equal(rows('plans').find(p => p.selected).sites, 'C+E+G');
assert.equal(rows('plans').find(p => p.recommended).sites, 'D+E+G');
assert.equal(rows('sites').filter(s => s.selected).map(s => s.site).join(''), 'CEG');
ids.plan.value = '0';
ids.plan.onchange();
assert.equal(ids.number.textContent, '50');
ids.best.onclick();
assert.equal(ids.number.textContent, '343');
ids.partial.onclick();
assert.equal(ids.number.textContent, '305');
assert.equal(rows('sites').reduce((n, s) => n + s.unmapped, 0), 668);
ids.budget.value = 109000;
ids.budget.oninput();
assert.equal(ids.effect.textContent, '10 more records');
assert.equal(ids.expense.textContent, '€4,000 less in activation costs');
ids.budget.value = 0;
ids.budget.oninput();
assert.equal(ids.plan.disabled, true);
assert.equal(ids.export.disabled, true);
assert.equal(rows('plans').length, 0);
assert.ok(rows('sites').every(s => !s.selected));
ids.reset.onclick();
ids.limit.value = 1;
ids.limit.oninput();
assert.equal(ids.number.textContent, '165');
ids.plot.onclick({target: {dataset: {plan: '0'}}});
assert.equal(ids.number.textContent, '50');
ids.best.onclick();
assert.equal(ids.number.textContent, '165');
ids.reset.onclick();

// Check every frontier against a direct, pairwise dominance test, including ties.
let checked = 0;
for (const key of ['partial', 'harmonized']) {
  ids[key].onclick();
  for (const budget of [0, 17999, 18000, 24000, 50000, 105000, 109000, 110000, 298000]) {
    for (let n = 1; n <= 8; n++) {
      ids.limit.value = n;
      ids.budget.value = budget;
      ids.budget.oninput();
      const feasible = data[key].plans.filter(p => p.cost <= budget && p.sites.length <= n && p.reach);
      const efficient = feasible.filter(p => !feasible.some(q => q.cost <= p.cost &&
        q.reach >= p.reach && (q.cost < p.cost || q.reach > p.reach)));
      const max = Math.max(0, ...feasible.map(p => p.reach));
      const actual = rows('plans');
      assert.equal(ids.number.textContent, max ? String(max) : '—');
      assert.deepEqual(actual.map(p => p.sites), efficient.map(p => p.sites.join('+')));
      assert.equal(actual.filter(p => p.selected).length, max ? 1 : 0);
      assert.ok(actual.every(p => p.budget_eur === budget && p.max_sites === n && p.mappings === key));
      assert.doesNotMatch(ids.plot.innerHTML, /NaN|Infinity|undefined/);
      checked++;
    }
  }
}

// Equal-objective choices remain accessible in the menu, even at one chart point.
const ties = structuredClone(data);
for (const key of ['partial', 'harmonized']) {
  const sites = ties[key].sites.slice(0, 2).map(s => ({...s, cost: 17001, reach: 30, yes: 30}));
  ties[key] = {sites, plans: sites.map(s => ({sites: [s.site], cost: s.cost, reach: s.reach}))};
}
const tied = loadReport(ties);
assert.equal(tied.ids.budget.step, 1);
assert.equal(tied.ids.plan.children.length, 2);
assert.equal(tied.rows('plans').find(p => p.selected).sites, 'A');
tied.ids.plan.value = '1';
tied.ids.plan.onchange();
assert.equal(tied.rows('plans').find(p => p.selected).sites, 'B');
assert.equal(tied.rows('plans').find(p => p.recommended).sites, 'A');

const empty = structuredClone(data);
for (const p of empty.partial.plans) p.reach = 0;
for (const s of empty.partial.sites) s.reach = 0;
const gap = loadReport(empty);
gap.ids.partial.onclick();
assert.match(gap.ids.trade.textContent, /site audit/);
assert.equal(gap.ids.effect.textContent, 'V2 enables a plan');
console.log('Verified ' + checked + ' frontier scenarios, selection, exports, ties and infeasible plans.');
