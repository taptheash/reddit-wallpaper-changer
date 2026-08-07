import feedparser
import requests
from typing import Optional, List
import logging
import time
from pathlib import Path
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class RedditHandler:
    """Handles Reddit RSS feed parsing and image fetching (no authentication needed)."""
    
    def __init__(self):
        """Initialize Reddit handler."""
        self.base_url = "https://www.reddit.com/r"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        }
    
    @staticmethod
    def _log_rate_limit_headers(response, subreddit_name: str) -> None:
        """
        Log Reddit's rate limit headers if present, so quota status is
        visible in the log instead of only showing up as a 429 after the fact.
        
        Args:
            response: requests.Response object
            subreddit_name: Name of subreddit being fetched, for log context
        """
        remaining = response.headers.get('x-ratelimit-remaining')
        reset = response.headers.get('x-ratelimit-reset')
        used = response.headers.get('x-ratelimit-used')
        
        if remaining is not None:
            try:
                level = logger.warning if float(remaining) <= 0 else logger.debug
                level(
                    f"r/{subreddit_name} rate limit - used: {used}, "
                    f"remaining: {remaining}, resets in: {reset}s"
                )
            except ValueError:
                logger.debug(f"r/{subreddit_name} rate limit header unparsable: {remaining}")
    
    def get_images_from_subreddit(
        self,
        subreddit_name: str,
        limit: int = 50,
        filter_nsfw: bool = True,
        valid_extensions: List[str] = None,
        rss_auth: Optional[str] = None
    ) -> List[dict]:
        """
        Fetch images from a subreddit via RSS.
        
        Args:
            subreddit_name: Name of subreddit (without r/)
            limit: Number of posts to check
            filter_nsfw: Whether to skip NSFW posts
            valid_extensions: List of valid image extensions
            rss_auth: Optional "user=...&feed=..." query string from
                https://www.reddit.com/prefs/feeds/ - Reddit started rate
                limiting unauthenticated RSS requests to ~1/minute in June 2026;
                these per-account tokens bypass that limit even on public feeds.
        
        Returns:
            List of dicts with 'url', 'title', 'subreddit' keys
        """
        if valid_extensions is None:
            valid_extensions = [".jpg", ".jpeg", ".png", ".webp"]
        
        images = []
        
        try:
            rss_url = f"{self.base_url}/{subreddit_name}/.rss"
            if rss_auth:
                rss_url = f"{rss_url}?{rss_auth}"
            logger.info(f"Fetching RSS from {rss_url.split('?')[0]}{'?<auth>' if rss_auth else ''}")
            
            # Use requests to fetch RSS with proper headers (feedparser's default UA gets blocked)
            response = requests.get(rss_url, headers=self.headers, timeout=10)
            self._log_rate_limit_headers(response, subreddit_name)
            response.raise_for_status()
            
            feed = feedparser.parse(response.content)
            
            if feed.bozo and not feed.entries:
                logger.warning(f"RSS parse error for r/{subreddit_name}: {feed.bozo_exception}")
                return images
            
            if not feed.entries:
                logger.warning(f"No entries found for r/{subreddit_name}")
                return images
            
            for entry in feed.entries[:limit]:
                try:
                    # Skip NSFW if filtering enabled
                    if filter_nsfw:
                        tags = [t.get('term', '').lower() for t in entry.get('tags', [])]
                        if 'nsfw' in tags:
                            continue
                    
                    # Extract image URL - try sources in order of quality
                    image_url = self._get_best_image_url(entry, valid_extensions)
                    
                    if image_url:
                        images.append({
                            'url': image_url,
                            'title': entry.get('title', 'Untitled'),
                            'subreddit': subreddit_name,
                            'post_link': entry.get('link', '')
                        })
                
                except Exception as e:
                    logger.debug(f"Error processing entry: {e}")
                    continue
            
            logger.info(f"Found {len(images)} images from r/{subreddit_name}")
            return images
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Network error fetching r/{subreddit_name}: {e}")
            return []
        except Exception as e:
            logger.error(f"Error fetching r/{subreddit_name}: {e}")
            return []
    
    @staticmethod
    def _get_best_image_url(entry, valid_extensions: List[str]) -> Optional[str]:
        """
        Extract best available image URL from an RSS entry.
        Prefers i.redd.it direct URLs (full resolution, no auth needed).
        Falls back to media_thumbnail preview URLs.
        """
        # Method 1: Parse content HTML links for i.redd.it direct URLs (FULL RESOLUTION)
        if entry.get('content'):
            try:
                soup = BeautifulSoup(entry.content[0].get('value', ''), 'html.parser')
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    if 'i.redd.it' in href:
                        if any(href.lower().endswith(ext) for ext in valid_extensions):
                            logger.debug(f"Found i.redd.it URL: {href}")
                            return href
            except Exception as e:
                logger.debug(f"Error parsing content links: {e}")
        
        # Method 2: media_thumbnail (640px preview, fallback only)
        if entry.get('media_thumbnail'):
            for thumb in entry.media_thumbnail:
                url = thumb.get('url', '')
                if url:
                    logger.debug(f"Falling back to media_thumbnail: {url[:60]}")
                    return url
        
        return None
    
    def get_images_from_subreddits(
        self,
        subreddit_list: List[str],
        limit: int = 50,
        filter_nsfw: bool = True,
        valid_extensions: List[str] = None,
        rss_auth: Optional[str] = None
    ) -> List[dict]:
        """
        Fetch images from multiple subreddits with a delay between requests
        to avoid rate limiting.
        
        Args:
            subreddit_list: List of subreddit names
            limit: Posts to check per subreddit
            filter_nsfw: Whether to skip NSFW
            valid_extensions: Valid image extensions
            rss_auth: Optional "user=...&feed=..." token, see get_images_from_subreddit
        
        Returns:
            Combined list of images from all subreddits
        """
        all_images = []
        # With auth tokens Reddit's rate limit doesn't apply, so we can move faster.
        # Without auth, keep the longer gap as a safety margin.
        delay = 1 if rss_auth else 5
        
        for i, sub in enumerate(subreddit_list):
            if i > 0:
                time.sleep(delay)
            
            images = self.get_images_from_subreddit(
                sub, limit, filter_nsfw, valid_extensions, rss_auth
            )
            all_images.extend(images)
        
        return all_images
    
    @staticmethod
    def download_image(url: str, save_path: str, timeout: int = 15) -> bool:
        """
        Download image from URL with proper headers.
        
        Args:
            url: Image URL
            save_path: Where to save the file
            timeout: Download timeout in seconds
        
        Returns:
            True if successful, False otherwise
        """
        try:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                'Referer': 'https://www.reddit.com/'
            }
            
            response = requests.get(url, timeout=timeout, allow_redirects=True, headers=headers, stream=True)
            response.raise_for_status()
            
            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            logger.info(f"Downloaded image to {save_path}")
            return True
        
        except requests.exceptions.Timeout:
            logger.error(f"Timeout downloading {url}")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download {url}: {e}")
            return False
        except Exception as e:
            logger.error(f"Error saving image: {e}")
            return False
