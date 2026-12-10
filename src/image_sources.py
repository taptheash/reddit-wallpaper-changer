"""
Image sources for the wallpaper changer.

Reddit retired RSS feeds on Nov 13, 2026 (our token-auth feeds died Nov 17),
so images now come from wallpaper/photo APIs instead:

  - WallhavenSource: no key needed for SFW. Filters by minimum resolution
    server-side, returns exact dimensions, so we never download an image
    just to find out it's too small. Mix of photos and digital art.
  - UnsplashSource: real photography only. Needs a free access key from
    unsplash.com/developers (demo tier = 50 requests/hour; we use 1 per
    rotation). API guidelines require pinging the photo's download_location
    when it's actually used - mark_used() does that.
  - WikimediaSource: Wikimedia Commons "Featured pictures" - hand-picked,
    award-quality real photos (landscapes, coasts, volcanoes...). No key.
    Freely licensed (CC/public domain).
  - MixedSource: picks a different source each rotation and falls back to
    the others if one fails, so a single outage never stops rotation.
  - WorkerSource: asks the wallpaper Cloudflare Worker (worker/ folder),
    which runs the sources above server-side. Wrapped in FallbackSource so
    the built-in sources take over if the Worker is unreachable.

Every source returns a list of dicts with the keys the rest of the app
already uses:
    url, title, subreddit (display label - kept for history/tray compat),
    source, width, height, page_url, and optionally download_location.
"""

import html
import logging
import random
import re
import time
from pathlib import Path
from typing import List, Optional

import requests

logger = logging.getLogger(__name__)

USER_AGENT = "WallpaperChanger/3.0 (personal desktop app)"

# Anything that looks like a credential in a URL gets masked before logging.
_SECRET_PARAMS = re.compile(r'(apikey|api_key|client_id|access_key|feed|token)=[^&\s]+', re.I)


def redact(text) -> str:
    """Mask credential-looking query params so keys never land in the log."""
    return _SECRET_PARAMS.sub(lambda m: f"{m.group(1)}=***", str(text))


class SourceError(Exception):
    """Raised for source failures worth surfacing to the user (bad key, rate limit)."""


class ImageSource:
    name = "base"

    def fetch_candidates(self, query: str, min_width: int, min_height: int,
                         filter_nsfw: bool = True) -> List[dict]:
        raise NotImplementedError

    def mark_used(self, image_info: dict) -> None:
        """Called once an image is actually set as wallpaper."""
        pass

    def download_headers(self, image_info: dict) -> dict:
        """Extra headers for downloading this source's image files."""
        return {}

    @staticmethod
    def _get(url: str, *, headers: dict = None, params: dict = None, timeout: int = 15):
        h = {"User-Agent": USER_AGENT}
        if headers:
            h.update(headers)
        return requests.get(url, headers=h, params=params, timeout=timeout)


