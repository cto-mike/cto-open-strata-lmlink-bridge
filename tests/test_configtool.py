"""Config-tool tests: validation rules, bridge.json editing, the split-machine checklist, and probe
against a local mock upstream (no real Strata or LM Studio needed)."""
import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from bridge import configtool, installer


def ns(**kw):
    return argparse.Namespace(**kw)


def good_bridge(tmp):
    cfg = {"version": 1, "fallback_backend": "fb", "models": [
        {"name": "m1", "gguf": "g1", "url": "http://127.0.0.1:18500"}]}
    p = tmp / "bridge.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


# --------------------------------------------------------------------------------------------- validate / detect

def test_detect_labels_sides(tmp_path):
    bridge = good_bridge(tmp_path)
    run = tmp_path / "strata-x.json"
    run.write_text(json.dumps({"model_name": "x", "args": ["--native", "g"], "port": 1}))
    other = tmp_path / "random.json"
    other.write_text("{}")
    assert configtool.detect(bridge) == ("bridge registry", configtool.CLIENT)
    assert configtool.detect(run) == ("Strata run config", configtool.SERVER)
    assert configtool.detect(other)[1] == configtool.UNKNOWN


def test_validate_good_bridge(tmp_path, capsys):
    p = good_bridge(tmp_path)
    configtool.cmd_validate(ns(paths=[str(p)]))
    out = capsys.readouterr().out
    assert "OK" in out and configtool.CLIENT in out and "all good" in out


def test_validate_finds_bridge_problems(tmp_path):
    p = tmp_path / "bridge.json"
    p.write_text(json.dumps({"models": [{"name": "x", "url": "ftp://nope"},
                                        {"url": "http://h:1", "match_all": False}]}))
    kind, side, problems = configtool.check(p)
    assert kind == "bridge registry" and side == configtool.CLIENT
    assert any("http" in x for x in problems)          # url must be http(s)
    assert any("gguf" in x for x in problems)          # no gguf and no match_all


def test_validate_run_config_rules(tmp_path):
    p = tmp_path / "strata-x.json"
    p.write_text(json.dumps({"model_name": "x", "args": ["--native"]}))   # --native with no path
    kind, side, problems = configtool.check(p)
    assert side == configtool.SERVER
    assert any("path" in x for x in problems)
    p.write_text(json.dumps({"port": "not-a-number"}))                    # not a run config by content
    assert configtool.check(p)[1] == configtool.UNKNOWN


def test_validate_broken_json(tmp_path):
    p = tmp_path / "bridge.json"
    p.write_text("{not json")
    kind, side, problems = configtool.check(p)
    assert len(problems) == 1 and "not valid JSON" in problems[0]
    with pytest.raises(SystemExit):
        configtool.cmd_validate(ns(paths=[str(p)]))


def test_validate_exit_code_on_problem(tmp_path):
    p = tmp_path / "bridge.json"
    p.write_text("{}")                                    # no models list
    with pytest.raises(SystemExit):
        configtool.cmd_validate(ns(paths=[str(p)]))


# --------------------------------------------------------------------------------------------- add/remove model

def test_add_model_creates_then_updates(tmp_path):
    p = good_bridge(tmp_path)
    configtool.cmd_add_model(ns(bridge=str(p), name="remote", url="http://192.168.1.50:8000",
                                api_key=None, api_key_env=None, gguf=None, kind=None, match_all=False,
                                protected=False, unmanaged=False, set=[]))
    cfg = json.loads(p.read_text())
    assert [m["name"] for m in cfg["models"]] == ["m1", "remote"]
    assert cfg["models"][1]["url"] == "http://192.168.1.50:8000"
    assert cfg["models"][0]["url"] == "http://127.0.0.1:18500"             # untouched
    configtool.cmd_add_model(ns(bridge=str(p), name="remote", url="http://192.168.1.51:9",
                                api_key="k", api_key_env=None, gguf=None, kind=None, match_all=False,
                                protected=True, unmanaged=False, set=["props.context_length=8192"]))
    cfg = json.loads(p.read_text())
    assert len(cfg["models"]) == 2                                          # updated, not appended
    assert cfg["models"][1]["url"] == "http://192.168.1.51:9"
    assert cfg["models"][1]["api_key"] == "k" and cfg["models"][1]["protected"] is True
    assert cfg["models"][1]["props"]["context_length"] == 8192              # JSON value, not string
    assert not p.read_bytes().startswith(b"\xef\xbb\xbf")                   # written without a BOM


