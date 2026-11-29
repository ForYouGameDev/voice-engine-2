from __future__ import annotations
import shutil
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit, QPushButton, QLabel, QInputDialog,
                               QComboBox, QCheckBox, QSlider, QProgressBar, QFileDialog, QMessageBox, QFormLayout)
from ..core import config as cfgmod
from ..core.audio_pipeline import GenSettings
from ..text.emotions import PRESETS, STORY_PRESETS
from ..engines.engine_registry import list_engines
from ..engines import piper_adapter, parler_adapter, mithi_adapter
from ..workers.generation_worker import GenerationWorker
from ..audio.audio_player import AudioPlayer
from ..text.pronunciation import PronunciationDict

WORDS_PER_SEC = 2.4  # rough estimate only


class Slider(QWidget):
    def __init__(self, lo, hi, val, scale=100, fmt="{:.2f}"):
        super().__init__(); l = QHBoxLayout(self); l.setContentsMargins(0, 0, 0, 0)
        self.s = QSlider(Qt.Horizontal); self.s.setRange(int(lo * scale), int(hi * scale)); self.s.setValue(int(val * scale))
        self.lbl = QLabel(); self.scale, self.fmt = scale, fmt; l.addWidget(self.s); l.addWidget(self.lbl)
        self.s.valueChanged.connect(lambda: self.lbl.setText(fmt.format(self.value()))); self.lbl.setText(fmt.format(self.value()))
    def value(self): return self.s.value() / self.scale


