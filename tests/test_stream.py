import unittest
from threading import Event
from unittest import mock

from PyQt5 import QtCore

from streaming import stream

app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])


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


class StreamLoaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.release = {"a": Event(), "b": Event()}

        def resolve(url: str) -> str:
            self.release[url].wait(5)
            if url == "bad":
                raise stream.StreamError("boom")
            return f"stream-{url}"

        patcher = mock.patch.object(stream, "resolve_stream_url", resolve)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.loader = stream.StreamLoader()
        self.loaded: list[tuple[str, str]] = []
        self.failed: list[str] = []
        self.loader.loaded.connect(lambda url, found: self.loaded.append((url, found)))
        self.loader.failed.connect(self.failed.append)

    def finish(self, url: str, thread) -> None:
        self.release[url].set()
        thread.join(5)
        app.processEvents()

    def test_only_latest_reports(self) -> None:
        first = self.loader.load("a")
        second = self.loader.load("b")
        self.finish("b", second)
        self.finish("a", first)  # older lookup finishes last
        self.assertEqual(self.loaded, [("b", "stream-b")])
        self.assertIsNone(self.loader.pending)

    def test_cancel(self) -> None:
        thread = self.loader.load("a")
        self.loader.cancel()
        self.finish("a", thread)
        self.assertEqual((self.loaded, self.failed), ([], []))

    def test_failure(self) -> None:
        self.release["bad"] = Event()
        with self.assertLogs(stream.log, "ERROR"):
            self.finish("bad", self.loader.load("bad"))
        self.assertEqual((self.loaded, self.failed), ([], ["bad"]))


if __name__ == "__main__":
    unittest.main()
