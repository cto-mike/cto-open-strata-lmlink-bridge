"""Core bridge tests against a mock OpenAI-compatible upstream (Strata stand-in).

Covers: health/props/auth, chat forwarding (JSON + SSE streaming), proxy passthrough,
protected-upstream refusal (AC-9 basis), generic-profile /props synthesis, sse_kind.
"""
import http.client
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import bridge.core as core


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class MockUpstream:
    """A minimal Strata/OpenAI stand-in: /health, /props, /v1/chat/completions, /v1/models."""

    def __init__(self, model="test-model", loaded=True, props=None, chat_sse=False,
                 sse_error_first_count=0, chat_fail_first=0, has_health=True, served=None,
                 reject_key=False):
        self.model = model
        self.loaded = loaded
        self.has_health = has_health   # False: /health 404s like a remote Strata build (2026-12-16)
        self.served = served           # when set, /v1/models lists these ids
        self.reject_key = reject_key   # when set, /v1/models answers 401 (stale key)
        self.props = props if props is not None else {"total_slots": 2,
                                                      "default_generation_settings": {"n_ctx": 8192}}
        self.has_props = True  # tests that want "upstream has no /props" set this False explicitly
        self.chat_status = None          # when set, answer every chat with this status + JSON error
        self.chat_sse = chat_sse
        self.sse_error_first_count = sse_error_first_count  # first N streams emit an error before any token
        self.chat_fail_first = chat_fail_first              # first N chats answer 503 (restarting engine)
        self.records = []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _record(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                outer.records.append((self.command, self.path, dict(self.headers), body))
                return body

            def _json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self._record()
                path = self.path.split("?")[0]
                if path == "/health":
                    if not outer.has_health:
                        return self._json(404, {"error": "not found"})
                    return self._json(200, {"model": outer.model, "loaded": outer.loaded, "status": "ok"})
                if path == "/props":
                    if not outer.has_props:
                        return self._json(404, {"error": "no props here"})
                    return self._json(200, outer.props)
                if path == "/v1/models":
                    if outer.reject_key:
                        return self._json(401, {"error": {"message": "invalid api key"}})
                    if outer.served is not None:
                        return self._json(200, {"object": "list", "data": [{"id": i} for i in outer.served]})
                    return self._json(200, {"object": "list", "data": []})
                return self._json(404, {"error": "no route"})

            def do_POST(self):
                body = self._record()
                path = self.path.split("?")[0]
                if path == "/v1/chat/completions":
                    try:
                        wants_stream = bool(json.loads(body).get("stream"))
                    except ValueError:
                        wants_stream = False
                    if outer.chat_fail_first > 0:
                        outer.chat_fail_first -= 1
                        return self._json(503, {"error": {"message": "engine restarting"}})
                    if outer.chat_status is not None:
                        return self._json(outer.chat_status, {"error": {"message": "engine restarting"}})
                    if outer.chat_sse and wants_stream:
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.send_header("Transfer-Encoding", "chunked")
                        self.end_headers()

                        def chunk(data):
                            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                            self.wfile.flush()

                        if outer.sse_error_first_count > 0:
                            outer.sse_error_first_count -= 1
                            chunk(b"data: {\"error\":{\"message\":\"out of memory\"}}\n\n")
                            self.wfile.write(b"0\r\n\r\n")
                            self.wfile.flush()
                            return
                        chunk(b"data: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\n")
                        chunk(b"data: {\"choices\":[{\"delta\":{\"content\":\"he\"}}]}\n\n")
                        chunk(b"data: {\"choices\":[{\"delta\":{\"content\":\"llo\"},"
                              b"\"finish_reason\":\"stop\"}]}\n\n")
                        chunk(b"data: {\"usage\":{\"total_tokens\":5}}\n\n")
                        chunk(b"data: [DONE]\n\n")
                        self.wfile.write(b"0\r\n\r\n")
                        self.wfile.flush()
                    else:
                        return self._json(200, {"id": "x", "object": "chat.completion",
                                                "choices": [{"message": {"role": "assistant", "content": "hi"},
                                                             "finish_reason": "stop"}]})
                return self._json(404, {"error": "no route"})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.srv.handle_error = lambda req, addr: None  # clients closing keep-alive sockets is normal here
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Patch HERE to a temp dir and make give_up observable instead of fatal. Engines created
    through make_engine are stopped at teardown - BEFORE monkeypatch unwinds - so a watch thread
    still polling a wrong/unready mock upstream can never reach the real os._exit (it would kill
    the whole pytest process; seen twice under load before this guard)."""
    monkeypatch.setattr(core, "HERE", str(tmp_path))
    exits = []
    made = []

    def fake_exit(code=0):
        exits.append(code)
        raise SystemExit(code)

    monkeypatch.setattr(core.os, "_exit", fake_exit)
    yield {"tmp": tmp_path, "exits": exits, "made": made}
    for eng in made:
        eng.stop_watching()


def make_engine(env, upstream, *, entry_name="test-model", entry_extra=None, model_file=True, cfg_extra=None):
    tmp = env["tmp"]
    gguf = tmp / "model.gguf"
    gguf.write_bytes(b"fake gguf")
    entry = {"name": entry_name, "gguf": str(gguf), "url": f"http://127.0.0.1:{upstream.port}",
             "api_key": "upstream-key"}
    entry.update(entry_extra or {})
    CFG = {"models": [entry], "wait_for_strata_s": 5, "log_dir": str(tmp), **(cfg_extra or {})}
    cfg_path = tmp / "bridge.json"
    cfg_path.write_text(json.dumps(CFG))
    CFG = core.load_config(str(cfg_path))
    entry = core.find_entry(CFG, str(gguf))
    args = ["--model", str(gguf), "--host", "127.0.0.1", "--port", str(free_port()), "--api-key", "lms-key"]
    eng = core.Engine(args, core.parse_args(args), CFG, entry)
    eng.engine_port = int(args[args.index("--port") + 1])
    eng.start_serving_async()
    env["made"].append(eng)
    return eng


def request(eng, method, path, body=None, key="lms-key"):
    c = http.client.HTTPConnection("127.0.0.1", eng.engine_port, timeout=10)
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = "Bearer " + key
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, data


# ------------------------------------------------------------------------------------- tests
def test_health_ok_and_loading(env):
    up = MockUpstream()
    eng = make_engine(env, up)
    status, data = request(eng, "GET", "/health")
    assert status == 200 and json.loads(data) == {"status": "ok"}
    up.loaded = False
    time.sleep(0.2)
    status, data = request(eng, "GET", "/health")
    assert status == 503 and "loading" in data.decode()


def test_health_wrong_model(env):
    up = MockUpstream(model="some-other-model")
    eng = make_engine(env, up)
    status, data = request(eng, "GET", "/health")
    assert status == 503 and "some-other-model" in data.decode()


def test_auth_required(env):
    up = MockUpstream()
    eng = make_engine(env, up)
    status, _ = request(eng, "GET", "/health", key=None)
    assert status == 401
    status, _ = request(eng, "GET", "/health", key="wrong")
    assert status == 401


def test_props_merges_defaults(env):
    up = MockUpstream(props={"total_slots": 2, "default_generation_settings": {"n_ctx": 8192}})
    eng = make_engine(env, up)
    status, data = request(eng, "GET", "/props")
    assert status == 200
    p = json.loads(data)
    assert p["model_path"] == p["model_alias"]
    assert p["total_slots"] == 2
    assert p["default_generation_settings"]["n_ctx"] == 8192
    assert p["endpoint_slots"] is False
    assert p["modalities"]["vision"] is False


def test_chat_json_forwarded_and_model_rewritten(env):
    up = MockUpstream()
    eng = make_engine(env, up)
    status, data = request(eng, "POST", "/v1/chat/completions",
                           body=json.dumps({"model": "anything", "messages": [{"role": "user", "content": "hi"}]}))
    assert status == 200
    assert json.loads(data)["choices"][0]["message"]["content"] == "hi"
    chat = [r for r in up.records if r[1] == "/v1/chat/completions"][-1]
    assert json.loads(chat[3])["model"] == "test-model"  # rewritten to the profile name


def test_chat_stream_passthrough(env):
    up = MockUpstream(chat_sse=True)
    eng = make_engine(env, up)
    status, data = request(eng, "POST", "/v1/chat/completions",
                           body=json.dumps({"model": "x", "messages": [], "stream": True}))
    assert status == 200
    text = data.decode(errors="replace")
    assert "he" in text and "llo" in text and "[DONE]" in text


def test_chat_forwards_tools_and_template_kwargs(env):
    up = MockUpstream()
    eng = make_engine(env, up)
    body = {"model": "x", "messages": [{"role": "user", "content": "hi"}],
            "tools": [{"type": "function", "function": {"name": "f", "parameters": {}}}],
            "chat_template_kwargs": {"enable_thinking": False}}
    status, _ = request(eng, "POST", "/v1/chat/completions", body=json.dumps(body))
    assert status == 200
    chat = [r for r in up.records if r[1] == "/v1/chat/completions"][-1]
    sent = json.loads(chat[3])
    assert sent["tools"] == body["tools"]
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}


def test_chat_retries_on_503_before_reply(env):
    up = MockUpstream(chat_fail_first=1)  # first answer: "engine restarting"
    eng = make_engine(env, up)
    status, data = request(eng, "POST", "/v1/chat/completions",
                           body=json.dumps({"model": "x", "messages": []}))
    assert status == 200
    assert json.loads(data)["choices"][0]["message"]["content"] == "hi"
    assert len([r for r in up.records if r[1] == "/v1/chat/completions"]) == 2


def test_chat_retries_on_stream_error_before_first_token(env):
    up = MockUpstream(chat_sse=True, sse_error_first_count=1)
    eng = make_engine(env, up, cfg_extra={"wait_for_strata_s": 10})
    status, data = request(eng, "POST", "/v1/chat/completions",
                           body=json.dumps({"model": "x", "messages": [], "stream": True}))
    assert status == 200
    text = data.decode(errors="replace")
    assert "he" in text and "llo" in text and "[DONE]" in text
    assert len([r for r in up.records if r[1] == "/v1/chat/completions"]) == 2


def test_proxy_passthrough(env):
    up = MockUpstream()
    eng = make_engine(env, up)
    status, data = request(eng, "GET", "/v1/models")
    assert status == 200 and json.loads(data)["object"] == "list"


def test_protected_entry_refuses_stop(env):
    up = MockUpstream()
    eng = make_engine(env, up, entry_extra={"protected": True})
    with pytest.raises(SystemExit):
        eng.stop(99999, "test")
    # give_up fired (exit recorded) and nothing was signalled


def test_protected_port_refuses_stop(env):
    import os as _os
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        up = MockUpstream()
        eng = make_engine(env, up, cfg_extra={"protected_ports": [port]})
        with pytest.raises(SystemExit):
            eng.stop(_os.getpid(), "test")  # our own pid listens on `port`
        # if the guard failed we would have SIGTERM'd ourselves — surviving is the assertion
    finally:
        s.close()


def test_generic_profile_synth_props(env):
    up = MockUpstream()
    up.has_props = False
    eng = make_engine(env, up, entry_extra={"kind": "openai", "props": {"context_length": 32768,
                                                                        "total_slots": 4}})
    status, data = request(eng, "GET", "/props")
    assert status == 200
    p = json.loads(data)
    assert p["default_generation_settings"]["n_ctx"] == 32768
    assert p["total_slots"] == 4
    assert p["build_info"] == "generic-openai"


def test_upstream_health_falls_back_to_v1_models(env):
    # Remote Strata builds 404 /health; a served model list is the real "up and ready" signal
    up = MockUpstream(model="inkling-2-mini-sq-20", has_health=False, served=["inkling-2-mini-sq-20"])
    eng = make_engine(env, up, entry_name="inkling-2-mini-sq-20")
    assert eng.upstream_health() == (True, "inkling-2-mini-sq-20", True, False)
    status, data = request(eng, "GET", "/health")
    assert status == 200 and json.loads(data) == {"status": "ok"}


def test_upstream_health_prefers_serves_over_picker_name(env):
    # Split-host rename: the entry is shown as pc2-... but serves records what the upstream runs
    up = MockUpstream(has_health=False, served=["inkling-2-mini-sq-20"])
    eng = make_engine(env, up, entry_name="pc2-inkling-2-mini-sq-20",
                      entry_extra={"serves": "inkling-2-mini-sq-20"})
    assert eng.expected == "inkling-2-mini-sq-20"
    assert eng.upstream_health() == (True, "inkling-2-mini-sq-20", True, False)
    status, _ = request(eng, "GET", "/health")
    assert status == 200
    # chats go upstream under the id the upstream serves, not the picker name
    status, _ = request(eng, "POST", "/v1/chat/completions",
                        body=json.dumps({"model": "pc2-inkling-2-mini-sq-20", "messages": []}))
    assert status == 200
    chat = [r for r in up.records if r[1] == "/v1/chat/completions"][-1]
    assert json.loads(chat[3])["model"] == "inkling-2-mini-sq-20"


def test_renamed_entry_without_serves_reports_wrong_model(env):
    up = MockUpstream(model="inkling-2-mini-sq-20", has_health=False, served=["inkling-2-mini-sq-20"])
    eng = make_engine(env, up, entry_name="pc2-inkling-2-mini-sq-20")
    status, data = request(eng, "GET", "/health")
    assert status == 503
    msg = data.decode()
    assert "'inkling-2-mini-sq-20'" in msg and "'pc2-inkling-2-mini-sq-20'" in msg  # names both ids


def test_wrong_model_hint_when_serves_recorded_but_upstream_changed(env):
    # serves is recorded but the upstream now runs a different model: the message must mention
    # both the picker name and the serves escape hatch
    up = MockUpstream(has_health=False, served=["z-model"])
    eng = make_engine(env, up, entry_name="pc2-m", entry_extra={"serves": "m"})
    status, data = request(eng, "GET", "/health")
    assert status == 503
    msg = data.decode()
    assert "'z-model'" in msg and "'pc2-m'" in msg and "serves" in msg


def test_upstream_health_key_rejected(env):
    up = MockUpstream(has_health=False, reject_key=True)
    eng = make_engine(env, up)
    assert eng.upstream_health() == (True, None, False, True)
    status, data = request(eng, "GET", "/health")
    assert status == 503 and "api key" in data.decode()


def test_strata_kind_synth_props_when_upstream_has_no_props(env):
    # Remote Strata builds 404 /props too: synthesize instead of relaying the 404 (which LM
    # Studio reads as a failed load - the 2026-12-16 split-host stall)
    up = MockUpstream(has_health=False, served=["test-model"])
    up.has_props = False
    eng = make_engine(env, up)
    status, data = request(eng, "GET", "/props")
    assert status == 200
    p = json.loads(data)
    assert p["model_path"] and p["build_info"] == "Strata"


@pytest.mark.parametrize("event,kind", [
    (b": keepalive\n\n", "comment"),
    (b"data: [DONE]\n\n", "other"),
    (b"data: {\"choices\":[{\"delta\":{\"content\":\"x\"}}]}\n\n", "token"),
    (b"data: {\"error\":{\"message\":\"bad\"}}\n\n", "error"),
    (b"data: {\"usage\":{\"total_tokens\":1}}\n\n", "token"),
    (b"data: not json\n\n", "token"),
])
def test_sse_kind(event, kind):
    assert core.sse_kind(event) == kind