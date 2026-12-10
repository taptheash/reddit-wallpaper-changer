# Wallpaper Changer (Windows)

Windows 11 system tray app that rotates the desktop wallpaper with landscape
photos on a schedule and can save the current one. Owner: Doug (taptheash).
Companion Android app lives in a separate repo (`reddit-wallpaper-changer-android`).

**Goal for images:** natural, EarthPorn-style landscape *photography*, not digital art.

## Status (Dec 2026)
- Reddit is gone as a source: RSS retired Nov 2026 (404s), `.json` returns 403. Don't try to bring it back.
- Sources now: Wikimedia Commons featured pictures, Wallhaven, Unsplash, plus `mix` (the default), which tries them in random order and falls through on failure.
- **Wallpaper Worker** (`worker/`, Cloudflare, https://wallpaper.taptheash.us) runs those sources server-side,
  holds the API keys and caches lookups. With a Worker URL in Settings the app asks the Worker first and
  falls back to its built-in sources if the Worker fails. Fix or add sources in the Worker first.
- Android port: **still to do**. It only needs to call the Worker's `/images` (no per-source code).
- Details and the source comparison: the Claude project doc `claude/source-migration.md`.

## Layout
```
src/main.py               entry point; --settings opens the Settings window instead of the tray
src/system_tray.py        pystray icon, menu, rotation loop thread, toasts
src/wallpaper_manager.py  pick candidate -> download -> set -> history/state, backoff
src/image_sources.py      Wallhaven / Unsplash / Wikimedia / Mixed sources, download_image, redact
src/wallpaper_setter.py   downscale to screen size, set on all virtual desktops (PSVirtualDesktop) or fallback API
src/settings_gui.py       tkinter Settings (Source, Rotation, History tabs)
src/config_manager.py     config.json load/save, dot-notation get/set, Reddit-era migration
tests/                    offline pytest suite (network blocked, temp config)
worker/                   Cloudflare Worker: src/index.js, test/ (node:test), wrangler.toml
test_wallpaper.py         LIVE check of the configured source (hits the real API, doesn't change wallpaper)
build.bat                 lint + tests -> stop app -> PyInstaller -> relaunch
```

## Commands (run from the project root)
| Task | Command |
|---|---|
| Run from source | `cd src` then `python main.py` (`pythonw main.py` for no console) |
| Settings window only | `python src/main.py --settings` |
| Lint | `python -m ruff check .` |
| Tests (offline) | `python -m pytest` |
| Live source check | `python test_wallpaper.py` or `python test_wallpaper.py wikimedia` |
| Build and relaunch | `build.bat` (`build.bat nolaunch`, `build.bat skipchecks`) |
| Dev tools | `python -m pip install -r requirements-dev.txt` |
| Worker tests | `cd worker` then `npm install` (once) and `npm test` |
| Worker deploy | `git push` to master (Workers Builds, root directory `/worker`) |

Always use `python -m <tool>`: the Python Scripts folder is not on PATH on this machine.

## Before handing off any change
1. `python -m ruff check .` is clean. Rule F811 catches duplicate method definitions,
   which have corrupted this project before. `py_compile` does **not** catch them.
2. `python -m pytest` passes. Add a test when adding a source or config option.
3. When an API's behaviour is in question, run `python test_wallpaper.py` on Doug's PC.
   A cloud sandbox can't reach some of these hosts, so don't diagnose from there.
4. Commit and push after every change that works. Local files have been lost twice.

## Wallpaper Worker
- Endpoints: `GET /health`; `GET /images?provider=&q=&min_w=&min_h=&nsfw=&photos_only=`
  returns `{source, images:[{url,title,label,source,width,height,page_url,download_location?}]}`;
  `POST /used {download_location}` (the Unsplash ping, sent by the Worker with its key; only api.unsplash.com URLs are accepted).
- Everything except `/health` needs header `X-App-Token` matching the `APP_TOKEN` secret. If that secret is missing, the Worker refuses every request.
- Secrets live in the Cloudflare dashboard (Settings > Variables and Secrets), never in this public repo:
  `APP_TOKEN` (required), `UNSPLASH_ACCESS_KEY`, `WALLHAVEN_API_KEY` (optional). Optional var `WIKIMEDIA_CATEGORIES` (`|`-separated).
- KV namespace `wallpaper-cache` (binding `CACHE`): Wikimedia category lists 24h, Wallhaven pages 1h.
- App side: `WorkerSource` + `FallbackSource` in `src/image_sources.py`; config `source.worker.url` / `source.worker.token`.

## Runtime facts
- Python 3.14. Dependencies: requests, pystray, Pillow (feedparser and bs4 were removed).
- Config: `%APPDATA%\RedditWallpaperChanger\config.json`, never bundled into the .exe.
  Missing keys fall back to code defaults. Logs, cache and saved images live beside it.
  Log: `logs\wallpaper_changer.log` (rotating, 2 MB x 3).
- Keys (Wallhaven optional, Unsplash required for Unsplash) go in request headers, never URLs.
  `redact()` masks secrets before logging.
- Unsplash API rules: ping `download_location` when a photo is actually used (`mark_used`).
- Pexels is ruled out: its API terms exclude wallpaper apps.
- Virtual desktops: needs `Install-Module -Name VirtualDesktop -Force -Scope CurrentUser`;
  without it only the active desktop changes.
- Failed rotations back off 10, 20, 40 minutes up to 6h. A tray toast shows after 3 failures in a row.

## Deliberately not changing
The repo name, the `RedditWallpaperChanger` AppData folder and the Android package still say
"reddit". Renaming them would mean migrating everyone's config for no user benefit. Leave them.
