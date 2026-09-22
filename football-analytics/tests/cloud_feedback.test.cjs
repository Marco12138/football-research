const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { DatabaseSync } = require('node:sqlite');
const { resolve } = require('node:path');

const workerPromise = import('data:text/javascript;base64,' + Buffer.from(
  readFileSync(resolve(__dirname, '../cloudflare/worker.js'), 'utf8')
).toString('base64'));

/** Exercise the real gateway SQL on isolated SQLite using the D1 binding shape. */
function fixture() {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(resolve(__dirname, '../cloudflare/schema.sql'), 'utf8'));
  const env = { GATEWAY_TOKEN: 'synthetic-test', DB: { prepare(sql) {
    return { bind(...values) { return {
      async all() { return { results: db.prepare(sql).all(...values) }; },
      async run() { return { meta: { changes: Number(db.prepare(sql).run(...values).changes) } }; },
    }; } };
  } } };
  return { db, async request(path, method = 'GET', payload = undefined, authenticated = true) {
    const worker = (await workerPromise).default;
    const headers = authenticated ? { authorization: 'Bearer synthetic-test' } : {};
    return worker.fetch(new Request('https://test.invalid' + path, {
      method, headers, ...(payload ? { body: JSON.stringify(payload) } : {}),
    }), env);
  } };
}

test('all 1000 synthetic reviewer records are returned with a bounded explicit limit', async () => {
  const f = fixture();
  try {
    assert.deepEqual((await (await f.request('/health')).json()).capabilities,
      { feedback_read_limit: 1000, immutable_offball_reviews: true });
    for (let i = 0; i < 1005; i++) {
      f.db.prepare('INSERT INTO feedback VALUES (?, ?, ?, ?, ?)').run(
        String(i), 'qa', i < 1000 ? 1 : 2, JSON.stringify({ id: i }), '2026-09-22'
      );
    }
    assert.equal((await (await f.request('/analyses/qa/feedback?revision=1&limit=1000')).json()).feedback.length, 1000);
    assert.equal((await (await f.request('/analyses/qa/feedback')).json()).feedback.length, 100);
    assert.equal((await (await f.request('/analyses/qa/feedback?limit=9999')).json()).feedback.length, 1000);
    for (const value of ['nan', '2.5', '-1', '0']) {
      assert.equal((await f.request('/analyses/qa/feedback?limit=' + value)).status, 400);
    }
    assert.equal((await f.request('/analyses/qa/feedback', 'GET', undefined, false)).status, 401);
  } finally { f.db.close(); }
});

test('a competing blind first review cannot overwrite the original', async () => {
  const f = fixture();
  const body = { analysis_id: 'qa', revision: 1, notes: 'first', model_params_json: { offball_review: { reviewer_id: 'reviewer_1' } } };
  try {
    const responses = await Promise.all([
      f.request('/feedback/fixed', 'PUT', body),
      f.request('/feedback/fixed', 'PUT', { ...body, notes: 'changed' }),
    ]);
    assert.deepEqual(responses.map(r => r.status).sort(), [200, 409]);
    const records = (await (await f.request('/analyses/qa/feedback')).json()).feedback;
    assert.equal(records.length, 1);
    assert.equal(records[0].notes, 'first');
  } finally { f.db.close(); }
});

test('legacy feedback keeps its existing update behavior', async () => {
  const f = fixture();
  try {
    const body = { analysis_id: 'qa', revision: 1, notes: 'first' };
    assert.equal((await f.request('/feedback/legacy', 'PUT', body)).status, 200);
    assert.equal((await f.request('/feedback/legacy', 'PUT', { ...body, notes: 'updated' })).status, 200);
    assert.equal((await (await f.request('/analyses/qa/feedback')).json()).feedback[0].notes, 'updated');
  } finally { f.db.close(); }
});
