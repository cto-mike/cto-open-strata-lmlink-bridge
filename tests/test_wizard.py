"""Wizard tests: detection, stand-in shape, probe leniency, and the flows (same machine, split host
with GGUF, split host with a generated placeholder, split host backend-only) against a fake LM
Studio home - no real LM Studio or Strata needed. Detection is isolated with --instances/
--strata-dir so the tests never see the real user's Strata folder."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from bridge import installer, wizard

FALLBACK = ("llama.cpp-win-x86_64-nvidia-cuda13-avx2-9.9.9" if installer.IS_WINDOWS
            else "llama.cpp-linux-x86_64-nvidia-cuda12-avx2-9.9.9")


def make_home(tmp):
    home = tmp / "lmstudio"
    (home / "extensions" / "backends").mkdir(parents=True)
    fb = home / "extensions" / "backends" / FALLBACK
    fb.mkdir()
    (fb / "backend-manifest.json").write_text(json.dumps({
        "engine": "llama.cpp", "manifest_version": "4", "name": FALLBACK.rsplit("-", 1)[0],
        "platform": "win" if installer.IS_WINDOWS else "linux",
        "engine_protocol_server": {"runtime_kind": "llama-server", "executable_relative_path": "llama-server"},
    }, indent=2))
    (fb / installer.SERVER_EXE).write_bytes(b"\x00" * 8192)
    (fb / ("lmstudiocore.dll" if installer.IS_WINDOWS else "libllama.so")).write_bytes(b"dll-bytes")
    return home


def fake_exe(tmp):
    exe = tmp / "strata-bridge.exe"
    exe.write_bytes(b"E" * 2048)
    return exe


def dest(home):
    return home / "extensions" / "backends" / f"{installer.NAME}-{installer.VERSION}"


def wizard_args(home, tmp, instances=None, strata_dir=None):
    """Wizard args for a test: isolated detection (nonexistent folders unless given), plus the
    install flags the wizard passes through (a fake engine, the fake fallback, no patching)."""
    a = ["--lmstudio-home", str(home), "--standin", str(tmp / "client-model.json"),
         "--instances", str(instances or tmp / "no-instances"),
         "--strata-dir", str(strata_dir or tmp / "no-strata")]
    return a + ["--fallback", FALLBACK, "--no-patch-strata", "--engine-exe", str(fake_exe(tmp))]


class _ScriptedInput:
    """Feeds the wizard's questions from a list, in order; records what was asked."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.asked = []

    def __call__(self, prompt=""):
        self.asked.append(prompt)
        return self.lines.pop(0)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"status": "ok", "model": "served-model"}).encode()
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


class _HandlerNoHealth(_Handler):
    def do_GET(self):
        if self.path == "/health":
            self.send_error(404)
            return
        super().do_GET()


class _HandlerCtx(BaseHTTPRequestHandler):
    """/v1/models that reports context_length - what the Strata server does, and the source of
    the entry's props.context_length (without it the bridge advertises the 4096 fallback)."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "served-model", "context_length": 131072}]}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _HandlerMods(_HandlerCtx):
    """/v1/models that reports architecture.input_modalities - what a Strata build with a vision
    model does; the probe turns it into the entry's props.modalities (the bridge merges those over
    its vision:false defaults, so without this Bionic hides the image capability)."""

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "served-model", "context_length": 131072,
                                         "architecture": {"input_modalities": ["text", "image"],
                                                          "output_modalities": ["text"]}}]}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _HandlerTextOnlyMods(_HandlerCtx):
    """Text-only architecture: nothing beyond the bridge's defaults -> the probe records nothing."""

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "served-model",
                                         "architecture": {"input_modalities": ["text"]}}]}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _HandlerAuthRequired(_Handler):
    def do_GET(self):
        self.send_error(401)


@pytest.fixture
def mock_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def no_health_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerNoHealth)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def auth_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerAuthRequired)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def ctx_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerCtx)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def mods_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerMods)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def text_only_mods_upstream():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _HandlerTextOnlyMods)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


# --------------------------------------------------------------------------------------------- units

