#!/usr/bin/env python3
"""
Reddit Wallpaper Changer
A configurable Windows wallpaper changer that downloads images from Reddit.
"""

import logging
import sys
import os
from pathlib import Path

# Import modules
from config_manager import ConfigManager
from reddit_handler import RedditHandler
from wallpaper_manager import WallpaperManager
from system_tray import SystemTrayApp


# Configure logging
def setup_logging(log_level: str = "INFO"):
    """Set up application logging."""
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter(log_format))
    
    # File handler (log to AppData)
    if os.name == 'nt':
        log_dir = Path(os.getenv('APPDATA')) / 'RedditWallpaperChanger' / 'logs'
    else:
        log_dir = Path.home() / '.config' / 'reddit-wallpaper-changer' / 'logs'
    
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / 'wallpaper_changer.log'
    
    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(logging.Formatter(log_format))
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level))
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    
    return logging.getLogger(__name__)





def main():
    """Main application entry point."""
    # If launched with --settings, open the settings window instead of the tray app.
    # This lets a single bundled .exe serve both roles (see system_tray.py).
    if '--settings' in sys.argv:
        import tkinter as tk
        from settings_gui import SettingsWindow
        root = tk.Tk()
        SettingsWindow(root)
        root.mainloop()
        return
    
    # Setup logging
    logger = setup_logging()
    logger.info("Starting Reddit Wallpaper Changer (RSS Mode - No Authentication Needed)")
    
    try:
        # Load configuration
        config_manager = ConfigManager()
        logger.info(f"Config location: {config_manager.config_path}")
        
        # Initialize Reddit RSS handler (no authentication needed)
        reddit_handler = RedditHandler()
        logger.info("Reddit RSS handler initialized (no authentication required)")
        
        # Initialize wallpaper manager
        wallpaper_manager = WallpaperManager(config_manager, reddit_handler)
        
        # Initialize and run system tray app
        tray_app = SystemTrayApp(wallpaper_manager, config_manager)
        logger.info("Launching system tray application")
        tray_app.run()
    
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        print(f"FATAL ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
