import os
import unittest
from unittest import mock

from PyQt5 import QtWidgets
from PyQt5.QtTest import QTest

from streaming import capture, config, stream, ui
from streaming.ui import LiveStreamGui

GEO, ARY = config.CHANNELS[0].url, config.CHANNELS[1].url


class NowWorker:
    """Stands in for Worker: runs each job at once, or holds it until release()."""

    def __init__(self, parent: object = None) -> None:
        self.hold = False
        self.jobs: list = []

    @property
    def busy(self) -> bool:
        return bool(self.jobs)

    def run(self, job, done) -> None:
        self.jobs.append((job, done))
        if not self.hold:
            self.release()

    def release(self) -> None:
        while self.jobs:
            job, done = self.jobs.pop(0)
            result = job()
            done(result)


class SwitchTest(unittest.TestCase):
    def setUp(self) -> None:
        for patcher in (
            mock.patch.object(stream, "Thread"),
            mock.patch.object(capture, "CaptureThread"),
            mock.patch.object(ui, "Worker", NowWorker),
            mock.patch.object(QtWidgets.QApplication, "quit"),
        ):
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

    def assert_video_16_9(self) -> None:
        frame = self.gui.vidFrame.size()
        self.assertAlmostEqual(frame.width() / frame.height(), 16 / 9, delta=0.01)

    def show_on_screen(self, max_height: int) -> None:
        with mock.patch.object(self.gui, "_max_height", return_value=max_height):
            self.gui.show()
            QTest.qWait(50)  # the second sizing pass runs after show

    def test_video_area_opens_at_16_9(self) -> None:
        self.show_on_screen(2000)
        self.assertEqual(self.gui.width(), config.WINDOW_WIDTH)
        self.assert_video_16_9()

    def test_video_area_survives_a_late_layout_change(self) -> None:
        with mock.patch.object(self.gui, "_max_height", return_value=2000):
            self.gui.show()
            # Something below the video grows 6 px after the window appears
            bar = self.gui.statusbar
            bar.setMinimumHeight(bar.height() + 6)
            QTest.qWait(50)
        self.assert_video_16_9()

    def test_window_fits_a_short_screen(self) -> None:
        self.show_on_screen(690)
        self.assertLessEqual(self.gui.height(), 690)
        self.assert_video_16_9()

    def test_size_set_by_hand_is_kept(self) -> None:
        self.show_on_screen(2000)
        self.gui.resize(1000, 700)
        self.gui.hide()
        self.gui.show()
        self.assertEqual((self.gui.width(), self.gui.height()), (1000, 700))

    def test_picked_folder_beats_default_location(self) -> None:
        with mock.patch.object(config, "BASE_DIR", os.path.abspath("elsewhere")), \
             mock.patch.object(ui.QFileDialog, "getExistingDirectory", return_value="picked"), \
             mock.patch.object(capture, "ensure_folders"):
            self.gui.choose_directory()
        self.assertEqual(self.gui.user_dir, os.path.join("picked", "saved_images"))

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
        self.assertEqual((folder, prefix), (os.path.join("saved_images", "ary"), "ARY"))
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
        self.assertEqual(
            self.message(), "Couldn't load Custom link. Geo News is still playing."
        )

    def test_switch_clears_unused_link(self) -> None:
        self.gui.txt_link.setText("half typed")
        self.gui.play(GEO)
        self.assertEqual(self.gui.txt_link.text(), "")

    def test_playback_failure_can_be_retried(self) -> None:
        self.gui.player.play_url.return_value = False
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

    def check(self, state: str, position: int, times: int = 1) -> None:
        self.gui.player.status.return_value = (state, position)
        for _ in range(times):
            self.gui._check_stream()

    def test_dead_stream_reloads_and_keeps_capturing(self) -> None:
        self.capture_on_geo()
        self.check("ended", 0, config.STALL_CHECKS)
        self.assertEqual(self.gui.loader.pending, GEO)
        self.assertEqual(
            self.message(), "Reconnecting to Geo News... Capture is still on."
        )
        self.finish()
        self.gui._capture_thread.stop.assert_not_called()
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.check("playing", 100)
        self.assertEqual(self.message(), "Capturing Geo News...")

    def test_stalled_stream_reloads(self) -> None:
        self.capture_on_geo()
        self.check("playing", 100)
        self.check("playing", 100, config.STALL_CHECKS)
        self.assertEqual(self.gui.loader.pending, GEO)

    def test_moving_or_untimed_video_is_left_alone(self) -> None:
        self.capture_on_geo()
        self.check("playing", -1, config.STALL_CHECKS + 2)
        for position in range(100, 1000, 100):
            self.check("playing", position)
        self.assertIsNone(self.gui.loader.pending)

    def test_failed_reconnect_tries_again(self) -> None:
        self.capture_on_geo()
        self.check("ended", 0, config.STALL_CHECKS)
        self.finish(ok=False)
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.check("ended", 0, config.STALL_CHECKS)
        self.assertEqual(self.gui.loader.pending, GEO)

    def test_start_waits_until_vlc_has_the_video(self) -> None:
        self.gui.worker.hold = True
        self.gui.play(GEO)
        self.finish()
        self.gui.play(GEO)
        self.assertEqual(self.message(), "Still loading Geo News...")
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.gui.worker.release()
        self.assertTrue(self.gui.btn_start.isEnabled())

    def test_exit_stops_capture_and_player(self) -> None:
        self.capture_on_geo()
        self.gui.close()
        self.gui._capture_thread.stop.assert_called()
        self.gui.player.stop.assert_called_once()
        self.assertFalse(self.gui.duration_timer.isActive())


if __name__ == "__main__":
    unittest.main()
