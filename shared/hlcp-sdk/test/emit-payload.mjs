import { createHlcpClient } from "../src/index.js";

const map = new Map();
globalThis.sessionStorage = {
  getItem: (key) => (map.has(key) ? map.get(key) : null),
  setItem: (key, value) => map.set(key, String(value)),
  removeItem: (key) => map.delete(key),
};
globalThis.localStorage = {
  getItem: () => null,
  setItem: () => {},
  removeItem: () => {},
};

const batches = [];
const client = createHlcpClient({
  serviceKey: "bds",
  publicKey: "hlcp_bds_public",
  endpoint: "https://houseandlife.vn/api/v1/analytics/events/batch",
  environment: "production",
  now: () => new Date("2026-12-17T10:00:00Z"),
  random: () => 0.1,
  batchIntervalMs: 100000,
  fetch: async (url, init) => {
    batches.push(JSON.parse(init.body));
    return { ok: true, status: 202 };
  },
});

client.setAttribution(
  "https://bds.example.test/nam-hoa-xuan?utm_source=google&utm_medium=organic&utm_campaign=launch",
);
client.pageView({
  page: { path: "/nam-hoa-xuan", host: "bdsnamdanang.vn", title: "Đất Nam Hòa Xuân" },
});
client.track("cta_click", {
  object: { type: "tool", id: "club-finder" },
  metadata: { cta_position: "hero", cta_label: "test@example.com" },
});
await client.flush();
client.destroy();
process.stdout.write(JSON.stringify(batches[0]));
