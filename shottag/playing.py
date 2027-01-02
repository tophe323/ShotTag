"""A video that plays, with its bar: play or pause, where it is, the sound."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget
from .previews import wait_free


def clock(ms):
    s = max(int(ms), 0) // 1000
    return f"{s // 60}:{s % 60:02}"


class Film(QWidget):
    """Nothing here takes the keys: the window around it says what Space and the arrows do."""

    def __init__(self):
        super().__init__()
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PySide6.QtMultimediaWidgets import QVideoWidget
        self.state = QMediaPlayer.PlaybackState
        self.screen, self.sound, self.player = QVideoWidget(), QAudioOutput(self), QMediaPlayer(self)
        self.player.setVideoOutput(self.screen)
        self.player.setAudioOutput(self.sound)
        self.play_button, self.sound_button = QPushButton("Pause"), QPushButton("Sound off")
        self.bar, self.time = QSlider(Qt.Horizontal), QLabel("0:00 / 0:00")
        self.bar.setAccessibleName("Where the video is")
        self.time.setObjectName("hint")
        self.trouble = QLabel()
        self.trouble.setObjectName("warning")
        self.trouble.setAlignment(Qt.AlignCenter)
        self.trouble.hide()
        for w in (self.play_button, self.sound_button, self.bar, self.screen):
            w.setFocusPolicy(Qt.NoFocus)
        for b in (self.play_button, self.sound_button):
            b.setMinimumWidth(96)                       # the same with either word
        row = QHBoxLayout()
        row.setSpacing(10)
        for w in (self.play_button, self.bar, self.time, self.sound_button):
            row.addWidget(w, 1 if w is self.bar else 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.screen, 1)
        lay.addWidget(self.trouble, 1)
        lay.addLayout(row)
        self.play_button.clicked.connect(lambda _c=False: self.toggle())
        self.sound_button.clicked.connect(lambda _c=False: self.mute(not self.sound.isMuted()))
        self.bar.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self._moved)
        self.player.durationChanged.connect(lambda ms: self.bar.setRange(0, int(ms)))
        self.player.playbackStateChanged.connect(lambda s: self.play_button.setText("Pause" if s == self.state.PlayingState else "Play"))
        self.player.errorOccurred.connect(self._error)

    def play(self, path):
        self.trouble.hide()
        self.screen.show()
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def toggle(self):
        self.player.pause() if self.player.playbackState() == self.state.PlayingState else self.player.play()

    def mute(self, on):
        self.sound.setMuted(on)
        self.sound_button.setText("Sound on" if on else "Sound off")

    def stop(self):
        """Lets go of the file."""
        path = self.player.source().toLocalFile()
        self.player.stop()
        self.player.setSource(QUrl())
        if path:
            wait_free(path, 2)

    def _moved(self, ms):
        if not self.bar.isSliderDown():
            self.bar.setValue(int(ms))
        self.time.setText(f"{clock(ms)} / {clock(self.player.duration())}")

    def _error(self, _kind, text):
        self.screen.hide()
        self.trouble.setText(f"This video cannot be played here. {text}")
        self.trouble.show()
