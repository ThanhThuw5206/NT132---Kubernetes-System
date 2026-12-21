import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";

import { createVisitProxy } from "../usecases/bookinfo-visits/proxy.mjs";

async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return new URL(`http://127.0.0.1:${server.address().port}`);
}

test("forwards Bookinfo traffic and records only successful GETs for /productpage", async (t) => {
  const origin = createServer((req, res) => {
    res.setHeader("x-bookinfo-visit-id", "fake-origin-id");
    res.statusCode = req.url.includes("fail") ? 500 : 200;
    res.end(req.url);
  });
  t.after(() => origin.close());
  const originUrl = await listen(origin);
  const recorded = [];
  const proxy = createVisitProxy(originUrl, (id, timestamp) => recorded.push([id, timestamp]));
  t.after(() => proxy.close());
  const url = await listen(proxy);

  const results = await Promise.all([
    fetch(new URL("/productpage", url), { headers: { "x-bookinfo-visit-id": "fake-client-id" } }),
    fetch(new URL("/productpage?test=ok", url)),
    fetch(new URL("/health", url)),
    fetch(new URL("/static/app.js", url)),
    fetch(new URL("/productpage", url), { method: "HEAD" }),
    fetch(new URL("/productpage?fail=1", url)),
  ]);
  const bodies = await Promise.all(results.map((result) => result.text()));
  assert.deepEqual(bodies, ["/productpage", "/productpage?test=ok", "/health", "/static/app.js", "", "/productpage?fail=1"]);
  assert.deepEqual(results.map((result) => result.status), [200, 200, 200, 200, 200, 500]);
  const ids = results.map((result) => result.headers.get("x-bookinfo-visit-id"));
  assert.match(ids[0], /^[0-9a-f-]{36}$/);
  assert.match(ids[1], /^[0-9a-f-]{36}$/);
  assert.notEqual(ids[0], ids[1]);
  assert.deepEqual(ids.slice(2), [null, null, null, null]);
  assert.deepEqual(new Set(recorded.map(([id]) => id)), new Set(ids.slice(0, 2)));
  assert.ok(recorded.every(([, timestamp]) => timestamp instanceof Date));
});

test("a database error is logged while Bookinfo still returns its page", async (t) => {
  const origin = createServer((_req, res) => res.end("Bookinfo"));
  t.after(() => origin.close());
  const originUrl = await listen(origin);
  const errors = [];
  const proxy = createVisitProxy(originUrl, async () => { throw new Error("database offline"); }, {
    error: (...args) => errors.push(args),
  });
  t.after(() => proxy.close());
  const url = await listen(proxy);

  const result = await fetch(new URL("/productpage", url));
  assert.equal(result.status, 200);
  assert.equal(await result.text(), "Bookinfo");
  for (let attempt = 0; attempt < 10 && errors.length === 0; attempt++) await delay(10);
  assert.equal(errors.length, 1);
});
