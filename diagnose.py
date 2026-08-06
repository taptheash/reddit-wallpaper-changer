#!/usr/bin/env python3
"""
Diagnostic script - single RSS fetch to inspect entry structure.
Designed to minimize Reddit requests to avoid rate limiting/bans.
"""

import sys
import requests
import feedparser
from pathlib import Path
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent / 'src'))

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
}

def diagnose():
    """Single RSS fetch - inspect first entry fully."""
    print("Reddit Wallpaper Changer - Diagnostic Script")
    print("(Single request only - Reddit-friendly)")
    print("=" * 60)
    
    # ONE fetch only
    print("\nFetching r/EarthPorn RSS (single request)...")
    response = requests.get(
        'https://www.reddit.com/r/EarthPorn/.rss',
        headers=HEADERS,
        timeout=10
    )
    print(f"Status: {response.status_code}")
    
    if response.status_code != 200:
        print(f"ERROR: {response.text[:200]}")
        return
    
    feed = feedparser.parse(response.content)
    print(f"Entries: {len(feed.entries)}")
    
    if not feed.entries:
        print("No entries found!")
        return
    
    entry = feed.entries[0]
    print(f"\nFirst entry title: {entry.get('title', 'N/A')}")
    print(f"Link: {entry.get('link', 'N/A')}")
    print(f"\nAll entry keys: {list(entry.keys())}")
    
    print(f"\n--- media_thumbnail ---")
    print(entry.get('media_thumbnail', 'NOT FOUND'))
    
    print(f"\n--- media_content ---")
    print(entry.get('media_content', 'NOT FOUND'))
    
    print(f"\n--- content field (full HTML) ---")
    if entry.get('content'):
        content = entry.content[0].get('value', '')
        print(content[:1000])
        
        # Parse for i.redd.it URLs
        soup = BeautifulSoup(content, 'html.parser')
        links = soup.find_all('a', href=True)
        imgs = soup.find_all('img', src=True)
        print(f"\nLinks found in content: {[a['href'] for a in links]}")
        print(f"Images found in content: {[i['src'] for i in imgs]}")
    else:
        print("NOT FOUND")
    
    print(f"\n--- summary field ---")
    if entry.get('summary'):
        print(entry.summary[:500])
    else:
        print("NOT FOUND")

if __name__ == "__main__":
    diagnose()

