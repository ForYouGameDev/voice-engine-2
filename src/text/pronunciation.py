"""User pronunciation dictionary (JSON). Whole-word, Unicode-safe replacement."""
from __future__ import annotations
import json, os, re, tempfile
from pathlib import Path

WORD = r"[\w\u0900-\u097F]"


class PronunciationDict:
    def __init__(self, path: Path | None = None):
        self.path = path; self.entries: dict[str, str] = {}
        if path: self.load()

    def load(self):
        try: self.entries = json.loads(Path(self.path).read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError): self.entries = {}

    def save(self):
        if not self.path: return
        p = Path(self.path); p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(self.entries, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)

    def add(self, word: str, spoken: str):
        if not word.strip() or not spoken.strip(): raise ValueError("word and pronunciation required")
        self.entries[word.strip()] = spoken.strip()

    def apply(self, text: str) -> str:
        # longest keys first so multi-word entries win
        for k in sorted(self.entries, key=len, reverse=True):
            pat = re.compile(r"(?<!" + WORD + r")" + re.escape(k) + r"(?!" + WORD + r")", re.IGNORECASE)
            text = pat.sub(lambda _m, v=self.entries[k]: v, text)
        return text
