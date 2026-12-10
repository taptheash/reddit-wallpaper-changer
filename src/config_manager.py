import json
import os
from pathlib import Path
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


class ConfigManager:
    """Manages application configuration."""
    
    def __init__(self, config_path: str = None):
        """
        Initialize config manager.
        
        Args:
            config_path: Path to config.json. If None, uses AppData default.
        """
        if config_path is None:
            # Use Windows AppData directory for config
            if os.name == 'nt':  # Windows
                appdata = os.getenv('APPDATA')
                config_dir = Path(appdata) / 'RedditWallpaperChanger'
            else:  # Linux/Mac fallback
                config_dir = Path.home() / '.config' / 'reddit-wallpaper-changer'
            
            config_dir.mkdir(parents=True, exist_ok=True)
            self.config_path = config_dir / 'config.json'
            self.cache_dir = config_dir / 'cache'
            self.saved_images_dir = config_dir / 'saved_images'
        else:
            self.config_path = Path(config_path)
            self.cache_dir = self.config_path.parent / 'cache'
            self.saved_images_dir = self.config_path.parent / 'saved_images'
        
        self.config: Dict[str, Any] = {}
        self.load()
    
    def load(self) -> None:
        """Load config from file, or create default if doesn't exist."""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r') as f:
                    self.config = json.load(f)
                logger.debug(f"Config loaded from {self.config_path}")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse config: {e}")
                self.config = self._get_default_config()
            if self._migrate():
                self.save()
        else:
            logger.info(f"Config not found, creating default at {self.config_path}")
            self.config = self._get_default_config()
            self.save()
    
    def save(self) -> None:
        """Save current config to file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, 'w') as f:
                json.dump(self.config, f, indent=2)
            logger.info(f"Config saved to {self.config_path}")
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get config value by dot-notation key (e.g., 'reddit.subreddits')."""
        keys = key.split('.')
        value = self.config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
        return value if value is not None else default
    
    def set(self, key: str, value: Any) -> None:
        """Set config value by dot-notation key."""
        keys = key.split('.')
        config = self.config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        self.save()
    
    # Rough search-term equivalents for subreddits people had configured
    # before Reddit killed RSS. Anything not listed becomes "landscape".
    SUBREDDIT_TO_QUERY = {
        "earthporn": "landscape",
        "spaceporn": "space",
        "imaginarylandscapes": "fantasy landscape",
        "skyporn": "sky",
        "cityporn": "city",
        "waterporn": "ocean",
        "villageporn": "village",
        "winterporn": "winter",
        "autumnporn": "autumn",
        "wallpapers": "nature",
        "wallpaper": "nature",
        "astrophotography": "galaxy",
        "natureisfuckinglit": "nature",
    }

    def _migrate(self) -> bool:
        """Add the 'source' section for configs written by the Reddit-era app.
        Leaves the old 'reddit' section in place (harmless, and lets you roll back).

        Returns:
            True if the config was changed and should be saved
        """
        if 'source' in self.config:
            return False

        old = self.config.get('reddit', {}) or {}
        queries = []
        for sub in old.get('subreddits', []) or []:
            q = self.SUBREDDIT_TO_QUERY.get(str(sub).lower())
            if q and q not in queries:
                queries.append(q)
        if not queries:
            queries = ["landscape"]

        defaults = self._get_default_config()['source']
        defaults['queries'] = queries
        defaults['filter_nsfw'] = old.get('filter_nsfw', True)
        self.config['source'] = defaults
        logger.info(f"Migrated config from Reddit subreddits to search terms: {queries}")
        return True

    @staticmethod
    def _get_default_config() -> Dict[str, Any]:
        """Return default configuration."""
        return {
            "source": {
                "provider": "mix",
                "queries": ["landscape", "mountains", "lake", "forest"],
                "filter_nsfw": True,
                "wallhaven": {
                    "api_key": "",
                    "categories": "100",
                    "sorting": "toplist",
                    "top_range": "1y",
                    "photos_only": True
                },
                "wikimedia": {
                    "categories": [
                        "Featured pictures of landscapes",
                        "Featured pictures of coasts",
                        "Featured pictures of volcanoes",
                        "Featured pictures of islands",
                        "Featured pictures of caves"
                    ]
                },
                "unsplash": {
                    "access_key": ""
                },
                "worker": {
                    "url": "",
                    "token": ""
                }
            },
            "wallpaper": {
                "rotation_interval_hours": 6,
                "min_resolution": [1920, 1080],
            },
            "app": {
                "run_on_startup": True,
                "check_on_startup": False,
                "log_level": "INFO"
            }
        }
    
    def ensure_directories(self) -> None:
        """Create necessary directories."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.saved_images_dir.mkdir(parents=True, exist_ok=True)
