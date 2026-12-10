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
        Downscales the image first if it's larger than the screen resolution,
        then uses PSVirtualDesktop PowerShell module if available,
        falling back to the standard Windows API.
        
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
        
        WallpaperSetter._resize_if_larger_than_screen(abs_path)
        
        # Try PSVirtualDesktop first (sets all virtual desktops)
        if WallpaperSetter._set_all_desktops_ps(abs_path):
            return True
        
        # Fall back to standard API (active desktop only)
        logger.warning("PSVirtualDesktop failed, falling back to standard API")
        return WallpaperSetter._set_wallpaper_standard(abs_path)
    
    @staticmethod
    def get_screen_resolution():
        """
        Get the primary screen's resolution in physical pixels.
        
        Returns:
            (width, height) tuple, or None if it couldn't be determined
        """
        try:
            # Opt into per-monitor DPI awareness so GetSystemMetrics returns
            # actual physical pixels rather than a DPI-virtualized value.
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            
            width = ctypes.windll.user32.GetSystemMetrics(0)
            height = ctypes.windll.user32.GetSystemMetrics(1)
            
            if width > 0 and height > 0:
                return (width, height)
        except Exception as e:
            logger.debug(f"Could not determine screen resolution: {e}")
        
        return None
    
    @staticmethod
    def _resize_if_larger_than_screen(image_path: str) -> None:
        """
        Resize the image in place to exactly cover the screen resolution,
        center-cropping any excess - this is a "cover" fit (like CSS
        background-size: cover), not a "contain" fit. A plain fit-within-
        bounds resize left black letterbox/pillarbox bars for images whose
        aspect ratio doesn't match the screen (e.g. wide panoramas), since
        Windows' wallpaper "Fit" style shows bars for undersized images
        rather than cropping. Cover-cropping guarantees a full-bleed
        wallpaper with no bars regardless of the source image's aspect ratio.
        
        Args:
            image_path: Absolute path to the image file to check/resize
        """
        resolution = WallpaperSetter.get_screen_resolution()
        if not resolution:
            return
        
        screen_w, screen_h = resolution
        
        try:
            from PIL import Image
            
            with Image.open(image_path) as img:
                if img.width == screen_w and img.height == screen_h:
                    return  # Already exact match, nothing to do
                
                original_size = f"{img.width}x{img.height}"
                
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Scale so the SMALLER relative dimension covers the screen,
                # then center-crop the overflow on the larger dimension.
                scale = max(screen_w / img.width, screen_h / img.height)
                scaled_w = max(screen_w, round(img.width * scale))
                scaled_h = max(screen_h, round(img.height * scale))
                img = img.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
                
                left = (scaled_w - screen_w) // 2
                top = (scaled_h - screen_h) // 2
                img = img.crop((left, top, left + screen_w, top + screen_h))
                
                img.save(image_path, quality=92)
                
                logger.info(
                    f"Resized wallpaper from {original_size} to fill screen "
                    f"exactly at {screen_w}x{screen_h} (cropped to cover)"
                )
        
        except Exception as e:
            logger.warning(f"Failed to resize wallpaper to screen size: {e}")
    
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
    def _set_all_desktops_ps(abs_path: str) -> bool:
        """
        Set wallpaper on all virtual desktops via the PSVirtualDesktop
        PowerShell module's Set-AllDesktopWallpapers command.
        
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
