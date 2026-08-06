#!/usr/bin/env python3
"""
Quick test script to verify Reddit Wallpaper Changer works.
Run this to test fetching images without starting the full app.
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from reddit_handler import RedditHandler
from config_manager import ConfigManager
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def test_rss_fetching():
    """Test fetching images from Reddit RSS."""
    print("=" * 60)
    print("Reddit Wallpaper Changer - RSS Fetch Test")
    print("=" * 60)
    
    # Load config
    print("\n1. Loading config...")
    config = ConfigManager()
    print(f"   ✓ Config loaded from: {config.config_path}")
    
    # Initialize handler
    print("\n2. Initializing Reddit RSS handler...")
    reddit = RedditHandler()
    print("   ✓ Handler initialized (no authentication needed!)")
    
    # Fetch images
    subreddits = config.get('reddit.subreddits', ['EarthPorn', 'SpacePorn'])
    print(f"\n3. Fetching images from: {subreddits}")
    
    images = reddit.get_images_from_subreddits(
        subreddit_list=subreddits,
        limit=config.get('reddit.limit', 50),
        filter_nsfw=config.get('reddit.filter_nsfw', True)
    )
    
    if not images:
        print("   ✗ No images found!")
        return False
    
    print(f"   ✓ Found {len(images)} images")
    
    # Show results
    print("\n4. Sample images:")
    for i, img in enumerate(images[:5], 1):
        print(f"\n   [{i}] {img['title'][:50]}...")
        print(f"       Subreddit: r/{img['subreddit']}")
        print(f"       URL: {img['url'][:60]}...")
    
    # Try to download one
    print("\n5. Testing image download...")
    if images:
        test_img = images[0]
        temp_path = "test_download.jpg"
        
        if RedditHandler.download_image(test_img['url'], temp_path, timeout=15):
            size = os.path.getsize(temp_path)
            print(f"   ✓ Downloaded: {size:,} bytes")
            
            # Check resolution
            try:
                from PIL import Image
                with Image.open(temp_path) as img:
                    print(f"   ✓ Resolution: {img.width}x{img.height}")
                    min_w, min_h = config.get('wallpaper.min_resolution', [1920, 1080])
                    if img.width >= min_w and img.height >= min_h:
                        print(f"   ✓ Meets minimum requirement ({min_w}x{min_h})")
                    else:
                        print(f"   ✗ Below minimum ({min_w}x{min_h})")
            except Exception as e:
                print(f"   ✗ Could not check resolution: {e}")
            
            # Cleanup
            try:
                os.remove(temp_path)
            except:
                pass
        else:
            print(f"   ✗ Failed to download")
            return False
    
    print("\n" + "=" * 60)
    print("✓ All tests passed! The wallpaper changer should work.")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Customize subreddits in config if desired")
    print("2. Run: python src/main.py")
    print("3. Right-click the tray icon to change wallpaper")
    
    return True


if __name__ == "__main__":
    try:
        success = test_rss_fetching()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
