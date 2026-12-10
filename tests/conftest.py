"""Shared fixtures. Every test runs offline: real HTTP is blocked, and the
config lives in a temp folder so your real %APPDATA% config is never touched."""

import json

import pytest
import requests

from config_manager import ConfigManager


class FakeResponse:
    def __init__(self, payload=None, status_code=200, headers=None, content=b""):
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}
        self._content = content

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def iter_content(self, chunk_size=65536):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Fail loudly if any test tries to reach the internet."""
    def refuse(*args, **kwargs):
        raise RuntimeError("Network access is blocked in tests - mock requests.get")
    monkeypatch.setattr(requests.sessions.Session, "request", refuse)


@pytest.fixture
def config(tmp_path):
    return ConfigManager(config_path=str(tmp_path / "config.json"))


@pytest.fixture
def write_config(tmp_path):
    """Write a raw config.json (e.g. a Reddit-era one) and load it."""
    def _write(data):
        path = tmp_path / "config.json"
        path.write_text(json.dumps(data))
        return ConfigManager(config_path=str(path))
    return _write


@pytest.fixture
def fake_get(monkeypatch):
    """Route requests.get to a function you supply: handler(url, params) -> FakeResponse."""
    def _install(handler):
        calls = []

        def get(url, headers=None, params=None, timeout=None, stream=False):
            calls.append({"url": url, "headers": headers or {}, "params": params or {}})
            return handler(url, params or {})
        monkeypatch.setattr(requests, "get", get)
        return calls
    return _install
