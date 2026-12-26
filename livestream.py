import vlc
import time
import platform
import tkinter as tk
from pafy import pafy
from threading import Thread, Event
import io,sys,os,subprocess


class ChkTime(Thread):

    def __init__(self, callback, tick):
        Thread.__init__(self)
        self.callback = callback
        # print("callback= ", callback())
        self.stopFlag = Event()
        self.tick = tick
        self.iters = 0

    def run(self):
        while not self.stopFlag.wait(self.tick):
            self.iters += 1
            self.callback()
            # print("ttkTimer start")

    def stop(self):
        self.stopFlag.set()

    def get(self):
        return self.iters


class LineStream(tk.Frame):

    def __init__(self, parent):
        tk.Frame.__init__(self, parent)

        # url of the video
        _url = "https://youtu.be/sOdRPZwcxOw"
        video = pafy.new(_url)
        best = video.getbest()
        self.playable = best.url

        self.parent = parent
        self.parent.title(video.title)

        # The second panel holds controls
        self.player = None
        self.videopanel = tk.Frame(self.parent)
        self.canvas = tk.Canvas(self.videopanel).pack(fill=tk.BOTH, expand=1)
        self.videopanel.pack(fill=tk.BOTH, expand=1)

        self.timer = ChkTime(self._cap_, 1.0)
        self.timer.start()
        self.parent.update()

        # VLC player controls
        self.Instance = vlc.Instance()
        self.player = self.Instance.media_player_new()

        self.Media = self.Instance.media_new(self.playable)
        self.player.set_media(self.Media)
        # set the window id where to render VLC's video output
        if platform.system() == 'Windows':
            self.player.set_hwnd(self._handler_())
        else:
            self.player.set_xwindow(self._handler_())  # this line messes up windows
        # FIXME: this should be made cross-platform
        if self.player.play() == -1:
            print("Unable to play.")
            self._exit_()

    def _cap_(self):
        self.player.video_take_snapshot(0, 'output//frame%d.jpg' % round(time.time()), 0, 0)

    def _exit_(self):
        self.timer.stop()
        self.destroy()
        os._exit(1)

    def _handler_(self):
        return self.videopanel.winfo_id()


if __name__ == "__main__":

    if not os.path.exists('output'):
        os.makedirs('output')

    root = tk.Tk()
    root.state('zoomed')
    liv = LineStream(root)

    root.protocol("WM_DELETE_WINDOW", liv._exit_)
    root.mainloop()