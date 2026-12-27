"""Channels, paths and yt-dlp options."""
from dataclasses import dataclass
from typing import Any

APP_TITLE = "Capture YouTube Stream"
APP_ICON = "assets/icons/app_icn.png"
WINDOW_WIDTH = 865  # startup width; the height makes the video area 16:9
MESSAGE_MS = 5000
HEALTH_MS = 5000  # how often the stream is checked
STALL_CHECKS = 4  # checks in a row without progress before reloading
EXIT_TIMEOUT_MS = 10000  # longest wait for VLC to stop on Exit
BASE_DIR = "saved_images"
README_NAME = "Read Me.txt"
README_TEXT = (
    "# Do not edit or delete this folder. This folder was automatically generated.\n"
    "# Any change, no matter how slight, may corrupt this folder beyond repair."
)
OTHERS_FOLDER = "others"
OTHERS_PREFIX = "Others"

YDL_OPTS: dict[str, Any] = {
    "quiet": True,
    "no_warnings": True,
    "format": "best[ext=mp4]/bestvideo[ext=mp4]/best",
    "format_sort": ["res:480", "+height", "+fps"],
    "extractor_args": {
        "youtube": {"player_client": ["web_safari", "web_embedded", "-tv_downgraded"]},
    },
}


@dataclass(frozen=True)
class Channel:
    label: str
    url: str
    folder: str
    prefix: str
    icon: str


# Order here is the button order in the window.
CHANNELS: tuple[Channel, ...] = (
    Channel(" Geo News", "https://youtu.be/t3fvgmDDmdc", "geo", "GEO", "assets/icons/geo_icn.png"),
    Channel(" ARY News", "https://youtu.be/5FW9ZVMR_7M", "ary", "ARY", "assets/icons/ary_icn.png"),
    Channel(" Samaa News", "https://youtu.be/aiod9yHW7kU", "samaa", "SAMAA", "assets/icons/samaa_icn.png"),
    Channel(" Aaj News", "https://youtu.be/gndJHsQ5zR4", "aaj", "AAJ", "assets/icons/aaj_icn.png"),
)


def channel_for(url: str) -> Channel | None:
    return next((c for c in CHANNELS if c.url == url), None)


def name_for(url: str) -> str:
    """Name shown to the user."""
    channel = channel_for(url)
    return channel.label.strip() if channel else "Custom link"


def folder_for(url: str) -> str:
    channel = channel_for(url)
    return channel.folder if channel else OTHERS_FOLDER


def prefix_for(url: str) -> str:
    channel = channel_for(url)
    return channel.prefix if channel else OTHERS_PREFIX
