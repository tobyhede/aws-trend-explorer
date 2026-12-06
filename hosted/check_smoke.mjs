// Self-test for hosted/smoke.mjs. Run from the repository root: node hosted/check_smoke.mjs
// It serves hosted/site/ from a small in-process host that applies the headers by hand, then runs the smoke
// check against a correct host and against hosts with one fault each: a missing header, an absent dated
// Parquet file, a wrong release cutoff, a served _headers file. A correct host must pass; each fault must fail
// with a message that names it. Needs Node 22 or later and no network or package install.
import { execFile } from 'node:child_process';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { createServer } from 'node:http';
import { dirname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const SITE = join(here, 'site');
const SMOKE = process.env.SMOKE ?? join(here, 'smoke.mjs');

// The headers hosted/site/_headers declares, written out here as literals so this test does not reuse the
// smoke check's parser. If _headers changes, change these too.
const PAGE_HEADERS = {
  'Content-Security-Policy': "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'Cache-Control': 'no-cache',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
};
const DATA_HEADERS = {
  ...PAGE_HEADERS,
  'Cache-Control': 'public, max-age=31536000, immutable',
  'Access-Control-Allow-Origin': '*',
};

const dated = readdirSync(join(SITE, 'data')).filter(name => /^aws-announcements-\d{4}-\d{2}-\d{2}\.parquet$/.test(name)).sort();
const earliest = dated[0];

// A host for hosted/site/. fault: {drop: [path prefix, header]}, missing: path, cutoff: ISO date, serveHeaders: true.
function host(fault = {}) {
  return createServer((request, response) => {
    const path = decodeURIComponent(new URL(request.url, 'http://host').pathname);
    const file = normalize(join(SITE, path === '/' ? 'index.html' : path));
    const inside = file.startsWith(SITE + '/') && !file.slice(SITE.length).includes('/.');
    const hidden = path === '/_headers' && !fault.serveHeaders;
    if (!inside || hidden || path === fault.missing || !existsSync(file) || !file.match(/\.[a-z]+$|_headers$/)) {
      response.writeHead(404).end('not found');
      return;
    }
    const headers = { ...(path.startsWith('/data/') ? DATA_HEADERS : PAGE_HEADERS) };
    if (fault.drop && path.startsWith(fault.drop[0])) delete headers[fault.drop[1]];
    let body = readFileSync(file);
    if (fault.cutoff && path === '/release.js') body = body.toString().replace(/cutoff: '[^']*'/, `cutoff: '${fault.cutoff}'`);
    response.writeHead(200, headers).end(body);
  });
}

function smoke(base) {
  return new Promise(resolve => {
    execFile(process.execPath, [SMOKE, base], (error, stdout, stderr) => resolve({ code: error ? error.code : 0, output: stdout + stderr }));
  });
}

const cases = [
  { name: 'a correct host passes', fault: {}, code: 0, says: 'Smoke check passed' },
  { name: 'a page without its security header fails', fault: { drop: ['/', 'Content-Security-Policy'] }, code: 1, says: '/: missing header content-security-policy' },
  { name: 'a dataset without its CORS header fails', fault: { drop: ['/data/', 'Access-Control-Allow-Origin'] }, code: 1, says: `/data/${earliest}: missing header access-control-allow-origin` },
  { name: 'a dataset with page caching fails', fault: { drop: ['/data/', 'Cache-Control'] }, code: 1, says: `/data/${earliest}: missing header cache-control (expected "public, max-age=31536000, immutable")` },
  { name: 'an absent earlier dated Parquet file fails', fault: { missing: `/data/${earliest}` }, code: 1, says: `/data/${earliest}: status 404, expected 200` },
  { name: 'a stale release cutoff fails', fault: { cutoff: '2000-01-01' }, code: 1, says: '/release.js: cutoff is 2000-01-01' },
  { name: 'a served _headers file fails', fault: { serveHeaders: true }, code: 1, says: '/_headers: status 200, expected 404' },
];

let failed = 0;
for (const { name, fault, code, says } of cases) {
  const server = host(fault);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const result = await smoke(`http://127.0.0.1:${server.address().port}`);
  server.close();
  const ok = result.code === code && result.output.includes(says);
  if (!ok) {
    failed++;
    console.error(`FAIL ${name}: exit ${result.code} (expected ${code}), output should include ${JSON.stringify(says)}\n${result.output.trim().replace(/^/gm, '    ')}`);
  } else console.log(`ok   ${name}`);
}
if (dated.length < 2) {
  failed++;
  console.error('FAIL hosted/site/data/ should hold an earlier dated Parquet file for the absent-file case');
}
if (failed) process.exit(1);
console.log(`Smoke check self-test passed: ${cases.length} cases.`);