def test_build_standin_shape():
    gguf = Path("D:/models/m.gguf")                     # str(Path) normalizes separators per platform
    s = wizard.build_standin("qwen4-35b-a3b-ud", "192.168.1.50", 18500, "", gguf)
    assert s == {"model_name": "qwen4-35b-a3b-ud", "host": "192.168.1.50", "port": 18500,
                 "api_key": None, "args": ["--native", str(gguf)]}   # empty key -> None


def test_build_standin_serves():
    gguf = Path("D:/models/m.gguf")
    s = wizard.build_standin("pc2-m", "192.168.1.50", 18500, "", gguf, serves="m")
    assert s["serves"] == "m" and s["model_name"] == "pc2-m"
    assert "serves" not in wizard.build_standin("m", "192.168.1.50", 18500, "", gguf)


def test_build_standin_context_length():
    gguf = Path("D:/models/m.gguf")
    s = wizard.build_standin("m", "192.168.1.50", 18500, "", gguf, context_length=131072)
    assert s["props"] == {"context_length": 131072}          # carried into the entry, advertised as n_ctx
    assert "props" not in wizard.build_standin("m", "192.168.1.50", 18500, "", gguf)


def test_build_standin_modalities():
    gguf = Path("D:/models/m.gguf")
    s = wizard.build_standin("m", "192.168.1.50", 18500, "", gguf, context_length=131072,
                             modalities={"vision": True, "video": False, "audio": False})
    assert s["props"] == {"context_length": 131072,
                          "modalities": {"vision": True, "video": False, "audio": False}}
    assert "props" not in wizard.build_standin("m", "192.168.1.50", 18500, "", gguf)  # no modalities -> no props


def test_find_runtime(tmp_path):
    assert wizard.find_runtime(make_home(tmp_path)) == FALLBACK
    empty = tmp_path / "empty"
    (empty / "extensions" / "backends").mkdir(parents=True)
    assert wizard.find_runtime(empty) is None
    assert wizard.find_runtime(tmp_path / "nowhere") is None      # no backends folder at all


def test_find_run_configs_filters(tmp_path):
    d = tmp_path / ("instances" if installer.IS_WINDOWS else "strata")
    d.mkdir()
    good = d / ("a.json" if installer.IS_WINDOWS else "strata-m.json")
    good.write_text(json.dumps({"model_name": "m", "args": ["--native", "g"], "port": 1}))
    (d / ("b.json" if installer.IS_WINDOWS else "strata-b.json")).write_text(
        json.dumps({"model_name": "m2", "args": ["--mmproj", "x"]}))     # no --native: skipped
    found = (wizard.find_run_configs(instances=str(d)) if installer.IS_WINDOWS
             else wizard.find_run_configs(strata_dir=str(d)))
    assert found == [good]


def test_find_run_configs_missing_dirs(tmp_path):
    assert wizard.find_run_configs(instances=str(tmp_path / "nope"),
                                   strata_dir=str(tmp_path / "nope")) == []


def test_run_configs_prefers_newest(tmp_path, monkeypatch):
    """Strata rewrites the live instance's config (and rotates its api key) when the served model
    changes; several configs share one port. The installer must trust the newest-written file."""
    import os
    import time
    if installer.IS_WINDOWS:
        d = tmp_path / "instances"
        d.mkdir()
        kw = {"instances": str(d)}
        old_name, new_name = "old.json", "new.json"
    else:
        d = tmp_path / "strata"
        d.mkdir()
        monkeypatch.setenv("STRATA_DIR", str(d))
        kw = {}
        old_name, new_name = "strata-old.json", "strata-new.json"
    cfg = {"model_name": "x", "port": 18500, "args": ["--native", "g"]}
    (d / old_name).write_text(json.dumps({**cfg, "model_name": "stale", "api_key": "old-key"}))
    (d / new_name).write_text(json.dumps({**cfg, "model_name": "live", "api_key": "new-key"}))
    past = time.time() - 3600
    os.utime(d / old_name, (past, past))
    os.utime(d / new_name, (time.time(), time.time()))
    models = installer.run_configs([], False, tmp_path / "dest", **kw)
    assert [m["name"] for m in models] == ["live"]            # newest wins; the stale one is skipped
    assert models[0]["api_key"] == "new-key"                  # ...with the current key


