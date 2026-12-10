// Run with: npm test   (plain node:test - no extra packages, no network)
import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const TOKEN = "test-token-123";

class MemoryKV {
  constructor() { this.store = new Map(); this.puts = 0; }
  async get(key, type) {
    const v = this.store.get(key);
    if (v === undefined) return null;
    return type === "json" ? JSON.parse(v) : v;
  }
  async put(key, value) { this.puts++; this.store.set(key, value); }
}

let calls;
let routes;
const realFetch = globalThis.fetch;

beforeEach(() => {
  calls = [];
  routes = [];
  globalThis.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.toString());
    calls.push({ url, headers: init.headers || {} });
    for (const [match, respond] of routes) {
      if (match(url)) return respond(url);
    }
    throw new Error(`Unexpected fetch in test: ${url}`);
  };
});

afterEach(() => { globalThis.fetch = realFetch; });

const reply = (body, status = 200) => new Response(JSON.stringify(body), { status });
const env = (extra = {}) => ({ APP_TOKEN: TOKEN, CACHE: new MemoryKV(), ...extra });
const call = (e, path, { token = TOKEN, method = "GET", body } = {}) =>
  worker.fetch(new Request(`https://wallpaper.test${path}`, {
    method,
    headers: { ...(token ? { "X-App-Token": token } : {}), ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  }), e);

// ---------- canned upstream responses ----------

const WALLHAVEN = {
  data: [
    { path: "https://w.wallhaven.cc/full/aa/1.jpg", dimension_x: 3840, dimension_y: 2160, resolution: "3840x2160", url: "https://wallhaven.cc/w/1" },
    { path: "https://w.wallhaven.cc/full/bb/2.jpg", dimension_x: 1080, dimension_y: 1920 },
  ],
  meta: { last_page: 5 },
};

function wikimediaRoutes() {
  routes.push([(u) => u.hostname === "commons.wikimedia.org" && u.searchParams.get("list") === "categorymembers",
    () => reply({ query: { categorymembers: [{ title: "File:Lake.jpg" }, { title: "File:Map.svg" }] } })]);
  routes.push([(u) => u.hostname === "commons.wikimedia.org" && u.searchParams.get("prop") === "imageinfo",
    () => reply({ query: { pages: [{ title: "File:Lake.jpg", imageinfo: [{
      width: 6000, height: 4000, thumburl: "https://upload.wikimedia.org/lake.jpg",
      descriptionurl: "https://commons.wikimedia.org/wiki/File:Lake.jpg",
      extmetadata: { ObjectName: { value: "Mountain <b>lake</b>" }, Artist: { value: "<a>Jo</a>" } } }] }] } })]);
}

// ---------- auth ----------

test("health needs no token", async () => {
  const r = await call({}, "/health", { token: null });
  assert.equal(r.status, 200);
});

test("refuses everything when APP_TOKEN isn't set (fails closed)", async () => {
  const r = await call({ CACHE: new MemoryKV() }, "/images");
  assert.equal(r.status, 503);
});

test("rejects missing or wrong token", async () => {
  assert.equal((await call(env(), "/images", { token: null })).status, 401);
  assert.equal((await call(env(), "/images", { token: "nope" })).status, 401);
});

// ---------- sources ----------

test("wallhaven: filters portrait, excludes art tags, caches page", async () => {
  routes.push([(u) => u.hostname === "wallhaven.cc", () => reply(WALLHAVEN)]);
  const e = env();
  const r = await call(e, "/images?provider=wallhaven&q=lake");
  assert.equal(r.status, 200);
  const body = await r.json();
  assert.equal(body.source, "wallhaven");
  assert.deepEqual(body.images.map((i) => i.url), ["https://w.wallhaven.cc/full/aa/1.jpg"]);
  assert.equal(body.images[0].label, "Wallhaven: lake");
  const q = calls[0].url.searchParams.get("q");
  assert.ok(q.startsWith("lake ") && q.includes("-anime"));
  assert.equal(calls[0].url.searchParams.get("atleast"), "1920x1080");
  assert.equal(await e.CACHE.get("wh:last:lake"), "5");
});

test("wallhaven: second identical request is served from cache", async () => {
  routes.push([(u) => u.hostname === "wallhaven.cc", () => reply(WALLHAVEN)]);
  const e = env();
  e.CACHE.get = (orig => async (k, t) => (k.startsWith("wh:last:") ? null : orig.call(e.CACHE, k, t)))(e.CACHE.get);
  await call(e, "/images?provider=wallhaven&q=lake");
  await call(e, "/images?provider=wallhaven&q=lake");
  assert.equal(calls.length, 1);
});

test("wikimedia: two-step lookup, skips non-images, strips html", async () => {
  wikimediaRoutes();
  const body = await (await call(env(), "/images?provider=wikimedia")).json();
  assert.equal(body.images.length, 1);
  assert.equal(body.images[0].title, "Mountain lake");
  assert.equal(body.images[0].label, "Wikimedia: Jo");
  const lookup = calls.find((c) => c.url.searchParams.get("prop") === "imageinfo");
  assert.ok(!lookup.url.searchParams.get("titles").includes("Map.svg"));
});

test("wikimedia: category list is cached for a day", async () => {
  wikimediaRoutes();
  const e = env({ WIKIMEDIA_CATEGORIES: "Featured pictures of coasts" });
  await call(e, "/images?provider=wikimedia");
  await call(e, "/images?provider=wikimedia");
  assert.equal(calls.filter((c) => c.url.searchParams.get("list") === "categorymembers").length, 1);
});

test("unsplash: needs a key on the Worker", async () => {
  const r = await call(env(), "/images?provider=unsplash&q=lake");
  assert.equal(r.status, 502);
  assert.match((await r.json()).error, /UNSPLASH_ACCESS_KEY/);
});

test("unsplash: parses photos and keeps the key server-side", async () => {
  routes.push([(u) => u.hostname === "api.unsplash.com", () => reply([
    { width: 6000, height: 4000, urls: { raw: "https://images.unsplash.com/p1?ixid=x" },
      user: { name: "Ann" }, description: "misty lake", location: { name: "Maine" },
      links: { html: "https://unsplash.com/p1", download_location: "https://api.unsplash.com/photos/p1/download" } },
  ])]);
  const body = await (await call(env({ UNSPLASH_ACCESS_KEY: "k" }), "/images?provider=unsplash&q=lake")).json();
  const img = body.images[0];
  assert.equal(img.title, "Misty lake - Maine");
  assert.ok(img.url.includes("w=3840"));
  assert.equal(calls[0].headers.Authorization, "Client-ID k");
  assert.ok(!JSON.stringify(body).includes("Client-ID"));
});

// ---------- mix ----------

test("mix: falls through to a working source", async () => {
  routes.push([(u) => u.hostname === "commons.wikimedia.org", () => reply({}, 500)]);
  routes.push([(u) => u.hostname === "wallhaven.cc", () => reply(WALLHAVEN)]);
  const body = await (await call(env(), "/images?q=lake")).json();
  assert.equal(body.source, "wallhaven");
});

test("mix: reports when every source fails", async () => {
  routes.push([() => true, () => reply({}, 500)]);
  const r = await call(env(), "/images?q=lake");
  assert.equal(r.status, 502);
  assert.match((await r.json()).error, /All sources failed/);
});

test("mix only includes unsplash when its key is set", async () => {
  routes.push([() => true, () => reply({}, 500)]);
  const without = await (await call(env(), "/images")).json();
  assert.ok(!without.error.includes("unsplash"));
  const withKey = await (await call(env({ UNSPLASH_ACCESS_KEY: "k" }), "/images")).json();
  assert.ok(withKey.error.includes("unsplash"));
});

// ---------- /used ----------

test("/used pings Unsplash with the Worker's key", async () => {
  routes.push([(u) => u.hostname === "api.unsplash.com", () => reply({})]);
  const r = await call(env({ UNSPLASH_ACCESS_KEY: "k" }), "/used", {
    method: "POST", body: { download_location: "https://api.unsplash.com/photos/p1/download" } });
  assert.equal(r.status, 204);
  assert.equal(calls[0].headers.Authorization, "Client-ID k");
});

test("/used refuses anything that isn't Unsplash (no open proxy)", async () => {
  const r = await call(env({ UNSPLASH_ACCESS_KEY: "k" }), "/used", {
    method: "POST", body: { download_location: "https://evil.example/steal" } });
  assert.equal(r.status, 400);
  assert.equal(calls.length, 0);
});

test("unknown provider is a clear error", async () => {
  const r = await call(env(), "/images?provider=reddit");
  assert.equal(r.status, 502);
});
