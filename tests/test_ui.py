import unittest
from unittest import mock

from PyQt5.QtTest import QTest

from streaming import capture, config, stream
from streaming.ui import LiveStreamGui

GEO, ARY = config.CHANNELS[0].url, config.CHANNELS[1].url


class SwitchTest(unittest.TestCase):
    def setUp(self) -> None:
        # No real lookups or capture threads; the player is a fake
        for target, name in ((stream, "Thread"), (capture, "CaptureThread"),
                             (capture, "DurationThread")):
            patcher = mock.patch.object(target, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.gui = LiveStreamGui(mock.MagicMock())
        self.addCleanup(self.gui.close)

    def finish(self, ok: bool = True) -> None:
        loader = self.gui.loader
        loader._deliver(loader._request, loader.pending, "stream" if ok else "")

    def capture_on_geo(self) -> None:
        self.gui.play(GEO)
        self.finish()
        self.gui.start_capture()

    def message(self) -> str:
        return self.gui.statusbar.currentMessage()

    def test_switch_stops_capture(self) -> None:
        self.capture_on_geo()
        thread = self.gui._capture_thread
        self.gui.play(ARY)
        thread.stop.assert_called_once()
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.assertFalse(self.gui.btn_stop.isEnabled())
        self.assertEqual(self.message(), "Capture stopped. Loading ARY News...")

    def test_new_capture_uses_new_channel(self) -> None:
        self.capture_on_geo()
        self.gui.play(ARY)
        self.finish()
        self.gui.start_capture()
        folder, prefix = capture.CaptureThread.call_args.args[-2:]
        self.assertEqual((folder, prefix), ("saved_images/ary/", "ARY"))
        self.assertFalse(self.gui.btn_start.isEnabled())

    def test_same_channel_keeps_capturing(self) -> None:
        self.capture_on_geo()
        self.gui.play(GEO)
        self.gui._capture_thread.stop.assert_not_called()
        self.assertFalse(self.gui.btn_start.isEnabled())

    def test_back_to_playing_channel(self) -> None:
        self.gui.play(GEO)
        self.finish()
        self.gui.play(ARY)
        self.gui.play(GEO)
        self.assertIsNone(self.gui.loader.pending)
        self.assertTrue(self.gui.btn_start.isEnabled())

    def test_failed_load_keeps_old_video_and_link(self) -> None:
        self.gui.play(GEO)
        self.finish()
        self.gui.txt_link.setText("bad")
        self.gui.play("bad")
        self.finish(ok=False)
        self.assertEqual(self.gui.txt_link.text(), "bad")
        self.assertTrue(self.gui.btn_start.isEnabled())
        self.assertEqual(self.message(), "Couldn't load Custom link. Geo News is still playing.")

    def test_switch_clears_unused_link(self) -> None:
        self.gui.txt_link.setText("half typed")
        self.gui.play(GEO)
        self.assertEqual(self.gui.txt_link.text(), "")

    def test_playback_failure_can_be_retried(self) -> None:
        self.gui.player.play.return_value = False
        self.gui.play(GEO)
        self.finish()
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.gui.play(GEO)
        self.assertEqual(self.gui.loader.pending, GEO)

    def expire(self, action) -> None:
        """Run an action and wait for its short message to time out."""
        with mock.patch.object(config, "MESSAGE_MS", 10):
            action()
        QTest.qWait(200)

    def test_short_message_returns_to_capturing(self) -> None:
        self.capture_on_geo()
        self.expire(lambda: self.gui.play(GEO))
        self.assertEqual(self.message(), "Capturing Geo News...")

    def test_short_message_returns_to_loading(self) -> None:
        self.gui.play(GEO)
        self.expire(lambda: self.gui.play(GEO))
        self.assertEqual(self.message(), "Loading Geo News...")

    def test_short_message_clears_when_idle(self) -> None:
        self.capture_on_geo()
        self.expire(self.gui.stop_capture)
        self.assertEqual(self.message(), "")

    def test_error_stays(self) -> None:
        self.gui.play("bad")
        self.expire(lambda: self.finish(ok=False))
        self.assertTrue(self.message().startswith("Couldn't load"))


if __name__ == "__main__":
    unittest.main()
