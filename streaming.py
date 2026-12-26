import os
import platform
import re
import sys
import time
from os.path import expanduser
from threading import Event

import vlc
import yt_dlp
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QMainWindow, QApplication, QFileDialog


class CapImage(QtCore.QThread):
    data_downloaded = QtCore.pyqtSignal(object)

    def __init__(self, callback, waiting, current_img_count, parent_loc, loc):
        QtCore.QThread.__init__(self)
        self.callback = callback
        self.stopFlag = Event()
        self.waiting = waiting
        self.current_img_count = current_img_count
        self.parent_loc = parent_loc
        self.loc = loc

    def run(self):
        while not self.stopFlag.wait(self.waiting):
            self.current_img_count += 1
            current_time = time.strftime("%Y-%m-%d at %H.%M.%S", time.localtime())
            file_format = os.path.join(self.parent_loc, 'IMG_' + self.loc + '_%s.jpg' % current_time)
            self.callback(file_format)
            self.data_downloaded.emit('%s' % (self.get()))

    def stop(self):
        self.stopFlag.set()

    def get(self):
        return self.current_img_count


class ChkDuration(QtCore.QThread):

    def __init__(self, callback, tick, itr):
        QtCore.QThread.__init__(self)
        self.callback = callback
        self.stopFlag = Event()
        self.tick = tick
        self.iters = itr

    def run(self):
        while not self.stopFlag.wait(self.tick):
            self.iters += 1
            self.callback()

    def stop(self):
        self.stopFlag.set()

    def get(self):
        return self.iters


