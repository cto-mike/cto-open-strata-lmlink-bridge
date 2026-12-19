"""bridge.core: an LM Studio engine-protocol server that forwards to a Strata (or any
OpenAI-compatible) upstream declared in bridge.json.

Ported from upstream StephenGenusa/strata-lmstudio-bridge `bridge/strata-bridge.py`, with:
  - every OS primitive behind bridge.shim (Windows: psutil/msvcrt, no signals),
  - the model list and keys moved from hardcoded Strata assumptions into bridge.json (FR-9),
  - a protected-upstream guard: pids/ports listed in `protected_ports`, and entries flagged
    `protected`, are never stopped or swapped (FR-10 / NFR-7),
  - generic OpenAI profiles: /props synthesis when the upstream has none (GUFO/Halogen path).

LM Studio starts it the way it starts llama-server (--model, --host, --port, --api-key, ...).
For a model listed in bridge.json it answers LM Studio's requests (GET /health, GET /props,
POST /v1/chat/completions, and proxies everything else) by forwarding upstream. Any other
model is handed to the real llama-server of the fallback llama.cpp backend.
"""
import http.client
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import shim
from .config import load_config, find_entry, port_of

HERE = os.path.dirname(os.path.realpath(sys.argv[0]))
MAX_LOG_BYTES = 5 * 1024 * 1024          # strata-bridge.log keeps one rotated copy past this size


def parse_args(args):
    def opt(name, default=None):
        i = args.index(name)
        return args[i + 1] if i + 1 < len(args) else default
    return opt


def run(argv=None, cfg_path=None):
    """Build the Engine for these arguments (does not serve). Exits to the fallback llama-server
    when the model is not listed in the config."""
    args = sys.argv[1:] if argv is None else argv
    opt = parse_args(args)
    cfg_path = cfg_path or os.path.join(HERE, "bridge.json")
    CFG = load_config(cfg_path)
    model = opt("--model")
    entry = find_entry(CFG, model)

    if entry is None:  # not a listed model (or --help/--version): run LM Studio's real llama-server
        exe = os.path.join(HERE, "llama-server-fallback.exe" if shim.IS_WINDOWS else "llama-server-fallback")
        if not os.path.isfile(exe):
            exe = os.path.join(CFG.get("fallback_backend", ""),
                               "llama-server.exe" if shim.IS_WINDOWS else "llama-server")
        os.execv(exe, [exe] + args)

    return Engine(args, opt, CFG, entry)