def test_run_configs_carries_serves(tmp_path, monkeypatch):
    """A stand-in config's "serves" - the id the upstream actually serves when the picker name is a
    rename (split-host Bionic naming, 2026-12-16 diagnosis) - must survive into the bridge.json
    entry, and stay absent when not given."""
    def cfgdir(tag, payload):
        if installer.IS_WINDOWS:
            d = tmp_path / tag / "instances"
            d.mkdir(parents=True)
            (d / "a.json").write_text(json.dumps(payload))
            return {"instances": str(d)}
        d = tmp_path / tag / "strata"
        d.mkdir(parents=True)
        monkeypatch.setenv("STRATA_DIR", str(d))
        (d / "strata-a.json").write_text(json.dumps(payload))
        return {}
    kw = cfgdir("with", {"model_name": "pc2-m", "port": 18500, "serves": "m",
                         "args": ["--native", "g"]})
    assert installer.run_configs([], False, tmp_path / "dest", **kw)[0]["serves"] == "m"
    kw = cfgdir("without", {"model_name": "m2", "port": 18500, "args": ["--native", "g"]})
    m = installer.run_configs([], False, tmp_path / "dest", **kw)[0]
    assert "serves" not in m and "props" not in m           # both ride along only when present
    # "props" (the context window the probe recorded) takes the same path into the bridge.json entry
    kw = cfgdir("props", {"model_name": "m3", "port": 18500, "props": {"context_length": 131072},
                          "args": ["--native", "g"]})
    assert installer.run_configs([], False, tmp_path / "dest", **kw)[0]["props"] == {"context_length": 131072}


def test_notice_after_install_mismatch(tmp_path, capsys, mock_upstream):
    home = make_home(tmp_path)
    dest(home).mkdir(parents=True, exist_ok=True)
    bridge = dest(home) / "bridge.json"
    bridge.write_text(json.dumps({"models": [{"name": "registered-model", "url": mock_upstream}]}))
    wizard.notice_after_install(home)
    out = capsys.readouterr().out
    assert "currently serves" in out and "registered-model" in out and "TROUBLESHOOTING" in out
    # an entry that matches what upstream serves is silent
    bridge.write_text(json.dumps({"models": [{"name": "served-model", "url": mock_upstream}]}))
    wizard.notice_after_install(home)
    assert capsys.readouterr().out == ""
    # a recorded serves id the upstream does not serve is flagged - by the served id, not the picker name
    bridge.write_text(json.dumps({"models": [{"name": "pc2-m", "serves": "y",
                                              "url": mock_upstream}]}))
    wizard.notice_after_install(home)
    out = capsys.readouterr().out
    assert "currently serves" in out and "'y'" in out
    # ...but a serves id that matches is silent even when the picker name differs
    bridge.write_text(json.dumps({"models": [{"name": "pc2-m",
                                              "serves": "served-model", "url": mock_upstream}]}))
    wizard.notice_after_install(home)
    assert capsys.readouterr().out == ""


def test_probe_server_ok_and_lenient(mock_upstream):
    p = wizard.probe_server(mock_upstream)
    assert p.reachable and p.status == 200
    assert p.health == {"status": "ok", "model": "served-model"} and p.ids == ["served-model"]
    assert p.err is None and p.ctx is None                # nothing reports a window -> None
    p = wizard.probe_server("http://127.0.0.1:1")
    assert not p.reachable and p.health is None and p.ids is None and p.err   # a message, not an exception


def test_probe_captures_context_length(ctx_upstream):
    """Strata's /v1/models reports context_length per model; the probe records it so the split-host
    install writes it as the entry's props.context_length - the number the bridge then advertises
    through its synthesized /props (TROUBLESHOOTING: 'Not enough context space')."""
    p = wizard.probe_server(ctx_upstream)
    assert p.reachable and p.ids == ["served-model"] and p.ctx == 131072


def test_probe_captures_modalities(mods_upstream):
    """architecture.input_modalities with 'image' -> the probe reports vision=True, which the
    install records as props.modalities; the bridge merges those over its vision:false defaults
    so Bionic shows the image capability the model actually has."""
    p = wizard.probe_server(mods_upstream)
    assert p.reachable and p.mods == {"vision": True, "video": False, "audio": False}
    assert p.ctx == 131072                                   # context_length still parsed alongside


