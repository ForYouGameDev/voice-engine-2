import http.server, threading, zipfile, io, os, pytest
from pathlib import Path
from src.core.downloader import download, safe_extract_zip, DownloadError, DownloadCancelled
from src.core import model_catalog as mc

DATA = os.urandom(300_000)

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path != "/f.bin": self.send_response(404); self.end_headers(); return
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].rstrip("-"))
            self.send_response(206); self.send_header("Content-Length", str(len(DATA) - start)); self.end_headers(); self.wfile.write(DATA[start:])
        else:
            self.send_response(200); self.send_header("Content-Length", str(len(DATA))); self.end_headers(); self.wfile.write(DATA)

def serve():
    srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"

def test_download_and_resume(tmp_path):
    srv, base = serve()
    try:
        seen = []
        out = download(base + "/f.bin", tmp_path / "a" / "f.bin", allow_http=True, progress=lambda d, t: seen.append((d, t)))
        assert out.read_bytes() == DATA and seen[-1] == (len(DATA), len(DATA))
        (tmp_path / "r.bin.part").write_bytes(DATA[:100_000])            # interrupted earlier
        assert download(base + "/f.bin", tmp_path / "r.bin", allow_http=True).read_bytes() == DATA
        assert not (tmp_path / "r.bin.part").exists()
    finally: srv.shutdown()

def test_404_rejects_http_and_cancel(tmp_path):
    srv, base = serve()
    try:
        with pytest.raises(DownloadError): download(base + "/nope", tmp_path / "x", allow_http=True, retries=0)
        with pytest.raises(DownloadError): download(base + "/f.bin", tmp_path / "x")            # http not allowed by default
        import threading as th; ev = th.Event(); ev.set()
        with pytest.raises(DownloadCancelled): download(base + "/f.bin", tmp_path / "c", allow_http=True, cancel=ev)
    finally: srv.shutdown()

def test_zip_slip_blocked(tmp_path):
    z = tmp_path / "e.zip"
    with zipfile.ZipFile(z, "w") as f: f.writestr("../evil.txt", "x")
    with pytest.raises(DownloadError): safe_extract_zip(z, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()

def test_catalog_sources_are_safe_and_explicit():
    mc.validate_catalog()
    assert {i.id for i in mc.CATALOG} >= {"piper-engine", "piper-voice-pratham"}
    assert all("NON-COMMERCIAL" in i.licence for i in mc.CATALOG if i.name.startswith("Hindi voice"))

def test_installed_delete_verify(tmp_path):
    v = mc.get_item("piper-voice-pratham"); e = mc.get_item("piper-engine")
    assert not mc.is_installed(v, tmp_path) and mc.verify_item(v, tmp_path)[0] is False
    for f in v.files:
        p = tmp_path / f.rel_path; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'{"audio": {"sample_rate": 22050}}' if f.rel_path.endswith(".json") else b"x" * 1_200_000)
    assert mc.is_installed(v, tmp_path) and mc.verify_item(v, tmp_path)[0]
    (tmp_path / "piper" / "piper.exe").write_bytes(b"x"); assert mc.is_installed(e, tmp_path)
    mc.delete_item(e, tmp_path)
    assert not mc.is_installed(e, tmp_path) and mc.is_installed(v, tmp_path)   # voices kept
    mc.delete_item(v, tmp_path); assert not mc.is_installed(v, tmp_path)
