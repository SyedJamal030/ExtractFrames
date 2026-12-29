import os
import tempfile
import unittest

from streaming import config
from streaming.channels import links, store
from streaming.channels.links import ChannelError, normalize_url
from streaming.channels.model import DEFAULT_CHANNELS
from streaming.channels.store import ChannelStore


class NormalizeTest(unittest.TestCase):
    def test_youtube_forms_are_one_link(self) -> None:
        for url in (
            "https://youtu.be/t3fvgmDDmdc?si=abc",
            "https://www.youtube.com/watch?v=t3fvgmDDmdc&t=5",
            "http://m.youtube.com/live/t3fvgmDDmdc",
            " https://YouTube.com/embed/t3fvgmDDmdc ",
        ):
            self.assertEqual(normalize_url(url), "https://youtu.be/t3fvgmDDmdc", url)

    def test_other_sources_are_kept(self) -> None:
        self.assertEqual(
            normalize_url("HTTPS://Example.COM/Live/a.m3u8?k=V#x"),
            "https://example.com/Live/a.m3u8?k=V",
        )

    def test_not_a_web_link(self) -> None:
        for url in (
            "",
            "youtu.be/t3fvgmDDmdc",
            "rtsp://host/a",
            "https://a b",
            "http://[bad",
        ):
            with self.assertRaises(ChannelError, msg=url):
                normalize_url(url)


class StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "channels.db")
        self.store = ChannelStore(self.path)

    def names(self) -> list[str]:
        return [c.name for c in ChannelStore(self.path).load()]  # as after a restart

    def test_first_run_has_the_defaults(self) -> None:
        self.assertEqual(self.store.load(), DEFAULT_CHANNELS)

    def test_add_edit_delete_survive_a_restart(self) -> None:
        self.store.add("Dunya News", "https://example.com/live.m3u8")
        added = self.store.load()[-1]
        self.assertEqual(
            (added.folder, added.prefix, added.icon),
            ("dunya_news", "DUNYA_NEWS", config.APP_ICON),
        )
        self.store.update(added.id, "Dunya", "https://example.com/new.m3u8")
        edited = self.store.load()[-1]
        self.assertEqual((edited.name, edited.folder), ("Dunya", "dunya_news"))
        self.store.delete(1)
        self.assertEqual(self.names(), ["ARY News", "Samaa News", "Aaj News", "Dunya"])

    def test_no_duplicates(self) -> None:
        geo = DEFAULT_CHANNELS[0]
        for name, url in (
            ("geo news", "https://example.com/a"),
            ("New", geo.url),
            ("New", "https://www.youtube.com/watch?v=t3fvgmDDmdc"),
        ):
            with self.assertRaises(ChannelError, msg=(name, url)):
                self.store.add(name, url)
        with self.assertRaises(ChannelError):
            self.store.update(2, "ARY News", geo.url)
        with self.assertRaises(ChannelError):  # the database refuses too
            self.store._write("UPDATE channels SET url = ? WHERE id = 2", (geo.url,))
        self.assertEqual(len(self.names()), 4)

    def test_folder_names(self) -> None:
        self.assertEqual(links.folder_name("Geo!", {"geo"}), "geo_2")
        self.assertEqual(links.folder_name("Others", set()), "others_2")
        self.assertEqual(links.folder_name("CON", set()), "con_2")
        self.assertEqual(links.folder_name("\u062c\u06cc\u0648", set()), "channel")

    def test_reset_restores_the_defaults(self) -> None:
        self.store.add("Extra", "https://example.com/a")
        self.store.update(1, "Changed", "https://example.com/b")
        self.store.reset()
        self.assertEqual(self.store.load(), DEFAULT_CHANNELS)
        self.store.add("Extra", "https://example.com/a")
        self.assertGreater(self.store.load()[-1].id, 4)

    def test_deleting_everything_brings_the_defaults_back(self) -> None:
        for channel in self.store.load():
            self.store.delete(channel.id)
        self.assertEqual(self.store.load(), DEFAULT_CHANNELS)

    def test_damaged_file_is_kept_aside(self) -> None:
        with open(self.path, "wb") as file:
            file.write(b"not a database" * 100)
        with self.assertLogs(store.log, "ERROR"):
            self.assertEqual(self.store.load(), DEFAULT_CHANNELS)
        with open(self.store.backup, "rb") as file:
            self.assertTrue(file.read().startswith(b"not a database"))


if __name__ == "__main__":
    unittest.main()
