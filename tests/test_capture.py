import os
import tempfile
import time
import unittest

from streaming import config
from streaming.channels.model import ChannelList
from streaming.media import capture


class HelpersTest(unittest.TestCase):
    def test_format_duration(self) -> None:
        self.assertEqual(capture.format_duration(0), "00:00:00")
        self.assertEqual(capture.format_duration(3661), "01:01:01")

    def test_channel_dir(self) -> None:
        self.assertEqual(
            capture.channel_dir("root", ChannelList(), ChannelList().items[2].url),
            os.path.join("root", "samaa"),
        )

    def test_image_path(self) -> None:
        when = time.struct_time((2026, 1, 2, 3, 4, 5, 0, 0, -1))
        self.assertEqual(
            capture.image_path("d", "GEO", when),
            os.path.join("d", "IMG_GEO_2026-01-02 at 03.04.05.jpg"),
        )

    def test_ensure_folders_keeps_readme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "saved_images")
            capture.ensure_folders(root, ChannelList())
            readme = os.path.join(root, config.README_NAME)
            with open(readme, "w", encoding="utf-8") as file:
                file.write("mine")
            capture.ensure_folders(root, ChannelList())
            with open(readme, encoding="utf-8") as file:
                self.assertEqual(file.read(), "mine")
            for folder in ("geo", "ary", "samaa", "aaj", "others"):
                self.assertTrue(os.path.isdir(os.path.join(root, folder)))


class CaptureThreadTest(unittest.TestCase):
    def run_once(self, saved: bool = True, fail: bool = False) -> list[int]:
        def snapshot(path: str) -> bool:
            thread.stop()
            if fail:
                raise RuntimeError("boom")
            return saved

        counts: list[int] = []
        thread = capture.CaptureThread(snapshot, 0.01, 4, "d", "GEO")
        thread.captured.connect(counts.append)
        thread.run()
        return counts

    def test_counts_up(self) -> None:
        self.assertEqual(self.run_once(), [5])

    def test_failed_snapshot_is_not_counted(self) -> None:
        with self.assertLogs(capture.log, "WARNING"):
            self.assertEqual(self.run_once(saved=False), [])

    def test_snapshot_error_is_logged(self) -> None:
        with self.assertLogs(capture.log, "ERROR"):
            self.assertEqual(self.run_once(fail=True), [])


if __name__ == "__main__":
    unittest.main()
