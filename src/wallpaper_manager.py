import logging
import random
import time
import json
import os
import re
from datetime import datetime, timedelta
from typing import Optional

import requests

from image_sources import build_source, download_image, redact, SourceError
from wallpaper_setter import WallpaperSetter
from config_manager import ConfigManager

logger = logging.getLogger(__name__)


class WallpaperManager:
    """Manages wallpaper fetching, downloading, and setting."""
    
    # Retry delays after consecutive failures, in minutes: 10, 20, 40 ... capped at 6h
    BACKOFF_BASE_MINUTES = 10
    BACKOFF_MAX_MINUTES = 360
    MAX_DOWNLOAD_ATTEMPTS = 3

    def __init__(self, config_manager: ConfigManager):
        """
        Initialize wallpaper manager.
        
        Args:
            config_manager: Configuration manager instance
        """
        self.config = config_manager
        self.config.ensure_directories()
        self._source = None
        self._source_sig = None
        self.last_error = None  # Human-readable reason for the most recent failure
        
        self.state_file = self.config.cache_dir / 'state.json'
        self.state = self._load_state()
    
    def _load_state(self) -> dict:
        """Load state from disk."""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load state: {e}")
        
        return {
            'last_wallpaper_set': None,
            'last_wallpaper_path': None,
            'rotation_count': 0,
            'history': []
        }
    
    def _save_state(self) -> None:
        """Save state to disk."""
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.state_file, 'w') as f:
                json.dump(self.state, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save state: {e}")
    
    def should_rotate(self) -> bool:
        """
        Check if enough time has passed to rotate wallpaper.
        After failed attempts, backs off exponentially (10, 20, 40 min ... 6h)
        instead of retrying on a fixed short interval forever.
        
        Returns:
            True if rotation is due, False otherwise
        """
        last_failed = self.state.get('last_failed_attempt')
        if last_failed:
            try:
                failed_at = datetime.fromisoformat(last_failed)
                if datetime.now() < failed_at + timedelta(minutes=self.retry_delay_minutes()):
                    return False
            except Exception:
                pass
        
        if self.state['last_wallpaper_set'] is None:
            return True
        
        try:
            last_set = datetime.fromisoformat(self.state['last_wallpaper_set'])
            interval_hours = self.config.get('wallpaper.rotation_interval_hours', 6)
            next_rotation = last_set + timedelta(hours=interval_hours)
            
            return datetime.now() >= next_rotation
        except Exception as e:
            logger.error(f"Error checking rotation time: {e}")
            return True
    
    def retry_delay_minutes(self) -> int:
        """Current backoff delay based on how many rotations in a row failed."""
        n = max(1, self.state.get('consecutive_failures', 1))
        return min(self.BACKOFF_BASE_MINUTES * 2 ** (n - 1), self.BACKOFF_MAX_MINUTES)

    def _get_source(self):
        """Return the configured image source, rebuilding it if Settings changed it."""
        sig = json.dumps(self.config.get('source', {}), sort_keys=True)
        if self._source is None or sig != self._source_sig:
            self._source = build_source(self.config)
            self._source_sig = sig
            logger.info(f"Using image source: {self._source.name}")
        return self._source

    def get_random_wallpaper(self) -> Optional[dict]:
        """Return one candidate image, or None (see get_candidates)."""
        candidates = self.get_candidates()
        return candidates[0] if candidates else None

    def get_candidates(self) -> list:
        """
        Pick a random search term, fetch candidates that already meet the
        minimum resolution (sources report dimensions up front), and return
        one that hasn't been shown recently.
        
        Returns:
            List of image dicts ('url', 'title', 'subreddit' display label...),
            best first; empty if nothing usable was found
        """
        queries = self.config.get('source.queries', []) or []
        provider = self.config.get('source.provider', 'wallhaven')
        if not queries and provider != 'wikimedia':   # Wikimedia uses categories instead
            self.last_error = "No search terms configured"
            logger.error(self.last_error)
            return []
        
        min_res = self.config.get('wallpaper.min_resolution', [1920, 1080])
        min_width, min_height = min_res[0], min_res[1]
        filter_nsfw = self.config.get('source.filter_nsfw', True)
        
        # One search term per rotation keeps us to a single API request.
        query = random.choice(queries) if queries else ""
        source = self._get_source()
        
        try:
            images = source.fetch_candidates(query, min_width, min_height, filter_nsfw)
        except SourceError as e:
            self.last_error = str(e)
            logger.error(f"{source.name}: {e}")
            return []
        except requests.RequestException as e:
            self.last_error = f"Network error reaching {source.name}"
            logger.error(f"Network error fetching '{query}' from {source.name}: {redact(e)}")
            return []
        except ValueError as e:  # bad JSON
            self.last_error = f"Unexpected response from {source.name}"
            logger.error(f"Unexpected response from {source.name}: {e}")
            return []
        except Exception as e:  # never let a source bug kill the rotation thread
            self.last_error = f"Unexpected error from {source.name}"
            logger.exception(f"Unexpected error from {source.name}: {redact(e)}")
            return []
        
        if not images:
            self.last_error = f"No images found for '{query}'" if query else "No images found"
            logger.warning(self.last_error)
            return []
        
        # Unseen images first (shuffled), recently shown ones only as a last resort.
        seen_urls = {entry.get('url') for entry in self.state.get('history', [])}
        unseen = [img for img in images if img['url'] not in seen_urls]
        seen = [img for img in images if img['url'] in seen_urls]
        random.shuffle(unseen)
        random.shuffle(seen)
        if not unseen:
            logger.debug("All candidates were shown recently - allowing repeats")
        return unseen + seen
    
    def set_random_wallpaper(self) -> bool:
        """
        Download and set a random wallpaper.
        
        Returns:
            True if successful, False otherwise
        """
        candidates = self.get_candidates()
        if not candidates:
            logger.error("Failed to get a wallpaper image")
            self._record_failure()
            return False
        
        filename = f"wallpaper_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        save_path = self.config.cache_dir / filename
        source = self._get_source()
        
        # Try a few candidates - one image server hiccup shouldn't fail the rotation.
        image_info = None
        for attempt, candidate in enumerate(candidates[:self.MAX_DOWNLOAD_ATTEMPTS]):
            if attempt:
                time.sleep(2)
            if download_image(candidate['url'], str(save_path),
                              headers=source.download_headers(candidate)):
                image_info = candidate
                break
        if image_info is None:
            self.last_error = "Image download failed"
            self._record_failure()
            return False
        
        # Validate image
        min_res = self.config.get('wallpaper.min_resolution', [1920, 1080])
        if not WallpaperSetter.validate_image(str(save_path), min_res[0], min_res[1]):
            logger.warning("Image validation failed, attempting to set anyway")
        
        # Set as wallpaper
        if not WallpaperSetter.set_wallpaper(str(save_path)):
            logger.error("Failed to set wallpaper")
            self.last_error = "Windows refused to set the wallpaper"
            self._record_failure()
            return False
        
        # Source-specific bookkeeping (Unsplash requires a download ping)
        try:
            source.mark_used(image_info)
        except Exception as e:
            logger.debug(f"mark_used failed: {redact(e)}")
        
        # Update state
        self.state['last_wallpaper_set'] = datetime.now().isoformat()
        self.state['last_wallpaper_path'] = str(save_path)
        self.state['rotation_count'] += 1
        self.state['last_image_info'] = {
            'title': image_info['title'],
            'subreddit': image_info['subreddit'],
            'url': image_info['url'],
            'page_url': image_info.get('page_url', '')
        }
        self.state.pop('last_failed_attempt', None)
        self.state['consecutive_failures'] = 0
        self.last_error = None
        
        # Append to history (most recent first), capped at 150 entries
        history = self.state.get('history', [])
        history.insert(0, {
            'timestamp': self.state['last_wallpaper_set'],
            'title': image_info['title'],
            'subreddit': image_info['subreddit'],
            'url': image_info['url'],
            'path': str(save_path)
        })
        self.state['history'] = history[:150]
        
        self._save_state()
        
        logger.info(
            f"Successfully set wallpaper: {image_info['title']} "
            f"from {image_info['subreddit']}"
        )
        return True
    
    def _record_failure(self) -> None:
        """Record a failed rotation attempt so should_rotate() backs off
        (exponentially) instead of retrying every loop tick until it succeeds."""
        self.state['last_failed_attempt'] = datetime.now().isoformat()
        self.state['consecutive_failures'] = self.state.get('consecutive_failures', 0) + 1
        self._save_state()
        logger.info(
            f"Rotation failed {self.state['consecutive_failures']} time(s) in a row - "
            f"next attempt in {self.retry_delay_minutes()} min"
        )
    
    def cleanup_old_images(self, keep_count: int = 10) -> None:
        """
        Clean up old cached images, keeping the most recent.
        
        Args:
            keep_count: Number of recent images to keep
        """
        try:
            image_files = sorted(
                self.config.cache_dir.glob('wallpaper_*.jpg'),
                key=os.path.getmtime,
                reverse=True
            )
            
            for image_file in image_files[keep_count:]:
                image_file.unlink()
                logger.info(f"Deleted old cache: {image_file}")
        
        except Exception as e:
            logger.error(f"Error cleaning up old images: {e}")
    
    def save_current_wallpaper(self) -> bool:
        """
        Save current wallpaper to saved images folder.
        
        Returns:
            True if successful, False otherwise
        """
        current_path = self.state.get('last_wallpaper_path')
        if not current_path or not os.path.exists(current_path):
            logger.error("No current wallpaper to save")
            return False
        
        try:
            image_info = self.state.get('last_image_info', {})
            title = re.sub(r'[<>:"/\\|?*]', '_', image_info.get('title', 'wallpaper'))[:50]
            
            filename = f"saved_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{title}.jpg"
            save_path = self.config.saved_images_dir / filename
            
            import shutil
            shutil.copy2(current_path, save_path)
            
            logger.info(f"Saved wallpaper to {save_path}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to save wallpaper: {e}")
            return False
