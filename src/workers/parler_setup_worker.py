import threading
from PySide6.QtCore import QThread, Signal
from ..core.parler_setup import setup_parler, SetupError, SetupCancelled, GatedError


class ParlerSetupWorker(QThread):
    progress = Signal(int, str)
    log = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)
    cancelled = Signal()
    need_token = Signal(str)     # model is gated: UI may ask for a Hugging Face token and start a new worker

    def __init__(self, models_dir, token=None):
        super().__init__(); self.models_dir, self.token = models_dir, token; self._cancel = threading.Event()

    def request_cancel(self): self._cancel.set()

    def run(self):
        try:
            setup_parler(self.models_dir, lambda p, m: self.progress.emit(p, m), lambda s: self.log.emit(s), self._cancel, self.token)
            self.finished_ok.emit("parler-indic")
        except SetupCancelled: self.cancelled.emit()
        except GatedError as e: self.need_token.emit(str(e))
        except SetupError as e: self.failed.emit(str(e))
        except Exception as e: self.failed.emit(f"Unexpected error: {type(e).__name__}: {e}")
