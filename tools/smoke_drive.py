"""Phase 1/2 acceptance: drive a REAL bridge engine process the way LM Studio would.

Starts a mock OpenAI upstream (Strata stand-in) and a separate engine process launched with
llama-server-style argv, then checks /health, /props, streaming chat and tool-call forwarding
end-to-end over real sockets.

Two engines are driven when available:
  * the Python engine (bridge/core.py) — always,
  * the compiled Windows engine (engine/strata-bridge.exe) — when it exists (see engine/build.ps1).

Usage:  uv run python tools/smoke_drive.py     (exit 0 = all checks pass)
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_core import MockUpstream  # noqa: E402  (reuses the test double)

CS_EXE = ROOT / "engine" / "strata-bridge.exe"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def make_config(tmp, up, gguf):
    """A bridge.json + model file; returns (cfg_path, gguf). The C# engine reads the config
    from next to its own exe, so it gets its own copy of the directory."""
    cfg = {"version": 1, "wait_for_strata_s": 10, "log_dir": str(tmp / "logs"),
           "models": [{"name": "smoke-model", "gguf": str(gguf),
                       "url": f"http://127.0.0.1:{up.port}", "api_key": "upstream-key"}]}
    cfg_path = tmp / "bridge.json"
    cfg_path.write_text(json.dumps(cfg))
    return cfg_path


def drive_engine(label, tmp, up, gguf, cfg_path, port):
    """Launch one engine process and run the acceptance checks against it. Returns True/False."""
    if label == "python":
        argv = [sys.executable, "-c",
                "import sys; from bridge.core import run; run(sys.argv[1:-1], sys.argv[-1]).serve()",
                "--model", str(gguf), "--host", "127.0.0.1", "--port", str(port),
                "--api-key", "lms-key", str(cfg_path)]
        proc = subprocess.Popen(argv, cwd=str(tmp), env=dict(os.environ, PYTHONPATH=str(ROOT)))
    else:  # the compiled C# engine: reads bridge.json from next to the exe
        cs_dir = tmp / "engine"
        cs_dir.mkdir(exist_ok=True)
        shutil.copyfile(CS_EXE, cs_dir / "strata-bridge.exe")
        shutil.copyfile(cfg_path, cs_dir / "bridge.json")
        argv = [str(cs_dir / "strata-bridge.exe"),
                "--model", str(gguf), "--host", "127.0.0.1", "--port", str(port),
                "--api-key", "lms-key"]
        proc = subprocess.Popen(argv, cwd=str(cs_dir))

    def get(path, method="GET", body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.request(method, path, body=body,
                  headers={"Content-Type": "application/json", "Authorization": "Bearer lms-key"})
        r = c.getresponse()
        d = r.read()
        c.close()
        return r.status, d

    ok = True
    try:
        for _ in range(30):  # wait for the engine to come up
            try:
                if get("/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            raise SystemExit(f"FAIL [{label}] engine never became healthy")

        checks = []
        s, d = get("/health")
        checks.append(("health 200", s == 200, s))
        s, d = get("/props")
        p = json.loads(d)
        checks.append(("props has model_path + n_ctx",
                       s == 200 and p.get("model_path") and p["default_generation_settings"]["n_ctx"] == 8192,
                       (s, d[:200])))
        s, d = get("/v1/chat/completions", "POST",
                   json.dumps({"model": "whatever", "messages": [], "stream": True}))
        checks.append(("streaming chat", s == 200 and b"llo" in d and b"[DONE]" in d,
                       (s, d[:300])))
        s, d = get("/v1/chat/completions", "POST",
                   json.dumps({"model": "whatever", "messages": [],
                               "tools": [{"type": "function", "function": {"name": "f", "parameters": {}}}],
                               "chat_template_kwargs": {"enable_thinking": False}}))
        sent = json.loads([r for r in up.records if r[1] == "/v1/chat/completions"][-1][3])
        checks.append(("tools + template kwargs forwarded", s == 200 and sent.get("tools")
                       and sent.get("chat_template_kwargs") == {"enable_thinking": False}, (s, d[:200])))

        print(f"--- engine: {label}")
        for name, passed, info in checks:
            print(("PASS " if passed else "FAIL ") + name + ("" if passed else f"  -> {info}"))
            ok &= bool(passed)
    finally:
        proc.kill()
    return ok


def main():
    up = MockUpstream(model="smoke-model", chat_sse=True)  # engine refuses any other-name upstream
    tmp = Path(tempfile.mkdtemp(prefix="smoke-"))
    gguf = tmp / "model.gguf"
    gguf.write_bytes(b"fake gguf")
    cfg_path = make_config(tmp, up, gguf)

    ok = True
    try:
        ok &= drive_engine("python", tmp, up, gguf, cfg_path, free_port())
        if CS_EXE.is_file():
            ok &= drive_engine("csharp", tmp, up, gguf, cfg_path, free_port())
        else:
            print("--- engine: csharp skipped (build it with engine/build.ps1)")
    finally:
        up.stop()
    print("smoke drive:", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()