class WallhavenSource(ImageSource):
    name = "wallhaven"
    API = "https://wallhaven.cc/api/v1/search"

    # Tags that mark digital art / renders rather than photographs.
    # Single words only - the API docs only show -tagname for exclusion.
    NON_PHOTO_TAGS = ["digital", "artwork", "fantasy", "concept", "painting",
                      "illustration", "anime", "CGI", "render", "artstation"]

    def __init__(self, api_key: str = "", categories: str = "100",
                 sorting: str = "toplist", top_range: str = "1y",
                 photos_only: bool = True):
        self.api_key = (api_key or "").strip()
        self.photos_only = photos_only
        self.categories = categories or "100"   # general / anime / people bits
        self.sorting = sorting or "toplist"
        self.top_range = top_range or "1y"
        # Remember how many pages each query has so later calls can jump to
        # a random page instead of always seeing the same top 24.
        self._last_page = {}

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        if filter_nsfw or not self.api_key:
            purity = "100"
            if not filter_nsfw:
                logger.info("Wallhaven needs an API key for non-SFW results - staying SFW")
        else:
            purity = "110"  # sfw + sketchy; nsfw left off deliberately

        known_last = self._last_page.get(query)
        page = random.randint(1, min(known_last, 10)) if known_last else 1

        q = query
        if self.photos_only:
            # Wallhaven's q syntax: -tag excludes a tag
            q += " " + " ".join(f"-{t}" for t in self.NON_PHOTO_TAGS)

        params = {
            "q": q,
            "categories": self.categories,
            "purity": purity,
            "sorting": self.sorting,
            "atleast": f"{min_width}x{min_height}",
        }
        if self.sorting == "toplist":
            params["topRange"] = self.top_range
        if page > 1:
            params["page"] = page

        # Key goes in a header, not the query string, so it can't leak via
        # exception messages (which is how the Reddit feed token got logged).
        headers = {"X-API-Key": self.api_key} if self.api_key else None

        logger.info(f"Fetching Wallhaven '{query}' (page {page}, {self.sorting})")
        resp = self._get(self.API, headers=headers, params=params)

        if resp.status_code == 401:
            raise SourceError("Wallhaven rejected the API key (401) - check it in Settings")
        if resp.status_code == 429:
            raise SourceError("Wallhaven rate limit hit (45 requests/minute)")
        resp.raise_for_status()

        payload = resp.json()
        meta = payload.get("meta") or {}
        if meta.get("last_page"):
            self._last_page[query] = int(meta["last_page"])

        images = []
        for item in payload.get("data", []):
            w, h = item.get("dimension_x", 0), item.get("dimension_y", 0)
            if w < min_width or h < min_height or w < h:   # skip portrait shots
                continue
            path = item.get("path")
            if not path:
                continue
            images.append({
                "url": path,
                "title": f"{query.title()} ({item.get('resolution', f'{w}x{h}')})",
                "subreddit": f"Wallhaven: {query}",
                "source": self.name,
                "width": w,
                "height": h,
                "page_url": item.get("url", ""),
            })

        logger.info(f"Found {len(images)} usable images for '{query}' on Wallhaven")
        return images


class UnsplashSource(ImageSource):
    name = "unsplash"
    API = "https://api.unsplash.com"

    def __init__(self, access_key: str):
        self.access_key = (access_key or "").strip()

    def _headers(self):
        return {"Authorization": f"Client-ID {self.access_key}", "Accept-Version": "v1"}

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        if not self.access_key:
            raise SourceError("Unsplash needs an access key - add one in Settings")

        params = {
            "query": query,
            "orientation": "landscape",
            "count": 30,                       # max per call; one call per rotation
            "content_filter": "high" if filter_nsfw else "low",
        }
        logger.info(f"Fetching Unsplash '{query}'")
        resp = self._get(f"{self.API}/photos/random", headers=self._headers(), params=params)

        if resp.status_code == 401:
            raise SourceError("Unsplash rejected the access key (401) - check it in Settings")
        if resp.status_code in (403, 429):
            raise SourceError("Unsplash hourly rate limit hit - will retry later")
        if resp.status_code == 404:
            logger.info(f"Unsplash has no photos for '{query}'")
            return []
        resp.raise_for_status()

        remaining = resp.headers.get("X-Ratelimit-Remaining")
        if remaining is not None:
            logger.debug(f"Unsplash requests remaining this hour: {remaining}")

        data = resp.json()
        if isinstance(data, dict):            # count=1 returns a single object
            data = [data]

        images = []
        for p in data:
            w, h = p.get("width", 0), p.get("height", 0)
            if w < min_width or h < min_height:
                continue
            raw = (p.get("urls") or {}).get("raw")
            if not raw:
                continue
            # Ask imgix for a sane size instead of a 40 MB original.
            target_w = max(min_width, 3840)
            url = f"{raw}&w={target_w}&q=85&fm=jpg&fit=max"
            user = (p.get("user") or {}).get("name", "Unknown")
            desc = (p.get("description") or p.get("alt_description") or query).strip()
            location = ((p.get("location") or {}).get("name") or "").strip()
            title = desc[:80].rstrip(". ").capitalize()
            if location:
                title = f"{title} - {location}"
            images.append({
                "url": url,
                "title": title,
                "subreddit": f"Unsplash: photo by {user}",
                "source": self.name,
                "width": w,
                "height": h,
                "page_url": (p.get("links") or {}).get("html", ""),
                "download_location": (p.get("links") or {}).get("download_location", ""),
            })

        logger.info(f"Found {len(images)} usable images for '{query}' on Unsplash")
        return images

    def mark_used(self, image_info):
        """Required by Unsplash API guidelines when a photo is set as wallpaper."""
        loc = image_info.get("download_location")
        if not loc:
            return
        try:
            self._get(loc, headers=self._headers(), timeout=10)
        except requests.RequestException as e:
            logger.debug(f"Unsplash download ping failed: {redact(e)}")


