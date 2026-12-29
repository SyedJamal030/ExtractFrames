import os
import tempfile
import unittest
from unittest import mock

from PyQt5 import QtWidgets
from PyQt5.QtTest import QTest

from streaming import config, loader
from streaming.channels.model import DEFAULT_CHANNELS
from streaming.channels.store import ChannelStore
from streaming.media import capture
from streaming.ui import window
from streaming.ui.form import ChannelForm
from streaming.ui.window import LiveStreamGui

GEO, ARY = DEFAULT_CHANNELS[0].url, DEFAULT_CHANNELS[1].url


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
            mock.patch.object(loader, "Thread"),
            mock.patch.object(capture, "CaptureThread"),
            mock.patch.object(window, "Worker", NowWorker),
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
             mock.patch.object(window.QFileDialog, "getExistingDirectory", return_value="picked"), \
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

    def panel_title(self) -> str:
        """The panel's title, or "" while the video is showing."""
        if self.gui.video_stack.currentWidget() is not self.gui.message_panel:
            return ""
        return self.gui.message_panel.lbl_title.text()

    def test_failed_first_load_shows_the_panel(self) -> None:
        self.gui.play(GEO)
        self.finish(ok=False)
        self.assertEqual(self.panel_title(), "Couldn't load Geo News")
        self.gui.play(ARY)
        self.assertEqual(self.panel_title(), "Loading ARY News...")
        self.finish()
        self.assertEqual(self.panel_title(), "")

    def test_failed_load_leaves_a_playing_video_uncovered(self) -> None:
        self.gui.play(GEO)
        self.finish()
        self.gui.play(ARY)
        self.assertEqual(self.panel_title(), "Loading ARY News...")
        self.finish(ok=False)
        self.assertEqual(self.panel_title(), "")

    def test_cancelling_a_load_brings_the_video_back(self) -> None:
        self.gui.play(GEO)
        self.finish()
        self.gui.play(ARY)
        self.gui.play(GEO)
        self.assertEqual(self.panel_title(), "")

    def test_vlc_failure_shows_the_panel(self) -> None:
        self.gui.player.play_url.return_value = False
        self.gui.play(GEO)
        self.finish()
        self.assertEqual(self.panel_title(), "Unable to play Geo News")

    def test_failed_reconnect_shows_the_panel_until_video_moves(self) -> None:
        self.capture_on_geo()
        self.check("ended", 0, config.STALL_CHECKS)
        self.assertEqual(self.panel_title(), "Reconnecting to Geo News...")
        self.finish(ok=False)
        self.assertEqual(self.panel_title(), "Couldn't reconnect to Geo News")
        self.check("playing", 100)
        self.assertEqual(self.panel_title(), "")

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


