import threading, numpy as np, pytest
from src.audio.stitching import stitch, normalize_peak, silence
from src.audio.audio_export import export_audio, safe_name, ExportError
from src.core.audio_pipeline import generate_audio, GenSettings, GenerationError
from src.engines.test_adapter import ToneAdapter
from src.engines.base_adapter import Cancelled, EngineError

SR = 16000
def tone(n=1600): return (0.5 * np.sin(np.arange(n) / 10)).astype(np.float32)

def test_stitch_pause_length_and_no_clip():
    out = stitch([(tone(), 500), (tone(), 0)], SR)
    assert len(out) > SR * 0.5 and np.max(np.abs(out)) <= 1.0

def test_normalize_peak_safe():
    a = normalize_peak(tone() * 3); assert np.max(np.abs(a)) <= 0.9
    assert np.all(normalize_peak(np.zeros(10, dtype=np.float32)) == 0)

def test_pipeline_end_to_end():
    ad = ToneAdapter(); r = generate_audio("नमस्ते दोस्तो। आज ₹500 मिले।\n\nफिर मिलेंगे।", ad, GenSettings(chunk_chars=40))
    assert r.chunks >= 2 and r.duration_s > 0.5 and r.sr == SR
    assert any("पाँच सौ रुपये" in c for c in ad.calls)

def test_tags_not_sent_to_engine():
    ad = ToneAdapter(); generate_audio("Hello [Excited] there [Pause] bye", ad, GenSettings(language="en"))
    assert all("[" not in c for c in ad.calls)

def test_empty_and_failure():
    with pytest.raises(GenerationError): generate_audio("  ", ToneAdapter(), GenSettings())
    with pytest.raises(GenerationError):
        generate_audio("bad", ToneAdapter(fail_on={"bad"}), GenSettings(language="en"))

def test_cancel():
    ev = threading.Event(); ad = ToneAdapter()
    def prog(d, t, _): ev.set()
    with pytest.raises(Cancelled):
        generate_audio("एक।\nदो।\nतीन।\nचार।", ad, GenSettings(chunk_chars=40), progress=prog, cancel=ev)
    assert len(ad.calls) == 1

def test_export_roundtrip_and_invalid(tmp_path):
    import wave
    p = export_audio(tmp_path / "a" / "x.wav", tone(), SR)
    with wave.open(str(p)) as w: assert w.getframerate() == SR and w.getnframes() == 1600
    with pytest.raises(ExportError): export_audio(tmp_path / "x.xyz", tone(), SR)
    assert safe_name('a/b:c*') == "a_b_c_"
