"""One full rotation end to end (source -> download -> set -> history),
plus the failure/backoff path. Nothing touches the real desktop."""

from datetime import datetime, timedelta

import pytest
from PIL import Image

import wallpaper_manager as wm_module
from wallpaper_manager import WallpaperManager
from wallpaper_setter import WallpaperSetter


class FakeSource:
    name = "fake"

    def __init__(self, images):
        self.images = images
        self.used = []

    def fetch_candidates(self, query, min_w, min_h, filter_nsfw=True):
        return list(self.images)

    def download_headers(self, info):
        return {}

    def mark_used(self, info):
        self.used.append(info["url"])


IMAGE = {"url": "https://example/img1.jpg", "title": "Lake", "subreddit": "Fake: lake",
         "source": "fake", "width": 3840, "height": 2160}


@pytest.fixture
def manager(config, monkeypatch):
    m = WallpaperManager(config)
    set_calls = []

    def fake_download(url, save_path, headers=None, timeout=30):
        Image.new("RGB", (1920, 1080), "steelblue").save(save_path, "JPEG")
        return True

    monkeypatch.setattr(wm_module, "download_image", fake_download)
    monkeypatch.setattr(WallpaperSetter, "set_wallpaper",
                        staticmethod(lambda path: set_calls.append(path) or True))
    monkeypatch.setattr(wm_module.time, "sleep", lambda s: None)
    m.set_calls = set_calls
    return m


def use_source(manager, source):
    manager._get_source = lambda: source
    return source


def test_successful_rotation_updates_state(manager):
    src = use_source(manager, FakeSource([IMAGE]))
    assert manager.set_random_wallpaper() is True
    assert len(manager.set_calls) == 1
    assert manager.state["history"][0]["url"] == IMAGE["url"]
    assert manager.state["consecutive_failures"] == 0
    assert manager.state["last_image_info"]["title"] == "Lake"
    assert src.used == [IMAGE["url"]]           # Unsplash-style download ping happens
    assert manager.should_rotate() is False      # next one not due for hours


def test_unseen_images_are_preferred(manager):
    seen = dict(IMAGE, url="https://example/seen.jpg")
    fresh = dict(IMAGE, url="https://example/fresh.jpg")
    manager.state["history"] = [{"url": seen["url"]}]
    use_source(manager, FakeSource([seen, fresh]))
    assert manager.get_candidates()[0]["url"] == fresh["url"]


def test_no_images_records_failure_and_backs_off(manager):
    use_source(manager, FakeSource([]))
    assert manager.set_random_wallpaper() is False
    assert manager.state["consecutive_failures"] == 1
    assert manager.last_error
    assert manager.should_rotate() is False      # inside the 10-minute backoff


def test_backoff_doubles_and_caps(manager):
    delays = []
    for n in (1, 2, 3, 10):
        manager.state["consecutive_failures"] = n
        delays.append(manager.retry_delay_minutes())
    assert delays == [10, 20, 40, 360]


def test_backoff_expires(manager):
    manager.state["consecutive_failures"] = 1
    manager.state["last_failed_attempt"] = (datetime.now() - timedelta(minutes=11)).isoformat()
    manager.state["last_wallpaper_set"] = None
    assert manager.should_rotate() is True


def test_source_exception_never_escapes(manager):
    class Exploding(FakeSource):
        def fetch_candidates(self, *a, **k):
            raise KeyError("surprise")
    use_source(manager, Exploding([]))
    assert manager.set_random_wallpaper() is False   # logged, not raised