def _strip_html(value: str) -> str:
    """extmetadata fields are HTML snippets; reduce to plain one-line text."""
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


class WikimediaSource(ImageSource):
    """Wikimedia Commons featured pictures. The `query` argument is ignored;
    this source draws from a fixed list of curated categories instead."""
    name = "wikimedia"
    API = "https://commons.wikimedia.org/w/api.php"
    # Wikimedia's API policy asks for a descriptive User-Agent with a contact URL.
    UA = "WallpaperChanger/3.0 (https://github.com/taptheash/reddit-wallpaper-changer; personal desktop app)"

    DEFAULT_CATEGORIES = [
        "Featured pictures of landscapes",
        "Featured pictures of coasts",
        "Featured pictures of volcanoes",
        "Featured pictures of islands",
        "Featured pictures of caves",
    ]
    MEMBER_CACHE_SECONDS = 24 * 3600
    MAX_MEMBER_PAGES = 4          # 4 x 500 titles is plenty per category
    BATCH = 20                    # titles looked up per rotation

    def __init__(self, categories: Optional[List[str]] = None):
        self.categories = [c.strip() for c in (categories or self.DEFAULT_CATEGORIES) if c.strip()]
        self._members = {}        # category -> (fetched_at, [file titles])

    def download_headers(self, image_info):
        # upload.wikimedia.org rate-limits anonymous clients much harder than
        # ones that identify themselves - send the same UA as the API calls.
        return {"User-Agent": self.UA}

    def _api(self, params: dict) -> dict:
        params = {"action": "query", "format": "json", "formatversion": "2", **params}
        resp = self._get(self.API, headers={"User-Agent": self.UA}, params=params, timeout=20)
        if resp.status_code == 429:
            raise SourceError("Wikimedia rate limit hit - will retry later")
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise SourceError("Unexpected response from Wikimedia")
        if "error" in data:
            raise SourceError(f"Wikimedia API error: {data['error'].get('info', 'unknown')}")
        return data

    def _category_files(self, category: str) -> List[str]:
        cached = self._members.get(category)
        if cached and time.time() - cached[0] < self.MEMBER_CACHE_SECONDS:
            return cached[1]

        titles, cont = [], {}
        for _ in range(self.MAX_MEMBER_PAGES):
            data = self._api({
                "list": "categorymembers",
                "cmtitle": f"Category:{category}",
                "cmtype": "file",
                "cmlimit": "500",
                **cont,
            })
            titles += [m["title"] for m in data.get("query", {}).get("categorymembers", [])]
            if "continue" not in data:
                break
            cont = data["continue"]

        logger.info(f"Wikimedia category '{category}' has {len(titles)} files")
        self._members[category] = (time.time(), titles)
        return titles

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        if not self.categories:
            raise SourceError("No Wikimedia categories configured")
        category = random.choice(self.categories)
        logger.info(f"Fetching Wikimedia Commons '{category}'")

        files = [t for t in self._category_files(category)
                 if t.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"))]
        if not files:
            logger.warning(f"No image files found in Wikimedia category '{category}'")
            return []

        picks = random.sample(files, min(self.BATCH, len(files)))
        target_w = max(min_width, 3840)
        data = self._api({
            "titles": "|".join(picks),
            "prop": "imageinfo",
            "iiprop": "url|size|extmetadata",
            "iiurlwidth": str(target_w),
            "iiextmetadatafilter": "ObjectName|ImageDescription|Artist",
        })

        images = []
        for page in data.get("query", {}).get("pages", []):
            info = (page.get("imageinfo") or [{}])[0]
            w, h = info.get("width", 0), info.get("height", 0)
            if w < min_width or h < min_height or w < h:
                continue
            # thumburl is a downscaled JPEG (falls back to the original when
            # the original is already smaller than the requested width).
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            meta = info.get("extmetadata") or {}
            title = _strip_html((meta.get("ObjectName") or {}).get("value", ""))
            if not title:
                title = re.sub(r"\.[a-z]+$", "", page.get("title", "").replace("File:", ""),
                               flags=re.I).replace("_", " ")
            artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:40] or "Wikimedia Commons"
            images.append({
                "url": url,
                "title": title[:90],
                "subreddit": f"Wikimedia: {artist}",
                "source": self.name,
                "width": w,
                "height": h,
                "page_url": info.get("descriptionurl", ""),
            })

        logger.info(f"Found {len(images)} usable images in '{category}' on Wikimedia Commons")
        return images


