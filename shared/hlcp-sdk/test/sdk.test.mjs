import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

import { createHlcpClient, HLCP_SERVICE_KEYS, HLCP_SERVER_ONLY_EVENTS } from "../src/index.js";

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function memoryStorage() {
  const map = new Map();
  return {
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
    removeItem(key) {
      map.delete(key);
    },
    clear() {
      map.clear();
    },
  };
}

beforeEach(() => {
  globalThis.sessionStorage = memoryStorage();
  globalThis.localStorage = memoryStorage();
});

const BASE_CONFIG = {
  serviceKey: "bds",
  publicKey: "hlcp_bds_public",
  endpoint: "https://houseandlife.vn/api/v1/analytics/events/batch",
  environment: "production",
  batchIntervalMs: 100000,
};

test("exports frozen service keys and server-only events", () => {
  assert.deepEqual([...HLCP_SERVICE_KEYS], [
    "houseandlife",
    "bds",
    "varena",
    "iqkids",
    "nongsan",
    "giaitri",
  ]);
  assert.ok(HLCP_SERVER_ONLY_EVENTS.includes("signup"));
  assert.ok(HLCP_SERVER_ONLY_EVENTS.includes("affiliate_click"));
});

test("no-op when disabled or missing configuration", async () => {
  let calls = 0;
  const fetchImpl = async () => {
    calls += 1;
    return { ok: true, status: 202 };
  };
  for (const config of [
    { ...BASE_CONFIG, enabled: false, fetch: fetchImpl },
    { ...BASE_CONFIG, publicKey: "", fetch: fetchImpl },
    { ...BASE_CONFIG, endpoint: "", fetch: fetchImpl },
    { ...BASE_CONFIG, serviceKey: "farm", fetch: fetchImpl },
  ]) {
    const client = createHlcpClient(config);
    assert.equal(client.enabled, false);
    assert.deepEqual(client.setAttribution("https://x.test/?utm_source=google"), {});
    assert.equal(client.pageView(), false);
    assert.equal(client.track("page_view"), false);
    assert.deepEqual(await client.flush(), { sent: 0, failed: 0 });
    client.destroy();
  }
  assert.equal(calls, 0);
});

