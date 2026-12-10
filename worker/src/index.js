/**
 * Wallpaper image service.
 *
 * One place that knows how to find landscape photos, so the Windows and
 * Android apps don't each need their own copy of every source. When a source
 * changes or dies (as Reddit did in Nov 2026), fix it here and both apps
 * pick it up on the next rotation - no new .exe or APK.
 *
 * Endpoints (all but /health need header X-App-Token: <APP_TOKEN secret>):
 *   GET  /health
 *   GET  /images?provider=mix&q=lake&min_w=1920&min_h=1080&nsfw=0&photos_only=1
 *        -> { source, images: [{url, title, label, source, width, height, page_url, download_location?}] }
 *   POST /used   {"download_location": "https://api.unsplash.com/..."}
 *        -> 204. Unsplash's API rules require this ping when a photo is used.
 */

const UA = "WallpaperWorker/1.0 (https://github.com/taptheash/reddit-wallpaper-changer; personal wallpaper app)";

const WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php";
const WALLHAVEN_API = "https://wallhaven.cc/api/v1/search";
const UNSPLASH_API = "https://api.unsplash.com";

const DEFAULT_CATEGORIES = [
  "Featured pictures of landscapes",
  "Featured pictures of coasts",
  "Featured pictures of volcanoes",
  "Featured pictures of islands",
  "Featured pictures of caves",
];

// Tags that mark digital art / renders rather than photographs.
const NON_PHOTO_TAGS = ["digital", "artwork", "fantasy", "concept", "painting",
  "illustration", "anime", "CGI", "render", "artstation"];

const DAY = 86400;
const HOUR = 3600;
const WIKIMEDIA_BATCH = 20;
const WIKIMEDIA_MAX_PAGES = 4;
const IMAGE_EXT = /\.(jpe?g|png|webp|tiff?)$/i;

export class SourceError extends Error {}