def test_add_model_match_all_and_unmanaged(tmp_path):
    p = tmp_path / "bridge.json"
    p.write_text(json.dumps({"models": [{"name": "m", "gguf": "g", "url": "http://h:1",
                                         "start": {"argv": ["x"], "cwd": "."}}]}))
    configtool.cmd_add_model(ns(bridge=str(p), name="catch", url="http://any:1", api_key=None,
                                api_key_env=None, gguf=None, kind=None, match_all=True, protected=False,
                                unmanaged=True, set=[]))
    configtool.cmd_add_model(ns(bridge=str(p), name="m", url=None, api_key=None, api_key_env=None,
                                gguf=None, kind=None, match_all=False, protected=False, unmanaged=True,
                                set=[]))
    cfg = json.loads(p.read_text())
    assert "start" not in cfg["models"][0] or cfg["models"][0]["start"] is None   # --unmanaged dropped it
    assert cfg["models"][1]["match_all"] is True and cfg["models"][1]["kind"] == "openai"
    assert "gguf" not in cfg["models"][1]


def test_remove_model(tmp_path):
    p = good_bridge(tmp_path)
    configtool.cmd_remove_model(ns(name="m1", bridge=str(p)))
    assert json.loads(p.read_text())["models"] == []
    with pytest.raises(SystemExit):
        configtool.cmd_remove_model(ns(name="m1", bridge=str(p)))           # gone: says so, exits 1


def test_add_model_without_bridge_exits(tmp_path, monkeypatch):
    monkeypatch.setattr(configtool, "default_bridge", lambda: None)
    with pytest.raises(SystemExit):
        configtool.cmd_add_model(ns(bridge=None, name="x", url="http://h:1", api_key=None,
                                    api_key_env=None, gguf=None, kind=None, match_all=False,
                                    protected=False, unmanaged=False, set=[]))


# --------------------------------------------------------------------------------------------- checklist

def test_checklist_separates_sides(capsys):
    configtool.cmd_checklist(ns(side="all"))
    out = capsys.readouterr().out
    assert configtool.SERVER in out and configtool.CLIENT in out
    assert "bridge.json" in out and "native-instances" in out or "strata-*.json" in out
    assert "add-model" in out and "probe" in out
    assert installer.as_alias(f"{installer.NAME}-{installer.VERSION}") in out


def test_checklist_side_filter(capsys):
    configtool.cmd_checklist(ns(side="client"))
    out = capsys.readouterr().out
    assert "On the CLIENT machine" in out and "On the SERVER machine" not in out


# --------------------------------------------------------------------------------------------- probe

class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"status": "ok", "model": "served-model", "loaded": True}).encode()
        elif self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "served-model"}]}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def mock_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


class _HandlerCtx(_Handler):
    """/v1/models with context_length - the probe shows it, the wizard records it as props."""

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "served-model", "context_length": 131072}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def test_probe_reports_context_length(capsys):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerCtx)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        configtool.cmd_probe(ns(url=f"http://127.0.0.1:{srv.server_address[1]}",
                                api_key=None, timeout=5))
        out = capsys.readouterr().out
        assert "context: 131072" in out and "props.context_length" in out
    finally:
        srv.shutdown()
        srv.server_close()