class LiveStreamGui(QMainWindow):

    def __init__(self):
        super().__init__()

        self._url, self.timer, self.dur, self.user_dir, self.save_loc, self.loc = None, None, None, None, None, None
        self.count = 0
        self.duration = [0, 0, 0]
        self.pattern = '{0:02d}:{1:02d}:{2:02d}'
        # self.base_path = 'saved_images/'
        self.parent_dir = 'saved_images'

        self.url_geo = 'https://youtu.be/t3fvgmDDmdc'
        self.url_ary = 'https://youtu.be/5FW9ZVMR_7M'
        self.url_sam = 'https://youtu.be/aiod9yHW7kU'
        self.url_aaj = 'https://youtu.be/gndJHsQ5zR4'

        # Parent Window Initialization
        self.setObjectName("mainWindow")
        self.setWindowModality(QtCore.Qt.NonModal)
        self.setMinimumSize(800, 600)

        # Setting Application Icon
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap("assets/icons/app_icn.jpg"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.setWindowIcon(icon)

        # Parent Widget where all child widgets will load
        self.centralWidget = QtWidgets.QWidget(self)
        self.centralWidget.setObjectName("centralWidget")

        # Converting & Initialization Parent Widget to GridLayout For Responsive Design
        self.gridLayout = QtWidgets.QGridLayout(self.centralWidget)
        self.gridLayout.setObjectName("gridLayout")
        self.gridLayout.setContentsMargins(5, 5, 5, 5)
        self.gridLayout.setSpacing(5)

        # Vertical Box for VideoFrame in which the videos will load
        self.VidLayout = QtWidgets.QVBoxLayout()

        # Initializing VideoFrame to Vertical Box
        self.vidFrame = QtWidgets.QFrame(self.centralWidget)

        # Defining Horizontal Layout For Buttons Exit & Image Counter
        self.BtnExtLayout = QtWidgets.QHBoxLayout()
        self.BtnExtLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnExtLayout.setObjectName("BtnExtLayout")
        self.BtnExtLayout.setSpacing(5)

        self.btn_exit = QtWidgets.QPushButton(self.centralWidget)

        # Another Horizontal Layout for Buttons & Link TextBox
        self.BtnLayout = QtWidgets.QHBoxLayout()
        self.btn_location = QtWidgets.QPushButton(self.centralWidget)
        self.btn_start = QtWidgets.QPushButton(self.centralWidget)
        self.btn_stop = QtWidgets.QPushButton(self.centralWidget)

        # Initializing Link Label
        self.lbl_link = QtWidgets.QLabel(self.centralWidget)

        # Initializing Seconds Label
        self.lbl_seconds = QtWidgets.QLabel(self.centralWidget)
        self.lbl_sec_info = QtWidgets.QLabel(self.centralWidget)

        # Initializing Duration & Image Count Label
        self.lbl_duration = QtWidgets.QLabel(self.centralWidget)
        self.val_duration = QtWidgets.QLabel(self.centralWidget)

        # These are seconds range selector + Link TextBox
        self.spin_secs = QtWidgets.QSpinBox(self.centralWidget)
        self.txt_link = QtWidgets.QLineEdit(self.centralWidget)

        # All Standard Channels Buttons Initialized below
        self.StandardButtonsLayout = QtWidgets.QHBoxLayout()
        self.btn_geo = QtWidgets.QPushButton(self.centralWidget)
        self.btn_ary = QtWidgets.QPushButton(self.centralWidget)
        self.btn_sam = QtWidgets.QPushButton(self.centralWidget)
        self.btn_aaj = QtWidgets.QPushButton(self.centralWidget)

        # Labels which will display duration & total image count
        self.OutLayout = QtWidgets.QHBoxLayout()
        self.lbl_img_count = QtWidgets.QLabel(self.centralWidget)
        self.val_img_count = QtWidgets.QLabel(self.centralWidget)

        # Initialization of StatusBar
        self.statusbar = QtWidgets.QStatusBar(self)

        # Initializing Default Font for whole application
        self.font = QtGui.QFont()
        self.font.setFamily("Century Gothic")
        self.font.setBold(False)
        self.font.setPointSize(8)

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(False)

        self.setup_ui()
        self._init_vlc()

        # press enter after pasting url into text box
        self.txt_link.returnPressed.connect(lambda: self.play(self.txt_link.text()))

        self.btn_start.clicked.connect(lambda: self.start_timer(True))
        self.btn_stop.clicked.connect(lambda: self.start_timer(False))

        self.btn_geo.clicked.connect(lambda: self.play(self.url_geo))
        self.btn_ary.clicked.connect(lambda: self.play(self.url_ary))
        self.btn_aaj.clicked.connect(lambda: self.play(self.url_aaj))
        self.btn_sam.clicked.connect(lambda: self.play(self.url_sam))

        self.btn_location.clicked.connect(self.choose_directory)

        self.btn_exit.clicked.connect(lambda: sys.exit(0))

    def _init_vlc(self):
        # VLC player controls
        self.Instance = vlc.Instance()
        self.Instance.log_unset()
        self.player = self.Instance.media_player_new()

    def choose_directory(self):
        input_dir = QFileDialog.getExistingDirectory(None, 'Select a folder:', expanduser("~"))
        if input_dir == '':
            return
        self.parent_dir = 'saved_images'
        self.user_dir = os.path.join(input_dir + '/', self.parent_dir)
        self.parent_dir = self.user_dir

        if not os.path.exists(self.parent_dir):
            os.makedirs(self.parent_dir)
            fol = open(self.parent_dir + "/Read Me.txt", "w+")
            fol.write("# Do not edit or delete this folder. This folder was automatically generated.\n"
                      "# Any change, no matter how slight, may corrupt this folder beyond repair.")
            fol.close()
        if not os.path.exists(self.parent_dir + '/geo'):
            os.makedirs(self.parent_dir + '/geo')
        if not os.path.exists(self.parent_dir + '/ary'):
            os.makedirs(self.parent_dir + '/ary')
        if not os.path.exists(self.parent_dir + '/samaa'):
            os.makedirs(self.parent_dir + '/samaa')
        if not os.path.exists(self.parent_dir + '/aaj'):
            os.makedirs(self.parent_dir + '/aaj')
        if not os.path.exists(self.parent_dir + '/others'):
            os.makedirs(self.parent_dir + '/others')

        if self._url is None:
            return
        elif self._url == self.url_geo:
            self.parent_dir = self.parent_dir + '/geo/'
        elif self._url == self.url_ary:
            self.parent_dir = self.parent_dir + '/ary/'
        elif self._url == self.url_sam:
            self.parent_dir = self.parent_dir + '/samaa/'
        elif self._url == self.url_aaj:
            self.parent_dir = self.parent_dir + '/aaj/'
        else:
            self.parent_dir = self.parent_dir + '/others/'

    def start_timer(self, chk):
        # start capturing image
        if chk is True:
            # self.duration = [0, 0, 0]
            self.dur = ChkDuration(self._update_, 1.0, self.count)
            self.dur.start()

            self.timer = CapImage(self._cap_, float(self.spin_secs.text()), self.count, self.parent_dir, self.loc)
            self.timer.data_downloaded.connect(self.on_data_ready)
            self.timer.start()

            self.spin_secs.setEnabled(False)
            self.btn_location.setEnabled(False)

            self.btn_start.setEnabled(False)
            self.btn_stop.setEnabled(True)
        else:
            self.count = int(re.search(r'\d+', self.val_img_count.text()).group())
            # self.val_duration.setText('00:00:00')
            self.timer.stop()
            self.dur.stop()

            self.spin_secs.setEnabled(True)
            self.btn_location.setEnabled(True)

            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)

    def update_duration(self):

        self.duration[2] += 1
        if self.duration[2] >= 60:
            self.duration[2] = 0
            self.duration[1] += 1

        if self.duration[1] >= 60:
            self.duration[0] += 1
            self.duration[1] = 0

        timeString = self.pattern.format(self.duration[0], self.duration[1], self.duration[2])
        return timeString

    def _cap_(self, location):
        # self.get_filename()
        self.player.video_take_snapshot(0, location, 0, 0)
        # print(save_loc)

    def on_data_ready(self, data):
        self.val_img_count.setText('Since begin: {}'.format(data))

    def _update_(self):
        self.val_duration.setText(self.update_duration())

    def play(self, url):

        if url == "":
            return

        if self._url == url:
            self.show_message('Current URL is playing...')
            # print('Current url is playing')
            return

        if self.user_dir is None:
            temp = self.parent_dir
            self.parent_dir = 'saved_images'
        else:
            temp = self.parent_dir
            self.parent_dir = self.user_dir

        temp_loc = self.loc
        if url == self.url_geo:
            self.parent_dir = self.parent_dir + '/geo/'
            self.loc = "GEO"
        elif url == self.url_ary:
            self.parent_dir = self.parent_dir + '/ary/'
            self.loc = "ARY"
        elif url == self.url_sam:
            self.parent_dir = self.parent_dir + '/samaa/'
            self.loc = "SAMAA"
        elif url == self.url_aaj:
            self.parent_dir = self.parent_dir + '/aaj/'
            self.loc = "AAJ"
        else:
            self.parent_dir = self.parent_dir + '/others/'
            self.loc = "Others"

        temp_url = self._url
        self._url = url
        self.show_message('Please wait, fetching the video...')

        try:
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "format": "best[ext=mp4]/bestvideo[ext=mp4]/best",
                "extractor_args": {
                    "youtube": {
                        "player_client": ["web_safari", "web_embedded", "-tv_downgraded"],
                    }
                },
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self._url, download=False)

            playable = info.get("url")
            if not playable and "requested_formats" in info and info["requested_formats"]:
                playable = info["requested_formats"][0].get("url")
            if not playable:
                raise RuntimeError("No playable stream URL found")

            Media = self.Instance.media_new(playable)
            self.player.set_media(Media)
        except Exception as ex:
            self.show_message('Unable to play this URL. Try again. If the issue continues, '
                              'the URL may expired.')
            print(f"Stream extraction error: {ex}")
            self._url = temp_url
            self.parent_dir = temp
            self.save_loc = temp_loc
            return

        if self.player.is_playing():
            self.show_message('Please wait, stopping previous video...')
            self.player.stop()

        # set the window id where to render VLC's video output
        # this should be made cross-platform
        if platform.system() == 'Windows':
            self.player.set_hwnd(self._handler_())
        else:
            self.player.set_xwindow(self._handler_())  # this line messes up windows

        if self.player.play() == -1:
            self.show_message('Unable to play this URL')
            return
        else:
            self.show_message('Video started')
            self.txt_link.setText('')
            self.btn_start.setEnabled(True)

    def show_message(self, message):
        self.statusbar.showMessage(message)

    def setup_ui(self):

        # Label: Capture Image After Every ____ Seconds
        self.font.setBold(True)
        self.lbl_seconds.setFont(self.font)
        self.lbl_seconds.setObjectName("lbl_seconds")
        self.BtnExtLayout.addWidget(self.lbl_seconds)

        # Label: Seconds Selector
        self.font.setBold(False)
        self.spin_secs.setFont(self.font)
        self.spin_secs.setMinimum(1)
        self.spin_secs.setProperty("value", 1)
        self.spin_secs.setObjectName("spin_secs")
        self.BtnExtLayout.addWidget(self.spin_secs, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnExtLayout.setAlignment(QtCore.Qt.AlignVCenter)

        # Label: 'sec'
        self.lbl_sec_info.setFont(self.font)
        self.lbl_sec_info.setStyleSheet("color: gray;")
        self.lbl_sec_info.setObjectName("lbl_sec_info")
        self.BtnExtLayout.addWidget(self.lbl_sec_info)

        # Stretching Horizontal Layout Components for responsivness
        sizePolicy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Minimum)
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(self.btn_exit.sizePolicy().hasHeightForWidth())

        # Button: Exit
        self.btn_exit.setSizePolicy(sizePolicy)
        self.btn_exit.setMinimumSize(QtCore.QSize(100, 25))

        self.btn_exit.setFont(self.font)
        self.btn_exit.setObjectName("btn_exit")
        self.BtnExtLayout.addWidget(self.btn_exit, 0, alignment=QtCore.Qt.AlignRight)
        self.gridLayout.addLayout(self.BtnExtLayout, 10, 0, 1, 1)

        # Video Layout
        self.VidLayout.setContentsMargins(10, 10, 10, 10)
        self.VidLayout.setSpacing(5)
        self.VidLayout.setObjectName("VidLayout")

        # Video Frame [Where video will be loaded]
        self.vidFrame.setStyleSheet("border: 1px solid black; padding 5px;")
        self.vidFrame.setFrameShape(QtWidgets.QFrame.Box)
        self.vidFrame.setFrameShadow(QtWidgets.QFrame.Raised)
        self.vidFrame.setObjectName("vidFrame")

        self.VidLayout.addWidget(self.vidFrame)
        self.gridLayout.addLayout(self.VidLayout, 0, 0, 1, 1)

        # Button Layout: All Standard links [Buttons] are placed here
        self.BtnLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnLayout.setSpacing(5)
        self.BtnLayout.setObjectName("BtnLayout")

        # Label: Link: Enter Link
        self.font.setBold(True)
        self.lbl_link.setFont(self.font)
        self.lbl_link.setIndent(0)
        self.lbl_link.setObjectName("lbl_link")
        self.BtnLayout.addWidget(self.lbl_link, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnLayout.setAlignment(QtCore.Qt.AlignVCenter)

        # Textbox: Place YouTube URL
        self.font.setBold(False)
        self.txt_link.setFont(self.font)
        self.txt_link.setMinimumSize(QtCore.QSize(75, 25))
        self.txt_link.setFocus()
        self.txt_link.setObjectName("txt_link")
        self.BtnLayout.addWidget(self.txt_link)

        # Button: Choose Location
        self.font.setBold(True)
        self.btn_location.setFont(self.font)
        self.btn_location.setMinimumSize(QtCore.QSize(150, 25))
        self.btn_location.setAutoFillBackground(False)
        self.btn_location.setObjectName("btn_location")
        self.BtnLayout.addWidget(self.btn_location)

        # Button: Start
        self.font.setBold(False)
        self.btn_start.setFont(self.font)
        self.btn_start.setMinimumSize(QtCore.QSize(100, 25))
        self.btn_start.setStyleSheet("background: lightgreen;")
        self.btn_start.setObjectName("btn_start")
        self.BtnLayout.addWidget(self.btn_start)

        # Button: Stop
        self.btn_stop.setFont(self.font)
        self.btn_stop.setStyleSheet("background: red; color: white;")
        self.btn_stop.setObjectName("btn_stop")
        self.btn_stop.setMinimumSize(QtCore.QSize(100, 25))

        # Layout: Adding Widget
        self.BtnLayout.addWidget(self.btn_stop)
        self.gridLayout.addLayout(self.BtnLayout, 2, 0, 1, 1)

        self.StandardButtonsLayout.setContentsMargins(10, 10, 10, 10)
        self.StandardButtonsLayout.setSpacing(50)
        self.StandardButtonsLayout.setObjectName("StandardButtonsLayout")

        # Button: Geo
        icon1 = QtGui.QIcon()
        icon1.addPixmap(QtGui.QPixmap("assets/icons/geo_icn.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.btn_geo.setIcon(icon1)

        self.btn_geo.setFont(self.font)
        self.btn_geo.setMinimumSize(QtCore.QSize(100, 35))
        self.btn_geo.setIconSize(QtCore.QSize(25, 25))
        self.btn_geo.setObjectName("btn_geo")

        # Button: Ary
        icon2 = QtGui.QIcon()
        icon2.addPixmap(QtGui.QPixmap("assets/icons/ary_icn.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.btn_ary.setIcon(icon2)
        self.btn_ary.setFont(self.font)
        self.btn_ary.setMinimumSize(QtCore.QSize(100, 35))
        self.btn_ary.setIconSize(QtCore.QSize(25, 25))
        self.btn_ary.setObjectName("btn_ary")

        # Button: Samma
        icon3 = QtGui.QIcon()
        icon3.addPixmap(QtGui.QPixmap("assets/icons/samaa_icn.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.btn_sam.setIcon(icon3)
        self.btn_sam.setFont(self.font)
        self.btn_sam.setMinimumSize(QtCore.QSize(100, 35))
        self.btn_sam.setIconSize(QtCore.QSize(25, 25))
        self.btn_sam.setObjectName("btn_sam")

        # Button: Aaj
        icon4 = QtGui.QIcon()
        icon4.addPixmap(QtGui.QPixmap("assets/icons/aaj_icn.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.btn_aaj.setIcon(icon4)
        self.btn_aaj.setIconSize(QtCore.QSize(25, 25))
        self.btn_aaj.setObjectName("btn_aaj")
        self.btn_aaj.setFont(self.font)
        self.btn_aaj.setMinimumSize(QtCore.QSize(100, 35))

        # Layout: Adding Widget
        self.StandardButtonsLayout.addWidget(self.btn_geo)
        self.StandardButtonsLayout.addWidget(self.btn_ary)
        self.StandardButtonsLayout.addWidget(self.btn_sam)
        self.StandardButtonsLayout.addWidget(self.btn_aaj)
        self.gridLayout.addLayout(self.StandardButtonsLayout, 4, 0, 1, 1)

        self.OutLayout.setSizeConstraint(QtWidgets.QLayout.SetDefaultConstraint)
        self.OutLayout.setContentsMargins(10, 10, 10, 10)
        self.OutLayout.setSpacing(5)
        self.OutLayout.setObjectName("OutLayout")

        # Label: Duration
        self.font.setBold(True)
        self.lbl_duration.setFont(self.font)
        self.lbl_duration.setMinimumSize(QtCore.QSize(0, 0))
        self.lbl_duration.setObjectName("lbl_duration")
        self.OutLayout.addWidget(self.lbl_duration, 0, QtCore.Qt.AlignLeft)

        self.font.setBold(False)
        self.val_duration.setFont(self.font)
        self.val_duration.setMinimumSize(QtCore.QSize(140, 0))
        self.val_duration.setStyleSheet("background-color: rgb(85, 255, 255);")
        self.val_duration.setAlignment(QtCore.Qt.AlignCenter)
        self.val_duration.setObjectName("val_duration")
        self.OutLayout.addWidget(self.val_duration, 0, QtCore.Qt.AlignLeft)
        self.OutLayout.setAlignment(QtCore.Qt.AlignVCenter)

        # Label: Image Count
        self.font.setBold(True)
        self.lbl_img_count.setFont(self.font)
        self.lbl_img_count.setMinimumSize(QtCore.QSize(0, 0))
        self.lbl_img_count.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.lbl_img_count.setAlignment(QtCore.Qt.AlignRight)
        self.lbl_img_count.setObjectName("lbl_img_count")

        self.font.setBold(False)
        self.val_img_count.setFont(self.font)
        self.val_img_count.setMinimumSize(QtCore.QSize(140, 0))
        self.val_img_count.setStyleSheet("background-color: rgb(85, 255, 255);")
        self.val_img_count.setAlignment(QtCore.Qt.AlignCenter)
        self.val_img_count.setObjectName("val_img_count")
        self.OutLayout.addWidget(self.val_img_count, 0, QtCore.Qt.AlignRight)
        self.OutLayout.addWidget(self.lbl_img_count, 0, QtCore.Qt.AlignRight)

        # Layout: Adding all widgets
        self.OutLayout.setStretch(1, 1)
        self.gridLayout.addLayout(self.OutLayout, 5, 0, 1, 1)
        self.gridLayout.setRowStretch(0, 10)
        self.setCentralWidget(self.centralWidget)

        # Status Bar
        self.statusbar.setObjectName("statusbar")
        self.statusbar.setStyleSheet("color: red")
        self.setStatusBar(self.statusbar)

        # Setting up text & titles for all widgets
        self._init_text()
        QtCore.QMetaObject.connectSlotsByName(self)

    def _init_text(self):
        _translate = QtCore.QCoreApplication.translate
        self.setWindowTitle(_translate("mainWindow", "Capture YouTube Stream"))

        self.lbl_seconds.setText(_translate("mainWindow", "Capture Image Every:"))
        self.lbl_sec_info.setText(_translate("mainWindow", "sec"))
        self.lbl_link.setText(_translate("mainWindow", "Enter Link"))
        self.lbl_duration.setText(_translate("mainWindow", "Duration: "))
        self.lbl_img_count.setText(_translate("mainWindow", "Images Captured"))

        self.val_duration.setText(_translate("mainWindow", "00:00:00"))
        self.val_img_count.setText(_translate("mainWindow", "0"))

        self.txt_link.setPlaceholderText(_translate("mainWindow", "Enter YouTube URL"))

        self.btn_exit.setText(_translate("mainWindow", "Exit"))

        self.btn_location.setText(_translate("mainWindow", "Select Save Location"))

        self.btn_start.setText(_translate("mainWindow", "Start"))
        self.btn_stop.setText(_translate("mainWindow", "Stop"))

        self.btn_geo.setText(_translate("mainWindow", " Geo News"))
        self.btn_ary.setText(_translate("mainWindow", " ARY News"))
        self.btn_sam.setText(_translate("mainWindow", " Samaa News"))
        self.btn_aaj.setText(_translate("mainWindow", " Aaj News"))

    def _handler_(self):
        return int(self.vidFrame.winId())


if __name__ == '__main__':

    if not os.path.exists('saved_images'):
        os.makedirs('saved_images')
        f = open("saved_images/Read Me.txt", "w+")
        f.write("# Do not edit or delete this folder. This folder was automatically generated.\n"
                "# Any change, no matter how slight, may corrupt this folder beyond repair.")
        f.close()
    if not os.path.exists('saved_images/geo'):
        os.makedirs('saved_images/geo')
    if not os.path.exists('saved_images/ary'):
        os.makedirs('saved_images/ary')
    if not os.path.exists('saved_images/samaa'):
        os.makedirs('saved_images/samaa')
    if not os.path.exists('saved_images/aaj'):
        os.makedirs('saved_images/aaj')
    if not os.path.exists('saved_images/others'):
        os.makedirs('saved_images/others')

    LivGui = QApplication(sys.argv)
    view = LiveStreamGui()
    view.show()
    sys.exit(LivGui.exec_())
    