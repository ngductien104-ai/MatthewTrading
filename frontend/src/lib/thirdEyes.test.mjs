import test from 'node:test';
import assert from 'node:assert/strict';
import { ThirdEyesClient } from './thirdEyes.ts';

test('bearer stays in headers and the complete versioned contract is reachable', async () => {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({url, options});
    return new Response(JSON.stringify({items: [], total: 0}), {status: 200});
  };
  try {
    const client = new ThirdEyesClient('http://localhost:8790/', () => 'secret');
    await client.health();
    await client.coverage();
    await client.inventory();
    await client.indicators();
    await client.portfolio();
    assert.equal((await client.signals({domain: 'company', entity: 'FPT', active: false, offset: 5})).total, 0);
    await client.signal('a/b');
    await client.evidence('hash/value');
    await client.acknowledge('a/b');
    assert.deepEqual(calls.slice(0, 5).map(call => new URL(call.url).pathname), [
      '/third-eyes/v1/health',
      '/third-eyes/v1/coverage',
      '/third-eyes/v1/inventory',
      '/third-eyes/v1/indicators',
      '/third-eyes/v1/portfolio',
    ]);
    const signalQuery = new URL(calls[5].url);
    assert.equal(signalQuery.searchParams.get('limit'), '500');
    assert.equal(signalQuery.searchParams.get('domain'), 'company');
    assert.equal(signalQuery.searchParams.get('entity'), 'FPT');
    assert.equal(signalQuery.searchParams.get('active'), 'false');
    assert.equal(signalQuery.searchParams.get('offset'), '5');
    assert.match(calls[6].url, /a%2Fb$/);
    assert.match(calls[7].url, /hash%2Fvalue$/);
    assert.equal(calls[8].options.method, 'POST');
    assert.match(calls[8].url, /a%2Fb\/ack$/);
    assert.equal(calls[0].options.headers.Authorization, 'Bearer secret');
    assert.ok(calls.every(c => !c.url.includes('secret')));
  } finally { globalThis.fetch = original; }
});

test('SSE handles split UTF-8 frames, ignores replayed IDs and supports abort', async () => {
  const original = globalThis.fetch;
  const controller = new AbortController();
  const bytes = new TextEncoder().encode('id: 1\nevent: signal\ndata: {}\n\nid: 2\nevent: signal\ndata: {"text":"Vĩ mô"}\n\n');
  globalThis.fetch = async () => new Response(new ReadableStream({
    start(c) { for (let i=0; i<bytes.length; i+=7) c.enqueue(bytes.slice(i,i+7)); c.close(); },
  }));
  const events = [];
  try {
    const client = new ThirdEyesClient('http://localhost:8790', () => 'secret');
    await client.events(1, e => { events.push(e); controller.abort(); }, controller.signal);
    assert.deepEqual(events, [{id: 2, event: 'signal', data: {text: 'Vĩ mô'}}]);
  } finally { globalThis.fetch = original; }
});
