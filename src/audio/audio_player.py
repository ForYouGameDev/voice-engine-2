"""Thin QtMultimedia wrapper. Handles missing audio devices without crashing."""
from __future__ import annotations
from PySide6.QtCore import QObject, QUrl, Signal


class AudioPlayer(QObject):
    position = Signal(int); duration = Signal(int); state_changed = Signal(bool)
    def __init__(self):
        super().__init__(); self.available = False
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices
            if not QMediaDevices.audioOutputs(): return
            self._p = QMediaPlayer(); self._out = QAudioOutput(); self._p.setAudioOutput(self._out)
            self._p.positionChanged.connect(self.position); self._p.durationChanged.connect(self.duration)
            self._p.playbackStateChanged.connect(lambda s: self.state_changed.emit(s == QMediaPlayer.PlayingState))
            self._QMP = QMediaPlayer; self.available = True
        except Exception:
            self.available = False
    def load(self, path: str):
        if self.available: self._p.setSource(QUrl.fromLocalFile(path))
    def toggle(self):
        if not self.available: return
        (self._p.pause if self._p.playbackState() == self._QMP.PlayingState else self._p.play)()
    def stop(self):
        if self.available: self._p.stop()
    def seek(self, ms: int):
        if self.available: self._p.setPosition(ms)
