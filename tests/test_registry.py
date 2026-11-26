import pytest
from src.engines.engine_registry import list_engines, get_adapter

def test_states_honest(tmp_path, monkeypatch):
    monkeypatch.delenv("LVS_TEST_MODE", raising=False)
    e = {x.id: x for x in list_engines(tmp_path)}
    assert e["xtts"].state == "not_integrated" and e["piper"].state == "not_installed"
    assert e["chatterbox"].state == "not_installed" and "test-tone" not in e
    with pytest.raises(ValueError): get_adapter("xtts", tmp_path)

def test_missing_dependencies_raise_clean_errors(tmp_path, monkeypatch):
    from src.engines.base_adapter import EngineNotInstalled
    monkeypatch.setenv("PATH", "")
    with pytest.raises(EngineNotInstalled): get_adapter("piper", tmp_path).initialize()
    with pytest.raises(EngineNotInstalled): get_adapter("chatterbox", tmp_path).initialize()

def test_chatterbox_capabilities_truthful(tmp_path):
    c = get_adapter("chatterbox", tmp_path).get_capabilities()
    assert c.emotion_params and c.cloning and not c.speed and "hi" in c.languages
