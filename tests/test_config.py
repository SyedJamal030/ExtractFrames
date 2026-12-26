import os
import unittest

from streaming import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ConfigTest(unittest.TestCase):
    def test_known_channel(self) -> None:
        url = config.CHANNELS[0].url
        self.assertEqual((config.folder_for(url), config.prefix_for(url)), ("geo", "GEO"))

    def test_other_url(self) -> None:
        url = "https://youtu.be/unknown"
        self.assertEqual((config.folder_for(url), config.prefix_for(url)), ("others", "Others"))

    def test_icons_exist(self) -> None:
        for icon in [config.APP_ICON] + [c.icon for c in config.CHANNELS]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, icon)), icon)


if __name__ == "__main__":
    unittest.main()