def test_probe_ignores_text_only_modalities(text_only_mods_upstream):
    """A text-only architecture matches the bridge's defaults - nothing to record."""
    p = wizard.probe_server(text_only_mods_upstream)
    assert p.reachable and p.mods is None


def test_probe_reachable_when_health_missing(no_health_upstream):
    # some Strata builds have no /health: a 404 there must NOT read as "unreachable"
    p = wizard.probe_server(no_health_upstream)
    assert p.reachable and p.ids == ["served-model"] and p.err is None and p.health is None


def test_probe_auth_rejection_is_not_unreachable(auth_upstream):
    p = wizard.probe_server(auth_upstream)
    assert p.reachable and p.status == 401 and p.ids is None and p.err is None


def test_ask_key_fingerprint(capsys):
    key = wizard._ask_key("API key", input_fn=lambda prompt: "f0c817ccdeadbeef1234")
    assert key == "f0c817ccdeadbeef1234"
    out = capsys.readouterr().out
    assert "20 characters" in out and "f0...34" in out      # confirmable without revealing
    capsys.readouterr()
    assert wizard._ask_key("API key", input_fn=lambda prompt: "") == ""
    assert "no key entered" in capsys.readouterr().out


def test_offer_serves():
    # no rename needed (name is a served id) or nothing served: no offer
    assert wizard._offer_serves("m", ["m"], input_fn=lambda p: "") is None
    assert wizard._offer_serves("m", [], input_fn=lambda p: "") is None
    assert wizard._offer_serves("m", None, input_fn=lambda p: "") is None
    # single served id, renamed: Enter accepts the default (Y), "n" declines
    assert wizard._offer_serves("pc2-m", ["m"], input_fn=lambda p: "") == "m"
    assert wizard._offer_serves("pc2-m", ["m"], input_fn=lambda p: "n") is None
    # several served ids: pick by number, Enter records nothing
    assert wizard._offer_serves("pc2-m", ["a", "b"], input_fn=lambda p: "2") == "b"
    assert wizard._offer_serves("pc2-m", ["a", "b"], input_fn=lambda p: "") is None


# --------------------------------------------------------------------------------------------- flows

def test_wizard_same_machine(tmp_path, capsys):
    home = make_home(tmp_path)
    inst = tmp_path / "instances"
    inst.mkdir()
    gguf = tmp_path / "models" / "test.gguf"
    gguf.parent.mkdir()
    gguf.write_bytes(b"G" * 50)
    cfg = inst / "m.json"
    cfg.write_text(json.dumps({"model_name": "local-model", "host": "127.0.0.1", "port": 59999,
                               "args": ["--native", str(gguf)], "api_key": "k"}))
    inp = _ScriptedInput(["Y", "n"])                         # Strata runs here; skip runtime select
    assert wizard.main(wizard_args(home, tmp_path, instances=inst), input_fn=inp) == 0
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert [m["name"] for m in reg["models"]] == ["local-model"]
    assert (home / "models" / "strata" / "local-model" / "cslb-local-model.gguf").is_file()
    out = capsys.readouterr().out
    assert "newest: local-model" in out                      # detection names the live model
    assert "could not reach" in out                          # and the post-install check is honest


def test_wizard_split_host_backend_only(tmp_path, capsys):
    home = make_home(tmp_path)
    inp = _ScriptedInput(["127.0.0.1", "1", "", "my-model", "", "n", "n"])
    # host, port (nothing listens -> the wizard warns and carries on), key, name, no GGUF,
    # decline the placeholder, skip the runtime-select question
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["models"] == []                               # backend only
    assert not (tmp_path / "client-model.json").exists()     # no stand-in written
    assert not wizard.placeholder_path(home, "my-model").exists()   # and no placeholder created
    out = capsys.readouterr().out
    assert "BACKEND ONLY" in out and "could not reach" in out


