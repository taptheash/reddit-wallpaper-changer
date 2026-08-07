# Reddit Wallpaper Changer

A configurable Windows 11 wallpaper changer that automatically downloads and displays images from user-defined subreddits. Runs in the system tray with minimal system overhead.

## Features

✨ **Phase 1 (MVP)**
- Download images from multiple subreddits
- Automatic wallpaper rotation on configurable intervals
- System tray integration
- Save current wallpaper locally
- Configurable subreddit list
- NSFW filtering
- Minimum resolution requirements

🔄 **Planned (Future Phases)**
- GUI settings panel
- Multiple monitor support
- Caching and offline mode
- Time-based schedule (different subreddits at different times)
- Windows installer (.msi)

## Prerequisites

- **Windows 11** (Windows 10 may work but untested)
- **Python 3.9+**
- **No Reddit account or API credentials needed!** (uses public RSS feeds)

## Installation

### 1. Clone or Download

```bash
git clone https://github.com/yourusername/reddit-wallpaper-changer.git
cd reddit-wallpaper-changer
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 3. (Optional) Customize Configuration

Run the app once to generate the default config:

```bash
python src/main.py
```

The config file will be created at:
```
C:\Users\YourUsername\AppData\Roaming\RedditWallpaperChanger\config.json
```

Edit this file to customize:
- Subreddit list
- Rotation interval (in hours)
- Minimum image resolution
- NSFW filtering

Example config:
```json
{
  "reddit": {
    "subreddits": [
      "EarthPorn",
      "SpacePorn",
      "ImaginaryLandscapes",
      "astrophotography"
    ],
    "sort_by": "hot",
    "limit": 50,
    "filter_nsfw": true
  },
  "wallpaper": {
    "rotation_interval_hours": 6,
    "min_resolution": [1920, 1080]
  },
  "app": {
    "run_on_startup": true,
    "check_on_startup": false
  }
}
```

## How It Works

This app fetches images from Reddit using **public RSS feeds** - no authentication required! 

Every subreddit on Reddit has an RSS feed at `https://www.reddit.com/r/{subreddit}/.rss`

The app:
1. Fetches recent posts from your configured subreddits
2. Extracts image URLs from the posts
3. Downloads each image and validates it meets your resolution requirements
4. Sets the first valid image as your wallpaper
5. Repeats on your configured schedule

No API keys, no credentials, no waiting for app approval. Just pure RSS simplicity!

## Usage

### Start the Application

```bash
python src/main.py
```

The app will minimize to the system tray. Right-click the tray icon for options:
- **Change Wallpaper Now** - Immediately fetch and set a new wallpaper
- **Save Current Wallpaper** - Save the current wallpaper to the saved images folder
- **Open Settings Folder** - Open the config directory
- **Open Saved Images** - Open the folder with saved wallpapers
- **Quit** - Exit the application

### Run on Startup

To run automatically when Windows starts:

**Option A: Task Scheduler (Recommended)**
1. Press `Win + R`, type `taskschd.msc`
2. Create Basic Task
3. Name: "Reddit Wallpaper Changer"
4. Trigger: "At log on"
5. Action: Start a program
6. Program: `python.exe`
7. Arguments: `C:\path\to\src\main.py`
8. Check "Run with highest privileges"

**Option B: Startup Folder**
1. Press `Win + R`, type `shell:startup`
2. Create a shortcut to `python src/main.py`

## File Locations

