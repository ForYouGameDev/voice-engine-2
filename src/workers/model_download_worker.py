import threading
from PySide6.QtCore import QThread, Signal
from ..core.downloader import DownloadError, DownloadCancelled
from ..core.model_catalog import install_item


class ModelInstallWorker(QThread):
    progress = Signal(int, str)      # percent (-1 = unknown), message
    finished_ok = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, item, models_dir):
        super().__init__(); self.item, self.models_dir = item, models_dir; self._cancel = threading.Event()

    def request_cancel(self): self._cancel.set()

    def run(self):
        def prog(done, total):
            mb = done / 1e6
            self.progress.emit(int(done * 100 / total) if total else -1,
                               f"{self.item.name}: {mb:.1f}" + (f" / {total / 1e6:.1f} MB" if total else " MB"))
        try:
            install_item(self.item, self.models_dir, progress=prog, cancel=self._cancel)
            self.finished_ok.emit(self.item.id)
        except DownloadCancelled: self.cancelled.emit()
        except (DownloadError, OSError) as e: self.failed.emit(str(e))
        except Exception as e: self.failed.emit(f"Unexpected error: {type(e).__name__}: {e}")