class Engine:
    def __init__(self, args, opt, CFG, entry):
        self.args, self.opt, self.CFG, self.entry = args, opt, CFG, entry
        self.model = opt("--model")
        self.key = opt("--api-key")
        self.url = urlsplit(entry.get("url", "http://127.0.0.1:8080"))
        self.port = port_of(entry)
        self.name = entry["name"]
        # the id the upstream actually serves; differs from the picker name when the entry was
        # renamed (split-host Bionic naming) - "serves" in bridge.json records the mapping
        self.expected = entry.get("serves") or self.name
        self.managed_lock_path = os.path.join(HERE, "run", "lock")

        log_dir = CFG.get("log_dir") or HERE
        os.makedirs(log_dir, exist_ok=True)
        self.lock_timeout = float(self.CFG.get("lock_timeout_s", 300))
        shim.rotate_log(os.path.join(log_dir, "strata-bridge.log"), MAX_LOG_BYTES)
        self.LOG = open(os.path.join(log_dir, "strata-bridge.log"), "a", buffering=1, encoding="utf-8")
        self.log(f"start: model={self.model} -> {self.url.geturl()} name={self.name} port={opt('--port')}")

        self.RUN = os.path.join(HERE, "run")
        os.makedirs(self.RUN, exist_ok=True)
        self.MANAGED = os.path.join(self.RUN, "managed.json")

        self.srv = ThreadingHTTPServer((opt("--host", "127.0.0.1"), int(opt("--port"))), self._handler_class())
        self.srv.daemon_threads = True
        self._watch_stop = threading.Event()    # tests stop the watch thread before their patches unwind
        threading.Thread(target=self.watch, daemon=True).start()
        self.reap_stale()

    # ------------------------------------------------------------------------------------- logging
    def log(self, msg):
        self.LOG.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")

    def give_up(self, msg, code=1):
        """End this engine. Before it is healthy LM Studio reports a failed load (and logs the
        message); after, LM Studio drops the model."""
        if self._watch_stop.is_set():
            return    # tests only: the watch thread was stopped; nothing left to give up on
        self.log(("giving up: " if code else "exiting: ") + msg)
        sys.stderr.write(f"strata-bridge: {msg}\n")
        sys.stderr.flush()
        os._exit(code)

    # ------------------------------------------------------------------------------------- upstream HTTP
    def upstream(self, method, path, body=None, timeout=10):
        c = http.client.HTTPConnection(self.url.hostname, self.url.port or 80, timeout=timeout)
        h = {"Content-Type": "application/json"}
        if self.entry.get("api_key"):
            h["Authorization"] = "Bearer " + self.entry["api_key"]
        c.request(method, path, body=body, headers=h)
        return c, c.getresponse()

    def upstream_health(self):
        """(reachable, model, loaded, key_rejected).

        /health first: it is the only source of "loaded". Upstreams without a usable /health -
        remote Strata builds 404 it, and their error body has no model/loaded keys - fall back to
        /v1/models, the real test the wizard and config.ps1 probe already use (2026-12-16 00:47):
        a served model list means the upstream is up and serving. A 401/403/405 there is reported
        as key_rejected so a wrong key fails the load at once instead of hanging to the deadline.
        """
        try:
            c, r = self.upstream("GET", "/health", timeout=5)
            h = json.loads(r.read() or b"{}")
            c.close()
            if isinstance(h, dict) and ("model" in h or "loaded" in h):
                return True, h.get("model"), bool(h.get("loaded")), False
        except (OSError, ValueError):
            pass
        try:
            c, r = self.upstream("GET", "/v1/models", timeout=5)
            code, body = r.status, r.read()
            c.close()
            if code in (401, 403, 405):
                return True, None, False, True
            h = json.loads(body or b"{}")
            data = h.get("data") if isinstance(h, dict) else None
            if code == 200 and isinstance(data, list):
                ids = [m.get("id") for m in data if isinstance(m, dict) and m.get("id")]
                serving = self.expected if self.expected in ids else (ids[0] if ids else None)
                return True, serving, bool(ids), False
            return False, None, False, False
        except (OSError, ValueError):
            return False, None, False, False

    def key_rejected_msg(self):
        return (f"the upstream {self.url.geturl()} rejected the api key (401/403/405 on /v1/models): "
                f"push a new key with config.ps1 add-model --api-key <key>")

    def wrong_model(self, serving):
        msg = (f"Strata is serving {serving!r}, not {self.expected!r}: restart Strata with that model's run config "
               f"(Strata's run configs share one port, so one model runs at a time)")
        if self.expected != self.name:
            msg += (f" (this entry's picker name is {self.name!r}; if the rename is intentional, record the id "
                    f"Strata serves as \"serves\" in bridge.json)")
        return msg

    # ------------------------------------------------------------------------------------- protection (FR-10)
    def protected_pid(self, pid):
        """True when pid must never be stopped: it listens on a protected port."""
        if not pid:
            return False
        for p in self.CFG.get("protected_ports", []):
            if shim.listener_pid(p) == pid:
                return True
        return False

    def check_protected(self, pid, why):
        """Refuse to stop or swap a protected upstream (raises SystemExit via give_up)."""
        if self.entry.get("protected"):
            self.give_up(f"{self.name!r} is protected: refusing to stop or swap it ({why})")
        if self.protected_pid(pid):
            self.give_up(f"pid {pid} listens on a protected port: refusing to stop it ({why})")

    # ------------------------------------------------------------------------------------- managed upstream state
    def managed(self):
        try:
            with open(self.MANAGED, encoding="utf-8") as f:
                m = json.load(f)
            return m if shim.pid_alive(m["pid"]) and self.is_upstream(m["pid"]) else None
        except (OSError, ValueError, KeyError):
            return None

    def is_upstream(self, pid):
        cmd = " ".join(shim.proc_cmdline(pid))
        return ("serve/server.py" in cmd) or ("serve.server" in cmd)

    def reap_stale(self):
        """Forget a managed record whose process is gone (Windows: LM Studio hard-kills engines,
        so no unload hook runs there; this is the cleanup path)."""
        try:
            with open(self.MANAGED, encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            return
        if not shim.pid_alive(m.get("pid", -1)):
            self.log(f"reaping stale managed record (pid {m.get('pid')} gone)")
            try:
                os.remove(self.MANAGED)
            except OSError:
                pass

    def stop(self, pid, why):
        """Stop an upstream server the bridge may stop. Never touches a protected one."""
        self.check_protected(pid, why)
        self.log(f"stopping upstream (pid {pid}): {why}")
        own = (self.managed() or {}).get("pid") == pid
        shim.stop_pid(pid, grace_s=60, own_process_group=own)
        if own:
            try:
                os.remove(self.MANAGED)
            except OSError:
                pass

    def start(self):
        s = self.entry.get("start")
        out = os.path.join(self.RUN, f"strata-{self.name}.log")
        p = shim.spawn_detached(s["argv"], cwd=s.get("cwd"), log_path=out)
        with open(self.MANAGED, "w", encoding="utf-8") as f:
            json.dump({"pid": p.pid, "model": self.name}, f)
        self.log(f"started upstream (pid {p.pid}) for {self.name}: {' '.join(s['argv'])}")

    def ensure_upstream(self):
        """Make the upstream serve this model: use it, start it, or swap it."""
        if not self.entry.get("start"):  # not managed: whoever runs the upstream chooses the model
            return
        try:
            with shim.acquire_lock(self.managed_lock_path, self.lock_timeout):
                up, serving, _, _ = self.upstream_health()
                if up and serving == self.expected:
                    return
                m = self.managed()
                if m and m["model"] == self.name:  # we started it a moment ago; it is still loading
                    return
                pid = shim.listener_pid(self.port) or (m or {}).get("pid")
                if pid:
                    if not self.is_upstream(pid):
                        self.give_up(f"port {self.port} is used by another program (pid {pid}), not by the upstream")
                    self.check_protected(pid, f"LM Studio loads {self.name}, upstream serves "
                                              f"{serving or (m or {}).get('model') or '?'}")
                    self.stop(pid, f"LM Studio loads {self.name}, upstream serves "
                                   f"{serving or (m or {}).get('model') or '?'}")
                self.start()
        except TimeoutError:
            self.give_up(f"another bridge held the swap lock for {self.lock_timeout:.0f} s")

    def on_unload(self):
        """LM Studio unloads the model: stop the upstream the bridge started for it (not one
        started by hand). POSIX only — see shim.install_signal_handlers."""
        if self.entry.get("start") and self.CFG.get("stop_on_unload", True):
            try:
                with shim.acquire_lock(self.managed_lock_path, self.lock_timeout):
                    m = self.managed()
                    if m and m["model"] == self.name:
                        self.stop(m["pid"], f"LM Studio unloaded {self.name}")
            except TimeoutError:
                self.log("swap lock busy for too long; leaving the upstream running")

    # ------------------------------------------------------------------------------------- lifecycle watch
    def stop_watching(self):
        """Ask the watch thread to stop at its next check (tests; production never calls it).
        Without this, a thread still polling a wrong/unready mock upstream outlives the test's
        monkeypatched os._exit and kills the whole pytest process via the real one."""
        self._watch_stop.set()

    def watch(self):
        wait = float(self.CFG.get("wait_for_strata_s", 600))
        try:
            self.ensure_upstream()
        except SystemExit:
            raise
        except Exception as e:  # never leave LM Studio waiting on a dead watcher
            self.give_up(f"could not start upstream: {e!r}")
        deadline = time.time() + wait
        while True:
            if self._watch_stop.is_set():
                return
            up, serving, loaded, rejected = self.upstream_health()
            if rejected:
                self.give_up(self.key_rejected_msg())
            if up and serving is not None and serving != self.expected:
                self.give_up(self.wrong_model(serving))
            if up and loaded:
                break
            if not self.entry.get("start") or self.managed() is None:  # nothing is starting it
                if time.time() > deadline:
                    self.give_up(f"upstream did not become ready at {self.url.geturl()} within {wait:g} s "
                                 f"({'loading' if up else 'not running'}): start it with this model's run config")
            elif time.time() > deadline:
                self.give_up(f"upstream did not become ready within {wait:g} s: see "
                             f"{os.path.join(self.RUN, 'strata-' + self.name + '.log')}")
            time.sleep(1)
        self.log(f"ready: upstream serves {serving or self.name}")
        while True:  # loaded: watch for a swap to another model
            time.sleep(3)
            if self._watch_stop.is_set():
                return
            up, serving, _, rejected = self.upstream_health()
            if up and serving is not None and serving != self.expected:
                self.give_up(f"upstream now serves {serving!r}: LM Studio drops {self.name!r}", code=0)

    # ------------------------------------------------------------------------------------- HTTP handler
    def _handler_class(self):
        engine = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def send_json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def authorized(self):
                if engine.key and self.headers.get("Authorization") != "Bearer " + engine.key:
                    self.send_json(401, {"error": {"message": "Invalid API Key", "type": "authentication_error",
                                                   "code": 401}})
                    return False
                return True

            def loading(self, why):
                self.send_json(503, {"error": {"message": f"Loading model ({why})", "type": "unavailable_error",
                                               "code": 503}})

            def do_GET(self):
                if not self.authorized():
                    return
                path = urlsplit(self.path).path
                if path == "/health":
                    up, serving, loaded, rejected = engine.upstream_health()
                    if rejected:
                        return self.loading(engine.key_rejected_msg())
                    if not up:
                        return self.loading(f"upstream not reachable at {engine.url.geturl()}")
                    if serving != engine.expected:
                        return self.loading(engine.wrong_model(serving))
                    return self.send_json(200, {"status": "ok"}) if loaded else self.loading("upstream is loading")
                if path == "/props":
                    return self.props()
                engine.proxy(self, "GET", None)

            def props(self):
                try:
                    _, r = engine.upstream("GET", "/props")
                    p, status = json.loads(r.read() or b"{}"), r.status
                except OSError as e:
                    p, status = None, e
                missing = p is None or "model_path" not in p
                if missing and (engine.entry.get("kind") == "openai" or p is None or status != 200):
                    # generic upstreams need no /props at all (FR-9); remote Strata builds 404 it -
                    # synthesizing beats relaying a 404 LM Studio reads as a failed load
                    p = engine.synth_props() or {}
                p["model_path"] = p["model_alias"] = engine.model  # LM Studio matches the instance by its file
                p["modalities"] = {"vision": False, "video": False, "audio": False, **p.get("modalities", {})}
                for k, v in (("endpoint_slots", False), ("endpoint_props", False), ("endpoint_metrics", False),
                             ("ui", False), ("ui_settings", {}), ("is_sleeping", False),
                             ("cors_proxy_enabled", False)):
                    p.setdefault(k, v)
                p.setdefault("build_info", "generic-openai" if engine.entry.get("kind") == "openai" else "Strata")
                engine.log(f"props: n_ctx={p.get('default_generation_settings', {}).get('n_ctx')} "
                           f"slots={p.get('total_slots')}")
                return self.send_json(200, p)

            def do_POST(self):
                if not self.authorized():
                    return
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                if urlsplit(self.path).path == "/v1/chat/completions":
                    try:
                        req = json.loads(body)
                    except ValueError:
                        return self.send_json(400, {"error": {"message": "bad JSON"}})
                    up, serving, _, rejected = engine.upstream_health()  # upstream answers any name with what it runs
                    if up and not rejected and serving is not None and serving != engine.expected:
                        engine.log("refused a chat: " + engine.wrong_model(serving))
                        return self.send_json(503, {"error": {"message": engine.wrong_model(serving),
                                                              "type": "unavailable_error", "code": 503}})
                    req["model"] = serving or engine.expected  # the id the upstream serves, not the picker name
                    engine.log(f"chat: {len(req.get('messages', []))} messages stream={req.get('stream')} "
                               f"max_tokens={req.get('max_tokens')}"
                               + (f" tools={len(req['tools'])}" if req.get("tools") else ""))
                    return engine._chat(self, json.dumps(req).encode())
                engine.proxy(self, "POST", body)

            def write_chunk(self, data):
                if data:
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                    self.wfile.flush()

        return Handler

    def synth_props(self):
        """/props for a generic OpenAI upstream that has none (GUFO/Halogen path, FR-9)."""
        p = dict(self.entry.get("props") or {})
        p.setdefault("default_generation_settings", {"n_ctx": p.get("context_length", 4096),
                                                     "params": {"temperature": 0.8, "top_k": 40, "top_p": 0.95,
                                                                "min_p": 0.05, "n_predict": -1}})
        p.setdefault("total_slots", 1)
        p.setdefault("chat_template", "{{ }}")
        return p

    # ------------------------------------------------------------------------------------- chat (upstream logic, unchanged semantics)
    def _chat(self, h, body):
        """POST /v1/chat/completions, sent once more when it fails before the reply's first token."""
        deadline = time.time() + self.CFG.get("wait_for_strata_s", 600)
        retried, started = False, False
        while True:
            try:
                c, r = self.upstream("POST", h.path, body, timeout=3600)
            except OSError as e:
                return self._chat_error(h, started, 502, f"upstream not reachable: {e}")
            if "text/event-stream" not in (r.getheader("Content-Type") or ""):
                data = r.read()
                c.close()
                if (r.status == 503 or (r.status == 500 and not retried)) and time.time() < deadline:
                    retried |= r.status == 500
                    self.log(f"retry: upstream answered {r.status} before the reply "
                             f"({data[:200].decode(errors='replace')})")
                    if (why := self.wait_until_ready(deadline)):
                        return self._chat_error(h, started, 503, why)
                    continue
                if started:
                    return self._chat_error(h, True, r.status, data.decode(errors="replace"))
                h.send_response(r.status)
                h.send_header("Content-Type", r.getheader("Content-Type") or "application/json")
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)
                return
            if not started:
                h.send_response(200)
                h.send_header("Content-Type", "text/event-stream")
                h.send_header("Cache-Control", "no-cache")
                h.send_header("Transfer-Encoding", "chunked")
                h.end_headers()
                started = True
            held, buf, error, committed = [], b"", None, False
            try:
                while True:
                    data = r.read1(65536)
                    if not data:
                        break
                    if committed:
                        h.write_chunk(data)
                        continue
                    buf += data
                    while not committed and error is None and b"\n\n" in buf:
                        ev, buf = buf.split(b"\n\n", 1)
                        kind = sse_kind(ev)
                        if kind == "comment":  # keep-alives while the upstream reads the prompt
                            h.write_chunk(ev + b"\n\n")
                        elif kind == "error":
                            error = ev
                        else:
                            held.append(ev + b"\n\n")
                            committed = kind == "token"
                    if error is not None:
                        break
                    if committed:
                        h.write_chunk(b"".join(held) + buf)
                        held, buf = [], b""
            except OSError:  # LM Studio stopped the stream: drop the upstream so it cancels the request
                self.log("client went away; closing the upstream request")
                c.close()
                return
            c.close()
            if error is not None and not retried and time.time() < deadline:
                retried = True
                self.log(f"retry: upstream's reply failed before its first token "
                         f"({error[6:300].decode(errors='replace')})")
                if (why := self.wait_until_ready(deadline)):
                    return self._chat_error(h, started, 503, why)
                continue
            try:
                h.write_chunk(b"".join(held) + (error + b"\n\ndata: [DONE]\n\n" if error is not None else b"")
                              + buf)
                h.wfile.write(b"0\r\n\r\n")
            except OSError:
                pass
            return

    def _chat_error(self, h, started, code, message):
        if not started:
            return h.send_json(code, {"error": {"message": message, "type": "server_error", "code": code}})
        try:
            h.write_chunk(b"data: " + json.dumps({"error": {"message": message, "type": "server_error"}}).encode()
                          + b"\n\ndata: [DONE]\n\n")
            h.wfile.write(b"0\r\n\r\n")
        except OSError:
            pass

    # ------------------------------------------------------------------------------------- proxy
    def proxy(self, h, method, body):
        try:
            c, r = self.upstream(method, h.path, body, timeout=3600)
        except OSError as e:
            return h.send_json(502, {"error": {"message": f"upstream not reachable: {e}"}})
        h.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length", "server", "date"):
                h.send_header(k, v)
        stream = "text/event-stream" in (r.getheader("Content-Type") or "")
        if stream:
            h.send_header("Transfer-Encoding", "chunked")
            h.end_headers()
            try:
                while True:
                    chunk = r.read1(65536)
                    if not chunk:
                        break
                    h.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                    h.wfile.flush()
                h.wfile.write(b"0\r\n\r\n")
            except OSError:  # LM Studio stopped the stream: drop the upstream so it cancels the request
                self.log("client went away; closing the upstream request")
            finally:
                c.close()
        else:
            data = r.read()
            c.close()
            h.send_header("Content-Length", str(len(data)))
            h.end_headers()
            h.wfile.write(data)

    def wait_until_ready(self, deadline):
        """Wait (at least a second) until the upstream serves this model, loaded.
        Returns None when it does, else why not."""
        time.sleep(1)
        while time.time() < deadline:
            up, serving, loaded, rejected = self.upstream_health()
            if rejected:
                return self.key_rejected_msg()
            if up and serving is not None and serving != self.expected:
                return self.wrong_model(serving)
            if up and loaded:
                return None
            time.sleep(1)
        return "the upstream was not ready again in time to send the request once more"

    # ------------------------------------------------------------------------------------- serve
    def start_serving_async(self):
        """Serve requests on a background thread (tests; the real engine uses serve())."""
        self.srv.handle_error = lambda req, addr: None  # clients dropping keep-alive sockets is normal
        threading.Thread(target=self.srv.serve_forever, daemon=True, name="engine-serve").start()

    def serve(self):
        def unload(*_):
            self.log("stop (LM Studio unloads the model)")

            def go():
                self.on_unload()
                self.srv.shutdown()
            threading.Thread(target=go).start()

        shim.install_signal_handlers(unload)
        self.srv.serve_forever()
        self.log("exited")


def sse_kind(ev):
    """An SSE event of a chat reply: 'comment', 'error', 'token' (the reply has begun) or 'other'."""
    data = b"".join(line[5:].strip() for line in ev.split(b"\n") if line.startswith(b"data:"))
    if not data:
        return "comment"
    if data == b"[DONE]":
        return "other"
    try:
        c = json.loads(data)
    except ValueError:
        return "token"
    if not isinstance(c, dict):
        return "token"
    if "error" in c:
        return "error"
    if c.get("usage"):
        return "token"
    for ch in c.get("choices") or []:
        d = ch.get("delta") or {}
        if ch.get("finish_reason") or any(d.get(k) for k in ("content", "reasoning_content", "reasoning",
                                                             "tool_calls")):
            return "token"
    return "other"


def main(argv=None):
    run(argv).serve()


if __name__ == "__main__":
    main()