def test_wizard_split_host_placeholder(tmp_path, capsys, mock_upstream):
    home = make_home(tmp_path)
    port = mock_upstream.rsplit(":", 1)[1]
    inp = _ScriptedInput(["127.0.0.1", port, "k", "", "", "", "n"])
    # host, port, key, name (empty -> the served default), no GGUF, accept the placeholder
    # (empty -> default Y), skip the runtime-select question
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    ph = wizard.placeholder_path(home, "served-model")
    assert ph == dest(home) / "served-model.gguf"            # bridge working dir, named after the model
    assert ph.read_bytes() == wizard.GGUF_STUB               # a structurally valid GGUF stub
    standin = json.loads((tmp_path / "client-model.json").read_text())
    assert standin["args"] == ["--native", str(ph)]
    reg = json.loads((dest(home) / "bridge.json").read_text())
    m = reg["models"][0]
    assert m["name"] == "served-model" and m["gguf"] == str(ph)
    assert (home / "models" / "strata" / "served-model" / "cslb-served-model.gguf").is_file()
    out = capsys.readouterr().out
    assert "wrote placeholder" in out


def test_wizard_split_host_with_gguf(tmp_path, capsys, mock_upstream):
    home = make_home(tmp_path)
    gguf = tmp_path / "models" / "local-copy.gguf"
    gguf.parent.mkdir()
    gguf.write_bytes(b"G" * 100)
    port = mock_upstream.rsplit(":", 1)[1]
    inp = _ScriptedInput(["127.0.0.1", port, "k", "", str(gguf), "n"])
    # host, port, key, model name (empty -> the served default), GGUF path, skip runtime select
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    standin = json.loads((tmp_path / "client-model.json").read_text())
    assert standin["model_name"] == "served-model" and standin["host"] == "127.0.0.1"
    assert standin["port"] == int(port) and standin["api_key"] == "k"
    reg = json.loads((dest(home) / "bridge.json").read_text())
    m = reg["models"][0]
    assert m["name"] == "served-model" and m["url"] == mock_upstream and m["api_key"] == "k"
    assert m["gguf"] == str(gguf)
    assert (home / "models" / "strata" / "served-model" / "cslb-served-model.gguf").is_file()
    out = capsys.readouterr().out
    assert "answers" in out and "Served models" in out      # the wizard confirmed the server live


def test_wizard_split_host_tunnel_url_kept(tmp_path, capsys, mock_upstream):
    """The address answered as a full URL (the Cloudflare/Pangolin tunnel branch) must reach the
    stand-in and bridge.json as "url" - the fresh-question path once dropped it and registered
    http://host:443 instead of the tunnel's https (2026-12-18 live run)."""
    home = make_home(tmp_path)
    inp = _ScriptedInput([mock_upstream, "k", "", "", "", "n"])
    # full URL (no port question), key, name (empty -> the served default), no GGUF, accept the
    # placeholder (Enter), skip the runtime-select question
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    standin = json.loads((tmp_path / "client-model.json").read_text())
    assert standin["url"] == mock_upstream and "host" not in standin and "port" not in standin
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["models"][0]["url"] == mock_upstream


def test_wizard_split_host_renamed_records_serves(tmp_path, capsys, mock_upstream):
    """2026-12-16 live test: the picker name (pc2-inkling-2-mini-sq-20) differed from what Strata
    serves (inkling-2-mini-sq-20). The wizard offers to record the mapping; it must land in the
    stand-in, the bridge.json entry and the known-good record."""
    home = make_home(tmp_path)
    port = mock_upstream.rsplit(":", 1)[1]
    inp = _ScriptedInput(["127.0.0.1", port, "k", "pc2-served-model",
                          "", "", "", "n"])
    # host, port, key, renamed picker name, accept the serves offer (Enter = default Y),
    # no GGUF (placeholder), accept the placeholder (Enter), skip runtime select
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    standin = json.loads((tmp_path / "client-model.json").read_text())
    assert standin["model_name"] == "pc2-served-model" and standin["serves"] == "served-model"
    reg = json.loads((dest(home) / "bridge.json").read_text())
    m = reg["models"][0]
    assert m["name"] == "pc2-served-model" and m["serves"] == "served-model"
    goods = wizard.list_known_goods(home)
    assert goods and goods[0][1]["serves"] == "served-model"
    assert "wrote placeholder" in capsys.readouterr().out