class StudioPage(QWidget):
    def __init__(self, cfg):
        super().__init__(); self.setObjectName("page"); self.cfg = cfg; self.worker = None
        self.data = cfgmod.default_data_dir(); self.player = AudioPlayer(); self.last_path = None
        root = QVBoxLayout(self)
        title = QLabel("Studio"); title.setObjectName("h1"); root.addWidget(title)
        self.edit = QPlainTextEdit(); self.edit.setPlaceholderText("यहाँ टेक्स्ट लिखें / paste text here…")
        root.addWidget(self.edit, 1)
        self.counter = QLabel(""); root.addWidget(self.counter)
        row = QHBoxLayout(); root.addLayout(row)
        b = QPushButton("Import TXT"); b.clicked.connect(self.import_txt); row.addWidget(b)
        b = QPushButton("Clear"); b.clicked.connect(self.edit.clear); row.addWidget(b)
        b = QPushButton("Add pronunciation…"); b.clicked.connect(self.add_pron); row.addWidget(b); row.addStretch()
        form = QFormLayout(); root.addLayout(form)
        self.voice = QComboBox(); form.addRow("Engine / voice", self.voice)
        self.en_voice = QComboBox(); form.addRow("English voice (mixed mode)", self.en_voice)
        self.lang = QComboBox(); self.lang.addItems(["hi", "en", "hinglish"]); self.lang.setCurrentText(cfg.language)
        form.addRow("Language", self.lang)
        self.mode = QComboBox()
        self.mode.addItem("Normalize (Hindi / English text)", "normalize")
        self.mode.addItem("Hinglish (Roman) -> Hindi voice", "hinglish_to_hindi")
        self.mode.addItem("Mixed: Hindi voice + English voice (best for English words)", "mixed_voices")
        self.mode.addItem("Preserve text as written", "preserve")
        form.addRow("Text handling", self.mode)
        self.lang.currentTextChanged.connect(self.on_lang)
        self.speed = Slider(0.6, 1.5, 1.0); form.addRow("Speed", self.speed)
        self.vol = Slider(0.2, 1.2, 1.0); form.addRow("Volume", self.vol)
        self.spause = Slider(0, 1500, 350, 1, "{:.0f} ms"); form.addRow("Sentence pause", self.spause)
        self.ppause = Slider(0, 3000, 700, 1, "{:.0f} ms"); form.addRow("Paragraph pause", self.ppause)
        self.emo = QComboBox(); self.emo.addItems(list(PRESETS)); form.addRow("Emotion", self.emo)
        self.inten = Slider(0, 100, 60, 1, "{:.0f}"); form.addRow("Emotion intensity", self.inten)
        self.story = QComboBox(); self.story.addItems(["Off (no automatic changes)"] + list(STORY_PRESETS))
        form.addRow("Storytelling preset", self.story)
        self.var = QCheckBox("Natural variation (slight speed changes between sentences; untick for flat/steady delivery)")
        self.var.setChecked(True); root.addWidget(self.var)
        self.cap = QLabel(""); self.cap.setWordWrap(True); root.addWidget(self.cap)
        self.voice.currentIndexChanged.connect(self.update_cap)
        self.info = QLabel(""); self.info.setWordWrap(True); self.info.setObjectName("warn"); root.addWidget(self.info)
        r2 = QHBoxLayout(); root.addLayout(r2)
        self.gen = QPushButton("Generate"); self.gen.clicked.connect(self.generate); r2.addWidget(self.gen)
        self.cancel = QPushButton("Cancel"); self.cancel.setEnabled(False); self.cancel.clicked.connect(self.cancel_gen); r2.addWidget(self.cancel)
        self.bar = QProgressBar(); r2.addWidget(self.bar, 1)
        self.status = QLabel("Ready"); root.addWidget(self.status)
        r3 = QHBoxLayout(); root.addLayout(r3)
        self.play = QPushButton("Play / Pause"); self.play.clicked.connect(self.player.toggle); r3.addWidget(self.play)
        self.stop = QPushButton("Stop"); self.stop.clicked.connect(self.player.stop); r3.addWidget(self.stop)
        self.seek = QSlider(Qt.Horizontal); r3.addWidget(self.seek, 1)
        self.seek.sliderMoved.connect(self.player.seek); self.player.position.connect(self.seek.setValue)
        self.player.duration.connect(self.seek.setMaximum)
        self.save = QPushButton("Export WAV…"); self.save.clicked.connect(self.export); r3.addWidget(self.save)
        for w in (self.play, self.stop, self.seek, self.save): w.setEnabled(False)
        if not self.player.available: self.status.setText("Ready (no audio output device found: playback disabled, export still works)")
        self.edit.textChanged.connect(self.update_counter); self._draft_timer = QTimer(self, singleShot=True, interval=1000)
        self._draft_timer.timeout.connect(self.save_draft); self.edit.textChanged.connect(self._draft_timer.start)
        self.load_draft(); self.refresh_voices(); self.update_counter()

    # --- drafts / counters
    @property
    def draft_path(self) -> Path: return self.data / "drafts" / "studio.txt"
    def load_draft(self):
        try: self.edit.setPlainText(self.draft_path.read_text(encoding="utf-8"))
        except OSError: pass
    def save_draft(self):
        try: self.draft_path.parent.mkdir(parents=True, exist_ok=True); self.draft_path.write_text(self.edit.toPlainText(), encoding="utf-8")
        except OSError: pass
    def update_counter(self):
        t = self.edit.toPlainText(); w = len(t.split())
        self.counter.setText(f"{len(t)} chars · {w} words · ≈ {w / WORDS_PER_SEC:.0f} s of audio (rough estimate)")
    def import_txt(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import text", "", "Text (*.txt)")
        if not p: return
        try: self.edit.setPlainText(Path(p).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError) as e: QMessageBox.warning(self, "Import failed", str(e))

    # --- engines
    def refresh_voices(self):
        self.voice.clear(); self.en_voice.clear(); self.en_voice.addItem("(none: English → Devanagari)", None)
        for v in piper_adapter.list_voices(self.cfg.models_path):
            if v.stem.startswith("en_"): self.en_voice.addItem(v.stem, v.stem)
        for e in list_engines(self.cfg.models_path):
            if e.state != "ready": continue
            if e.id == "piper":
                for v in piper_adapter.list_voices(self.cfg.models_path): self.voice.addItem(f"Piper · {v.stem}", ("piper", v.stem))
            elif e.id == "parler":
                for sp, d in parler_adapter.SPEAKERS.items(): self.voice.addItem(f"Indic Parler · {sp} ({d})", ("parler", sp))
            elif e.id == "mithi":
                for sp, d in mithi_adapter.VOICES.items(): self.voice.addItem(f"Mithi · {sp} ({d})", ("mithi", sp))
            else: self.voice.addItem(e.name, (e.id, None))
        if not self.voice.count():
            self.voice.addItem("No engine installed (open Model Manager)", None)
        self.update_cap()

    def add_pron(self):
        """Teach the app how to say a word/name, e.g. Nizamuddin -> निज़ामुद्दीन. Saved locally."""
        w, ok = QInputDialog.getText(self, "Pronunciation", "Word / name as written in your text:")
        if not ok or not w.strip(): return
        v, ok = QInputDialog.getText(self, "Pronunciation", f"How should '{w.strip()}' be spoken? (write in Devanagari)")
        if not ok or not v.strip(): return
        try:
            d = PronunciationDict(self.data / "pronunciation.json"); d.add(w, v); d.save()
            self.status.setText(f"Saved: {w.strip()} -> {v.strip()}")
        except (ValueError, OSError) as e: QMessageBox.warning(self, "Could not save", str(e))

    def on_lang(self, lang):
        want = "hinglish_to_hindi" if lang == "hinglish" else "normalize"
        cur = self.mode.currentData()
        if cur != "preserve" and cur != want: self.mode.setCurrentIndex(self.mode.findData(want))

    def update_cap(self):
        sel = self.voice.currentData()
        if not sel: self.cap.setText(""); return
        self.cap.setText({"chatterbox": "Chatterbox: real expressiveness control (exaggeration/pacing). No speed control. Needs ~3 GB+ RAM; slow on CPU.",
                          "parler": "Indic Parler-TTS: emotion is requested through a text description (real emotion; the authors say Hindi emotion is not extensively tested). Slow on CPU, needs ~4-5 GB RAM (about half in Low-RAM mode, set on the Dashboard; auto by default).",
                          "mithi": "Mithi v1 Flash: small and CPU-friendly (about 1.5 GB RAM, my estimate). Emotion is flat (model card); the app only approximates it with volume and pauses. No speed control.",
                          "piper": "Piper: no emotion model. Emotion is approximated with speed, volume and pauses only."}
                         .get(sel[0], ""))

    # --- generation
    def generate(self):
        if self.worker and self.worker.isRunning(): return  # no duplicate tasks
        sel = self.voice.currentData()
        if not sel: QMessageBox.information(self, "No engine", "Open Model Manager and install the Piper engine and a Hindi voice first."); return
        text = self.edit.toPlainText()
        if not text.strip(): QMessageBox.information(self, "Empty", "Please enter some text."); return
        s = GenSettings(language=self.lang.currentText(), speed=self.speed.value(), volume=self.vol.value(),
                        sentence_pause_ms=int(self.spause.value()), paragraph_pause_ms=int(self.ppause.value()),
                        text_mode=self.mode.currentData(), emotion=self.emo.currentText(),
                        intensity=int(self.inten.value()),
                        story_preset="" if self.story.currentIndex() == 0 else self.story.currentText(),
                        variation=0.03 if self.var.isChecked() else 0.0)
        self.worker = GenerationWorker(self.cfg, text, sel[0], sel[1], s, self.data / "outputs", self.data / "pronunciation.json",
                                    self.en_voice.currentData() if self.mode.currentData() == "mixed_voices" else None)
        self.worker.progress.connect(self.on_progress); self.worker.finished_ok.connect(self.on_done)
        self.worker.failed.connect(self.on_fail); self.worker.cancelled.connect(self.on_cancel)
        self.gen.setEnabled(False); self.cancel.setEnabled(True); self.bar.setValue(0); self.info.setText("")
        self.status.setText("Generating…"); self.worker.start()
    def cancel_gen(self):
        if self.worker: self.status.setText("Cancelling…"); self.worker.request_cancel()
    def _idle(self): self.gen.setEnabled(True); self.cancel.setEnabled(False)
    def on_progress(self, d, t, s): self.bar.setMaximum(t); self.bar.setValue(d); self.status.setText(f"Chunk {d}/{t}: {s}")
    def on_done(self, path, info):
        self._idle(); self.last_path = path; self.player.load(path)
        for w in (self.play, self.stop, self.seek): w.setEnabled(self.player.available)
        self.save.setEnabled(True)
        self.status.setText(f"Done: {info['duration']:.1f}s audio in {info['elapsed']:.1f}s (RTF {info['rtf']:.2f}) · {path}")
        self.info.setText("\n".join(info["warnings"]))
    def on_fail(self, msg): self._idle(); self.status.setText("Failed"); QMessageBox.warning(self, "Generation failed", msg)
    def on_cancel(self): self._idle(); self.status.setText("Cancelled")
    def export(self):
        if not self.last_path: return
        p, _ = QFileDialog.getSaveFileName(self, "Export WAV", "voice.wav", "WAV (*.wav)")
        if p:
            try: shutil.copyfile(self.last_path, p)
            except OSError as e: QMessageBox.warning(self, "Export failed", str(e))
