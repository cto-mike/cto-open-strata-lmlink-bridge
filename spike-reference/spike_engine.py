"""Spike engine: proves LM Studio on Windows can start a non-llama-server program as an engine.

Logs every invocation and request, answers /health and /props minimally, echoes chat completions.
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = open(HERE / "spike-requests.log", "a", buffering=1, encoding="utf-8")


def log(msg):
    LOG.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


args = sys.argv[1:]
log(f"INVOKED argv={args}")


def opt(name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


model = opt("--model") or "?"
port = int(opt("--port") or "0")
host = opt("--host") or "127.0.0.1"

PROPS = {
    "model_path": model,
    "model_alias": "spike-model",
    "model_info": {"vocab_length": 128, "context_length": 4096},
    "default_generation_settings": {"n_ctx": 4096, "params": {"temperature": 0.8, "top_k": 40, "top_p": 0.95,
                                                              "min_p": 0.05, "n_predict": -1}},
    "total_slots": 1,
    "chat_template": "{{ }} spike",
    "tau_air": False,
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        log(f"GET {self.path}")
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        elif self.path == "/props":
            self._send(200, PROPS)
        else:
            self._send(404, {"error": f"spike: no route {self.path}"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        log(f"POST {self.path} body[:400]={raw[:400]!r}")
        if self.path == "/v1/chat/completions":
            try:
                req = json.loads(raw or b"{}")
            except ValueError:
                req = {}
            reply = {"id": "spike-1", "object": "chat.completion", "created": int(time.time()),
                     "model": "spike-model",
                     "choices": [{"index": 0, "message": {"role": "assistant",
                                                          "content": "spike engine replied"},
                                  "finish_reason": "stop"}],
                     "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
            self._send(200, reply)
        else:
            self._send(404, {"error": f"spike: no route {self.path}"})

    def log_message(self, *_):
        pass


srv = ThreadingHTTPServer((host, port), Handler)
log(f"listening on {host}:{port}")
srv.serve_forever()