# --------------------------------------------------------------------------------------------- known-good + runtime select

def test_known_good_save_list_roundtrip(tmp_path):
    home = make_home(tmp_path)
    assert wizard.list_known_goods(home) == []
    p1 = wizard.save_known_good(home, {"kind": "split-host", "url": "http://a:1", "model": "one"})
    p2 = wizard.save_known_good(home, {"kind": "same-machine", "models": ["two"]})
    assert p1 and p2 and p1 != p2                     # two saves in the same second do not collide
    goods = wizard.list_known_goods(home)
    assert [prof["kind"] for _, prof in goods] == ["same-machine", "split-host"]   # newest first
    assert goods[1][1]["saved_at"]                    # timestamp carries its UTC offset
    # a split-host record with a model but no gguf registers nothing on restore - say so plainly
    assert "registers no model" in wizard.describe_good(goods[1][1])
    assert "registers no model" not in wizard.describe_good(
        {"kind": "split-host", "model": "m", "gguf": "g"})


def test_offer_runtime_select_skip_and_run(tmp_path, capsys, monkeypatch):
    home = make_home(tmp_path)
    dest(home).mkdir(parents=True, exist_ok=True)
    wizard.offer_runtime_select(home, _ScriptedInput(["n"]))
    out = capsys.readouterr().out
    assert "skipped" in out and "lms runtime select" in out      # the command is still shown

    called = []
    monkeypatch.setattr(installer, "lms", lambda exe, *a: called.append((exe, *a)))
    wizard.offer_runtime_select(home, _ScriptedInput(["Y"]))
    out = capsys.readouterr().out
    assert called and called[0][1:] == ("runtime", "select", installer.as_alias(dest(home).name))
    assert "selected" in out


def _vision_home(tmp, name="qwen4-35b-a3b-gsq-rco-iq3_xxs", mmproj=None, family_dir="Qwen4-35B-A3B-GGUF"):
    """A home with our backend installed, one vision entry without mmproj recorded, the picker
    folder in place, and (optionally) a candidate projector under the models root."""
    home = make_home(tmp)
    d = dest(home)
    d.mkdir(parents=True, exist_ok=True)
    (d / "backend-manifest.json").write_text(json.dumps({"name": installer.NAME}))
    (d / "bridge.json").write_text(json.dumps({"models": [
        {"name": name, "props": {"modalities": {"vision": True}}}, ]}, indent=2))
    root = home / "models"
    (root / "strata" / name).mkdir(parents=True)
    if mmproj:
        sdir = root / family_dir
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / mmproj).write_bytes(b"M" * 1024)
    return home


def test_offer_projector_link_links_and_records(tmp_path, capsys):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    inp = _ScriptedInput(["Y"])
    wizard.offer_projector_link(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp)
    out = capsys.readouterr().out
    assert "family match" in out and "Reload the model" in out
    tgt = home / "models" / "strata" / "qwen4-35b-a3b-gsq-rco-iq3_xxs" / "mmproj-F32.gguf"
    assert tgt.is_file() and tgt.stat().st_size == 1024          # linked into the picker folder
    entry = json.loads((dest(home) / "bridge.json").read_text())["models"][0]
    assert entry["mmproj"] == str(tgt)                           # the in-folder copy is recorded


