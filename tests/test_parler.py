import sys, threading, time, pytest
from src.engines.parler_adapter import ParlerAdapter, build_description, WORKER_SRC, is_installed, SPEAKERS
from src.engines.base_adapter import EngineError, Cancelled, EngineNotInstalled
from src.engines.engine_registry import list_engines, get_adapter
from src.core.audio_pipeline import generate_audio, GenSettings
from src.core import model_catalog as mc

FAKE = r'''
import sys, json, wave, math, struct, time
_p = sys.stdout; sys.stdout = sys.stderr
def send(o): _p.write(json.dumps(o) + "\n"); _p.flush()
for line in sys.stdin:
    r = json.loads(line)
    if r["cmd"] == "init": send({"ok": True})
    elif r["cmd"] == "gen":
        if "FAIL" in r["prompt"]: send({"ok": False, "error": "boom"}); continue
        if "CRASH" in r["prompt"]: sys.exit(3)
        if "SLOW" in r["prompt"]: time.sleep(30)
        w = wave.open(r["out"], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 10))) for i in range(8000))); w.close()
        send({"ok": True, "sr": 24000})
    elif r["cmd"] == "quit": break
'''

def fake(tmp_path): return ParlerAdapter(tmp_path, python_exe=sys.executable, worker_source=FAKE, init_timeout=20, gen_timeout=20)

def test_real_worker_source_is_valid_python():
    compile(WORKER_SRC, "worker", "exec")

def test_description_reflects_emotion_intensity_and_pace():
    d = build_description("Divya", {"emotion": "sad", "level": 85}, 0.85)
    assert d.startswith("Divya") and "sad" in d and "highly expressive" in d and "slow pace" in d and "very clear audio" in d
    assert "slightly expressive" in build_description("Rohit", {"emotion": "neutral", "level": 10}, 1.0)
    assert "fast pace" in build_description("Rohit", {}, 1.2)

def test_generate_through_worker_and_unload(tmp_path):
    a = fake(tmp_path); a.initialize("Rohit")
    try:
        audio, sr = a.generate("नमस्ते", style={"emotion": "happy", "level": 60})
        assert sr == 24000 and len(audio) == 8000 and a.speaker == "Rohit" and "Rohit" in a.last_description
        assert a.generate("दूसरा")[1] == 24000                    # model stays loaded between calls
    finally: a.unload()
    assert a.proc is None

def test_errors_and_crash_are_clean(tmp_path):
    a = fake(tmp_path); a.initialize()
    with pytest.raises(EngineError): a.generate("FAIL please")
    assert a.generate("ok again")[1] == 24000                     # still usable after an error reply
    with pytest.raises(EngineError): a.generate("CRASH now")
    with pytest.raises(EngineError): a.generate("after crash")
    a.unload()

def test_cancel_kills_slow_generation(tmp_path):
    a = fake(tmp_path); a.initialize()
    threading.Timer(0.6, a.cancel).start(); t = time.time()
    with pytest.raises(Cancelled): a.generate("SLOW one")
    assert time.time() - t < 10; a.unload()

def test_pipeline_sends_emotion_to_parler(tmp_path):
    a = fake(tmp_path); a.initialize("Divya")
    try:
        r = generate_audio("वह चुप हो गया...\nरुक जाओ!", a, GenSettings(story_preset="Mahabharat Storytelling"))
        assert r.sr == 24000 and r.chunks == 2 and not any("no emotion model" in w for w in r.warnings)
    finally: a.unload()

def test_not_installed_and_registry(tmp_path, monkeypatch):
    assert is_installed(tmp_path)[0] is False
    with pytest.raises(EngineNotInstalled): ParlerAdapter(tmp_path).initialize("Divya")
    monkeypatch.delenv("LVS_TEST_MODE", raising=False)
    e = {x.id: x for x in list_engines(tmp_path)}
    assert e["parler"].state == "not_installed" and isinstance(get_adapter("parler", tmp_path), ParlerAdapter)
    c = get_adapter("parler", tmp_path).get_capabilities()
    assert c.emotion_params and not c.cloning and SPEAKERS["Divya"].startswith("female")

def test_catalog_manual_item(tmp_path):
    it = mc.get_item("parler-indic"); mc.validate_catalog()
    assert it.kind == "manual" and not mc.is_installed(it, tmp_path) and mc.verify_item(it, tmp_path)[0] is False
    with pytest.raises(Exception): mc.install_item(it, tmp_path)
    root = tmp_path / "parler"; (root / "model").mkdir(parents=True); (root / "model" / "keep.txt").write_text("x")
    mc.delete_item(it, tmp_path); assert not root.exists()
