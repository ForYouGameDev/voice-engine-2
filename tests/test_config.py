from src.core.config import AppConfig, load_config, save_config


def test_roundtrip(tmp_path):
    c = AppConfig(ram_profile="12", language="hi"); save_config(c, tmp_path)
    assert load_config(tmp_path).ram_profile == "12"


def test_corrupt_falls_back(tmp_path):
    (tmp_path / "config.json").write_text("{bad", encoding="utf-8")
    assert load_config(tmp_path).ram_profile == "8"


def test_unknown_keys_ignored(tmp_path):
    (tmp_path / "config.json").write_text('{"zzz":1,"language":"en"}', encoding="utf-8")
    assert load_config(tmp_path).language == "en"
