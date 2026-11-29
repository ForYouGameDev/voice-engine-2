from __future__ import annotations
import os, sys
from pathlib import Path
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QPushButton,
                               QLabel, QProgressBar, QMessageBox, QFileDialog, QAbstractItemView, QPlainTextEdit,
                               QInputDialog, QLineEdit)
from ..core import config as cfgmod
from ..core.model_catalog import CATALOG, is_installed, delete_item, verify_item
from ..workers.model_download_worker import ModelInstallWorker
from ..workers.parler_setup_worker import ParlerSetupWorker
from ..core.parler_setup import setup_parler
from ..core.mithi_setup import setup_mithi


class ModelManagerPage(QWidget):
    changed = Signal()   # emitted after install/delete so Studio can refresh its voice list

    def __init__(self, cfg):
        super().__init__(); self.setObjectName("page"); self.cfg = cfg; self.worker = None
        root = QVBoxLayout(self)
        t = QLabel("Model Manager"); t.setObjectName("h1"); root.addWidget(t)
        self.path_lbl = QLabel(); self.path_lbl.setWordWrap(True); root.addWidget(self.path_lbl)
        self.table = QTableWidget(len(CATALOG), 5); self.table.setHorizontalHeaderLabels(["Name", "Type", "Size", "Licence", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 300); self.table.setColumnWidth(3, 220); root.addWidget(self.table, 1)
        row = QHBoxLayout(); root.addLayout(row)
        for text, fn in (("Install selected", self.install), ("Delete selected", self.delete), ("Verify selected", self.verify),
                         ("Open folder", self.open_folder), ("Change folder…", self.change_folder)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
            if text.startswith("Install"): self.btn_install = b
        self.cancel_btn = QPushButton("Cancel download"); self.cancel_btn.setEnabled(False); self.cancel_btn.clicked.connect(self.cancel); row.addWidget(self.cancel_btn)
        row.addStretch()
        self.bar = QProgressBar(); root.addWidget(self.bar)
        self.logbox = QPlainTextEdit(); self.logbox.setReadOnly(True); self.logbox.setMaximumBlockCount(600); self.logbox.setMaximumHeight(160)
        self.logbox.setPlaceholderText("Setup log appears here (Indic Parler-TTS install)"); root.addWidget(self.logbox)
        self.msg = QLabel("Nothing is downloaded until you confirm. Chatterbox (multi-GB) is manual: see README. Indic Parler and Mithi install in one click (asks first)."); self.msg.setWordWrap(True); root.addWidget(self.msg)
        self.refresh()

    @property
    def mdir(self): return self.cfg.models_path

    def refresh(self):
        self.path_lbl.setText(f"Models folder: {self.mdir}")
        for r, it in enumerate(CATALOG):
            vals = [it.name, it.kind, it.size_label, it.licence.split(".")[0][:40], "Installed" if is_installed(it, self.mdir) else "Not installed"]
            for c, v in enumerate(vals): self.table.setItem(r, c, QTableWidgetItem(v))

    def _sel(self):
        r = self.table.currentRow()
        if r < 0: self.msg.setText("Select a row first."); return None
        return CATALOG[r]

    def install(self):
        it = self._sel()
        if not it or (self.worker and self.worker.isRunning()): return
        if is_installed(it, self.mdir): self.msg.setText("Already installed."); return
        if it.kind == "manual": self._install_manual(it); return
        srcs = "\n".join(f"• {f.url}" for f in it.files)
        ok = QMessageBox.question(self, "Confirm download",
            f"Download {it.name}?\n\nSource:\n{srcs}\n\nSize: {it.size_label}\nLicence: {it.licence}\n"
            f"Saved to: {self.mdir}\n\n{it.note}") == QMessageBox.Yes
        if not ok: return
        self._start(ModelInstallWorker(it, self.mdir))

    def _start(self, worker):
        self.worker = worker
        worker.progress.connect(self.on_prog); worker.finished_ok.connect(self.on_ok)
        worker.failed.connect(self.on_fail); worker.cancelled.connect(self.on_cancel)
        if hasattr(worker, "log"): worker.log.connect(self.logbox.appendPlainText)
        if hasattr(worker, "need_token"): worker.need_token.connect(self.on_need_token)
        self.btn_install.setEnabled(False); self.cancel_btn.setEnabled(True); self.bar.setValue(0); worker.start()

    def _install_manual(self, it, token=None):
        fn = setup_mithi if it.id == "mithi-flash" else setup_parler
        if token is None:
            what = ("• download PyTorch (CPU), the Mithi model (~200 MB) and its Python packages + a spaCy English model\n"
                    if it.id == "mithi-flash" else
                    "• download PyTorch (CPU), parler-tts (GitHub) and the model (several GB, Hugging Face)\n")
            ok = QMessageBox.question(self, f"Install {it.name}?",
                f"This will set up {it.name} on this PC. It will:\n\n"
                f"• create a separate Python environment in {self.mdir / ('mithi' if it.id == 'mithi-flash' else 'parler')}\n"
                f"{what}"
                f"• need Python 3.11 ('py' launcher); Git is optional\n\n"
                f"Licence: {it.licence}\nNothing else is changed or sent anywhere. You can cancel at any time.\n\nContinue?") == QMessageBox.Yes
            if not ok: return
            self.logbox.clear()
        self._start(ParlerSetupWorker(self.mdir, token, setup_fn=fn, item_id=it.id))

    def on_need_token(self, detail):
        self._idle(); self.bar.setRange(0, 100)
        tok, ok = QInputDialog.getText(self, "Hugging Face token needed",
            "This model may be gated. On huggingface.co: log in, open the model page and accept its conditions, then create a "
            "READ token (Settings → Access Tokens) and paste it here.\nIt is used only for this setup and is not saved.",
            QLineEdit.Password)
        if ok and tok.strip(): self._install_manual(self._sel() or CATALOG[-1], token=tok.strip())
        else: self.msg.setText("Setup stopped: model needs a Hugging Face login (run Install again to retry).")

    def _idle(self): self.btn_install.setEnabled(True); self.cancel_btn.setEnabled(False)
    def on_prog(self, pct, m):
        self.bar.setRange(0, 0 if pct < 0 else 100)
        if pct >= 0: self.bar.setValue(pct)
        self.msg.setText(m)
    def on_ok(self, _id): self._idle(); self.bar.setRange(0, 100); self.bar.setValue(100); self.msg.setText("Installed."); self.refresh(); self.changed.emit()
    def on_fail(self, e): self._idle(); self.bar.setRange(0, 100); self.msg.setText(f"Failed: {e}"); QMessageBox.warning(self, "Download failed", f"{e}\n\nYou can press Install again to retry (partial downloads resume).")
    def on_cancel(self): self._idle(); self.bar.setRange(0, 100); self.msg.setText("Cancelled (partial file kept; Install resumes it).")
    def cancel(self):
        if self.worker: self.worker.request_cancel()

    def delete(self):
        it = self._sel()
        if not it: return
        if QMessageBox.question(self, "Delete", f"Delete {it.name} from disk?") == QMessageBox.Yes:
            try: delete_item(it, self.mdir)
            except OSError as e: QMessageBox.warning(self, "Delete failed", str(e))
            self.refresh(); self.changed.emit()

    def verify(self):
        it = self._sel()
        if it: ok, m = verify_item(it, self.mdir); self.msg.setText(("✔ " if ok else "✖ ") + m)

    def open_folder(self):
        self.mdir.mkdir(parents=True, exist_ok=True)
        try: os.startfile(str(self.mdir))  # Windows
        except Exception: self.msg.setText(str(self.mdir))

    def change_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Choose models folder", str(self.mdir))
        if d: self.cfg.model_dir = d; cfgmod.save_config(self.cfg); self.refresh(); self.changed.emit()