class MixedSource(ImageSource):
    """Rotates between several sources. Each rotation tries them in random
    order and uses the first that returns usable images."""
    name = "mix"

    def __init__(self, sources: List[ImageSource]):
        self.sources = sources

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        errors = []
        for src in random.sample(self.sources, len(self.sources)):
            try:
                images = src.fetch_candidates(query, min_width, min_height, filter_nsfw)
                if images:
                    return images
                errors.append(f"{src.name}: no images")
            except Exception as e:  # any one source misbehaving must not stop the others
                logger.warning(f"{src.name} failed, trying next source: {redact(e)}")
                errors.append(f"{src.name}: {redact(e)}")
        raise SourceError("All sources failed - " + "; ".join(errors))

    def mark_used(self, image_info):
        for src in self.sources:
            if src.name == image_info.get("source"):
                src.mark_used(image_info)

    def download_headers(self, image_info):
        for src in self.sources:
            if src.name == image_info.get("source"):
                return src.download_headers(image_info)
        return {}


class WorkerSource(ImageSource):
    """Asks the wallpaper Cloudflare Worker (worker/ in this repo) for images.
    The Worker runs the same sources server-side, holds the API keys and
    caches lookups, so a source change is fixed there without a new .exe."""
    name = "worker"

    def __init__(self, url: str, token: str, provider: str = "mix", photos_only: bool = True):
        self.url = (url or "").strip().rstrip("/")
        self.token = (token or "").strip()
        self.provider = provider or "mix"
        self.photos_only = photos_only

    def _headers(self):
        return {"X-App-Token": self.token, "Accept": "application/json"}

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        if not self.url or not self.token:
            raise SourceError("Worker URL or token missing - check Settings")
        params = {
            "provider": self.provider,
            "q": query,
            "min_w": min_width,
            "min_h": min_height,
            "nsfw": "0" if filter_nsfw else "1",
            "photos_only": "1" if self.photos_only else "0",
        }
        logger.info(f"Fetching '{query}' via wallpaper Worker ({self.provider})")
        resp = self._get(f"{self.url}/images", headers=self._headers(), params=params)

        if resp.status_code == 401:
            raise SourceError("The Worker rejected the app token - check it in Settings")
        if resp.status_code == 503:
            raise SourceError("The Worker isn't configured yet (APP_TOKEN secret missing)")
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code >= 400:
            raise SourceError(f"Worker: {data.get('error') or f'HTTP {resp.status_code}'}")

        images = []
        for img in data.get("images", []):
            if not img.get("url"):
                continue
            images.append({
                "url": img["url"],
                "title": img.get("title", "Wallpaper"),
                "subreddit": img.get("label", f"Worker: {data.get('source', '')}"),
                "source": img.get("source", data.get("source", "")),
                "width": img.get("width", 0),
                "height": img.get("height", 0),
                "page_url": img.get("page_url", ""),
                "download_location": img.get("download_location", ""),
                "via": self.name,
            })
        logger.info(f"Worker returned {len(images)} images from {data.get('source', '?')}")
        return images

    def mark_used(self, image_info):
        loc = image_info.get("download_location")
        if not loc:
            return
        try:
            requests.post(f"{self.url}/used", json={"download_location": loc},
                          headers={**self._headers(), "User-Agent": USER_AGENT}, timeout=10)
        except requests.RequestException as e:
            logger.debug(f"Worker download ping failed: {redact(e)}")

    def download_headers(self, image_info):
        # upload.wikimedia.org throttles anonymous clients - identify ourselves
        if image_info.get("source") == "wikimedia":
            return {"User-Agent": WikimediaSource.UA}
        return {}


