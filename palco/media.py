"""Reprodução de vídeo/áudio; entrega quadros e amostras para as saídas."""
import numpy as np
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import (QAudioBufferOutput, QAudioFormat, QAudioOutput,
                                  QMediaPlayer, QVideoSink)


class Media(QObject):
    frame_changed = Signal()
    audio = Signal(object)  # float32 (2, n) a 48 kHz

    def __init__(self, parent=None):
        super().__init__(parent)
        fmt = QAudioFormat()
        fmt.setSampleRate(48000)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.Float)
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.monitor = QAudioOutput(self)  # retorno local, mudo por padrão
        self.monitor.setMuted(True)
        self.tap = QAudioBufferOutput(fmt, self)
        self.player.setVideoSink(self.sink)
        self.player.setAudioOutput(self.monitor)
        self.player.setAudioBufferOutput(self.tap)
        self.sink.videoFrameChanged.connect(self._on_video)
        self.tap.audioBufferReceived.connect(self._on_audio)
        self.image = None
        self.rect = None

    def load(self, path, rect):
        self.stop()
        self.rect = rect
        self.player.setSource(QUrl.fromLocalFile(path))

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        self.player.stop()
        self.image = None
        self.frame_changed.emit()

    def unload(self):
        self.stop()
        self.rect = None
        self.player.setSource(QUrl())

    def _on_video(self, frame):
        if frame.isValid() and self.player.playbackState() != QMediaPlayer.StoppedState:
            self.image = frame.toImage()
            self.frame_changed.emit()

    def _on_audio(self, buffer):
        data = np.frombuffer(bytes(buffer.constData()), np.float32)
        if data.size:
            self.audio.emit(data.reshape(-1, 2).T.copy())
