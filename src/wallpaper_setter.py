import os
import ctypes
import subprocess
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class WallpaperSetter:
    """Handles setting Windows wallpaper across all virtual desktops."""
    
    @staticmethod
    def set_wallpaper(image_path: str) -> bool:
        """
        Set Windows wallpaper on all virtual desktops.
        Uses PSVirtualDesktop PowerShell module if available,
        falls back to standard Windows API.
        
        Args:
            image_path: Full path to image file
        
        Returns:
            True if successful, False otherwise
        """
        if not os.path.exists(image_path):
            logger.error(f"Image not found: {image_path}")
            return False
        
        if os.name != 'nt':
            logger.error("Wallpaper setting is only supported on Windows")
            return False
        
        abs_path = os.path.abspath(image_path)
        
        # Try PSVirtualDesktop first (sets all virtual desktops)
        if WallpaperSetter._set_all_desktops_ps(abs_path):
            return True
        
        # Fall back to standard API (active desktop only)
        logger.warning("PSVirtualDesktop failed, falling back to standard API")
        return WallpaperSetter._set_wallpaper_standard(abs_path)
    
    @staticmethod
    def _set_all_desktops_ps(abs_path: str) -> bool:
        """
        Set wallpaper on all virtual desktops via PSVirtualDesktop module.
        
        Args:
            abs_path: Absolute path to image file
        
        Returns:
            True if successful, False otherwise
        """
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            
            result = subprocess.run(
                [
                    'powershell', '-NoProfile', '-Command',
                    f'Import-Module VirtualDesktop; Set-AllDesktopWallpapers "{abs_path}"'
                ],
                capture_output=True,
                text=True,
                timeout=15,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            if result.returncode == 0:
                logger.info(f"Set wallpaper on all virtual desktops: {abs_path}")
                return True
            else:
                logger.warning(f"PSVirtualDesktop error: {result.stderr.strip()}")
                return False
        
        except FileNotFoundError:
            logger.warning("PowerShell not found")
            return False
        except subprocess.TimeoutExpired:
            logger.warning("PSVirtualDesktop timed out")
            return False
        except Exception as e:
            logger.warning(f"PSVirtualDesktop failed: {e}")
            return False
    
    @staticmethod
    def _set_wallpaper_standard(abs_path: str) -> bool:
        """
        Set wallpaper using standard Windows API (active desktop only).
        
        Args:
            abs_path: Absolute path to image file
        
        Returns:
            True if successful, False otherwise
        """
        try:
            ctypes.windll.user32.SystemParametersInfoW(
                20,  # SPI_SETDESKWALLPAPER
                0,
                abs_path,
                3   # SPIF_UPDATEINIFILE | SPIF_SENDWININICHANGE
            )
            logger.info(f"Set wallpaper via standard API: {abs_path}")
            return True
        except Exception as e:
            logger.error(f"Standard API failed: {e}")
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