test("builds hlcp/1 events with attribution, page, PII filtering and blocks server-only", async () => {
  const requests = [];
  const client = createHlcpClient({
    ...BASE_CONFIG,
    now: () => new Date("2026-12-17T10:00:00Z"),
    random: () => 0.2,
    fetch: async (url, init) => {
      requests.push({ url, init });
      return { ok: true, status: 202 };
    },
  });
  const attribution = client.setAttribution(
    "https://bds.example.test/nam-hoa-xuan?utm_source=google&utm_medium=organic&utm_campaign=launch&utm_content=hero&utm_term=dat",
  );
  assert.deepEqual(attribution, {
    source: "google",
    medium: "organic",
    campaign: "launch",
    content: "hero",
    term: "dat",
  });
  assert.equal(
    client.pageView({
      page: { path: "/nam-hoa-xuan", host: "bdsnamdanang.vn", title: "Đất Nam Hòa Xuân" },
    }),
    true,
  );
  assert.equal(
    client.track("cta_click", {
      object: { type: "tool", id: "club-finder" },
      metadata: {
        cta_position: "hero",
        cta_label: "test@example.com",
        BadKey: "ignored",
      },
    }),
    true,
  );
  assert.equal(
    client.track("signup", { metadata: { signup_channel: "web_form" } }),
    false,
  );
  assert.equal(
    client.track("affiliate_click", { metadata: { placement_code: "bds:trang-chinh" } }),
    false,
  );
  assert.equal(client.track("cta_click", { metadata: { cta_position: "footer" } }), true);

  const result = await client.flush();
  assert.deepEqual(result, { sent: 3, failed: 0 });
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, BASE_CONFIG.endpoint);
  assert.equal(requests[0].init.method, "POST");
  assert.equal(requests[0].init.headers["Content-Type"], "application/json");
  assert.equal(requests[0].init.headers["X-HLCP-Public-Key"], "hlcp_bds_public");
  assert.equal(requests[0].init.keepalive, false);

  const body = JSON.parse(requests[0].init.body);
  assert.equal(body.protocol, "hlcp/1");
  assert.equal(body.events.length, 3);
  const [pageView, ctaClick, footerClick] = body.events;
  for (const event of body.events) {
    assert.equal(event.protocol, "hlcp/1");
    assert.equal(event.service_key, "bds");
    assert.equal(event.environment, "production");
    assert.equal(event.event_source, "browser");
    assert.match(event.event_id, UUID_V4);
    assert.equal(event.occurred_at, "2026-12-17T10:00:00.000Z");
    assert.ok(event.session_id);
    assert.ok(event.anonymous_id);
    assert.equal(event.attribution.source, "google");
    assert.equal(event.attribution.medium, "organic");
    assert.equal(event.attribution.campaign, "launch");
    assert.equal(event.attribution.content, "hero");
    assert.equal(event.attribution.term, "dat");
    assert.ok(["desktop", "mobile", "tablet", "other", "unknown"].includes(event.device.class));
    assert.equal("metadata" in event && "email" in event.metadata, false);
  }
  assert.equal(pageView.event_name, "page_view");
  assert.equal(pageView.page.path, "/nam-hoa-xuan");
  assert.equal(pageView.page.host, "bdsnamdanang.vn");
  assert.equal(pageView.page.title, "Đất Nam Hòa Xuân");
  assert.equal(pageView.session_id, ctaClick.session_id);
  assert.equal(pageView.anonymous_id, ctaClick.anonymous_id);
  assert.equal(ctaClick.event_name, "cta_click");
  assert.equal(ctaClick.object.type, "tool");
  assert.equal(ctaClick.object.id, "club-finder");
  assert.equal(ctaClick.metadata.cta_position, "hero");
  assert.equal(ctaClick.metadata.cta_label, undefined);
  assert.equal(ctaClick.metadata.BadKey, undefined);
  assert.equal(footerClick.metadata.cta_position, "footer");
  assert.equal(new Set(body.events.map((event) => event.event_id)).size, 3);
  client.destroy();
});

test("sampleRate and maxBatch batching", async () => {
  const requests = [];
  const fetchImpl = async (url, init) => {
    requests.push(JSON.parse(init.body));
    return { ok: true, status: 202 };
  };
  const zero = createHlcpClient({
    ...BASE_CONFIG,
    sampleRate: 0,
    fetch: fetchImpl,
  });
  assert.equal(zero.track("page_view"), false);
  zero.destroy();

  const skipping = createHlcpClient({
    ...BASE_CONFIG,
    sampleRate: 0.5,
    random: () => 0.9,
    fetch: fetchImpl,
  });
  assert.equal(skipping.track("page_view"), false);
  skipping.destroy();

  const batched = createHlcpClient({
    ...BASE_CONFIG,
    maxBatch: 20,
    random: () => 0.1,
    fetch: fetchImpl,
  });
  for (let i = 0; i < 20; i += 1) {
    batched.track("page_view", { page: { path: `/trang-${i}` } });
  }
  await batched.flush();
  assert.equal(requests.length, 1);
  assert.equal(requests[0].events.length, 20);
  batched.destroy();
});