def test_offer_projector_link_skip_keeps_entry_clean(tmp_path, capsys):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    wizard.offer_projector_link(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", _ScriptedInput(["n"]))
    out = capsys.readouterr().out
    assert "skipped" in out and "not offered" in out
    entry = json.loads((dest(home) / "bridge.json").read_text())["models"][0]
    assert not entry.get("mmproj")


def test_offer_projector_link_wrong_family_is_not_offered(tmp_path, capsys):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf", family_dir="Mistral-Small-GGUF")
    inp = _ScriptedInput([])                                     # must never ask about a stranger
    wizard.offer_projector_link(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp)
    out = capsys.readouterr().out
    assert inp.asked == [] and "no projector file" in out


def test_offer_projector_link_no_vision_no_ask(tmp_path, capsys):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    (dest(home) / "bridge.json").write_text(json.dumps({"models": [
        {"name": "qwen4-35b-a3b-gsq-rco-iq3_xxs"}]}))            # no props at all
    inp = _ScriptedInput([])
    wizard.offer_projector_link(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp)
    assert inp.asked == [] and capsys.readouterr().out == ""


def test_offer_projector_link_prefixed_name_uses_served_id(tmp_path, capsys):
    """2026-12-18 live run: the picker name carried a prefix the projector's family folder does
    not know ('ambassador-qwen4-...'); the auto-lookup must search the served id, not the display
    name - the projector WAS on the machine."""
    home = _vision_home(tmp_path, name="ambassador-qwen4-35b-a3b-gsq-rco-iq3_xxs",
                        mmproj="mmproj-F32.gguf")
    cfg_path = dest(home) / "bridge.json"
    c = json.loads(cfg_path.read_text())
    c["models"][0]["serves"] = "qwen4-35b-a3b-gsq-rco-iq3_xxs"
    cfg_path.write_text(json.dumps(c))
    inp = _ScriptedInput(["Y"])
    wizard.offer_projector_link(home, "ambassador-qwen4-35b-a3b-gsq-rco-iq3_xxs", inp)
    out = capsys.readouterr().out
    assert "family match" in out and "recorded" in out
    tgt = (home / "models" / "strata" / "ambassador-qwen4-35b-a3b-gsq-rco-iq3_xxs"
           / "mmproj-F32.gguf")
    assert tgt.is_file()
    entry = json.loads(cfg_path.read_text())["models"][0]
    assert entry["mmproj"] == str(tgt)


def test_ask_projector_override_records_bare_name(tmp_path, capsys):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    inp = _ScriptedInput(["mmproj-F32.gguf"])        # a bare file name: searched under the models root
    assert wizard.ask_projector_override(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp) is True
    tgt = home / "models" / "strata" / "qwen4-35b-a3b-gsq-rco-iq3_xxs" / "mmproj-F32.gguf"
    assert tgt.is_file()                             # linked into the picker folder
    entry = json.loads((dest(home) / "bridge.json").read_text())["models"][0]
    assert entry["mmproj"] == str(tgt)               # and recorded in bridge.json
    assert "recorded" in capsys.readouterr().out


def test_ask_projector_override_enter_skips(tmp_path):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    inp = _ScriptedInput([""])                       # Enter = no override; auto-lookup still runs later
    assert wizard.ask_projector_override(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp) is False
    entry = json.loads((dest(home) / "bridge.json").read_text())["models"][0]
    assert not entry.get("mmproj")


def test_ask_projector_override_missing_name_falls_back(tmp_path, capsys):
    home = _vision_home(tmp_path)                    # no projector anywhere on this machine
    inp = _ScriptedInput(["nope.gguf"])
    assert wizard.ask_projector_override(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp) is False
    out = capsys.readouterr().out
    assert "not found" in out and "auto-lookup" in out    # honest, and the fallback still gets a chance


def test_ask_projector_override_full_path_wins(tmp_path):
    home = _vision_home(tmp_path, mmproj="mmproj-F32.gguf")
    src = home / "models" / "Qwen4-35B-A3B-GGUF" / "mmproj-F32.gguf"
    inp = _ScriptedInput([str(src)])
    assert wizard.ask_projector_override(home, "qwen4-35b-a3b-gsq-rco-iq3_xxs", inp) is True
    entry = json.loads((dest(home) / "bridge.json").read_text())["models"][0]
    assert entry["mmproj"].endswith("mmproj-F32.gguf")


def test_saved_split_restore_installs(tmp_path, capsys):
    home = make_home(tmp_path)
    wizard.save_known_good(home, {"kind": "split-host", "url": "http://127.0.0.1:1",
                                  "host": "127.0.0.1", "port": 1, "api_key": None,
                                  "model": "saved-model", "gguf": None})
    inp = _ScriptedInput(["1", "Y", "n"])   # pick the record, confirm, skip the runtime-select ask
    assert wizard.main(wizard_args(home, tmp_path), input_fn=inp) == 0
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["models"] == []              # backend only, from the saved profile
    out = capsys.readouterr().out
    assert "could not reach" in out         # the probe warned honestly before installing