// ---------------------------------------------------------------- helpers

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function sameToken(a, b) {
  // Constant-time compare so the token can't be guessed byte by byte.
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function randInt(lo, hi) {
  return lo + Math.floor(Math.random() * (hi - lo + 1));
}

function shuffle(list) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function sample(list, n) {
  return shuffle(list).slice(0, n);
}

function titleCase(s) {
  return s.replace(/\b\w/g, (c) => c.toUpperCase());
}

function stripHtml(value) {
  return String(value || "")
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

async function getJson(url, headers = {}) {
  const resp = await fetch(url, { headers: { "User-Agent": UA, ...headers } });
  return resp;
}

async function cached(env, key, ttl, produce) {
  if (env.CACHE) {
    const hit = await env.CACHE.get(key, "json");
    if (hit !== null) return hit;
  }
  const value = await produce();
  if (env.CACHE && value !== undefined) {
    await env.CACHE.put(key, JSON.stringify(value), { expirationTtl: Math.max(60, ttl) });
  }
  return value;
}

// ---------------------------------------------------------------- sources

async function wikimediaApi(params) {
  const url = new URL(WIKIMEDIA_API);
  for (const [k, v] of Object.entries({ action: "query", format: "json", formatversion: "2", ...params })) {
    url.searchParams.set(k, v);
  }
  const resp = await getJson(url);
  if (resp.status === 429) throw new SourceError("Wikimedia rate limit hit");
  if (!resp.ok) throw new SourceError(`Wikimedia returned ${resp.status}`);
  const data = await resp.json();
  if (data && data.error) throw new SourceError(`Wikimedia API error: ${data.error.info || "unknown"}`);
  return data;
}

async function wikimediaCategoryFiles(env, category) {
  return cached(env, `wm:cat:${category}`, DAY, async () => {
    let titles = [];
    let cont = {};
    for (let i = 0; i < WIKIMEDIA_MAX_PAGES; i++) {
      const data = await wikimediaApi({
        list: "categorymembers", cmtitle: `Category:${category}`,
        cmtype: "file", cmlimit: "500", ...cont,
      });
      titles = titles.concat((data.query?.categorymembers || []).map((m) => m.title));
      if (!data.continue) break;
      cont = data.continue;
    }
    return titles.filter((t) => IMAGE_EXT.test(t));
  });
}

export async function wikimedia(env, { minW, minH }) {
  const categories = (env.WIKIMEDIA_CATEGORIES || "").split("|").map((c) => c.trim()).filter(Boolean);
  const category = sample(categories.length ? categories : DEFAULT_CATEGORIES, 1)[0];
  const files = await wikimediaCategoryFiles(env, category);
  if (!files.length) return [];

  const data = await wikimediaApi({
    titles: sample(files, WIKIMEDIA_BATCH).join("|"),
    prop: "imageinfo",
    iiprop: "url|size|extmetadata",
    iiurlwidth: String(Math.max(minW, 3840)),
    iiextmetadatafilter: "ObjectName|ImageDescription|Artist",
  });

  const images = [];
  for (const page of data.query?.pages || []) {
    const info = (page.imageinfo || [{}])[0];
    const w = info.width || 0;
    const h = info.height || 0;
    if (w < minW || h < minH || w < h) continue;
    const url = info.thumburl || info.url;
    if (!url) continue;
    const meta = info.extmetadata || {};
    let title = stripHtml(meta.ObjectName?.value);
    if (!title) {
      title = (page.title || "").replace(/^File:/, "").replace(/\.[a-z]+$/i, "").replace(/_/g, " ");
    }
    const artist = stripHtml(meta.Artist?.value).slice(0, 40) || "Wikimedia Commons";
    images.push({
      url, title: title.slice(0, 90), label: `Wikimedia: ${artist}`, source: "wikimedia",
      width: w, height: h, page_url: info.descriptionurl || "",
    });
  }
  return images;
}

export async function wallhaven(env, { q, minW, minH, nsfw, photosOnly }) {
  const query = q || "landscape";
  const key = (env.WALLHAVEN_API_KEY || "").trim();
  const purity = nsfw && key ? "110" : "100";

  // Jump to a random page (of the first 10) once we know how many there are.
  const lastPage = env.CACHE ? Number(await env.CACHE.get(`wh:last:${query}`)) || 0 : 0;
  const page = lastPage ? randInt(1, Math.min(lastPage, 10)) : 1;

  const url = new URL(WALLHAVEN_API);
  const params = {
    q: photosOnly ? `${query} ${NON_PHOTO_TAGS.map((t) => `-${t}`).join(" ")}` : query,
    categories: "100", purity, sorting: "toplist", topRange: "1y",
    atleast: `${minW}x${minH}`,
  };
  if (page > 1) params.page = String(page);
  for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);

  const payload = await cached(env, `wh:${url.search}`, HOUR, async () => {
    const resp = await getJson(url, key ? { "X-API-Key": key } : {});
    if (resp.status === 401) throw new SourceError("Wallhaven rejected the API key");
    if (resp.status === 429) throw new SourceError("Wallhaven rate limit hit");
    if (!resp.ok) throw new SourceError(`Wallhaven returned ${resp.status}`);
    return resp.json();
  });

  const last = Number(payload.meta?.last_page) || 0;
  if (last && env.CACHE && last !== lastPage) {
    await env.CACHE.put(`wh:last:${query}`, String(last), { expirationTtl: DAY });
  }

  const images = [];
  for (const item of payload.data || []) {
    const w = item.dimension_x || 0;
    const h = item.dimension_y || 0;
    if (w < minW || h < minH || w < h || !item.path) continue;
    images.push({
      url: item.path, title: `${titleCase(query)} (${item.resolution || `${w}x${h}`})`,
      label: `Wallhaven: ${query}`, source: "wallhaven",
      width: w, height: h, page_url: item.url || "",
    });
  }
  return images;
}

export async function unsplash(env, { q, minW, minH, nsfw }) {
  const key = (env.UNSPLASH_ACCESS_KEY || "").trim();
  if (!key) throw new SourceError("Unsplash isn't configured on the Worker (UNSPLASH_ACCESS_KEY)");
  const query = q || "landscape";
  const url = new URL(`${UNSPLASH_API}/photos/random`);
  url.searchParams.set("query", query);
  url.searchParams.set("orientation", "landscape");
  url.searchParams.set("count", "30");
  url.searchParams.set("content_filter", nsfw ? "low" : "high");

  const resp = await getJson(url, { Authorization: `Client-ID ${key}`, "Accept-Version": "v1" });
  if (resp.status === 401) throw new SourceError("Unsplash rejected the access key");
  if (resp.status === 403 || resp.status === 429) throw new SourceError("Unsplash hourly rate limit hit");
  if (resp.status === 404) return [];
  if (!resp.ok) throw new SourceError(`Unsplash returned ${resp.status}`);

  let data = await resp.json();
  if (!Array.isArray(data)) data = [data];

  const targetW = Math.max(minW, 3840);
  const images = [];
  for (const p of data) {
    const w = p.width || 0;
    const h = p.height || 0;
    const raw = p.urls?.raw;
    if (w < minW || h < minH || !raw) continue;
    const desc = String(p.description || p.alt_description || query).trim();
    let title = desc.slice(0, 80).replace(/[. ]+$/, "");
    title = title.charAt(0).toUpperCase() + title.slice(1).toLowerCase();
    const location = String(p.location?.name || "").trim();
    if (location) title = `${title} - ${location}`;
    images.push({
      url: `${raw}${raw.includes("?") ? "&" : "?"}w=${targetW}&q=85&fm=jpg&fit=max`,
      title, label: `Unsplash: photo by ${p.user?.name || "Unknown"}`, source: "unsplash",
      width: w, height: h, page_url: p.links?.html || "",
      download_location: p.links?.download_location || "",
    });
  }
  return images;
}

const SOURCES = { wikimedia, wallhaven, unsplash };

export async function findImages(env, opts) {
  const provider = opts.provider || "mix";
  if (provider !== "mix") {
    const fn = SOURCES[provider];
    if (!fn) throw new SourceError(`Unknown provider '${provider}'`);
    return { source: provider, images: await fn(env, opts) };
  }

  const names = ["wikimedia", "wallhaven"];
  if ((env.UNSPLASH_ACCESS_KEY || "").trim()) names.push("unsplash");
  const errors = [];
  for (const name of shuffle(names)) {
    try {
      const images = await SOURCES[name](env, opts);
      if (images.length) return { source: name, images };
      errors.push(`${name}: no images`);
    } catch (e) {
      errors.push(`${name}: ${e.message}`);
    }
  }
  throw new SourceError(`All sources failed - ${errors.join("; ")}`);
}

// ---------------------------------------------------------------- routing

function parseOptions(params) {
  const int = (name, dflt) => {
    const n = parseInt(params.get(name) || "", 10);
    return Number.isFinite(n) && n > 0 && n <= 16384 ? n : dflt;
  };
  return {
    provider: (params.get("provider") || "mix").toLowerCase(),
    q: (params.get("q") || "").trim().slice(0, 100),
    minW: int("min_w", 1920),
    minH: int("min_h", 1080),
    nsfw: params.get("nsfw") === "1",
    photosOnly: params.get("photos_only") !== "0",
  };
}

async function markUsed(env, request) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "Expected a JSON body" }, 400);
  }
  const loc = String(body?.download_location || "");
  // Only ever call Unsplash's own API - this must not become an open proxy.
  if (!loc.startsWith(`${UNSPLASH_API}/`)) return json({ error: "Not an Unsplash download_location" }, 400);
  const key = (env.UNSPLASH_ACCESS_KEY || "").trim();
  if (key) {
    try {
      await getJson(loc, { Authorization: `Client-ID ${key}`, "Accept-Version": "v1" });
    } catch {
      // best effort; never fail the app over a tracking ping
    }
  }
  return new Response(null, { status: 204 });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/health") return json({ ok: true });

    if (!env.APP_TOKEN) return json({ error: "Worker not configured: set the APP_TOKEN secret" }, 503);
    if (!sameToken(request.headers.get("X-App-Token") || "", env.APP_TOKEN)) {
      return json({ error: "Missing or wrong X-App-Token" }, 401);
    }

    try {
      if (url.pathname === "/images" && request.method === "GET") {
        return json(await findImages(env, parseOptions(url.searchParams)));
      }
      if (url.pathname === "/used" && request.method === "POST") {
        return await markUsed(env, request);
      }
      return json({ error: "Not found" }, 404);
    } catch (e) {
      if (e instanceof SourceError) return json({ error: e.message }, 502);
      console.error(e);
      return json({ error: "Internal error" }, 500);
    }
  },
};
