"""Each source parses its API's response correctly, using canned responses."""

import pytest

from conftest import FakeResponse
from image_sources import (MixedSource, SourceError, UnsplashSource, WallhavenSource,
                           WikimediaSource, build_source, redact)


# ---------- build_source ----------

def test_mix_without_unsplash_key_uses_two_sources(config):
    src = build_source(config)
    assert isinstance(src, MixedSource)
    assert sorted(s.name for s in src.sources) == ["wallhaven", "wikimedia"]


def test_mix_with_unsplash_key_adds_unsplash(config):
    config.set("source.unsplash.access_key", "key123")
    assert sorted(s.name for s in build_source(config).sources) == ["unsplash", "wallhaven", "wikimedia"]


@pytest.mark.parametrize("provider,cls", [
    ("wallhaven", WallhavenSource), ("unsplash", UnsplashSource), ("wikimedia", WikimediaSource),
])
def test_single_providers(config, provider, cls):
    config.set("source.provider", provider)
    assert isinstance(build_source(config), cls)


# ---------- Wallhaven ----------

WALLHAVEN_PAYLOAD = {
    "data": [
        {"path": "https://w.wallhaven.cc/full/aa/1.jpg", "dimension_x": 3840, "dimension_y": 2160,
         "resolution": "3840x2160", "url": "https://wallhaven.cc/w/1"},
        {"path": "https://w.wallhaven.cc/full/bb/2.jpg", "dimension_x": 1080, "dimension_y": 1920},  # portrait
        {"path": "https://w.wallhaven.cc/full/cc/3.jpg", "dimension_x": 1280, "dimension_y": 720},   # too small
    ],
    "meta": {"last_page": 7},
}


def test_wallhaven_filters_and_excludes_art(fake_get):
    calls = fake_get(lambda url, params: FakeResponse(WALLHAVEN_PAYLOAD))
    images = WallhavenSource(photos_only=True).fetch_candidates("lake", 1920, 1080)
    assert [i["url"] for i in images] == ["https://w.wallhaven.cc/full/aa/1.jpg"]
    assert images[0]["source"] == "wallhaven"
    q = calls[0]["params"]["q"]
    assert q.startswith("lake ") and "-digital" in q and "-anime" in q
    assert calls[0]["params"]["purity"] == "100"


def test_wallhaven_key_goes_in_header_not_url(fake_get):
    calls = fake_get(lambda url, params: FakeResponse(WALLHAVEN_PAYLOAD))
    WallhavenSource(api_key="secret").fetch_candidates("lake", 1920, 1080)
    assert calls[0]["headers"].get("X-API-Key") == "secret"
    assert "secret" not in str(calls[0]["params"])


def test_wallhaven_bad_key_is_a_clear_error(fake_get):
    fake_get(lambda url, params: FakeResponse({}, status_code=401))
    with pytest.raises(SourceError, match="API key"):
        WallhavenSource(api_key="bad").fetch_candidates("lake", 1920, 1080)


# ---------- Unsplash ----------

def test_unsplash_requires_key():
    with pytest.raises(SourceError, match="access key"):
        UnsplashSource("").fetch_candidates("lake", 1920, 1080)


def test_unsplash_parses_photos(fake_get):
    photos = [
        {"width": 6000, "height": 4000, "urls": {"raw": "https://images.unsplash.com/p1?ixid=x"},
         "user": {"name": "Ann"}, "description": "misty lake", "location": {"name": "Maine"},
         "links": {"html": "https://unsplash.com/p1", "download_location": "https://api.unsplash.com/dl/p1"}},
        {"width": 800, "height": 600, "urls": {"raw": "https://images.unsplash.com/p2?x=1"}},
    ]
    calls = fake_get(lambda url, params: FakeResponse(photos))
    images = UnsplashSource("key").fetch_candidates("lake", 1920, 1080)
    assert len(images) == 1
    img = images[0]
    assert "w=3840" in img["url"] and img["title"] == "Misty lake - Maine"
    assert img["download_location"].endswith("/dl/p1")
    assert calls[0]["headers"]["Authorization"] == "Client-ID key"


# ---------- Wikimedia ----------

def test_wikimedia_two_step_lookup(fake_get):
    def handler(url, params):
        if params.get("list") == "categorymembers":
            return FakeResponse({"query": {"categorymembers": [
                {"title": "File:Lake.jpg"}, {"title": "File:Tall.jpg"}, {"title": "File:Map.svg"}]}})
        return FakeResponse({"query": {"pages": [
            {"title": "File:Lake.jpg", "imageinfo": [{
                "width": 6000, "height": 4000, "thumburl": "https://upload.wikimedia.org/lake_3840.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Lake.jpg",
                "extmetadata": {"ObjectName": {"value": "Mountain <b>lake</b>"},
                                "Artist": {"value": "<a href='x'>Jo</a>"}}}]},
            {"title": "File:Tall.jpg", "imageinfo": [{"width": 2000, "height": 5000,
                                                      "thumburl": "https://upload.wikimedia.org/tall.jpg"}]},
        ]}})

    calls = fake_get(handler)
    images = WikimediaSource(["Featured pictures of landscapes"]).fetch_candidates("", 1920, 1080)
    assert [i["title"] for i in images] == ["Mountain lake"]
    assert images[0]["subreddit"] == "Wikimedia: Jo"
    # .svg files are never requested
    assert "Map.svg" not in calls[1]["params"]["titles"]


def test_wikimedia_caches_category_list(fake_get):
    def handler(url, params):
        if params.get("list") == "categorymembers":
            return FakeResponse({"query": {"categorymembers": [{"title": "File:A.jpg"}]}})
        return FakeResponse({"query": {"pages": []}})
    calls = fake_get(handler)
    src = WikimediaSource(["Featured pictures of coasts"])
    src.fetch_candidates("", 1920, 1080)
    src.fetch_candidates("", 1920, 1080)
    assert sum(1 for c in calls if c["params"].get("list") == "categorymembers") == 1


# ---------- Mix ----------

class _Broken:
    name = "broken"
    def fetch_candidates(self, *a, **k):
        raise RuntimeError("boom")


class _Empty:
    name = "empty"
    def fetch_candidates(self, *a, **k):
        return []


class _Good:
    name = "good"
    def fetch_candidates(self, *a, **k):
        return [{"url": "u", "source": "good"}]


def test_mix_falls_through_failing_sources():
    assert MixedSource([_Broken(), _Empty(), _Good()]).fetch_candidates("q", 1, 1) == [
        {"url": "u", "source": "good"}]


def test_mix_reports_when_everything_fails():
    with pytest.raises(SourceError, match="All sources failed"):
        MixedSource([_Broken(), _Empty()]).fetch_candidates("q", 1, 1)


# ---------- redaction ----------

def test_redact_masks_credentials():
    text = "GET https://x/api?apikey=SECRET1&q=lake&client_id=SECRET2&feed=SECRET3"
    out = redact(text)
    assert "SECRET" not in out and "q=lake" in out