class ManageChannelsTest(unittest.TestCase):
    setUp_window = SwitchTest.setUp
    finish = SwitchTest.finish
    message = SwitchTest.message
    show_on_screen = SwitchTest.show_on_screen
    assert_video_16_9 = SwitchTest.assert_video_16_9

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patcher in (
            mock.patch.object(capture, "ensure_folders"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.setUp_window()
        self.gui.store = self.store = ChannelStore(os.path.join(folder.name, "c.db"))

    def play_geo(self) -> None:
        self.gui.play(GEO)
        self.finish()

    def test_manage_is_locked_while_capturing(self) -> None:
        self.play_geo()
        self.gui.start_capture()
        self.assertFalse(self.gui.btn_manage.isEnabled())
        self.gui.stop_capture()
        self.assertTrue(self.gui.btn_manage.isEnabled())

    def test_deleting_the_playing_channel_stops_everything(self) -> None:
        self.play_geo()
        self.store.delete(1)
        self.gui.reload_channels()
        self.gui.player.stop.assert_called_once()
        self.assertIsNone(self.gui._url)
        self.assertFalse(self.gui.btn_start.isEnabled())
        self.assertEqual(self.message(), "Stopped: Geo News was deleted.")

    def test_delete_during_a_reconnect_says_why_it_stopped(self) -> None:
        self.play_geo()
        self.gui._reconnect()
        self.store.delete(1)
        self.gui.reload_channels()
        self.assertIsNone(self.gui.loader.pending)
        self.assertEqual(self.message(), "Stopped: Geo News was deleted.")

    def test_new_link_for_the_playing_channel_is_loaded(self) -> None:
        self.play_geo()
        self.store.update(1, "Geo News", "https://example.com/new")
        self.gui.reload_channels()
        self.gui.player.stop.assert_called_once()
        self.assertEqual(self.gui.loader.pending, "https://example.com/new")
        self.finish()
        self.assertEqual(self.gui.prefix, "GEO")

    def test_deleting_the_failed_channel_clears_the_panel(self) -> None:
        self.gui.play(GEO)
        self.finish(ok=False)
        self.store.delete(1)
        self.gui.reload_channels()
        self.assertIs(self.gui.video_stack.currentWidget(), self.gui.vidFrame)

    def test_loading_panel_survives_deleting_the_playing_channel(self) -> None:
        self.play_geo()
        self.gui.play(ARY)
        self.store.delete(1)
        self.gui.reload_channels()
        self.assertEqual(self.gui.message_panel.lbl_title.text(), "Loading ARY News...")
        self.assertIs(self.gui.video_stack.currentWidget(), self.gui.message_panel)

    def test_rename_leaves_the_video_alone(self) -> None:
        self.play_geo()
        self.store.update(1, "Geo", GEO)
        self.gui.reload_channels()
        self.gui.player.stop.assert_not_called()
        self.assertEqual(self.gui.channel_bar.buttons[0].text(), " Geo")

    def test_deleting_a_loading_channel_cancels_it(self) -> None:
        self.play_geo()
        self.gui.play(ARY)
        self.store.delete(2)
        self.gui.reload_channels()
        self.assertIsNone(self.gui.loader.pending)
        self.assertEqual(self.gui._url, GEO)
        self.assertTrue(self.gui.btn_start.isEnabled())

    def test_late_result_after_a_delete_is_ignored(self) -> None:
        self.gui.worker.hold = True
        self.play_geo()  # VLC has not answered yet
        self.store.delete(1)
        self.gui.reload_channels()
        self.gui.worker.release()
        self.assertIsNone(self.gui._url)
        self.assertFalse(self.gui.btn_start.isEnabled())

    def test_extra_channels_go_under_more(self) -> None:
        for number in range(8):
            self.store.add(f"Channel {number}", f"https://example.com/{number}")
        self.show_on_screen(2000)
        self.gui.reload_channels()
        QTest.qWait(50)
        bar = self.gui.channel_bar
        shown = [b for b in bar.buttons if not b.isHidden()]
        self.assertFalse(bar.more.isHidden())
        self.assertEqual(len(shown) + len(bar.menu.actions()), 12)
        self.assertEqual(self.gui.width(), config.WINDOW_WIDTH)
        self.assert_video_16_9()
        bar.menu.actions()[-1].trigger()
        self.assertEqual(self.gui.loader.pending, "https://example.com/7")

    def test_form_saves_a_new_link_only_if_playable(self) -> None:
        form = ChannelForm(self.store, parent=self.gui)
        form.txt_name.setText("Extra")
        form.txt_url.setText("https://example.com/a")
        form.save()
        self.assertFalse(form.btn_save.isEnabled())
        form.loader._deliver(form.loader._request, form.loader.pending, "")
        self.assertIn("No playable stream", form.lbl_status.text())
        self.assertEqual(len(self.store.load()), 4)
        form.save()
        form.loader._deliver(form.loader._request, form.loader.pending, "stream")
        self.assertEqual(self.store.load()[-1].name, "Extra")

    def test_cancelled_check_saves_nothing(self) -> None:
        form = ChannelForm(self.store, parent=self.gui)
        form.txt_name.setText("Extra")
        form.txt_url.setText("https://example.com/a")
        form.save()
        request, url = form.loader._request, form.loader.pending
        form.reject()
        form.loader._deliver(request, url, "stream")
        self.assertEqual(len(self.store.load()), 4)


if __name__ == "__main__":
    unittest.main()
