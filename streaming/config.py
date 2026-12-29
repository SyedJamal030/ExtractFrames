"""Settings and paths."""

import os
from typing import Any

# Application
APP_TITLE = "Capture YouTube Stream"
APP_ICON = "assets/icons/AppIcon.png"

# Paths
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(PROJECT_DIR, "channels.db")
DEFAULT_CHANNELS_FILE = os.path.join(
    PROJECT_DIR, "streaming", "channels", "default_channels.json"
)
ICON_FOLDER = "assets/channel_icons"

# Window and timing
WINDOW_WIDTH = 865
MESSAGE_MS = 5000
HEALTH_MS = 5000  # how often the stream is checked
STALL_CHECKS = 4  # checks in a row without progress before reloading
EXIT_TIMEOUT_MS = 10000  # longest wait for VLC to stop on Exit

# Saved images
FOLDER_NAME = "saved_images"  # created inside a folder picked by the user
BASE_DIR = os.environ.get("EXTRACT_FRAMES_BASE_DIR", FOLDER_NAME)
README_NAME = "ReadMe.md"
README_TEXT = (
    "# Automated capture folder.\n"
    "### Files here are written by the app; moving or renaming them may affect counts."
)
OTHERS_FOLDER = "others"  # for links that are not a saved channel
OTHERS_PREFIX = "Others"

# yt-dlp
YDL_OPTS: dict[str, Any] = {
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "extract_flat": "in_playlist",
    "format": "best[ext=mp4]/bestvideo[ext=mp4]/best",
    "format_sort": ["res:480", "+height", "+fps"],
    "extractor_args": {
        "youtube": {"player_client": ["web_safari", "web_embedded", "-tv_downgraded"]},
    },
}
