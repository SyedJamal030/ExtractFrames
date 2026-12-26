import sys
import unittest
from unittest import mock

from streaming.player import PlayerError, VlcPlayer


class PlayerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vlc = mock.MagicMock()
        patcher = mock.patch.dict(sys.modules, {"vlc": self.vlc})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.media = self.vlc.Instance.return_value.media_player_new.return_value

    def test_play_result(self) -> None:
        self.media.play.return_value = -1
        self.assertFalse(VlcPlayer().play())

    def test_snapshot_result(self) -> None:
        self.media.video_take_snapshot.return_value = 0
        self.assertTrue(VlcPlayer().snapshot("x.jpg"))
        self.media.video_take_snapshot.assert_called_with(0, "x.jpg", 0, 0)

    def test_attach_on_windows(self) -> None:
        with mock.patch("platform.system", return_value="Windows"):
            VlcPlayer().attach(7)
        self.media.set_hwnd.assert_called_with(7)

    def test_start_failure(self) -> None:
        self.vlc.Instance.return_value = None
        with self.assertRaises(PlayerError):
            VlcPlayer()


if __name__ == "__main__":
    unittest.main()
