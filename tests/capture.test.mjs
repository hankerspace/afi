import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { capture, parsePlan } from '../skills/afi/scripts/capture.mjs';

const shot = { op: 'shot' };
const local = 'http://localhost:3000';

test('reject remote URLs, credentials and unexpected commands', () => {
  for (const url of ['https://example.org', 'file:///tmp/x', 'http://localhost.example.org', 'http://a:b@127.0.0.1']) {
    assert.throws(() => parsePlan({ url, steps: [shot] }));
  }
  for (const step of [{ op: 'eval' }, { op: 'click' }, { op: 'text', value: 'x' }, { op: 'shot', url: local }]) {
    assert.throws(() => parsePlan({ url: local, steps: [shot, step] }));
  }
  assert.throws(() => parsePlan({ url: local, steps: [] }));
  assert.throws(() => parsePlan({ url: local, width: 0, steps: [shot] }));
  assert.throws(() => parsePlan({ url: local, them: 'dark', steps: [shot] }));
  assert.equal(parsePlan({ url: local, steps: [shot] }).width, 1440);
  assert.equal(parsePlan({ url: local, steps: [shot] }).locale, 'en-US');
});

async function fixture(t) {
  const root = await mkdtemp(join(tmpdir(), 'afi-web-'));
  const server = createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end('<!doctype html><html lang="en"><head><title>Sample</title>' +
      '<meta name="viewport" content="width=device-width, initial-scale=1"></head>' +
      '<body><main><h1>Sample</h1><input><button>Show</button>' +
      '<div style="width:700px" role="status">Waiting</div>' +
      '<img alt="" src="http://127.0.0.1:40987/blocked">' +
      '<script>document.querySelector("button").onclick=()=>{' +
      'document.querySelector("div").textContent="Success"}</script></main></body></html>');
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(async () => {
    server.close();
    await rm(root, { recursive: true, force: true });
  });
  return { url: 'http://127.0.0.1:' + server.address().port, out: join(root, 'capture') };
}

test('mobile interaction, assertions, accessibility and blocked requests', async t => {
  const { url, out } = await fixture(t);
  const plan = {
    url, mobile: true, width: 390, height: 844, axe: true,
    steps: [
      { op: 'visible', selector: 'input' }, { op: 'fill', selector: 'input', value: 'private-test-value' },
      shot, { op: 'click', selector: 'button' }, { op: 'text', selector: 'div', value: 'Success' },
      { op: 'full' }, { op: 'exact', selector: 'div', value: 'Success' },
      { op: 'count', selector: 'input', value: 1 }, { op: 'count', selector: 'li', value: 0 },
    ],
  };
  const trace = await capture(plan, out);
  const json = await readFile(join(out, 'trace.json'), 'utf8');
  assert.equal(trace.complete, true);
  assert.equal(trace.steps.at(-1).actualCount, 0);
  assert.equal(trace.blockedRequests, 1);
  assert.equal(json.includes('private-test-value'), false);
  assert.deepEqual(JSON.parse(json), trace);
  const metrics = trace.steps[2].metrics;
  assert.ok(metrics.overflowX > 0);
  assert.equal(metrics.layoutViewport[0], 390);
  assert.equal(metrics.overflowX, metrics.contentWidth - metrics.layoutViewport[0]);
  assert.equal(metrics.focus.tag, 'INPUT');
  assert.ok(metrics.accessibility.violations.some(v => v.id === 'label'));
  assert.ok((await readFile(join(out, '06.png'))).length > 500);
  await assert.rejects(() => capture(plan, out), { code: 'EEXIST' });
});

test('a failed interaction leaves an incomplete trace', async t => {
  const { url, out } = await fixture(t);
  await assert.rejects(() => capture({ url, steps: [shot, { op: 'click', selector: '??' }] }, out),
    /step 2/);
  const trace = JSON.parse(await readFile(join(out, 'trace.json'), 'utf8'));
  assert.equal(trace.complete, false);
  assert.equal(trace.steps[0].ok, true);
  assert.equal(trace.steps[1].ok, false);
  assert.ok((await readFile(join(out, 'failure.png'))).length > 500);
});

test('exact checks reject partial text and extra results', async t => {
  const { url, out } = await fixture(t);
  const partial = { op: 'exact', selector: 'div', value: 'Wait' };
  await assert.rejects(() => capture({ url, steps: [shot, partial] }, out), /step 2/);
  const count = { op: 'count', selector: 'input,button', value: 1 };
  await assert.rejects(() => capture({ url, steps: [shot, count] }, out + '-2'), /step 2/);
  const trace = JSON.parse(await readFile(join(out + '-2', 'trace.json'), 'utf8'));
  assert.equal(trace.steps[1].actualCount, 2);
  assert.equal(trace.steps[1].expectedCount, 1);
});