def test_probe_reports_served_model(mock_upstream, capsys):
    configtool.cmd_probe(ns(url=mock_upstream, api_key=None, timeout=5))
    out = capsys.readouterr().out
    assert "served-model" in out and "serves:" in out
    assert "THIS computer" in out                          # loopback warning is shown


def test_probe_failure_exits_1(capsys):
    with pytest.raises(SystemExit):
        configtool.cmd_probe(ns(url="http://127.0.0.1:1", api_key=None, timeout=2))
    assert "FAILED" in capsys.readouterr().out


def test_probe_401_hint_and_key_works(capsys):
    class AuthHandler(_Handler):
        def do_GET(self):
            if not self.headers.get("Authorization"):
                self.send_error(401)
                return
            super().do_GET()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), AuthHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with pytest.raises(SystemExit):
            configtool.cmd_probe(ns(url=url, api_key=None, timeout=5))
        assert "wants an api key" in capsys.readouterr().out
        configtool.cmd_probe(ns(url=url, api_key="k", timeout=5))
        assert "served-model" in capsys.readouterr().out
    finally:
        srv.shutdown()
        srv.server_close()


def test_probe_tolerates_missing_health(capsys):
    # Some Strata builds have no /health endpoint: its 404 must not fail the probe - reachability
    # is proven by /v1/models answering (consistent with the wizard's probe classification).
    class NoHealthHandler(_Handler):
        def do_GET(self):
            if self.path == "/health":
                self.send_error(404)
                return
            super().do_GET()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), NoHealthHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        configtool.cmd_probe(ns(url=url, api_key=None, timeout=5))    # must NOT raise SystemExit
        out = capsys.readouterr().out
        assert "served-model" in out and "serves:" in out
        assert "FAILED" not in out
    finally:
        srv.shutdown()
        srv.server_close()


# --------------------------------------------------------------------------------------------- CLI wiring

def test_config_subcommand_through_installer_cli(tmp_path):
    p = good_bridge(tmp_path)
    installer.main(["config", "validate", str(p)])                    # exits 0 on a good file
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    with pytest.raises(SystemExit):
        installer.main(["config", "validate", str(bad)])


def test_show_run_config_reading(tmp_path, capsys):
    p = tmp_path / "strata-x.json"
    p.write_text(json.dumps({"model_name": "x", "args": ["--native", "g"], "port": 9000,
                             "host": "0.0.0.0"}))
    configtool.cmd_show(ns(path=str(p)))
    out = capsys.readouterr().out
    assert configtool.SERVER in out and "0.0.0.0:9000" in out and "split host" in out

def test_probe_rejected_key_hint(capsys):
    # A key that was sent but rejected (Strata's stale-key shape: 405 + authentication_error body)
    # gets the fix hint, distinct from the no-key-sent-at-all case.
    class RejectHandler(_Handler):
        def do_GET(self):
            if self.headers.get("Authorization"):
                self.send_error(405, "Invalid or missing API key")
                return
            super().do_GET()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), RejectHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with pytest.raises(SystemExit):
            configtool.cmd_probe(ns(url=url, api_key="stale", timeout=5))
        out = capsys.readouterr().out
        assert "REJECTED" in out and "add-model" in out
    finally:
        srv.shutdown()
        srv.server_close()


def test_check_bridge_link_name():
    base = {"name": "m", "url": "http://h:1", "gguf": "g.gguf"}
    assert configtool._check_bridge({"models": [dict(base, link_name="Qwen4-35B")]}) == []
    probs = configtool._check_bridge({"models": [dict(base, link_name="")]})
    assert any("link_name" in p for p in probs)


def test_check_bridge_name_prefix():
    base = {"name": "m", "url": "http://h:1", "gguf": "g.gguf"}
    assert configtool._check_bridge({"models": [base], "name_prefix": "cslb-"}) == []
    assert configtool._check_bridge({"models": [base], "name_prefix": ""}) == []   # "" disables it
    probs = configtool._check_bridge({"models": [base], "name_prefix": 5})
    assert any("name_prefix" in p for p in probs)


