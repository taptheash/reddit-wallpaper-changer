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

Every source returns a list of dicts with the keys the rest of the app
already uses:
    url, title, subreddit (display label - kept for history/tray compat),
    source, width, height, page_url, and optionally download_location.
"""

import logging
import random
import re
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

    @staticmethod
    def _get(url: str, *, headers: dict = None, params: dict = None, timeout: int = 15):
        h = {"User-Agent": USER_AGENT}
        if headers:
            h.update(headers)
        return requests.get(url, headers=h, params=params, timeout=timeout)


class WallhavenSource(ImageSource):
    name = "wallhaven"
    API = "https://wallhaven.cc/api/v1/search"

    def __init__(self, api_key: str = "", categories: str = "100",
                 sorting: str = "toplist", top_range: str = "1y"):
        self.api_key = (api_key or "").strip()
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

        params = {
            "q": query,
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


def build_source(config) -> ImageSource:
    """Create the configured source from a ConfigManager."""
    provider = (config.get("source.provider", "wallhaven") or "wallhaven").lower()
    if provider == "unsplash":
        return UnsplashSource(config.get("source.unsplash.access_key", ""))
    return WallhavenSource(
        api_key=config.get("source.wallhaven.api_key", ""),
        categories=config.get("source.wallhaven.categories", "100"),
        sorting=config.get("source.wallhaven.sorting", "toplist"),
        top_range=config.get("source.wallhaven.top_range", "1y"),
    )


def download_image(url: str, save_path: str, timeout: int = 30) -> bool:
    """Download an image to save_path. Errors are logged with secrets masked."""
    try:
        Path(save_path).parent.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
        with requests.get(url, timeout=timeout, headers=headers, stream=True) as resp:
            resp.raise_for_status()
            with open(save_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        logger.info(f"Downloaded image to {save_path}")
        return True
    except requests.RequestException as e:
        logger.error(f"Failed to download {redact(url)}: {redact(e)}")
    except OSError as e:
        logger.error(f"Error saving image: {e}")
    return False
