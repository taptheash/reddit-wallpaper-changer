import os
import ctypes
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class WallpaperSetter:
    """Handles setting Windows wallpaper."""
    
    @staticmethod
    def set_wallpaper(image_path: str) -> bool:
        """
        Set Windows wallpaper.
        
        Args:
            image_path: Full path to image file
        
        Returns:
            True if successful, False otherwise
        """
        if not os.path.exists(image_path):
            logger.error(f"Image not found: {image_path}")
            return False
        
        # Convert to absolute path
        abs_path = os.path.abspath(image_path)
        
        if os.name != 'nt':
            logger.error("Wallpaper setting is only supported on Windows")
            return False
        
        try:
            # Windows API call to set wallpaper
            # SPI_SETDESKWALLPAPER = 20
            ctypes.windll.user32.SystemParametersInfoW(
                20,  # SPI_SETDESKWALLPAPER
                0,
                abs_path,
                3  # SPIF_UPDATEINIFILE | SPIF_SENDWININICHANGE
            )
            
            logger.info(f"Successfully set wallpaper to {abs_path}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to set wallpaper: {e}")
            return False
    
    @staticmethod
    def validate_image(image_path: str, min_width: int = 1920, min_height: int = 1080) -> bool:
        """
        Validate image file and resolution.
        
        Args:
            image_path: Path to image
            min_width: Minimum width requirement
            min_height: Minimum height requirement
        
        Returns:
            True if valid, False otherwise
        """
        if not os.path.exists(image_path):
            logger.warning(f"Image does not exist: {image_path}")
            return False
        
        try:
            from PIL import Image
            
            with Image.open(image_path) as img:
                width, height = img.size
                
                if width < min_width or height < min_height:
                    logger.warning(
                        f"Image too small: {width}x{height} "
                        f"(minimum: {min_width}x{min_height})"
                    )
                    return False
            
            logger.info(f"Image validation passed: {image_path}")
            return True
        
        except Exception as e:
            logger.error(f"Error validating image: {e}")
            return False
