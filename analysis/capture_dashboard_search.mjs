/** Capture the Motion Dashboard's actual WASM search results for CHARTER. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = new URL('../', import.meta.url);
const read = path => readFileSync(new URL(path, root));
const manifest = JSON.parse(read('almanac/query-engine.manifest.json'));
const checkedWasm = 'almanac/query-engine.wasm';
const bundlePath = 'almanac/query-data.json';
const bundle = read(bundlePath);
const checkedBinary = read(checkedWasm);
for (const [path, bytes] of [[checkedWasm, checkedBinary], [bundlePath, bundle]]) {
  if (createHash('sha256').update(bytes).digest('hex') !== manifest.sha256[path]) {
    throw new Error(`Dashboard asset mismatches the build manifest: ${path}`);
  }
}

const [output, wasmPath] = process.argv.slice(2);
if (!output) throw new Error('Usage: node analysis/capture_dashboard_search.mjs OUTPUT.json [ENGINE.wasm]');
const { instance } = await WebAssembly.instantiate(wasmPath ? readFileSync(wasmPath) : checkedBinary, {});
const engine = instance.exports;
function call(exportName, bytes) {
  const ptr = engine.osw_alloc(bytes.length);
  try {
    new Uint8Array(engine.memory.buffer, ptr, bytes.length).set(bytes);
    engine[exportName](ptr, bytes.length);
    const result = JSON.parse(new TextDecoder().decode(new Uint8Array(
      engine.memory.buffer, engine.osw_result_ptr(), engine.osw_result_len(),
    )));
    if (!result.ok) throw new Error(result.error ?? `${exportName} failed`);
    return result;
  } finally {
    engine.osw_dealloc(ptr, bytes.length);
  }
}

call('osw_load', bundle);
const inventory = new Map(JSON.parse(bundle).collections.objects.map(row => [row.id, row]));
const plan = JSON.parse(read('analysis/fixtures/dashboard-search-plan.json'));
const cases = plan.cases.map(({ id, query, filters = {} }) => {
  const request = { text: query, metric: 'reference_route', ...filters };
  const result = call('osw_dashboard_select', Buffer.from(JSON.stringify(request)));
  const hits = result.ids.slice(0, plan.window).map(id => {
    const record = inventory.get(id);
    const fields = { basin: record.basin, record_type: record.type };
    const facets = Object.fromEntries(Object.keys(filters).map(field => [field, fields[field]]));
    return { id, facets };
  });
  return { id, query, filters, total: result.ids.length, hits };
});
const revision = execFileSync('git', ['rev-parse', 'HEAD'], {
  cwd: fileURLToPath(root), encoding: 'utf8',
}).trim();
const command = 'node analysis/capture_dashboard_search.mjs OUTPUT.json' + (wasmPath ? ' ' + wasmPath : '');
const capture = { schema: 'charter.search-results.v1', revision, command, cases };
writeFileSync(output, JSON.stringify(capture, null, 2) + '\n');
