"""The app's Worker client and its fallback to the built-in sources."""

import pytest
import requests

from conftest import FakeResponse
from image_sources import (FallbackSource, MixedSource, SourceError, WorkerSource,
                           build_source)

WORKER_REPLY = {
    "source": "wikimedia",
    "images": [{
        "url": "https://upload.wikimedia.org/lake.jpg", "title": "Mountain lake",
        "label": "Wikimedia: Jo", "source": "wikimedia", "width": 6000, "height": 4000,
        "page_url": "https://commons.wikimedia.org/wiki/File:Lake.jpg",
    }],
}


def test_no_worker_url_means_built_in_sources(config):
    assert isinstance(build_source(config), MixedSource)


def test_worker_url_wraps_built_in_sources_as_fallback(config):
    config.set("source.worker.url", "https://wallpaper.example/")
    config.set("source.worker.token", "t")
    src = build_source(config)
    assert isinstance(src, FallbackSource)
    assert isinstance(src.primary, WorkerSource) and src.primary.url == "https://wallpaper.example"
    assert isinstance(src.fallback, MixedSource)


def test_worker_request_and_mapping(fake_get):
    calls = fake_get(lambda url, params: FakeResponse(WORKER_REPLY))
    images = WorkerSource("https://w.example", "tok", "mix").fetch_candidates("lake", 2560, 1440, True)
    assert calls[0]["url"] == "https://w.example/images"
    assert calls[0]["headers"]["X-App-Token"] == "tok"
    assert calls[0]["params"]["min_w"] == 2560 and calls[0]["params"]["nsfw"] == "0"
    img = images[0]
    assert img["subreddit"] == "Wikimedia: Jo"       # label -> the app's display field
    assert img["via"] == "worker" and img["source"] == "wikimedia"


def test_worker_wikimedia_downloads_identify_themselves():
    headers = WorkerSource("https://w", "t").download_headers({"source": "wikimedia"})
    assert "WallpaperChanger" in headers["User-Agent"]


@pytest.mark.parametrize("status,match", [(401, "token"), (503, "APP_TOKEN"), (502, "All sources failed")])
def test_worker_errors_are_readable(fake_get, status, match):
    fake_get(lambda url, params: FakeResponse({"error": "All sources failed - x"}, status_code=status))
    with pytest.raises(SourceError, match=match):
        WorkerSource("https://w", "t").fetch_candidates("lake", 1920, 1080)


def test_worker_needs_url_and_token():
    with pytest.raises(SourceError):
        WorkerSource("", "").fetch_candidates("lake", 1920, 1080)


class _Local:
    name = "local"

    def __init__(self):
        self.used = []

    def fetch_candidates(self, *a, **k):
        return [{"url": "https://local/1.jpg", "source": "wallhaven"}]

    def mark_used(self, info):
        self.used.append(info["url"])

    def download_headers(self, info):
        return {"X-Local": "1"}


def test_fallback_when_worker_is_down(fake_get):
    def down(url, params):
        raise requests.ConnectionError("unreachable")
    fake_get(down)
    local = _Local()
    src = FallbackSource(WorkerSource("https://w", "t"), local)
    images = src.fetch_candidates("lake", 1920, 1080)
    assert images[0]["url"] == "https://local/1.jpg"
    src.mark_used(images[0])
    assert local.used == ["https://local/1.jpg"]   # bookkeeping goes to the source that supplied it
    assert src.download_headers(images[0]) == {"X-Local": "1"}


def test_worker_images_are_marked_by_the_worker(fake_get, monkeypatch):
    reply = {"source": "unsplash", "images": [dict(WORKER_REPLY["images"][0], source="unsplash",
             download_location="https://api.unsplash.com/photos/p1/download")]}
    fake_get(lambda url, params: FakeResponse(reply))
    posts = []
    monkeypatch.setattr(requests, "post", lambda url, **kw: posts.append((url, kw["json"])))
    local = _Local()
    src = FallbackSource(WorkerSource("https://w", "t"), local)
    img = src.fetch_candidates("lake", 1920, 1080)[0]
    src.mark_used(img)
    assert posts == [("https://w/used", {"download_location": "https://api.unsplash.com/photos/p1/download"})]
    assert local.used == []
