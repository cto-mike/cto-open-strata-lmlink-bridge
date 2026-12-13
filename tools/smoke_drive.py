"""Phase 1 acceptance: drive a REAL bridge engine process the way LM Studio would.

Starts a mock OpenAI upstream (Strata stand-in) and a separate engine subprocess launched
with llama-server-style argv, then checks /health, /props, streaming chat and tool-call
forwarding end-to-end over real sockets.

Usage:  uv run python tools/smoke_drive.py     (exit 0 = all checks pass)
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_core import MockUpstream  # noqa: E402  (reuses the test double)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    tmp = Path(tempfile.mkdtemp(prefix="smoke-"))
    up = MockUpstream(model="smoke-model", chat_sse=True)  # engine refuses any other-name upstream
    gguf = tmp / "model.gguf"
    gguf.write_bytes(b"fake gguf")
    cfg = {"version": 1, "wait_for_strata_s": 10, "log_dir": str(tmp / "logs"),
           "models": [{"name": "smoke-model", "gguf": str(gguf),
                       "url": f"http://127.0.0.1:{up.port}", "api_key": "upstream-key"}]}
    cfg_path = tmp / "bridge.json"
    cfg_path.write_text(json.dumps(cfg))

    port = free_port()
    argv = [sys.executable, "-c",
            "import sys; from bridge.core import run; run(sys.argv[1:-1], sys.argv[-1]).serve()",
            "--model", str(gguf), "--host", "127.0.0.1", "--port", str(port),
            "--api-key", "lms-key", str(cfg_path)]
    proc = subprocess.Popen(argv, cwd=str(tmp), env=dict(os.environ, PYTHONPATH=str(ROOT)))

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
            raise SystemExit("FAIL engine never became healthy")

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

        for name, passed, info in checks:
            print(("PASS " if passed else "FAIL ") + name + ("" if passed else f"  -> {info}"))
            ok &= bool(passed)
    finally:
        proc.kill()
        up.stop()
    print("smoke drive:", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()