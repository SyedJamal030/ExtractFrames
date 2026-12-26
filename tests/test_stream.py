import unittest
from unittest import mock

from streaming import stream


class PickUrlTest(unittest.TestCase):
    def test_direct_url(self) -> None:
        self.assertEqual(stream.pick_url({"url": "a"}), "a")

    def test_requested_formats(self) -> None:
        self.assertEqual(stream.pick_url({"requested_formats": [{"url": "v"}]}), "v")

    def test_nothing(self) -> None:
        self.assertIsNone(stream.pick_url({}))


class ResolveTest(unittest.TestCase):
    def resolve(self, **extract: object) -> str:
        with mock.patch.object(stream.yt_dlp, "YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info = mock.Mock(**extract)
            return stream.resolve_stream_url("u")

    def test_success(self) -> None:
        self.assertEqual(self.resolve(return_value={"url": "a"}), "a")

    def test_extractor_error(self) -> None:
        with self.assertRaises(stream.StreamError):
            self.resolve(side_effect=RuntimeError("boom"))

    def test_no_url(self) -> None:
        with self.assertRaises(stream.StreamError):
            self.resolve(return_value={})


if __name__ == "__main__":
    unittest.main()