# --------------------------------------------------------------------------------------------- sync

def _sync_server(models_payload):
    """A local upstream whose /v1/models answers with the given per-model entries."""
    class SyncHandler(_Handler):
        def do_GET(self):
            if self.path == "/v1/models":
                body = json.dumps({"data": models_payload}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), SyncHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _sync_home(tmp_path, monkeypatch, models):
    """(backend dir, bridge path) with the fake LM Studio home wired in."""
    from bridge import wizard
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setattr(installer, "lms_home", lambda arg=None: home)
    backend = tmp_path / "backend"
    backend.mkdir(exist_ok=True)
    bridge = backend / "bridge.json"
    bridge.write_text(json.dumps({"models": models}), encoding="utf-8")
    return backend, bridge, wizard


def test_sync_creates_entries_and_links(tmp_path, monkeypatch, capsys):
    backend, bridge, wizard = _sync_home(tmp_path, monkeypatch, [])
    srv, url = _sync_server([
        {"id": "alpha-model", "context_length": 32768},
        {"id": "beta-vision", "context_length": 8192,
         "architecture": {"input_modalities": ["text", "image"]}},
    ])
    try:
        configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key="k", prune=False,
                               dry_run=False, timeout=5, lmstudio_home=None))
        cfg = json.loads(bridge.read_text())
        assert [m["name"] for m in cfg["models"]] == ["alpha-model", "beta-vision"]
        a, b = cfg["models"]
        assert a["url"] == url and a["api_key"] == "k" and a["props"]["context_length"] == 32768
        assert "modalities" not in a["props"]                    # text-only: nothing recorded
        assert b["props"]["modalities"]["vision"] is True        # the server's architecture lands in props
        assert (backend / "alpha-model.gguf").read_bytes() == wizard.GGUF_STUB   # placeholder
        link = tmp_path / "home" / "models" / "strata" / "alpha-model" / "cslb-alpha-model.gguf"
        assert link.is_file() and link.stat().st_size == len(wizard.GGUF_STUB)   # picker link
        assert a["gguf"] == str(backend / "alpha-model.gguf")
        out = capsys.readouterr().out
        assert "added   alpha-model" in out and "the server reports vision" in out  # no projector here
    finally:
        srv.shutdown()
        srv.server_close()


def test_sync_updates_existing_entry_in_place(tmp_path, monkeypatch, capsys):
    from bridge import wizard
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setattr(installer, "lms_home", lambda arg=None: home)
    backend = tmp_path / "backend"
    backend.mkdir(exist_ok=True)
    bridge = backend / "bridge.json"
    (backend / "alpha-model.gguf").write_bytes(wizard.GGUF_STUB)
    bridge.write_text(json.dumps({"models": [
        {"name": "alpha-model", "url": "http://old:1", "gguf": str(backend / "alpha-model.gguf"),
         "props": {"context_length": 4096}},
    ]}), encoding="utf-8")
    srv, url = _sync_server([{"id": "alpha-model", "context_length": 131072}])
    try:
        configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key=None, prune=False,
                               dry_run=False, timeout=5, lmstudio_home=None))
        cfg = json.loads(bridge.read_text())
        assert len(cfg["models"]) == 1                            # updated, not duplicated
        assert cfg["models"][0]["url"] == url
        assert cfg["models"][0]["props"]["context_length"] == 131072
        out = capsys.readouterr().out
        assert "updated" in out
        assert "ctx 4096 -> 131072" in out                          # the plan says WHAT changed
    finally:
        srv.shutdown()
        srv.server_close()


