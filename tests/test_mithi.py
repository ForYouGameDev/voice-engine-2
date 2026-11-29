import sys, json, pytest
from src.engines import mithi_adapter as ma
from src.engines.base_adapter import EngineError, EngineNotInstalled
from src.engines.engine_registry import list_engines, get_adapter
from src.core import model_catalog as mc, mithi_setup as ms

FAKE = r'''
import sys, json, wave, math, struct
_p = sys.stdout; sys.stdout = sys.stderr
def send(o): _p.write(json.dumps(o) + "\n"); _p.flush()
for line in sys.stdin:
    r = json.loads(line)
    if r["cmd"] == "init": send({"ok": True})
    elif r["cmd"] == "gen":
        if "FAIL" in r["prompt"]: send({"ok": False, "error": "boom"}); continue
        w = wave.open(r["out"], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(struct.pack("<h", 1000) * (4000 if r["voice"] == "satvik" else 8000) + b""); w.close()
        send({"ok": True, "sr": 24000})
    elif r["cmd"] == "quit": break
'''

def fake(tmp_path): return ma.MithiAdapter(tmp_path, python_exe=sys.executable, worker_source=FAKE, init_timeout=20, gen_timeout=20)

def test_real_worker_source_compiles_and_protocol_newline_is_real():
    compile(ma.WORKER_SRC, "w", "exec")
    assert '+ "\\n")' in ma.WORKER_SRC and '+ "\\\\n")' not in ma.WORKER_SRC     # must be a real newline escape in the worker

def test_generate_voices_language_errors_and_unload(tmp_path):
    a = fake(tmp_path); a.initialize("Satvik")
    try:
        assert len(a.generate("नमस्ते")[0]) == 4000
        with pytest.raises(EngineError): a.generate("FAIL x")
        assert a.generate("फिर से")[1] == 24000                 # still usable after an error reply
        with pytest.raises(EngineError): a.generate("hello", language="ta")   # unsupported language
    finally: a.unload()
    assert a.proc is None
    b = fake(tmp_path); b.initialize("Charvi")
    try: assert len(b.generate("नमस्ते")[0]) == 8000
    finally: b.unload()

def test_capabilities_are_honest_and_memory_estimate(tmp_path):
    c = fake(tmp_path).get_capabilities()
    assert not (c.emotion or c.emotion_params or c.speed or c.seed or c.cloning or c.prosody)
    assert fake(tmp_path).get_memory_estimate() == ma.MEM_MB and ma.MEM_MB < 2000 and fake(tmp_path).supports_low_ram is False

def test_not_installed_and_marker_required(tmp_path):
    assert ma.is_installed(tmp_path)[0] is False
    with pytest.raises(EngineNotInstalled): ma.MithiAdapter(tmp_path).initialize("Charvi")
    root, py, model, marker = ma.paths(tmp_path)
    py.parent.mkdir(parents=True); py.write_text("x"); model.mkdir(parents=True); (model / "config.json").write_text("{}")
    assert ma.is_installed(tmp_path) == (False, "Setup did not finish (press Install in Model Manager again)")
    marker.write_text("ok"); assert ma.is_installed(tmp_path)[0] is True

def test_registry_catalog_and_setup_steps(tmp_path):
    e = {x.id: x for x in list_engines(tmp_path)}
    assert e["mithi"].state == "not_installed" and isinstance(get_adapter("mithi", tmp_path), ma.MithiAdapter)
    it = mc.get_item("mithi-flash"); assert it.kind == "manual" and mc.is_installed(it, tmp_path) is False
    st = ms.build_steps(tmp_path, ["py", "-3.11"])
    assert all(isinstance(s.argv, list) for s in st) and st[-1].argv[1:2] == ["-c"]
    assert any("requirements.txt" in " ".join(s.argv) for s in st) and any("spacy" in s.argv for s in st)
