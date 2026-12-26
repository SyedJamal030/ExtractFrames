import os
from threading import Thread
import cv2
import pafy
import time


class ThreadedCamera(object):
    def __init__(self, src=0):

        self.count = 0

        # start the video
        # cap = cv2.VideoCapture()
        self.capture = cv2.VideoCapture(src)
        self.capture.set(cv2.CAP_PROP_BUFFERSIZE, 2)

        # FPS = 1/X
        # X = desired FPS
        self.FPS = 1 / int(self.capture.get(cv2.CAP_PROP_FPS))
        self.FPS_MS = int(self.FPS * 1000)

        # Start frame retrieval thread
        self.thread = Thread(target=self.update, args=())
        self.thread.daemon = True
        self.thread.start()

    def update(self):
        while True:
            if self.capture.isOpened():
                self.status, self.frame = self.capture.read()
                if self.count % (1 * int(self.capture.get(cv2.CAP_PROP_FPS))) == 0 and self.status:
                    cv2.imwrite('output//frame%d.jpg' % self.count, self.frame)  # save frame as JPEG file
                self.count = self.count + 1
            else:
                break
            time.sleep(self.FPS)

    def show_frame(self):
        if self.status:
            cv2.imshow('Video Streaming From URL', self.frame)
            cv2.waitKey(self.FPS_MS)
        else:
            exit(0)


if __name__ == '__main__':

    if not os.path.exists('output'):
        os.makedirs('output')

   # url = 'https://youtu.be/f7FR3eWucuI'
    url = 'https://youtu.be/sOdRPZwcxOw'
    vPafy = pafy.new(url)
    play = vPafy.getbest()

    threaded_camera = ThreadedCamera(play.url)
    while True:
        try:
            threaded_camera.show_frame()
        except AttributeError:
            pass