def test_sync_keeps_real_gguf_entries(tmp_path, monkeypatch, capsys):
    backend, bridge, _ = _sync_home(tmp_path, monkeypatch, [])
    real = backend / "real.gguf"
    real.write_bytes(b"GGUF" + b"x" * 64)                         # not a stub: a real file
    bridge.write_text(json.dumps({"models": [
        {"name": "alpha-model", "url": "http://old:1", "gguf": str(real)}]}), encoding="utf-8")
    srv, url = _sync_server([{"id": "alpha-model"}])
    try:
        configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key=None, prune=False,
                               dry_run=False, timeout=5, lmstudio_home=None))
        assert real.read_bytes() == b"GGUF" + b"x" * 64           # untouched
        assert json.loads(bridge.read_text())["models"][0]["gguf"] == str(real)
        assert "untouched" in capsys.readouterr().out
    finally:
        srv.shutdown()
        srv.server_close()


def test_sync_prune_removes_stale_placeholder_entries(tmp_path, monkeypatch, capsys):
    backend, bridge, wizard = _sync_home(tmp_path, monkeypatch, [])
    stale = backend / "stale-model.gguf"
    stale.write_bytes(wizard.GGUF_STUB)
    folder = tmp_path / "home" / "models" / "strata" / "stale-model"
    folder.mkdir(parents=True)
    (folder / "cslb-stale-model.gguf").write_bytes(wizard.GGUF_STUB)
    real = backend / "real.gguf"
    real.write_bytes(b"GGUF" + b"x" * 64)
    bridge.write_text(json.dumps({"models": [
        {"name": "stale-model", "url": "http://x:1", "gguf": str(stale)},
        {"name": "real-model", "url": "http://x:1", "gguf": str(real)},
    ]}), encoding="utf-8")
    srv, url = _sync_server([{"id": "new-model"}])
    try:
        configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key=None, prune=True,
                               dry_run=False, timeout=5, lmstudio_home=None))
        names = [m["name"] for m in json.loads(bridge.read_text())["models"]]
        assert names == ["real-model", "new-model"]               # stale gone, real + new kept
        assert not stale.exists() and not folder.exists()
        assert real.exists()                                      # real files are never pruned
        out = capsys.readouterr().out
        assert "pruned  stale-model" in out and "real file" in out
    finally:
        srv.shutdown()
        srv.server_close()


def test_sync_dry_run_writes_nothing(tmp_path, monkeypatch, capsys):
    backend, bridge, _ = _sync_home(tmp_path, monkeypatch, [])
    srv, url = _sync_server([{"id": "alpha-model"}])
    try:
        configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key=None, prune=False,
                               dry_run=True, timeout=5, lmstudio_home=None))
        assert json.loads(bridge.read_text()) == {"models": []}   # registry untouched
        assert not (backend / "alpha-model.gguf").exists()        # no placeholder either
        out = capsys.readouterr().out
        assert "would add" in out and "dry run" in out
    finally:
        srv.shutdown()
        srv.server_close()


def test_sync_empty_model_list_exits(tmp_path, monkeypatch):
    backend, bridge, _ = _sync_home(tmp_path, monkeypatch, [])
    srv, url = _sync_server([])
    try:
        with pytest.raises(SystemExit, match="nothing to sync"):
            configtool.cmd_sync(ns(bridge=str(bridge), url=url, api_key=None, prune=False,
                                   dry_run=False, timeout=5, lmstudio_home=None))
    finally:
        srv.shutdown()
        srv.server_close()


def test_add_model_mmproj(tmp_path):
    p = tmp_path / "bridge.json"
    p.write_text(json.dumps({"models": []}), encoding="utf-8")
    configtool.cmd_add_model(ns(bridge=str(p), name="vis", url="http://h:1", api_key=None,
                                api_key_env=None, gguf=None, kind=None, match_all=False,
                                protected=False, unmanaged=False, set=[],
                                mmproj="D:/AI/mmproj-F32.gguf"))
    entry = json.loads(p.read_text())["models"][0]
    assert entry["mmproj"] == "D:/AI/mmproj-F32.gguf"
