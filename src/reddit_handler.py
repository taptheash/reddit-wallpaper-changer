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
        rss_auth: Optional[str] = None,
        sort: str = 'hot'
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
            sort: 'hot', 'new', or 'top' - Reddit's plain RSS endpoint only
                exposes ~25 posts per listing with no pagination, so pulling
                from different sort orders is how we reach more than just
                the same 25 "hot" posts every time.
        
        Returns:
            List of dicts with 'url', 'title', 'subreddit' keys
        """
        if valid_extensions is None:
            valid_extensions = [".jpg", ".jpeg", ".png", ".webp"]
        
        images = []
        
        try:
            if sort == 'new':
                rss_url = f"{self.base_url}/{subreddit_name}/new/.rss"
            elif sort == 'top':
                rss_url = f"{self.base_url}/{subreddit_name}/top/.rss?t=week"
            else:
                rss_url = f"{self.base_url}/{subreddit_name}/.rss"
            
            if rss_auth:
                separator = '&' if '?' in rss_url else '?'
                rss_url = f"{rss_url}{separator}{rss_auth}"
            logger.info(f"Fetching {sort} RSS from {rss_url.split('?')[0]}{'?<auth>' if rss_auth else ''}")
            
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
        
        # No usable full-resolution image found. We deliberately do NOT fall
        # back to media_thumbnail here - Reddit's RSS thumbnails are always
        # small (~140px) regardless of what dimensions the feed claims, so
        # they can never satisfy a real wallpaper resolution requirement.
        # Better to report no candidate than waste a download on something
        # guaranteed to fail validation.
        return None
    
    def get_images_from_subreddits(
        self,
        subreddit_list: List[str],
        limit: int = 50,
        filter_nsfw: bool = True,
        valid_extensions: List[str] = None,
        rss_auth: Optional[str] = None,
        sorts: List[str] = None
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
            sorts: Which listing types to pull from each subreddit, e.g.
                ['hot'] or ['hot', 'new', 'top']. Each sort is a separate
                request. Defaults to just 'hot' if not specified.
        
        Returns:
            Combined list of images from all subreddits/sorts
        """
        if sorts is None:
            sorts = ['hot']
        
        all_images = []
        # With auth tokens Reddit's rate limit doesn't apply, so we can move faster.
        # Without auth, keep the longer gap as a safety margin.
        delay = 1 if rss_auth else 5
        
        first_request = True
        for sub in subreddit_list:
            for sort in sorts:
                if not first_request:
                    time.sleep(delay)
                first_request = False
                
                images = self.get_images_from_subreddit(
                    sub, limit, filter_nsfw, valid_extensions, rss_auth, sort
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
