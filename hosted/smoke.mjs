// Smoke check for a served copy of the hosted explorer, deployed or local. Run from the repository root:
//   node hosted/smoke.mjs <base-url>     e.g. node hosted/smoke.mjs http://127.0.0.1:8787
// It compares what the server returns with hosted/site/: the release date and cutoff, every dated Parquet
// file, the headers that _headers declares, and 404s for anything outside hosted/site/. Needs Node 22 or later.
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const SITE = join(dirname(fileURLToPath(import.meta.url)), 'site');
const base = process.argv[2];
if (!base) {
  console.error('Usage: node hosted/smoke.mjs <base-url>');
  process.exit(2);
}
const url = path => new URL(path, base.endsWith('/') ? base : base + '/').href;
const failures = [];
const fail = message => failures.push(message);

// Release values as written in release.js, read as text so a served copy parses the same way.
const releaseOf = text => Object.fromEntries([...text.matchAll(/(\w+): '(\d{4}-\d{2}-\d{2})'/g)].map(m => [m[1], m[2]]));
const longDate = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

// _headers rules in file order: [{pattern, ops: [[name, value] | ['!', name]]}].
const rules = [];
for (const line of readFileSync(join(SITE, '_headers'), 'utf8').split(/\r?\n/)) {
  if (!line.trim() || line.trim().startsWith('#')) continue;
  if (!/^\s/.test(line)) rules.push({ pattern: line.trim(), ops: [] });
  else if (line.trim().startsWith('!')) rules.at(-1).ops.push(['!', line.trim().slice(1).trim().toLowerCase()]);
  else {
    const at = line.indexOf(':');
    rules.at(-1).ops.push([line.slice(0, at).trim().toLowerCase(), line.slice(at + 1).trim()]);
  }
}
const matches = (pattern, path) => new RegExp('^' + pattern.split('*').map(s => s.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*') + '$').test(path);
// Headers a path should carry: rules stack in order, `! Name` removes what earlier rules set, duplicates join with commas.
function expectedHeaders(path) {
  const headers = new Map();
  for (const { pattern, ops } of rules) {
    if (!matches(pattern, path)) continue;
    for (const [name, value] of ops) {
      if (name === '!') headers.delete(value);
      else headers.set(name, headers.has(name) ? `${headers.get(name)}, ${value}` : value);
    }
  }
  return headers;
}
function checkHeaders(path, response) {
  for (const [name, value] of expectedHeaders(path)) {
    const got = response.headers.get(name);
    if (got === null) fail(`${path}: missing header ${name} (expected "${value}")`);
    else if (got !== value) fail(`${path}: header ${name} is "${got}", expected "${value}"`);
  }
}

async function get(path) {
  try {
    return await fetch(url(path), { redirect: 'manual' });
  } catch (error) {
    fail(`${path}: request failed: ${error.cause?.message ?? error.message}`);
    return null;
  }
}

// The page and the release module report the current release.
const local = releaseOf(readFileSync(join(SITE, 'release.js'), 'utf8'));
const dataset = `aws-announcements-${local.date}.parquet`;
const page = await get('/');
if (page) {
  if (page.status !== 200) fail(`/: status ${page.status}, expected 200`);
  checkHeaders('/', page);
  const html = await page.text();
  if (!html.includes(`href="data/${dataset}"`)) fail(`/: download link does not name data/${dataset}`);
  for (const [key, attribute] of [['date', 'data-release'], ['cutoff', 'data-cutoff']]) {
    const shown = [...html.matchAll(new RegExp(`<span ${attribute}>([^<]*)</span>`, 'g'))].map(m => m[1]);
    if (!shown.length) fail(`/: no <span ${attribute}> for the release ${key}`);
    for (const text of shown) if (text !== longDate(local[key])) fail(`/: ${attribute} says "${text}", expected "${longDate(local[key])}"`);
  }
}
const releaseModule = await get('/release.js');
if (releaseModule) {
  if (releaseModule.status !== 200) fail(`/release.js: status ${releaseModule.status}, expected 200`);
  else {
    const served = releaseOf(await releaseModule.text());
    for (const key of ['date', 'cutoff']) {
      if (served[key] !== local[key]) fail(`/release.js: ${key} is ${served[key] ?? 'missing'}, expected ${local[key]}`);
    }
  }
}

// Every dated Parquet file downloads in full, including earlier releases, with the /data/* headers.
const parquet = readdirSync(join(SITE, 'data')).filter(name => /^aws-announcements-\d{4}-\d{2}-\d{2}\.parquet$/.test(name)).sort();
if (!parquet.includes(dataset)) fail(`hosted/site/data/ has no ${dataset} for release ${local.date}`);
for (const name of parquet) {
  const path = `/data/${name}`;
  const response = await get(path);
  if (!response) continue;
  if (response.status !== 200) {
    fail(`${path}: status ${response.status}, expected 200`);
    continue;
  }
  checkHeaders(path, response);
  const size = (await response.arrayBuffer()).byteLength;
  const expected = statSync(join(SITE, 'data', name)).size;
  if (size !== expected) fail(`${path}: ${size} bytes, expected ${expected}`);
}

// Nothing outside hosted/site/ is served, and _headers is read by the host, not served.
for (const path of ['/_headers', '/wrangler.jsonc', '/README.txt', '/CLAUDE.md', '/announcements.duckdb', '/hosted/check_site.py', '/.git/config', '/site/index.html']) {
  const response = await get(path);
  if (response && response.status !== 404) fail(`${path}: status ${response.status}, expected 404`);
}

if (failures.length) {
  console.error(`Smoke check failed against ${base}:`);
  for (const message of failures) console.error(`  - ${message}`);
  process.exit(1);
}
console.log(`Smoke check passed against ${base}: release ${local.date}, cutoff ${local.cutoff}, ${parquet.length} dated Parquet files, headers as _headers declares, nothing outside hosted/site/ served.`);