test("retries on 5xx and network errors but not on 4xx", async () => {
  const statuses = [500, 502, 202];
  let calls = 0;
  const retrying = createHlcpClient({
    ...BASE_CONFIG,
    retryDelays: [0, 0, 0],
    now: () => new Date("2026-12-17T10:00:00Z"),
    fetch: async () => {
      const status = statuses[calls];
      calls += 1;
      return { ok: status >= 200 && status < 300, status };
    },
  });
  retrying.track("page_view", { page: { path: "/retry" } });
  const retried = await retrying.flush();
  assert.deepEqual(retried, { sent: 1, failed: 0 });
  assert.equal(calls, 3);
  retrying.destroy();

  let rejectedCalls = 0;
  const rejected = createHlcpClient({
    ...BASE_CONFIG,
    retryDelays: [0, 0, 0],
    fetch: async () => {
      rejectedCalls += 1;
      return { ok: false, status: 400 };
    },
  });
  rejected.track("page_view", { page: { path: "/bad" } });
  const rejectedResult = await rejected.flush();
  assert.equal(rejectedResult.sent, 0);
  assert.equal(rejectedResult.failed, 1);
  assert.equal(rejectedCalls, 1);
  rejected.destroy();

  let timeoutCalls = 0;
  const exhausted = createHlcpClient({
    ...BASE_CONFIG,
    retryDelays: [0, 0],
    fetch: async () => {
      timeoutCalls += 1;
      if (timeoutCalls <= 3) throw new Error("network down");
      return { ok: true, status: 202 };
    },
  });
  exhausted.track("page_view", { page: { path: "/offline" } });
  const offline = await exhausted.flush();
  assert.equal(offline.sent, 0);
  assert.equal(offline.failed, 1);
  assert.equal(timeoutCalls, 3);
  const recovered = await exhausted.flush();
  assert.deepEqual(recovered, { sent: 1, failed: 0 });
  assert.equal(timeoutCalls, 4);
  exhausted.destroy();
});

test("offline queue persists in sessionStorage, trims to maxQueue and ttl", async () => {
  let calls = 0;
  const failing = createHlcpClient({
    ...BASE_CONFIG,
    maxQueue: 2,
    retryDelays: [],
    fetch: async () => {
      calls += 1;
      throw new Error("offline");
    },
  });
  failing.track("page_view", { page: { path: "/1" } });
  failing.track("page_view", { page: { path: "/2" } });
  failing.track("page_view", { page: { path: "/3" } });
  await failing.flush();
  const stored = JSON.parse(globalThis.sessionStorage.getItem("hlcp_bds_queue_v1"));
  assert.equal(stored.length, 2);
  assert.deepEqual(
    stored.map((item) => item.event.page.path),
    ["/2", "/3"],
  );
  failing.destroy();

  const requests = [];
  const restored = createHlcpClient({
    ...BASE_CONFIG,
    fetch: async (url, init) => {
      requests.push(JSON.parse(init.body));
      return { ok: true, status: 202 };
    },
  });
  const sent = await restored.flush();
  assert.deepEqual(sent, { sent: 2, failed: 0 });
  assert.equal(requests.length, 1);
  assert.deepEqual(
    requests[0].events.map((event) => event.page.path),
    ["/2", "/3"],
  );
  restored.destroy();

  globalThis.sessionStorage.clear();
  globalThis.sessionStorage.setItem(
    "hlcp_bds_queue_v1",
    JSON.stringify([
      {
        event: { protocol: "hlcp/1", event_id: "old", event_name: "page_view" },
        ts: Date.now() - 3600 * 1000,
      },
    ]),
  );
  let expiredRequests = 0;
  const fresh = createHlcpClient({
    ...BASE_CONFIG,
    queueTtlMs: 60000,
    fetch: async () => {
      expiredRequests += 1;
      return { ok: true, status: 202 };
    },
  });
  assert.deepEqual(await fresh.flush(), { sent: 0, failed: 0 });
  assert.equal(expiredRequests, 0);
  fresh.destroy();
});

test("UMD bundle exposes createHlcpClient", () => {
  const code = readFileSync(new URL("../dist/hlcp-sdk.umd.js", import.meta.url), "utf8");
  const context = { console, setTimeout, clearTimeout };
  vm.createContext(context);
  const kind = vm.runInContext(
    `${code}\n;typeof Hlcp.createHlcpClient`,
    context,
  );
  assert.equal(kind, "function");
  const enabled = vm.runInContext(
    `Hlcp.createHlcpClient({ serviceKey: "bds", publicKey: "hlcp_bds_public", endpoint: "https://x.test", enabled: false }).enabled`,
    context,
  );
  assert.equal(enabled, false);
});
