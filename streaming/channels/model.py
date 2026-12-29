"""The channel record, the defaults and the list in use."""

import json
from dataclasses import dataclass

from .. import config


@dataclass(frozen=True)
class Channel:
    name: str
    url: str
    folder: str
    prefix: str
    icon: str
    id: int = 0


def _read_defaults() -> tuple[Channel, ...]:
    with open(config.DEFAULT_CHANNELS_FILE, encoding="utf-8") as file:
        return tuple(Channel(**item) for item in json.load(file))


# Loaded on first run, after Reset, and when no channels are left.
DEFAULT_CHANNELS = _read_defaults()


class ChannelList:
    """The channels in use, in button order; one instance is shared by the windows."""

    def __init__(self, items: tuple[Channel, ...] = DEFAULT_CHANNELS) -> None:
        self.items = items

    def channel_for(self, url: str) -> Channel | None:
        return next((c for c in self.items if c.url == url), None)

    def name_for(self, url: str) -> str:
        """Name shown to the user."""
        channel = self.channel_for(url)
        return channel.name if channel else "Custom link"

    def folder_for(self, url: str) -> str:
        channel = self.channel_for(url)
        return channel.folder if channel else config.OTHERS_FOLDER

    def prefix_for(self, url: str) -> str:
        channel = self.channel_for(url)
        return channel.prefix if channel else config.OTHERS_PREFIX