class FallbackSource(ImageSource):
    """Use the primary source (the Worker); if it fails or returns nothing,
    fall back to the sources built into the app so rotation never stops."""

    def __init__(self, primary: ImageSource, fallback: ImageSource):
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name} (fallback: {fallback.name})"

    def fetch_candidates(self, query, min_width, min_height, filter_nsfw=True):
        try:
            images = self.primary.fetch_candidates(query, min_width, min_height, filter_nsfw)
            if images:
                return images
            logger.warning(f"{self.primary.name} returned no images - using built-in sources")
        except Exception as e:  # Worker down, bad token, network - never stop rotation
            logger.warning(f"{self.primary.name} failed ({redact(e)}) - using built-in sources")
        return self.fallback.fetch_candidates(query, min_width, min_height, filter_nsfw)

    def _owner(self, image_info):
        return self.primary if image_info.get("via") == self.primary.name else self.fallback

    def mark_used(self, image_info):
        self._owner(image_info).mark_used(image_info)

    def download_headers(self, image_info):
        return self._owner(image_info).download_headers(image_info)


def build_source(config) -> ImageSource:
    """Create the configured source from a ConfigManager. When a Worker URL is
    set, the Worker is tried first and the built-in sources are the fallback."""
    local = _build_local_source(config)
    worker_url = (config.get("source.worker.url", "") or "").strip()
    if not worker_url:
        return local
    worker = WorkerSource(
        url=worker_url,
        token=config.get("source.worker.token", ""),
        provider=(config.get("source.provider", "mix") or "mix").lower(),
        photos_only=config.get("source.wallhaven.photos_only", True),
    )
    return FallbackSource(worker, local)


def _build_local_source(config) -> ImageSource:
    """The sources built into the app (used directly, or as the Worker's fallback)."""
    provider = (config.get("source.provider", "wallhaven") or "wallhaven").lower()

    def wallhaven():
        return WallhavenSource(
            api_key=config.get("source.wallhaven.api_key", ""),
            categories=config.get("source.wallhaven.categories", "100"),
            sorting=config.get("source.wallhaven.sorting", "toplist"),
            top_range=config.get("source.wallhaven.top_range", "1y"),
            photos_only=config.get("source.wallhaven.photos_only", True),
        )

    def unsplash():
        return UnsplashSource(config.get("source.unsplash.access_key", ""))

    def wikimedia():
        return WikimediaSource(config.get("source.wikimedia.categories", None))

    if provider == "unsplash":
        return unsplash()
    if provider == "wikimedia":
        return wikimedia()
    if provider == "mix":
        sources = [wikimedia(), wallhaven()]
        if config.get("source.unsplash.access_key", "").strip():
            sources.append(unsplash())      # only when a key is set
        return MixedSource(sources)
    return wallhaven()


def download_image(url: str, save_path: str, timeout: int = 30,
                   headers: Optional[dict] = None) -> bool:
    """Download an image to save_path. Errors are logged with secrets masked."""
    try:
        Path(save_path).parent.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8", **(headers or {})}
        with requests.get(url, timeout=timeout, headers=headers, stream=True) as resp:
            resp.raise_for_status()
            with open(save_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        logger.info(f"Downloaded image to {save_path}")
        return True
    except requests.RequestException as e:
        logger.error(f"Failed to download {redact(url.split('?')[0])}: {redact(e).split(' for url:')[0]}")
    except OSError as e:
        logger.error(f"Error saving image: {e}")
    return False
