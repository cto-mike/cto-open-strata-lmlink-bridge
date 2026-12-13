"""Installer tests: idempotent install/uninstall against a fake LM Studio home (no real LM Studio needed)."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from bridge import installer
from bridge import strata_server_patch as patch_mod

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
    return home, fb


def make_instance(tmp, name="test-strata", port=59997, vision=None, ready_s=None):
    inst = tmp / "instances"
    inst.mkdir(exist_ok=True)
    gguf = tmp / "models" / "test.gguf"
    gguf.parent.mkdir(exist_ok=True)
    gguf.write_bytes(b"G" * 100)
    c = {"model_name": name, "port": port, "host": "127.0.0.1",
         "args": ["--native", str(gguf)], "api_key": "k"}
    if vision is not None:
        c["vision"] = vision
    if ready_s is not None:
        c["engine_ready_s"] = ready_s
    cfg = inst / f"{name}.json"
    cfg.write_text(json.dumps(c))
    return cfg, gguf


def fake_exe(tmp):
    exe = tmp / "strata-bridge.exe"
    exe.write_bytes(b"E" * 2048)
    return exe


def run_install(home, cfgs, tmp, extra=()):
    installer.changes = 0
    argv = ["install", "--lmstudio-home", str(home), "--fallback", FALLBACK, "--no-patch-strata",
            "--engine-exe", str(fake_exe(tmp)), *extra]
    for c in cfgs:
        argv += ["--config", str(c)]
    installer.main(argv)
    return installer.changes


def dest(home):
    return home / "extensions" / "backends" / f"{installer.NAME}-{installer.VERSION}"


# --------------------------------------------------------------------------------------------- install

def test_install_then_nothing_to_change(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    assert run_install(home, [cfg], tmp_path) > 0
    assert run_install(home, [cfg], tmp_path) == 0          # exit criterion: second run changes nothing


def test_install_artifacts(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, gguf = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    d = dest(home)
    m = json.loads((d / "backend-manifest.json").read_text())
    assert m["name"] == installer.NAME
    assert m["engine_protocol_server"]["executable_relative_path"] == installer.ENGINE
    reg = json.loads((d / "bridge.json").read_text())
    assert reg["models"][0]["name"] == "test-strata"
    assert reg["models"][0]["gguf"] == str(gguf)
    assert reg["managed"] is False                          # FR-10: disabled until --manage
    launch = json.loads((d / "strata-launch.json").read_text())
    assert launch["managed"] is False and launch["models"]["test-strata"]
    assert (d / installer.ENGINE).is_file()                 # engine program shared in
    assert (d / installer.FALLBACK_EXE).is_file()           # fallback server shared in
    lib = "lmstudiocore.dll" if installer.IS_WINDOWS else "libllama.so"
    assert (d / lib).is_file()


def test_model_linked_same_content(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, gguf = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    linked = home / "models" / "strata" / "test-strata" / gguf.name
    assert linked.is_file()
    assert os.path.samefile(linked, gguf) or linked.read_bytes() == gguf.read_bytes()


def test_duplicate_port_skipped(tmp_path):
    home, _ = make_home(tmp_path)
    c1, _ = make_instance(tmp_path, name="one", port=59997)
    c2, _ = make_instance(tmp_path, name="two", port=59997)   # same port: only the first wins
    run_install(home, [c1, c2], tmp_path)
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert [m["name"] for m in reg["models"]] == ["one"]


def test_instance_config_with_bom(tmp_path):
    # Windows tools (Set-Content -Encoding UTF8) write a BOM; the installer must still read it.
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    cfg.write_bytes(b"\xef\xbb\xbf" + cfg.read_bytes())
    assert run_install(home, [cfg], tmp_path) > 0


def test_links_into_configured_downloads_folder(tmp_path):
    # LM Studio stores models wherever settings.json says; links must follow, not guess <home>/models.
    home, _ = make_home(tmp_path)
    store = tmp_path / "my-model-store"
    store.mkdir()
    (home / "settings.json").write_text(json.dumps({"downloadsFolder": str(store)}))
    cfg, gguf = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    linked = store / "strata" / "test-strata" / gguf.name
    assert linked.is_file()
    assert not (home / "models" / "strata").exists()


def test_vision_mmproj_linked_from_config(tmp_path):
    # Strata keeps the projector path in the config's vision block, not necessarily as a --mmproj arg.
    home, _ = make_home(tmp_path)
    proj = tmp_path / "models" / "mmproj-BF16.gguf"
    proj.parent.mkdir(exist_ok=True)
    proj.write_bytes(b"P" * 50)
    cfg, _ = make_instance(tmp_path, vision={"mmproj": str(proj), "gpu": False})
    run_install(home, [cfg], tmp_path)
    linked = home / "models" / "strata" / "test-strata" / "mmproj-BF16.gguf"
    assert linked.is_file()
    assert os.path.samefile(linked, proj) or linked.read_bytes() == proj.read_bytes()


def test_renamed_projector_survives_prune(tmp_path):
    # A projector not named mmproj-* gets linked as mmproj-<name>; the prune step must keep that link.
    home, _ = make_home(tmp_path)
    proj = tmp_path / "models" / "projector.gguf"
    proj.parent.mkdir(exist_ok=True)
    proj.write_bytes(b"P" * 50)
    cfg, _ = make_instance(tmp_path, vision={"mmproj": str(proj)})
    run_install(home, [cfg], tmp_path)
    assert (home / "models" / "strata" / "test-strata" / "mmproj-projector.gguf").is_file()


def test_protect_port_flag(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path, port=59997)
    run_install(home, [cfg], tmp_path, ["--protect-port", "59997"])
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert 59997 in reg["protected_ports"]


def test_windows_requires_engine_exe(tmp_path):
    if not installer.IS_WINDOWS:
        pytest.skip("Windows-only check")
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    installer.changes = 0
    with pytest.raises(SystemExit):
        # Point at an explicitly missing exe (the repo's own engine/strata-bridge.exe may or may
        # not be built; the check must hold either way).
        installer.main(["install", "--lmstudio-home", str(home), "--fallback", FALLBACK,
                        "--config", str(cfg), "--no-patch-strata",
                        "--engine-exe", str(tmp_path / "no-such-engine.exe")])


def test_auto_protect_running_upstream(tmp_path):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"model": "test-strata", "loaded": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        home, _ = make_home(tmp_path)
        cfg, _ = make_instance(tmp_path, port=srv.server_address[1])
        run_install(home, [cfg], tmp_path)
        reg = json.loads((dest(home) / "bridge.json").read_text())
        assert reg["models"][0]["protected"] is True          # FR-10: a running upstream is protected
        assert srv.server_address[1] in reg["protected_ports"]
    finally:
        srv.shutdown()


# --------------------------------------------------------------------------------------------- uninstall / status

def test_uninstall_roundtrip(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    installer.changes = 0
    installer.main(["uninstall", "--lmstudio-home", str(home), "--fallback", FALLBACK])
    assert installer.changes > 0
    assert not dest(home).exists()
    assert not (home / "models" / "strata" / "test-strata").exists()
    installer.changes = 0
    installer.main(["uninstall", "--lmstudio-home", str(home), "--fallback", FALLBACK])
    assert installer.changes == 0                             # uninstall is idempotent too


def test_status_and_doctor_run(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    installer.main(["status", "--lmstudio-home", str(home), "--fallback", FALLBACK])
    installer.main(["doctor", "--lmstudio-home", str(home), "--fallback", FALLBACK])


# --------------------------------------------------------------------------------------------- units

def test_version_key_and_alias():
    from pathlib import Path
    assert installer.version_key(Path("x-1.2.3")) == [1, 2, 3]
    assert installer.as_alias(f"{installer.NAME}-0.1.0") == f"{installer.NAME}@0.1.0"


MISSING_SRC = ('class S:\n'
               '    def __init__(self):\n'
               '        self.started_at = 1.0\n'
               '    def models(self):\n'
               '        if path == "/v1/models":\n'
               '            model = {"id": svc.model, "object": "model", "status": {"value": "loaded"},\n'
               '                     "other": 1}\n'
               '            return [model]\n')
UPSTREAM_SRC = ('if path == "/v1/models":\n'
                '    model = {"id": svc.model, "object": "model", "created": 1, "owned_by": "strata",\n'
                '             "status": {"value": "loaded"},\n')


def test_patcher_cycle(tmp_path):
    p = tmp_path / "server.py"
    p.write_text(MISSING_SRC)
    assert patch_mod.state(p.read_text()) == "missing"
    assert patch_mod.apply(p) == "patched"
    assert patch_mod.apply(p) == "unchanged"                  # idempotent
    assert patch_mod.state(p.read_text()) == "applied"
    assert patch_mod.revert(p) == "reverted"
    assert patch_mod.revert(p) == "unchanged"
    assert p.read_text() == MISSING_SRC                       # fully restored


def test_patcher_detects_upstream_fix():
    assert patch_mod.state(UPSTREAM_SRC) == "upstream"        # Strata 0.1.78 already lists both fields


# --------------------------------------------------------------------------------------------- tuning (Phase 3)

def test_wait_derived_from_measured_load(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path, ready_s=960)
    run_install(home, [cfg], tmp_path)
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["wait_for_strata_s"] == 960 * 3 // 2 + 120    # measured cold load x 1.5 (1560 s)
    assert "ready_s" not in reg["models"][0]                 # internal detail, not shipped to the bridge
    assert reg["lock_timeout_s"] == 300


def test_wait_floor_and_explicit_override(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path, ready_s=10)
    run_install(home, [cfg], tmp_path)
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["wait_for_strata_s"] == 600                   # small measured load: the 600 s floor wins
    installer.changes = 0
    installer.main(["install", "--lmstudio-home", str(home), "--fallback", FALLBACK, "--no-patch-strata",
                    "--engine-exe", str(fake_exe(tmp_path)), "--wait-for-strata", "42", "--config", str(cfg)])
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["wait_for_strata_s"] == 42                    # explicit flag wins over the derivation


def test_load_guardrail_rows(tmp_path):
    home, _ = make_home(tmp_path)
    gguf = tmp_path / "big.gguf"
    gguf.write_bytes(b"G" * 4096)
    models = [{"name": "test-strata", "gguf": str(gguf)}]
    settings = home / "settings.json"
    settings.write_text(json.dumps(
        {"modelLoadingGuardrails": {"mode": "custom", "customThresholdBytes": 8192}}))
    rows = {name: ok for ok, name, _ in installer.lmstudio_settings(home, models)}
    assert rows["load guardrail"] is True                    # 4 KiB model under the 8 KiB limit
    settings.write_text(json.dumps(
        {"modelLoadingGuardrails": {"mode": "custom", "customThresholdBytes": 1024}}))
    rows = {name: ok for ok, name, _ in installer.lmstudio_settings(home, models)}
    assert rows["load guardrail"] is False                   # model bigger than the limit: doctor warns


def test_start_command_win_host_takes_a_value(tmp_path, monkeypatch):
    # serve.server's --host takes a value ("--host 127.0.0.1", like the live app passes); a bare
    # "--host" would make argparse eat "--port" and the launch would die before binding.
    cc = tmp_path / "control-component"
    monkeypatch.setattr(installer, "control_component", lambda: (cc, cc / "python" / "python.exe"))
    cmd = installer.start_command_win(tmp_path / "strata-x.json", 18600)
    argv = cmd["argv"]
    i = argv.index("--host")
    assert argv[i + 1] == "127.0.0.1"
    assert argv[i + 2:i + 4] == ["--port", "18600"]
    assert cmd["cwd"] == str(cc)