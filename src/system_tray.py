import logging
import threading
import time
from datetime import datetime
from typing import Callable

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
    
    def create_icon(self) -> Image.Image:
        """
        Create a simple icon for the system tray.
        
        Returns:
            PIL Image object
        """
        # Create a simple 64x64 icon
        img = Image.new('RGB', (64, 64), color='blue')
        draw = ImageDraw.Draw(img)
        
        # Draw a simple frame
        draw.rectangle([8, 8, 56, 56], outline='white', width=2)
        draw.text((20, 25), "WP", fill='white')
        
        return img
    
    def get_menu(self):
        """Build the context menu."""
        status = "Not initialized"
        
        if self.manager.state.get('last_wallpaper_set'):
            last_set = self.manager.state['last_wallpaper_set']
            count = self.manager.state['rotation_count']
            status = f"Rotations: {count}"
        
        return pystray.Menu(
            pystray.MenuItem(
                f"Reddit Wallpaper Changer",
                pystray.Menu(),
                enabled=False
            ),
            pystray.MenuItem("-", None),
            pystray.MenuItem(
                "Change Wallpaper Now",
                self._on_change_now,
                default=False
            ),
            pystray.MenuItem(
                "Save Current Wallpaper",
                self._on_save_current,
                default=False
            ),
            pystray.MenuItem(
                "Open Settings Folder",
                self._on_open_settings,
                default=False
            ),
            pystray.MenuItem(
                "Open Saved Images",
                self._on_open_saved,
                default=False
            ),
            pystray.MenuItem("-", None),
            pystray.MenuItem(
                f"Status: {status}",
                pystray.Menu(),
                enabled=False
            ),
            pystray.MenuItem(
                "Quit",
                self._on_quit,
                default=False
            ),
        )
    
    def _on_change_now(self, icon, item):
        """Handle 'Change Wallpaper Now' menu item."""
        logger.info("User requested wallpaper change")
        threading.Thread(target=self.manager.set_random_wallpaper, daemon=True).start()
    
    def _on_save_current(self, icon, item):
        """Handle 'Save Current Wallpaper' menu item."""
        logger.info("User requested save current wallpaper")
        if self.manager.save_current_wallpaper():
            # Update menu
            self.icon.update_menu()
        else:
            logger.error("Failed to save wallpaper")
    
    def _on_open_settings(self, icon, item):
        """Open settings folder in explorer."""
        logger.info("Opening settings folder")
        import subprocess
        try:
            subprocess.Popen(f'explorer "{self.config.config_path.parent}"')
        except Exception as e:
            logger.error(f"Failed to open settings: {e}")
    
    def _on_open_saved(self, icon, item):
        """Open saved images folder in explorer."""
        logger.info("Opening saved images folder")
        import subprocess
        try:
            subprocess.Popen(f'explorer "{self.config.saved_images_dir}"')
        except Exception as e:
            logger.error(f"Failed to open saved images: {e}")
    
    def _on_quit(self, icon, item):
        """Handle quit menu item."""
        logger.info("User quit the application")
        self.running = False
        icon.stop()
    
    def rotation_loop(self):
        """Background thread for wallpaper rotation."""
        logger.info("Starting rotation loop")
        
        # Check on startup if configured
        if self.config.get('app.check_on_startup', False):
            logger.info("Checking on startup")
            self.manager.set_random_wallpaper()
        
        while self.running:
            try:
                if self.manager.should_rotate():
                    logger.info("Time to rotate wallpaper")
                    self.manager.set_random_wallpaper()
                    self.manager.cleanup_old_images()
                    
                    # Update menu to show new status
                    if self.icon:
                        self.icon.update_menu()
                
                # Check every minute if rotation is due
                time.sleep(60)
            
            except Exception as e:
                logger.error(f"Error in rotation loop: {e}")
                time.sleep(60)
    
    def run(self):
        """Start the system tray application."""
        logger.info("Starting system tray application")
        
        # Start rotation thread
        self.rotation_thread = threading.Thread(
            target=self.rotation_loop,
            daemon=True
        )
        self.rotation_thread.start()
        
        # Create and show icon
        icon = pystray.Icon(
            name="reddit-wallpaper-changer",
            icon=self.create_icon(),
            title="Reddit Wallpaper Changer",
            menu=self.get_menu()
        )
        
        self.icon = icon
        
        logger.info("System tray icon created and running")
        icon.run()