| Purpose | Location |
|---------|----------|
| Config file | `%APPDATA%\RedditWallpaperChanger\config.json` |
| Cached images | `%APPDATA%\RedditWallpaperChanger\cache\` |
| Saved images | `%APPDATA%\RedditWallpaperChanger\saved_images\` |
| Logs | `%APPDATA%\RedditWallpaperChanger\logs\` |

## Good Subreddits for Wallpapers

- `EarthPorn` - Landscapes and nature
- `SpacePorn` - Space and astronomy
- `ImaginaryLandscapes` - Fantasy and concept art
- `astrophotography` - Astronomy and night sky
- `MacroPorn` - Close-up photography
- `CityPorn` - Urban photography
- `AnimalsBeingBros` - Cute animals
- `Catsstandingup` - Cats
- `BotanicalIllustration` - Art and nature

## Troubleshooting

### 429 "Too Many Requests" errors in the log
Reddit tightened RSS rate limits in June 2026 to roughly 1 unauthenticated request per
minute. If you see 429 errors, get a personal RSS auth token:

1. Log into Reddit in your browser and visit https://www.reddit.com/prefs/feeds/
2. Copy the part of any feed URL after the `?` (looks like `user=xxxx&feed=yyyy`)
3. Right-click the tray icon → **Settings...** → **Subreddits** tab → paste it into
   **RSS auth token** → **Save**

This token is tied to your Reddit account - treat it like a password and don't share it.

### "No valid images found"
- Check that subreddit names are correct (without `r/`)
- The subreddit might be private or have strict posting requirements
- Try adding more subreddits to the list

### Wallpaper not changing
- Check the log file: `%APPDATA%\RedditWallpaperChanger\logs\wallpaper_changer.log`
- Make sure you have write permissions to the image directory
- Try "Change Wallpaper Now" from the tray menu

### Image resolution too small
- Adjust `min_resolution` in the config file
- Add higher-quality subreddits to your list

## Development

### Project Structure

```
reddit-wallpaper-changer/
├── src/
│   ├── main.py              # Entry point
│   ├── config_manager.py    # Configuration handling
│   ├── reddit_handler.py    # Reddit API interface
│   ├── wallpaper_setter.py  # Windows wallpaper API
│   ├── wallpaper_manager.py # Core logic
│   └── system_tray.py       # System tray UI
├── config/
│   └── default_config.json  # Default configuration
├── requirements.txt         # Python dependencies
├── README.md               # This file
└── LICENSE                 # MIT License
```

### Logging

The app logs to both console and file:
- Console: Shows info during development
- File: Persists at `%APPDATA%\RedditWallpaperChanger\logs\wallpaper_changer.log`

View logs for debugging:
```bash
type %APPDATA%\RedditWallpaperChanger\logs\wallpaper_changer.log
```

## Known Limitations

- Windows-only (Phase 2 may add cross-platform support)
- Requires Python installation
- PRAW has rate limits (not an issue for typical usage)
- Some subreddits may have gallery posts (only first image used)

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Add tests if possible
4. Submit a pull request

## Future Plans

- [ ] GUI settings panel (WPF/PyQt)
- [ ] Multiple monitor support
- [ ] Installer (.msi)
- [ ] Schedule different subreddits by time
- [ ] Image preview before setting
- [ ] Favorites/blacklist system
- [ ] Windows 10 support
- [ ] Mac/Linux support

## License

MIT License - See LICENSE file for details

## Support

Having issues? Check:
1. The log file for error messages
2. Reddit API credentials are correct
3. Subreddit names are correct
4. You have write permissions to AppData
5. Open an issue on GitHub

## Credits

Built with:
- [feedparser](https://feedparser.readthedocs.io/) - Reddit RSS parsing
- [pystray](https://github.com/moses-palmer/pystray) - System tray integration
- [Pillow](https://python-pillow.org/) - Image handling
- [requests](https://requests.readthedocs.io/) - HTTP library
- [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/) - HTML parsing
- [PSVirtualDesktop](https://github.com/mzomparelli/VirtualDesktop) (PowerShell) - Multi-desktop wallpaper support

## Building a Standalone .exe (Sharing With Others)

Want to share this with someone who doesn't have Python installed? You can package
it into a single `.exe` using PyInstaller.

### 1. Build it

From the project root, run:

```bash
build.bat
```

This installs PyInstaller if needed and produces:

```
dist\WallpaperChanger.exe
```

That single file is fully standalone - no Python required on the machine you share it with.

### 2. Share it

Just copy `WallpaperChanger.exe` to the other machine and double-click it. It will:
- Create its own config in `%APPDATA%\RedditWallpaperChanger\`
- Start with default subreddits (EarthPorn, etc.)
- Appear in the system tray immediately

Right-click the tray icon -> **Settings...** opens the same settings window, no separate
Python process needed - the `.exe` relaunches itself in settings mode.

### 3. Optional: multi-desktop wallpaper support

The app can set the wallpaper across all Windows 11 virtual desktops, but this relies
on the PowerShell **VirtualDesktop** module, which isn't bundled into the `.exe`
(it's a Windows package, not a Python one). Without it, wallpapers still work fine -
they just apply to the active virtual desktop only.

To enable it on a new machine, run this once in PowerShell:

```powershell
Install-Module -Name VirtualDesktop -Force -Scope CurrentUser
```

### 4. Run on startup (optional)

Use Task Scheduler as described above, but point **Program/script** directly at
`WallpaperChanger.exe` instead of `python`/`pythonw`, and leave **Add arguments** blank.
