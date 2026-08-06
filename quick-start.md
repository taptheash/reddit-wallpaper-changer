# Quick Start Guide

Get your Reddit wallpaper changer running in 5 minutes!

## Step 1: Clone the Repo

```bash
git clone https://github.com/yourusername/reddit-wallpaper-changer.git
cd reddit-wallpaper-changer
```

## Step 2: Install Dependencies

```bash
pip install -r requirements.txt
```

**That's it!** No API keys, no credentials, no waiting for approval. The app uses public Reddit RSS feeds.

## Step 3: Test It

Run the test script to verify everything works:

```bash
python test_wallpaper.py
```

You should see output like:

```
============================================================
Reddit Wallpaper Changer - RSS Fetch Test
============================================================

1. Loading config...
   ✓ Config loaded from: C:\Users\...\config.json

2. Initializing Reddit RSS handler...
   ✓ Handler initialized (no authentication needed!)

3. Fetching images from: ['EarthPorn', 'SpacePorn']
   ✓ Found 87 images

4. Sample images:
   [1] Stunning mountain landscape at sunset...
   ...

5. Testing image download...
   ✓ Downloaded: 1,234,567 bytes
   ✓ Resolution: 2560x1440
   ✓ Meets minimum requirement (1920x1080)

✓ All tests passed! The wallpaper changer should work.
```

## Step 4: Run It

```bash
python src/main.py
```

The app will appear in your system tray (bottom right). Right-click it to:
- **Change Wallpaper Now** - Get a new wallpaper instantly
- **Save Current Wallpaper** - Save to a folder
- **Open Settings Folder** - Edit configuration
- **Quit** - Exit the app

## Step 5: Configure (Optional)

Edit the config file to customize:

**Location:** `C:\Users\YourUsername\AppData\Roaming\RedditWallpaperChanger\config.json`

**Example customizations:**

```json
{
  "reddit": {
    "subreddits": [
      "EarthPorn",
      "SpacePorn",
      "astrophotography",
      "MacroPorn"
    ]
  },
  "wallpaper": {
    "rotation_interval_hours": 3,
    "min_resolution": [2560, 1440]
  },
  "app": {
    "check_on_startup": true
  }
}
```

Save and the app will reload automatically.

## Good Subreddit Sources

**Landscapes & Nature:**
- `EarthPorn` - Beautiful landscapes
- `MacroPorn` - Detailed close-ups
- `CityPorn` - Urban photography
- `WaterPorn` - Water and ocean
- `DesertPorn` - Desert landscapes

**Space & Science:**
- `SpacePorn` - Astronomy and space
- `astrophotography` - Night sky photography
- `Astronomy` - Astronomical images

**Abstract & Art:**
- `ImaginaryLandscapes` - Fantasy art
- `Art` - Digital art
- `LandscapePhotography` - Professional landscapes

**Animals:**
- `Catsstandingup` - Standing cats (yes, really)
- `AnimalsBeingBros` - Cute animals
- `IllegallySmolCats` - Tiny cats

## Troubleshooting

### "No images found"
- Check subreddit names are spelled correctly
- Some subreddits may not have recent image posts
- Try different subreddits from the list above
- Check the log file: `%APPDATA%\RedditWallpaperChanger\logs\`

### "Image resolution too small"
- Reduce `min_resolution` in config (or remove it)
- Add higher-quality subreddits
- Wait for better posts (subreddits update regularly)

### "Wallpaper not changing"
- Right-click tray icon → "Change Wallpaper Now"
- Check logs for errors
- Ensure Windows can write to AppData folder

### Need Help?
1. Check the logs: `%APPDATA%\RedditWallpaperChanger\logs\wallpaper_changer.log`
2. Run `python test_wallpaper.py` to diagnose
3. Open an issue on GitHub

## Next: Run on Startup

To auto-start when Windows boots:

### Option A: Task Scheduler (Recommended)
1. Press `Win + R`, type `taskschd.msc`
2. Right-click "Task Scheduler" → "Create Basic Task"
3. Name: "Reddit Wallpaper Changer"
4. Trigger: "At log on"
5. Action: Start program
6. Program: `python.exe`
7. Arguments: `C:\path\to\src\main.py`
8. Check "Run with highest privileges"

### Option B: Startup Folder (Simple)
1. Press `Win + R`, type `shell:startup`
2. Create a shortcut to `python src/main.py`
3. Double-click to test, then place shortcut in startup folder

## That's It!

You now have a fully functional Reddit wallpaper changer. Enjoy your rotating desktop!

For more info, see README.md
