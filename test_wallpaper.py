#!/usr/bin/env python3
"""
Quick check that the configured image source works - fetches one batch of
candidates, downloads one image to a temp file, and reports its size.
Does NOT change your wallpaper.

Run from the project root:  python test_wallpaper.py
Optional: python test_wallpaper.py unsplash   (test a provider other than the configured one)
"""

import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))

from config_manager import ConfigManager
from image_sources import build_source, download_image, SourceError

logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')


def main():
    config = ConfigManager()
    if len(sys.argv) > 1:
        config.config.setdefault('source', {})['provider'] = sys.argv[1]  # in-memory only

    source = build_source(config)
    queries = config.get('source.queries', ['landscape'])
    min_w, min_h = config.get('wallpaper.min_resolution', [1920, 1080])

    print(f"Provider:   {source.name}")
    print(f"Search:     '{queries[0]}' (min {min_w}x{min_h})")

    try:
        images = source.fetch_candidates(queries[0], min_w, min_h,
                                         config.get('source.filter_nsfw', True))
    except SourceError as e:
        print(f"FAILED: {e}")
        return 1

    print(f"Candidates: {len(images)}")
    if not images:
        print("No images returned - try a broader search term.")
        return 1

    for img in images[:3]:
        print(f"  - {img['title']}  [{img['width']}x{img['height']}]  {img['subreddit']}")

    tmp = Path(tempfile.gettempdir()) / 'wallpaper_source_test.jpg'
    for img in images[:3]:   # same retry rule as the app
        if download_image(img['url'], str(tmp), headers=source.download_headers(img)):
            break
    else:
        print("FAILED: could not download any of the first 3 images")
        return 1

    from PIL import Image
    with Image.open(tmp) as im:
        print(f"Downloaded: {im.size[0]}x{im.size[1]}, {tmp.stat().st_size / 1e6:.1f} MB -> {tmp}")
    print("OK - source is working.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
