import logging
import random
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from reddit_handler import RedditHandler
from wallpaper_setter import WallpaperSetter
from config_manager import ConfigManager

logger = logging.getLogger(__name__)


class WallpaperManager:
    """Manages wallpaper fetching, downloading, and setting."""
    
    def __init__(self, config_manager: ConfigManager, reddit_handler: RedditHandler):
        """
        Initialize wallpaper manager.
        
        Args:
            config_manager: Configuration manager instance
            reddit_handler: Reddit handler instance
        """
        self.config = config_manager
        self.reddit = reddit_handler
        self.config.ensure_directories()
        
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
        After a failed attempt, waits a short cooldown before trying again
        instead of retrying every loop tick (every ~60s) all day.
        
        Returns:
            True if rotation is due, False otherwise
        """
        last_failed = self.state.get('last_failed_attempt')
        if last_failed:
            try:
                failed_at = datetime.fromisoformat(last_failed)
                if datetime.now() < failed_at + timedelta(minutes=10):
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
    
    def get_random_wallpaper(self) -> Optional[dict]:
        """
        Fetch random wallpaper with resolution validation.
        Only queries a small random subset of configured subreddits per call,
        rather than all of them - this avoids tripping Reddit's rate limiting
        when several subreddits are configured. Over many rotations, all
        configured subreddits still get used.
        
        Returns:
            Image dict with 'url', 'title', 'subreddit' or None if failed
        """
        subreddits = self.config.get('reddit.subreddits', [])
        if not subreddits:
            logger.error("No subreddits configured")
            return None
        
        min_res = self.config.get('wallpaper.min_resolution', [1920, 1080])
        min_width, min_height = min_res[0], min_res[1]
        
        # Only hit a couple of subreddits this rotation, chosen at random.
        # Keeps request volume low enough to avoid Reddit's rate limiting.
        sample_size = min(2, len(subreddits))
        subreddits_to_query = random.sample(subreddits, sample_size)
        logger.debug(f"Querying subreddits this rotation: {subreddits_to_query}")
        
        # With an RSS auth token, Reddit's rate limit doesn't apply, so we can
        # afford to pull from hot/new/top instead of just the same 25 hot posts
        # every time - this is what actually gives more variety over a day of
        # rotations. Without a token, stay conservative to avoid 429s.
        rss_auth = self.config.get('reddit.rss_auth', '') or None
        sorts = ['hot', 'new', 'top'] if rss_auth else ['hot']
        
        # Fetch candidate images
        images = self.reddit.get_images_from_subreddits(
            subreddit_list=subreddits_to_query,
            limit=self.config.get('reddit.limit', 50),
            filter_nsfw=self.config.get('reddit.filter_nsfw', True),
            valid_extensions=self.config.get('reddit.valid_extensions'),
            rss_auth=rss_auth,
            sorts=sorts
        )
        
        if not images:
            logger.warning("No images found from subreddits")
            return None
        
        # Skip images already shown recently, based on the same URL appearing
        # in history. Falls back to the full candidate list if everything
        # fetched this round has already been seen (better a repeat than
        # no wallpaper at all).
        seen_urls = {entry.get('url') for entry in self.state.get('history', [])}
        unseen_images = [img for img in images if img['url'] not in seen_urls]
        
        if unseen_images:
            images = unseen_images
        else:
            logger.debug("All fetched images were already shown recently - allowing repeats")
        
        # Shuffle to avoid always trying the same image first
        random.shuffle(images)
        
        # Try each image until we find one with valid resolution
        for image_info in images:
            temp_path = self.config.cache_dir / 'temp_validation.jpg'
            
            try:
                # Download and validate
                if RedditHandler.download_image(image_info['url'], str(temp_path)):
                    if WallpaperSetter.validate_image(str(temp_path), min_width, min_height):
                        logger.info(f"Found valid wallpaper: {image_info['title']}")
                        return image_info
                    else:
                        logger.debug(f"Image rejected (resolution): {image_info['title']}")
                else:
                    logger.debug(f"Failed to download: {image_info['url']}")
            
            except Exception as e:
                logger.debug(f"Error validating image: {e}")
                continue
        
        logger.warning(f"No valid wallpapers found (tested {len(images)} images)")
        return None
    
    def set_random_wallpaper(self) -> bool:
        """
        Download and set a random wallpaper.
        
        Returns:
            True if successful, False otherwise
        """
        # Fetch random image
        image_info = self.get_random_wallpaper()
        if not image_info:
            logger.error("Failed to get image from Reddit")
            self._record_failure()
            return False
        
        # Generate filename
        filename = f"wallpaper_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        save_path = self.config.cache_dir / filename
        
        # Download image
        if not RedditHandler.download_image(image_info['url'], str(save_path)):
            logger.error(f"Failed to download image from {image_info['url']}")
            self._record_failure()
            return False
        
        # Validate image
        min_res = self.config.get('wallpaper.min_resolution', [1920, 1080])
        if not WallpaperSetter.validate_image(str(save_path), min_res[0], min_res[1]):
            logger.warning("Image validation failed, attempting to set anyway")
        
        # Set as wallpaper
        if not WallpaperSetter.set_wallpaper(str(save_path)):
            logger.error("Failed to set wallpaper")
            self._record_failure()
            return False
        
        # Update state
        self.state['last_wallpaper_set'] = datetime.now().isoformat()
        self.state['last_wallpaper_path'] = str(save_path)
        self.state['rotation_count'] += 1
        self.state['last_image_info'] = {
            'title': image_info['title'],
            'subreddit': image_info['subreddit'],
            'url': image_info['url']
        }
        self.state.pop('last_failed_attempt', None)
        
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
            f"from r/{image_info['subreddit']}"
        )
        return True
    
    def _record_failure(self) -> None:
        """Record a failed rotation attempt so should_rotate() backs off
        instead of retrying every loop tick until it succeeds."""
        self.state['last_failed_attempt'] = datetime.now().isoformat()
        self._save_state()
    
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
            title = image_info.get('title', 'wallpaper').replace('/', '_')[:50]
            
            filename = f"saved_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{title}.jpg"
            save_path = self.config.saved_images_dir / filename
            
            import shutil
            shutil.copy2(current_path, save_path)
            
            logger.info(f"Saved wallpaper to {save_path}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to save wallpaper: {e}")
            return False
