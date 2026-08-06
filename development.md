# Development Guide

## Setting Up Development Environment

### 1. Clone Repository

```bash
git clone https://github.com/yourusername/reddit-wallpaper-changer.git
cd reddit-wallpaper-changer
```

### 2. Create Virtual Environment

```bash
python -m venv venv
venv\Scripts\activate  # Windows
```

### 3. Install Development Dependencies

```bash
pip install -r requirements.txt
pip install pytest pytest-cov pylint black  # Development tools
```

### 4. Configure Reddit API

Create `.env` file with Reddit credentials:
```
REDDIT_CLIENT_ID=your_id_here
REDDIT_CLIENT_SECRET=your_secret_here
```

### 5. Run the Application

```bash
python src/main.py
```

## Code Structure

### `config_manager.py`
- Handles reading/writing configuration
- Manages AppData directory structure
- Provides dotted notation access to config values

**Key Methods:**
- `load()` - Load config from disk
- `save()` - Write config to disk
- `get(key)` - Access config values
- `set(key, value)` - Update config values

### `reddit_handler.py`
- Interfaces with Reddit API via PRAW
- Fetches images from subreddits
- Downloads images to disk

**Key Methods:**
- `authenticate()` - Connect to Reddit
- `get_images_from_subreddit()` - Fetch posts from one subreddit
- `get_images_from_subreddits()` - Fetch from multiple subreddits
- `download_image()` - Static method to download file

### `wallpaper_setter.py`
- Sets Windows wallpaper using Windows API
- Validates image quality and resolution

**Key Methods:**
- `set_wallpaper(path)` - Set Windows wallpaper
- `validate_image(path, min_w, min_h)` - Check image requirements

### `wallpaper_manager.py`
- Main business logic
- Orchestrates Reddit fetching, downloading, and setting
- Manages rotation state and scheduling

**Key Methods:**
- `should_rotate()` - Check if rotation is due
- `get_random_wallpaper()` - Fetch random image
- `set_random_wallpaper()` - Complete rotation cycle
- `save_current_wallpaper()` - Save current to user folder

### `system_tray.py`
- Manages system tray icon and menu
- Runs rotation in background thread
- Handles user interactions

**Key Methods:**
- `create_icon()` - Generate tray icon
- `get_menu()` - Build context menu
- `rotation_loop()` - Background thread for scheduling
- `run()` - Start the tray application

### `main.py`
- Entry point
- Sets up logging
- Initializes all components

## Common Development Tasks

### Adding a New Config Option

1. **Update default config in `config_manager.py`:**
   ```python
   @staticmethod
   def _get_default_config():
       return {
           "new_section": {
               "new_option": "default_value"
           }
       }
   ```

2. **Use in code:**
   ```python
   value = config.get('new_section.new_option')
   ```

### Adding a New Menu Item

1. **In `system_tray.py`, update `get_menu()`:**
   ```python
   pystray.MenuItem(
       "My New Item",
       self._on_new_item,
   )
   ```

2. **Add handler:**
   ```python
   def _on_new_item(self, icon, item):
       logger.info("User clicked my item")
       # Do something
   ```

### Testing Reddit API Locally

```python
from reddit_handler import RedditHandler

reddit = RedditHandler("your_id", "your_secret")
reddit.authenticate()

images = reddit.get_images_from_subreddit("EarthPorn")
for img in images:
    print(f"{img['title']} - {img['url']}")
```

### Testing Wallpaper Setting

```python
from wallpaper_setter import WallpaperSetter

# Validate first
is_valid = WallpaperSetter.validate_image("path/to/image.jpg")
print(f"Valid: {is_valid}")

# Set wallpaper
success = WallpaperSetter.set_wallpaper("path/to/image.jpg")
print(f"Set: {success}")
```

## Debugging

### Enable Debug Logging

Temporarily modify `main.py`:
```python
logger = setup_logging("DEBUG")  # Instead of "INFO"
```

### View Application Logs

```bash
type %APPDATA%\RedditWallpaperChanger\logs\wallpaper_changer.log
```

### Use Python Debugger

```python
import pdb; pdb.set_trace()  # Drop into debugger
```

## Testing

### Run Tests

```bash
pytest -v
```

### Test Coverage

```bash
pytest --cov=src --cov-report=html
```

### Manual Testing Checklist

- [ ] Application starts without errors
- [ ] System tray icon appears
- [ ] "Change Now" fetches new wallpaper
- [ ] Wallpaper changes on schedule
- [ ] Config can be edited and reloaded
- [ ] "Save Current" works
- [ ] Logs are created properly
- [ ] Old cache images are cleaned up

## Performance Considerations

- **Reddit API calls**: Rate limited to 60/minute (not an issue)
- **Image downloads**: Happens in separate thread via `threading.Thread`
- **Rotation checks**: Run every 60 seconds
- **Image caching**: Keeps last 10 images to avoid re-downloads

## Known Issues & TODOs

See the main README for planned features.

## Contributing

1. Code style: Follow PEP 8
2. Format with `black`:
   ```bash
   black src/
   ```
3. Lint with `pylint`:
   ```bash
   pylint src/
   ```
4. Add tests for new features
5. Update README if adding features

## Release Checklist

- [ ] All tests passing
- [ ] No hardcoded credentials
- [ ] Version number updated
- [ ] CHANGELOG updated
- [ ] README updated
- [ ] Tag created: `git tag v1.0.0`
- [ ] GitHub release created
