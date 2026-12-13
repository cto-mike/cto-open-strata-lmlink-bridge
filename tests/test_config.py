"""bridge.config: the model-matching rules of find_entry (one per documented case)."""
import os

from bridge import config


def make_entry(tmp_path, name="test-model", gguf="D:/AI/strata/models/x.gguf", **extra):
    e = {"name": name, "url": "http://127.0.0.1:9900"}
    if gguf is not None:
        e["gguf"] = str(gguf)
    e.update(extra)
    return e


def test_empty_model_matches_nothing():
    assert config.find_entry({"models": []}, None) is None
    assert config.find_entry({"models": []}, "") is None


def test_exact_gguf_match(tmp_path):
    gguf = tmp_path / "model.gguf"
    gguf.write_bytes(b"x")
    entry = make_entry(tmp_path, gguf=str(gguf))
    assert config.find_entry({"models": [entry]}, str(gguf)) is entry


def test_match_all_catches_any_model():
    entry = make_entry(tmp_path=None, gguf=None, match_all=True, kind="openai")
    assert config.find_entry({"models": [entry]}, "C:/anywhere/other.gguf") is entry


def test_installer_folder_rule(tmp_path):
    # A hardlink (Windows) or copy of the entry's gguf does NOT resolve to the original path,
    # so only the ".../strata/<name>/" folder the installer links/copies into can match it.
    link_dir = tmp_path / "models" / "strata" / "test-model"
    link_dir.mkdir(parents=True)
    link = link_dir / "model.gguf"
    link.write_bytes(b"x")  # a copy, like the cross-volume fallback
    entry = make_entry(tmp_path, gguf="D:/never/on/this/volume.gguf")
    assert config.find_entry({"models": [entry]}, str(link)) is entry


def test_folder_rule_needs_both_levels(tmp_path):
    # ".../strata/<name>/" must be the whole suffix: a wrong parent or a wrong grandparent
    # must NOT match.
    wrong_parent = tmp_path / "strata" / "other-name" / "model.gguf"
    wrong_parent.parent.mkdir(parents=True)
    wrong_parent.write_bytes(b"x")
    wrong_grand = tmp_path / "elsewhere" / "test-model" / "model.gguf"
    wrong_grand.parent.mkdir(parents=True)
    wrong_grand.write_bytes(b"x")
    entry = make_entry(tmp_path)
    assert config.find_entry({"models": [entry]}, str(wrong_parent)) is None
    assert config.find_entry({"models": [entry]}, str(wrong_grand)) is None


def test_first_entry_wins():
    a = make_entry(None, name="a", match_all=True)
    b = make_entry(None, name="b", match_all=True)
    assert config.find_entry({"models": [a, b]}, "any.gguf") is a


def test_load_config_tolerates_bom(tmp_path):
    # Windows tools (e.g. PowerShell 5.1 Set-Content -Encoding utf8) write a BOM; a hand-edited
    # bridge.json must still load.
    p = tmp_path / "bridge.json"
    p.write_bytes(b"\xef\xbb\xbf" + b'{"version": 1, "models": [{"name": "m"}]}')
    CFG = config.load_config(str(p))
    assert CFG["models"][0]["name"] == "m"


def test_port_of():
    assert config.port_of({"url": "http://127.0.0.1:18500"}) == 18500
    assert config.port_of({"url": "http://127.0.0.1"}) == 80
    assert config.port_of({}) == 8080  # default url is http://127.0.0.1:8080
    assert config.port_of({"url": "https://example.org"}) == 443