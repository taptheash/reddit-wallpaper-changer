import logging
import threading
import time
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)


class SystemTrayApp:
    """Manages system tray icon and menu."""
    
    def __init__(self, wallpaper_manager, config_manager):
        """
        Initialize system tray app.
        
        Args:
            wallpaper_manager: WallpaperManager instance
            config_manager: ConfigManager instance
        """
        self.manager = wallpaper_manager
        self.config = config_manager
        self.icon = None
        self.running = True
        self.rotation_thread = None
        self._icon_cache = None
        self._changing = False  # Debounce flag
    
    def create_icon_from_wallpaper(self) -> Image.Image:
        """
        Create tray icon from current wallpaper.
        Uses cache if available, falls back to default icon if no wallpaper exists.
        
        Returns:
            PIL Image object (64x64)
        """
        # Return cached icon if available
        if self._icon_cache is not None:
            return self._icon_cache
        
        try:
            current_path = self.manager.state.get('last_wallpaper_path')
            
            if current_path and Path(current_path).exists():
                with Image.open(current_path) as img:
                    if img.mode != 'RGB':
                        img = img.convert('RGB')
                    
                    img.thumbnail((64, 64), Image.Resampling.LANCZOS)
                    
                    icon = Image.new('RGB', (64, 64), color=(30, 30, 30))
                    offset = ((64 - img.width) // 2, (64 - img.height) // 2)
                    icon.paste(img, offset)
                    
                    self._icon_cache = icon
                    logger.debug("Created tray icon from current wallpaper")
                    return icon
        
        except Exception as e:
            logger.debug(f"Failed to create icon from wallpaper: {e}")
        
        return self._create_default_icon()
    
    @staticmethod
    def _create_default_icon() -> Image.Image:
        """
        Create default icon (blue box with 'WP').
        
        Returns:
            PIL Image object
        """
        img = Image.new('RGB', (64, 64), color=(66, 135, 245))
        draw = ImageDraw.Draw(img)
        draw.rectangle([8, 8, 56, 56], outline='white', width=2)
        draw.text((20, 25), "WP", fill='white')
        return img
    
    def get_tooltip(self) -> str:
        """
        Get current tooltip text with wallpaper info.
        Avoids newlines for Windows compatibility.
        
        Returns:
            Tooltip string (single line)
        """
        image_info = self.manager.state.get('last_image_info', {})
        
        if image_info:
            title = image_info.get('title', 'Unknown')[:40]
            subreddit = image_info.get('subreddit', 'Unknown')
            return f"{title} | r/{subreddit}"
        
        return "Wallpaper Changer - Ready"
    
    def get_menu(self):
        """Build the context menu."""
        count = self.manager.state.get('rotation_count', 0)
        
        return pystray.Menu(
            pystray.MenuItem(
                f"Wallpaper Changer ({count} rotations)",
                pystray.Menu(),
                enabled=False
            ),
            pystray.MenuItem("-", None),
            pystray.MenuItem(
                "Change Wallpaper Now",
                self._on_change_now,
                default=True
            ),
            pystray.MenuItem(
                "Save Current Wallpaper",
                self._on_save_current,
            ),
            pystray.MenuItem(
                "Settings...",
                self._on_open_gui_settings,
            ),
            pystray.MenuItem(
                "Open Settings Folder",
                self._on_open_settings,
            ),
            pystray.MenuItem(
                "Open Saved Images",
                self._on_open_saved,
            ),
            pystray.MenuItem(
                "View Log File",
                self._on_view_log,
            ),
            pystray.MenuItem("-", None),
            pystray.MenuItem(
                "Quit",
                self._on_quit,
            ),
        )
    
    def _on_change_now(self, icon, item):
        """Handle 'Change Wallpaper Now' menu item."""
        if self._changing:
            logger.info("Change already in progress, ignoring request")
            return
        
        logger.info("User requested wallpaper change")
        self._changing = True
        
        def change_in_thread():
            try:
                if self.manager.set_random_wallpaper():
                    self._icon_cache = None
                    self._update_icon_and_menu(icon)
                    self._notify_wallpaper_changed(icon)
            finally:
                self._changing = False
        
        threading.Thread(target=change_in_thread, daemon=True).start()
    
    def _on_save_current(self, icon, item):
        """Handle 'Save Current Wallpaper' menu item."""
        logger.info("User requested save current wallpaper")
        threading.Thread(
            target=self.manager.save_current_wallpaper,
            daemon=True
        ).start()
    
    def _on_open_settings(self, icon, item):
        """Open settings folder in explorer."""
        import subprocess
        try:
            subprocess.Popen(f'explorer "{self.config.config_path.parent}"')
        except Exception as e:
            logger.error(f"Failed to open settings: {e}")
    
    def _on_open_gui_settings(self, icon, item):
        """Launch the settings window - as a self-relaunch if frozen (.exe), or as
        a separate script process during development."""
        import subprocess
        import sys
        try:
            if getattr(sys, 'frozen', False):
                # Running as a bundled .exe - relaunch self with --settings flag
                subprocess.Popen([sys.executable, '--settings'])
            else:
                # Dev mode - launch the script directly via pythonw (no console flash)
                gui_path = Path(__file__).parent / 'settings_gui.py'
                exe = sys.executable
                pythonw = exe.replace('python.exe', 'pythonw.exe')
                interpreter = pythonw if Path(pythonw).exists() else exe
                subprocess.Popen([interpreter, str(gui_path)])
            logger.info("Launched settings GUI")
        except Exception as e:
            logger.error(f"Failed to launch settings GUI: {e}")
    
    def _on_open_saved(self, icon, item):
        """Open saved images folder in explorer."""
        import subprocess
        try:
            subprocess.Popen(f'explorer "{self.config.saved_images_dir}"')
        except Exception as e:
            logger.error(f"Failed to open saved images: {e}")
    
    def _on_view_log(self, icon, item):
        """Open log file in Notepad."""
        import subprocess
        import os
        try:
            log_path = Path(os.getenv('APPDATA')) / 'RedditWallpaperChanger' / 'logs' / 'wallpaper_changer.log'
            if log_path.exists():
                subprocess.Popen(f'notepad "{log_path}"')
            else:
                logger.error(f"Log file not found: {log_path}")
        except Exception as e:
            logger.error(f"Failed to open log file: {e}")
    
    def _on_quit(self, icon, item):
        """Handle quit menu item."""
        logger.info("User quit the application")
        self.running = False
        icon.stop()
    
    def _update_icon_and_menu(self, icon):
        """Update tray icon and tooltip after wallpaper changes."""
        try:
            icon.icon = self.create_icon_from_wallpaper()
            icon.title = self.get_tooltip()
            icon.update_menu()
            logger.debug("Updated tray icon and tooltip")
        except Exception as e:
            logger.error(f"Failed to update icon: {e}")
    
    def _notify_wallpaper_changed(self, icon):
        """Show a toast notification with the new wallpaper's info."""
        try:
            image_info = self.manager.state.get('last_image_info', {})
            title = image_info.get('title', 'New wallpaper')[:60]
            subreddit = image_info.get('subreddit', 'Unknown')
            icon.notify(title, f"r/{subreddit}")
        except Exception as e:
            # Balloon notifications aren't supported on all platforms/backends -
            # this should never break the wallpaper change itself.
            logger.debug(f"Failed to show notification: {e}")
    
    def rotation_loop(self):
        """Background thread for wallpaper rotation."""
        logger.info("Starting rotation loop")
        
        if self.config.get('app.check_on_startup', False):
            logger.info("Checking on startup")
            self.manager.set_random_wallpaper()
        
        while self.running:
            try:
                self.config.load()  # Pick up changes saved from the Settings GUI
                
                if self.manager.should_rotate():
                    logger.info("Time to rotate wallpaper")
                    if self.manager.set_random_wallpaper():
                        self.manager.cleanup_old_images()
                        self._icon_cache = None  # Invalidate cache on rotation
                        
                        if self.icon:
                            self._update_icon_and_menu(self.icon)
                            self._notify_wallpaper_changed(self.icon)
                
                time.sleep(60)
            
            except Exception as e:
                logger.error(f"Error in rotation loop: {e}")
                time.sleep(60)
    
    def run(self):
        """Start the system tray application."""
        logger.info("Starting system tray application")
        
        self.rotation_thread = threading.Thread(
            target=self.rotation_loop,
            daemon=True
        )
        self.rotation_thread.start()
        
        icon = pystray.Icon(
            name="reddit-wallpaper-changer",
            icon=self.create_icon_from_wallpaper(),
            title=self.get_tooltip(),
            menu=self.get_menu()
        )
        
        self.icon = icon
        logger.info("System tray icon created and running")
        icon.run()
