import os
import unittest

from streaming import config
from streaming.channels.model import ChannelList

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ConfigTest(unittest.TestCase):
    def test_known_channel(self) -> None:
        url = ChannelList().items[0].url
        self.assertEqual((ChannelList().folder_for(url), ChannelList().prefix_for(url)), ("geo", "GEO"))

    def test_other_url(self) -> None:
        url = "https://youtu.be/unknown"
        self.assertEqual((ChannelList().folder_for(url), ChannelList().prefix_for(url)), ("others", "Others"))

    def test_icons_exist(self) -> None:
        for icon in [config.APP_ICON] + [c.icon for c in ChannelList().items]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, icon)), icon)


if __name__ == "__main__":
    unittest.main()
