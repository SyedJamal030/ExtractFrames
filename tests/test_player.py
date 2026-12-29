import sys
import unittest
from threading import Lock, get_ident
from unittest import mock

from PyQt5.QtTest import QTest

from streaming.media.player import PlayerError, VlcPlayer, Worker


class WorkerTest(unittest.TestCase):
    def test_runs_off_the_ui_thread_and_reports_back(self) -> None:
        worker, results = Worker(), []
        worker.run(get_ident, results.append)
        self.assertTrue(worker.busy)
        for _ in range(200):
            if results:
                break
            QTest.qWait(10)
        self.assertNotEqual(results, [get_ident()])
        self.assertEqual(len(results), 1)
        self.assertFalse(worker.busy)

    def test_multiple_queued_jobs_drain_and_clear_busy(self) -> None:
        worker, results = Worker(), []
        gate = Lock()
        gate.acquire()

        def first_job() -> str:
            gate.acquire()
            gate.release()
            return "first"

        worker.run(first_job, results.append)
        worker.run(lambda: "second", results.append)
        self.assertTrue(worker.busy)
        gate.release()

        for _ in range(200):
            if len(results) == 2:
                break
            QTest.qWait(10)
        self.assertEqual(results, ["first", "second"])
        self.assertFalse(worker.busy)


class PlayerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vlc = mock.MagicMock()
        patcher = mock.patch.dict(sys.modules, {"vlc": self.vlc})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.media = self.vlc.Instance.return_value.media_player_new.return_value

    def test_play_url(self) -> None:
        self.media.play.return_value = -1
        with mock.patch("platform.system", return_value="Windows"):
            self.assertFalse(VlcPlayer().play_url("stream", 7))
        self.media.set_hwnd.assert_called_with(7)
        self.vlc.Instance.return_value.media_new.return_value.release.assert_called_once()

    def test_snapshot_result(self) -> None:
        self.media.video_take_snapshot.return_value = 0
        with mock.patch("os.path.isfile", return_value=True):
            self.assertTrue(VlcPlayer().snapshot("x.jpg"))
        self.media.video_take_snapshot.assert_called_with(0, "x.jpg", 0, 0)

    def test_snapshot_without_a_file_fails(self) -> None:
        self.media.video_take_snapshot.return_value = 0
        with mock.patch("os.path.isfile", return_value=False):
            self.assertFalse(VlcPlayer().snapshot("x.jpg"))

    def test_busy_player_does_not_block(self) -> None:
        player = VlcPlayer()
        with player._lock:
            self.assertFalse(player.snapshot("x.jpg"))
            self.assertIsNone(player.status())
        self.media.video_take_snapshot.assert_not_called()

    def test_status(self) -> None:
        self.media.get_time.return_value = 5
        self.media.get_state.return_value = self.vlc.State.Error
        self.assertEqual(VlcPlayer().status(), ("ended", 5))

    def test_status_clamps_negative_position(self) -> None:
        self.media.get_time.return_value = -1
        self.media.get_state.return_value = self.vlc.State.Playing
        self.assertEqual(VlcPlayer().status(), ("playing", 0))

    def test_start_failure(self) -> None:
        self.vlc.Instance.return_value = None
        with self.assertRaises(PlayerError):
            VlcPlayer()


if __name__ == "__main__":
    unittest.main()
