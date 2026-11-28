"""Resumable, cancellable HTTPS downloader (stdlib only). Only called after the user confirms."""
from __future__ import annotations
import http.client, os, time, zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class DownloadError(Exception): pass
class DownloadCancelled(Exception): pass


def download(url: str, dest, *, progress=None, cancel=None, retries: int = 3, timeout: float = 30,
             allow_http: bool = False) -> Path:
    scheme = urlparse(url).scheme
    if scheme != "https" and not (allow_http and scheme == "http"):
        raise DownloadError("Only https downloads are allowed.")
    dest = Path(dest); part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            have = part.stat().st_size if part.exists() else 0
            headers = {"User-Agent": "LocalVoiceStudio"}
            if have: headers["Range"] = f"bytes={have}-"
            with urlopen(Request(url, headers=headers), timeout=timeout) as r:
                if have and r.status != 206: have = 0  # server ignored Range -> restart
                cl = r.headers.get("Content-Length")
                total = int(cl) + have if cl else None
                done = have
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        chunk = r.read(1 << 16)
                        if not chunk: break
                        if cancel is not None and cancel.is_set(): raise DownloadCancelled()
                        f.write(chunk); done += len(chunk)
                        if progress: progress(done, total)
            if total is not None and part.stat().st_size != total:
                part.unlink(missing_ok=True); raise DownloadError("Downloaded size does not match; file removed.")
            os.replace(part, dest); return dest
        except DownloadCancelled: raise
        except DownloadError: raise
        except HTTPError as e:
            if e.code == 416: part.unlink(missing_ok=True); last = e
            elif 400 <= e.code < 500: raise DownloadError(f"HTTP {e.code}: file not found or not allowed ({url})")
            else: last = e
        except (URLError, OSError, TimeoutError, http.client.HTTPException) as e:
            last = e
        if attempt < retries: time.sleep(min(2 ** attempt, 5))
    raise DownloadError(f"Download failed after {retries + 1} attempts: {last}")


def safe_extract_zip(zip_path, dest) -> None:
    dest = Path(dest).resolve(); dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            t = (dest / name).resolve()
            if t != dest and not str(t).startswith(str(dest) + os.sep):
                raise DownloadError(f"Unsafe path in archive: {name}")
        z.extractall(dest)
