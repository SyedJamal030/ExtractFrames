"""Thin wrapper around the VLC media player."""
import platform


class PlayerError(Exception):
    """VLC could not be loaded or started."""


class VlcPlayer:
    def __init__(self) -> None:
        try:
            import vlc  # imported here so a missing VLC can be reported

            self._instance = vlc.Instance()
            if self._instance is None:
                raise PlayerError("VLC did not start")
            self._instance.log_unset()
            self._player = self._instance.media_player_new()
        except PlayerError:
            raise
        except Exception as ex:
            raise PlayerError(f"VLC could not be loaded: {ex}") from ex

    def load(self, url: str) -> None:
        self._player.set_media(self._instance.media_new(url))

    def attach(self, window_id: int) -> None:
        """Render video inside the given window."""
        if platform.system() == "Windows":
            self._player.set_hwnd(window_id)
        else:
            self._player.set_xwindow(window_id)

    def is_playing(self) -> bool:
        return bool(self._player.is_playing())

    def play(self) -> bool:
        return self._player.play() != -1

    def stop(self) -> None:
        self._player.stop()

    def snapshot(self, path: str) -> bool:
        return self._player.video_take_snapshot(0, path, 0, 0) == 0
