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


def test_install_keeps_gguf_placeholders(tmp_path):
    """The dest cleanup removes leftover runtime files, but .gguf files are the wizard's
    placeholder models (wizard.placeholder_path) - the source of the store links - and survive."""
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    placeholder = dest(home) / "placeholder-model.gguf"
    placeholder.write_bytes(b"GGUF" + b"\x00" * 20)
    stale = dest(home) / "leftover.dll"                     # a genuine leftover still goes
    stale.write_bytes(b"x")
    run_install(home, [cfg], tmp_path)
    assert placeholder.is_file()
    assert not stale.exists()


def test_model_linked_same_content(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, gguf = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    linked = home / "models" / "strata" / "test-strata" / "cslb-test-strata.gguf"
    assert linked.is_file()
    assert os.path.samefile(linked, gguf) or linked.read_bytes() == gguf.read_bytes()


def test_install_no_models_backend_only(tmp_path):
    # Split-host clients have no Strata run configs on this machine: --no-models installs the
    # backend alone (no exit about missing run configs), with an empty registry.
    home, _ = make_home(tmp_path)
    run_install(home, [], tmp_path, extra=("--no-models",))
    d = dest(home)
    reg = json.loads((d / "bridge.json").read_text())
    assert reg["models"] == []
    assert reg["fallback_backend"].endswith(FALLBACK)
    assert (d / "backend-manifest.json").is_file()
    assert (d / "strata-launch.json").is_file()
    assert run_install(home, [], tmp_path, extra=("--no-models",)) == 0      # idempotent


def test_no_models_keeps_existing_registry_and_links(tmp_path):
    # --no-models must not wipe a registry (or its links) an earlier run installed.
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    linked = home / "models" / "strata" / "test-strata" / "cslb-test-strata.gguf"
    assert linked.is_file()
    run_install(home, [], tmp_path, extra=("--no-models",))
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert [m["name"] for m in reg["models"]] == ["test-strata"]
    assert linked.is_file()                               # the link survived (no prune)


def test_no_models_with_config_is_rejected(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    with pytest.raises(SystemExit):
        run_install(home, [cfg], tmp_path, extra=("--no-models",))


def test_link_named_after_model_not_source_file(tmp_path):
    # The picker name (what LM Studio indexes and Bionic shows) comes from the run config's
    # model_name - prefixed so bridge-served models are recognizable - never the source GGUF's
    # codename filename (test.gguf here).
    home, _ = make_home(tmp_path)
    cfg, gguf = make_instance(tmp_path, name="qwen4-35b-ud")
    run_install(home, [cfg], tmp_path)
    folder = home / "models" / "strata" / "qwen4-35b-ud"
    assert (folder / "cslb-qwen4-35b-ud.gguf").is_file()
    assert not (folder / gguf.name).exists()


def test_link_name_override_kept_across_reinstall(tmp_path):
    # The picker name is a client-side choice: a link_name set in bridge.json survives a reinstall,
    # and a link that no longer matches (the old source-file name) is pruned.
    home, _ = make_home(tmp_path)
    cfg, gguf = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    folder = home / "models" / "strata" / "test-strata"
    stale = folder / gguf.name                       # simulate a link from before the rename
    stale.write_bytes(b"old")
    p = dest(home) / "bridge.json"
    reg = json.loads(p.read_text())
    reg["models"][0]["link_name"] = "Qwen4-35B-UD"
    p.write_text(json.dumps(reg))
    run_install(home, [cfg], tmp_path)               # reinstall: the override must survive
    reg = json.loads(p.read_text())
    assert reg["models"][0]["link_name"] == "Qwen4-35B-UD"
    assert (folder / "Qwen4-35B-UD.gguf").is_file()
    assert not stale.exists()                        # pruned: no longer a wanted link


def test_split_shards_renamed_keep_numbering(tmp_path):
    # A split GGUF links as <model>-00001-of-0000N.gguf: the codename base is replaced, the
    # numbering is kept so LM Studio still sees one multi-part model.
    home, _ = make_home(tmp_path)
    inst = tmp_path / "instances"
    inst.mkdir(exist_ok=True)
    parts = [tmp_path / "models" / f"trunk40-{i:05d}-of-00002.gguf" for i in (1, 2)]
    for q in parts:
        q.parent.mkdir(exist_ok=True)
        q.write_bytes(b"S" * 10)
    c = {"model_name": "qwen-ud", "port": 59997, "host": "127.0.0.1",
         "args": ["--native", str(parts[0])], "api_key": "k"}
    cfg = inst / "qwen-ud.json"
    cfg.write_text(json.dumps(c))
    run_install(home, [cfg], tmp_path)
    folder = home / "models" / "strata" / "qwen-ud"
    assert (folder / "cslb-qwen-ud-00001-of-00002.gguf").is_file()
    assert (folder / "cslb-qwen-ud-00002-of-00002.gguf").is_file()
    assert not (folder / "trunk40-00001-of-00002.gguf").exists()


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
    linked = store / "strata" / "test-strata" / "cslb-test-strata.gguf"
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


def test_self_contained_projector_kept_when_source_missing(tmp_path):
    # The entry may name an external projector copy that later moves or is deleted. If the picker
    # folder already carries a projector (the self-contained setup), a re-run must keep it instead
    # of pruning the model's only vision trigger.
    home, _ = make_home(tmp_path)
    proj = tmp_path / "models" / "mmproj-BF16.gguf"
    proj.parent.mkdir(exist_ok=True)
    proj.write_bytes(b"P" * 50)
    cfg, _ = make_instance(tmp_path, vision={"mmproj": str(proj), "gpu": False})
    run_install(home, [cfg], tmp_path)
    kept = home / "models" / "strata" / "test-strata" / "mmproj-BF16.gguf"
    assert kept.is_file()
    proj.unlink()                                        # original source goes away ...
    run_install(home, [cfg], tmp_path)                   # ... but the in-folder copy survives
    assert kept.is_file()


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


def test_config_install_carries_installed_registry_entries(tmp_path):
    """--config installs/updates ONE entry: entries already in bridge.json (split-host stand-ins,
    add-model runs) are not run configs and must ride along - a second entry's install once pruned
    the first one's registry entry and picker folder (2026-12-18 live run)."""
    home, _ = make_home(tmp_path)
    cfg_a, _ = make_instance(tmp_path, name="entry-a", port=59997)
    run_install(home, [cfg_a], tmp_path)
    cfg_b, _ = make_instance(tmp_path, name="entry-b", port=59998)
    run_install(home, [cfg_b], tmp_path)
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert sorted(m["name"] for m in reg["models"]) == ["entry-a", "entry-b"]   # the earlier entry survived
    assert (home / "models" / "strata" / "entry-a" / "cslb-entry-a.gguf").is_file()
    assert (home / "models" / "strata" / "entry-b" / "cslb-entry-b.gguf").is_file()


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

# --------------------------------------------------------------------------------------------- doctor key probe

def test_key_status_ok_missing_rejected(tmp_path):
    # doctor's early-warning probe: an accepted key, a required-but-absent one, and Strata's
    # stale-key shape (405 + an authentication_error body).
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            auth = self.headers.get("Authorization")
            if auth == "Bearer good":
                body = b'{"data":[]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif auth is None:
                self.send_error(401)
            else:
                self.send_error(405, "Invalid or missing API key")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert installer.key_status(url, "good") == "ok"
        assert installer.key_status(url, None) == "missing"
        assert installer.key_status(url, "stale") == "rejected"
        assert installer.key_status("http://127.0.0.1:1", "k") is None   # nothing listening
    finally:
        srv.shutdown()
        srv.server_close()


# --------------------------------------------------------------------------------------------- clean

def make_config(tmp, name, gguf, port=59997):
    """A Strata run config pointing --native at an arbitrary file (a placeholder or a real GGUF)."""
    inst = tmp / "instances"
    inst.mkdir(exist_ok=True)
    cfg = inst / f"{name}.json"
    cfg.write_text(json.dumps({"model_name": name, "port": port, "host": "127.0.0.1",
                               "args": ["--native", str(gguf)], "api_key": "k"}))
    return cfg


def install_dummy_and_real(tmp_path):
    """One real model (real GGUF) + one dummy model (wizard placeholder), both installed.
    Returns (home, real_gguf, dummy_gguf)."""
    from bridge import wizard
    home, _ = make_home(tmp_path)
    real_cfg, real_gguf = make_instance(tmp_path)                 # test-strata, gguf b"G"*100
    dummy_gguf = wizard.make_placeholder(home, "dummy-model")     # dest/dummy-model.gguf (GGUF_STUB)
    dummy_cfg = make_config(tmp_path, "dummy-model", dummy_gguf, port=59998)
    run_install(home, [real_cfg, dummy_cfg], tmp_path)
    return home, real_gguf, dummy_gguf


def test_clean_nothing_to_clean(tmp_path, capsys):
    home, _ = make_home(tmp_path)                                 # no install, no known-good records
    installer.changes = 0
    installer.main(["clean", "--lmstudio-home", str(home), "--all"])
    out = capsys.readouterr().out
    assert "0 known-good records" in out
    assert "0 placeholder-backed registry entries" in out


def test_clean_listing_removes_nothing(tmp_path, capsys):
    from bridge import wizard
    home, real_gguf, dummy_gguf = install_dummy_and_real(tmp_path)
    wizard.save_known_good(home, {"kind": "split-host", "url": "http://a:1", "api_key": "sec", "model": "m"})
    installer.changes = 0
    installer.main(["clean", "--lmstudio-home", str(home)])       # no delete flag: list only
    out = capsys.readouterr().out
    assert "listing only" in out
    assert dummy_gguf.is_file()                                   # placeholder kept
    assert (home / "models" / "strata" / "dummy-model" / "cslb-dummy-model.gguf").is_file()
    assert wizard.list_known_goods(home)                          # record kept
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert {m["name"] for m in reg["models"]} == {"test-strata", "dummy-model"}


def test_clean_connections_removes_known_good_only(tmp_path):
    from bridge import wizard
    home, real_gguf, dummy_gguf = install_dummy_and_real(tmp_path)
    g = wizard.save_known_good(home, {"kind": "split-host", "url": "http://a:1", "api_key": "sec", "model": "m"})
    installer.changes = 0
    installer.main(["clean", "--lmstudio-home", str(home), "--connections"])
    assert not g.exists() and wizard.list_known_goods(home) == []
    assert dummy_gguf.is_file()                                   # dummy + registry untouched
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert {m["name"] for m in reg["models"]} == {"test-strata", "dummy-model"}


def test_clean_dummies_full_removal_keeps_real(tmp_path):
    from bridge import wizard
    home, real_gguf, dummy_gguf = install_dummy_and_real(tmp_path)
    g = wizard.save_known_good(home, {"kind": "same-machine", "models": ["x"]})
    dummy_picker = home / "models" / "strata" / "dummy-model" / "cslb-dummy-model.gguf"
    assert dummy_picker.is_file()
    installer.changes = 0
    installer.main(["clean", "--lmstudio-home", str(home), "--dummies"])
    assert not dummy_gguf.exists()                                # placeholder file gone
    assert not dummy_picker.exists()                              # picker link gone
    assert not (home / "models" / "strata" / "dummy-model").exists()   # emptied folder gone
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert [m["name"] for m in reg["models"]] == ["test-strata"]  # registry entry gone
    assert real_gguf.is_file()                                    # real model untouched
    assert (home / "models" / "strata" / "test-strata" / "cslb-test-strata.gguf").is_file()
    assert g.is_file()                                            # known-good untouched by --dummies


def test_clean_all_removes_everything(tmp_path):
    from bridge import wizard
    home, real_gguf, dummy_gguf = install_dummy_and_real(tmp_path)
    g = wizard.save_known_good(home, {"kind": "same-machine", "models": ["x"]})
    installer.changes = 0
    installer.main(["clean", "--lmstudio-home", str(home), "--all"])
    assert not g.exists() and not dummy_gguf.exists()
    assert not (home / "models" / "strata" / "dummy-model").exists()
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert [m["name"] for m in reg["models"]] == ["test-strata"]
    assert real_gguf.is_file()


# --------------------------------------------------------------------------------------------- picker name prefix

def test_link_base_prefix_rules():
    # The cslb- prefix marks bridge-served models in the LM Studio/Bionic picker.
    assert installer.link_base({"name": "foo"}) == "cslb-foo"                     # default prefix
    assert installer.link_base({"name": "foo"}, prefix="") == "foo"               # "" disables it
    assert installer.link_base({"name": "cslb-foo"}) == "cslb-foo"                # never double-prefixed
    assert installer.link_base({"name": "foo bar"}) == "cslb-foo-bar"             # sanitized first
    # An explicit link_name is a deliberate choice: it wins as-is, no prefix.
    assert installer.link_base({"name": "foo", "link_name": "Bar Baz"}) == "Bar-Baz"


def test_install_prefixes_picker_names_routing_unchanged(tmp_path):
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    reg = json.loads((dest(home) / "bridge.json").read_text())
    assert reg["name_prefix"] == "cslb-"
    assert [m["name"] for m in reg["models"]] == ["test-strata"]     # routing name stays bare
    folder = home / "models" / "strata" / "test-strata"              # folder = entry name
    assert (folder / "cslb-test-strata.gguf").is_file()
    assert not (folder / "cslb-cslb-test-strata.gguf").exists()
    # The engine still routes the prefixed link to its entry (folder rule) - reinstalling twice
    # must not accumulate prefixes either.
    from bridge import config as cfgmod
    c = cfgmod.load_config(str(dest(home) / "bridge.json"))
    entry = cfgmod.find_entry(c, str(folder / "cslb-test-strata.gguf"))
    assert entry is not None and entry["name"] == "test-strata"
    run_install(home, [cfg], tmp_path)
    assert (folder / "cslb-test-strata.gguf").is_file()


def test_reinstall_renames_link_and_honours_custom_prefix(tmp_path):
    # "name_prefix" in bridge.json is the knob: change or empty it and the next install relinks
    # (old picker file pruned) - this is how existing entries get renamed automatically.
    home, _ = make_home(tmp_path)
    cfg, _ = make_instance(tmp_path)
    run_install(home, [cfg], tmp_path)
    folder = home / "models" / "strata" / "test-strata"
    p = dest(home) / "bridge.json"
    reg = json.loads(p.read_text())
    reg["name_prefix"] = ""                            # user disables the prefix
    p.write_text(json.dumps(reg))
    run_install(home, [cfg], tmp_path)
    assert (folder / "test-strata.gguf").is_file()          # new bare link
    assert not (folder / "cslb-test-strata.gguf").exists()          # old prefixed link pruned
    assert json.loads(p.read_text())["name_prefix"] == ""           # choice persists


# --------------------------------------------------------------------------------- engine selection

def _prefs(home, v1=None, v2=None):
    d = home / ".internal"
    d.mkdir(parents=True, exist_ok=True)
    if v1 is not None:
        (d / "backend-preferences-v1.json").write_text(json.dumps(v1))
    if v2 is not None:
        (d / "backend-preferences-v2.json").write_text(json.dumps(v2))
    return home


def test_selected_gguf_reads_v2_preferred_over_stale_v1(tmp_path):
    # LM Studio 0.4.x writes backend-preferences-v2.json; the v1 list can be stale (it stopped
    # being written before 0.4.x). The guard must report the v2 choice, not the stale v1 one.
    home = _prefs(
        tmp_path / "lmstudio",
        v1=[{"model_format": "gguf", "name": "llama.cpp-win-x86_64-nvidia-cuda12-avx2", "version": "2.67.0"}],
        v2={"formatDefaults": {"gguf": "strata-windows-x86_64"},
            "versions": {"strata-windows-x86_64": "0.4.0"}},
    )
    assert installer.selected_gguf(home) == "strata-windows-x86_64-0.4.0"


def test_selected_gguf_falls_back_to_v1(tmp_path):
    home = _prefs(tmp_path / "lmstudio",
                  v1=[{"model_format": "gguf", "name": "llama.cpp-linux-x86_64-nvidia-cuda12-avx2", "version": "9.9.9"}])
    assert installer.selected_gguf(home) == "llama.cpp-linux-x86_64-nvidia-cuda12-avx2-9.9.9"


def test_selected_gguf_v2_without_gguf_default_falls_back_to_v1(tmp_path):
    home = _prefs(
        tmp_path / "lmstudio",
        v1=[{"model_format": "gguf", "name": "llama.cpp-x", "version": "1.0"}],
        v2={"formatDefaults": {}, "versions": {}},
    )
    assert installer.selected_gguf(home) == "llama.cpp-x-1.0"


def test_selected_gguf_none_when_nothing_recorded(tmp_path):
    home = tmp_path / "lmstudio"
    home.mkdir()
    assert installer.selected_gguf(home) is None
