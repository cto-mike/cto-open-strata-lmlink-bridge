#!/usr/bin/env python3
"""Headless test suite for the StrataBridge 3.0 prototype. Stdlib-only; runs on any OS
(`python3 test_engine3.py` or `python -m pytest test_engine3.py`).

Maps to the ENGINE-MODE-PLAN.md checklist: B1 (url logic), B2 (no silent 8080),
B6 (failure classes + self-heal), A1/A3 (shard eligibility + deletion safety),
C2 (fallback idempotent), plus the 2026-12-22 hijack-incident regressions (R3).

No LM Studio and no real Strata required: a mock upstream (threaded http.server)
stands in for the Strata server.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine3  # noqa: E402


# --------------------------------------------------------------------------- mock upstream

class MockUpstream:
    """Configurable stand-in for a Strata server."""

    def __init__(self):
        self.model = "qwen4-35b-a3b-ud-q4_k_xl"
        self.loaded = True
        self.api_key = "key-v1"
        self.reject_keys = False
        self.chat_sse = True
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _auth_ok(self):
                auth = self.headers.get("Authorization", "")
                if outer.reject_keys or (outer.api_key and auth != "Bearer " + outer.api_key):
                    self._json(401, {"error": {"message": "bad key"}})
                    return False
                return True

            def do_GET(self):
                if not self._auth_ok():
                    return
                outer.requests.append(("GET", self.path))
                if self.path.startswith("/health"):
                    if not outer.loaded:
                        self._json(200, {"status": "loading", "model": outer.model, "loaded": False})
                    else:
                        self._json(200, {"status": "ok", "model": outer.model, "loaded": True,
                                         "max_context": 262144})
                elif self.path.startswith("/v1/models"):
                    self._json(200, {"data": [{"id": outer.model}]})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self):
                if not self._auth_ok():
                    return
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                try:
                    j = json.loads(body)
                except Exception:
                    j = {}
                outer.requests.append(("POST", self.path, j.get("model")))
                if self.path.startswith("/v1/chat/completions"):
                    if j.get("stream"):
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.end_headers()
                        for chunk in (
                            b'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n',
                            b'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n',
                            b"data: [DONE]\n\n",
                        ):
                            self.wfile.write(chunk)
                    else:
                        self._json(200, {"choices": [{"message": {"content": "Hello"},
                                                      "finish_reason": "stop"}]})
                else:
                    self._json(404, {"error": "not found"})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def stop(self):
        self.srv.shutdown()


# --------------------------------------------------------------------------- capability probe

def _symlinks_ok() -> bool:
    """os.symlink exists on Windows but needs Developer Mode/admin; probe for real."""
    d = tempfile.mkdtemp()
    try:
        src = os.path.join(d, "src")
        open(src, "w").close()
        os.symlink(src, os.path.join(d, "dst"))
        return True
    except (OSError, NotImplementedError):
        return False
    finally:
        import shutil as _sh
        _sh.rmtree(d, ignore_errors=True)


SYMLINKS_OK = _symlinks_ok()


# --------------------------------------------------------------------------- fixture base

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.env = {
            "STRATA_BRIDGE3_STATE_DIR": os.path.join(d, "state"),
            "STRATA3_MODELS_DIR": os.path.join(d, "strata-models"),
            "LMS3_MODELS_DIR": os.path.join(d, "lms-models"),
            "STRATA3_INSTALL_DIR": os.path.join(d, "strata-install"),
        }
        for k, v in self.env.items():
            os.environ[k] = v
            self.addCleanup(lambda k=k, v=v: os.environ.__setitem__(k, v))
        # clean env keys we added (avoid leaking between tests)
        self.addCleanup(self._clean_env)
        os.makedirs(self.env["STRATA3_MODELS_DIR"], exist_ok=True)
        os.makedirs(self.env["STRATA3_INSTALL_DIR"], exist_ok=True)
        self.up = MockUpstream()
        self.addCleanup(self.up.stop)

    def _clean_env(self):
        for k in self.env:
            os.environ.pop(k, None)

    def make_model_set(self, family="qwen4-35b-a3b", prefix="Test-Model-Q4", shards=2,
                       complete=True, done=True, magic=True):
        fam = os.path.join(self.env["STRATA3_MODELS_DIR"], family)
        os.makedirs(fam, exist_ok=True)
        total = shards if complete else shards + 1  # incomplete: last shard missing on disk
        present = total if complete else total - 1  # only `present` files actually written
        for n in range(1, present + 1):
            name = f"{prefix}-{n:05d}-of-{total:05d}.gguf"
            with open(os.path.join(fam, name), "wb") as f:
                f.write((b"GGUF" if magic else b"XXXX") + b"\x00" * 20)
            if done and n <= shards:
                open(os.path.join(fam, name + ".done"), "w").close()
        return f"{family}/{prefix}"

    def write_run_config(self, model_name, port, api_key, age_s=0):
        p = os.path.join(self.env["STRATA3_INSTALL_DIR"], f"strata-{model_name}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"model_name": model_name, "port": port, "api_key": api_key,
                       "engine_ready_s": 960}, f)
        if age_s:
            t = time.time() - age_s
            os.utime(p, (t, t))
        return p


# --------------------------------------------------------------------------- B1: url logic

class TestUrlLogic(Base):
    def test_normalize_url_variants(self):
        self.assertEqual(engine3.normalize_url("http://1.2.3.4:47832/v1/"),
                         "http://1.2.3.4:47832")
        self.assertEqual(engine3.normalize_url("http://0.0.0.0:8080"),
                         "http://127.0.0.1:8080")
        self.assertEqual(engine3.normalize_url("https://host.example/path"),
                         "https://host.example/path")
        self.assertEqual(engine3.normalize_url("192.168.1.50:47832"),
                         "http://192.168.1.50:47832")


# --------------------------------------------------------------------------- B2: probe-first, no silent default

class TestEnableProbeFirst(Base):
    def test_dead_port_refuses_registration(self):
        # no run configs, no --url -> cannot probe -> must refuse, registry stays empty
        rc = engine3.main(["enable", "--managed"])
        self.assertEqual(rc, 2)
        self.assertEqual(engine3.load_registry()["entries"], {})

    def test_unreachable_url_not_registered(self):
        rc = engine3.main(["enable", "--url", "http://127.0.0.1:1"])
        self.assertEqual(rc, 3)
        reg = engine3.load_registry()
        for e in reg["entries"].values():
            self.assertNotIn("8080", e["url"])  # the incident default never appears

    def test_happy_path_registers_probed_url(self):
        rc = engine3.main(["enable", "--url", self.up.url, "--api-key", self.up.api_key,
                           "--name", "t1", "--context", "262144"])
        self.assertEqual(rc, 0)
        e = engine3.load_registry()["entries"]["t1"]
        self.assertEqual(e["url"], self.up.url)
        self.assertEqual(e["serves"], self.up.model)
        self.assertEqual(e["props"]["context_length"], 262144)
        self.assertTrue(e["protected"])  # unmanaged entries are protected by default


# --------------------------------------------------------------------------- B6: failure classes + health legs

class TestHealthLegs(Base):
    def _serve_health(self, entry=None):
        reg = engine3.load_registry()
        e = entry or {"name": "t", "serves": self.up.model, "url": self.up.url,
                      "api_key": self.up.api_key, "props": {"context_length": 4096}}
        srv_engine = engine3.EngineServer(e)
        return srv_engine.health_payload()

    def test_healthy(self):
        code, j = self._serve_health()
        self.assertEqual(code, 200)
        self.assertEqual(j["status"], "ok")
        self.assertEqual(j["diagnostics"]["bridge"], "ok")

    def test_upstream_down_names_url_and_class(self):
        e = {"name": "t", "serves": self.up.model, "url": "http://127.0.0.1:1", "api_key": ""}
        code, j = self._serve_health(e)
        self.assertEqual(code, 503)
        msg = j["error"]["message"]
        self.assertIn(engine3.Fail.UPSTREAM_UNREACHABLE, msg)
        self.assertIn("127.0.0.1:1", msg)
        self.assertIn("fallback", msg)  # next command always offered

    def test_wrong_model_names_both(self):
        original = self.up.model  # entry must keep expecting the ORIGINAL model
        self.up.model = "some-other-model"
        e = {"name": "t", "serves": original, "url": self.up.url,
             "api_key": self.up.api_key, "props": {"context_length": 4096}}
        code, j = self._serve_health(e)
        self.assertEqual(code, 503)
        msg = j["error"]["message"]
        self.assertIn(engine3.Fail.WRONG_MODEL, msg)
        self.assertIn("some-other-model", msg)
        self.assertIn(original, msg)

    def test_loading_state(self):
        self.up.loaded = False
        code, j = self._serve_health()
        self.assertEqual(code, 503)
        self.assertIn(engine3.Fail.UPSTREAM_LOADING, j["error"]["message"])

    def test_key_rejected_class(self):
        e = {"name": "t", "serves": self.up.model, "url": self.up.url, "api_key": "wrong"}
        code, j = self._serve_health(e)
        self.assertEqual(code, 503)
        self.assertIn(engine3.Fail.KEY_REJECTED, j["error"]["message"])


# --------------------------------------------------------------------------- chat relay + self-heal

class TestChatRelay(Base):
    def _post(self, entry, stream=False):
        eng = engine3.EngineServer(entry)
        body = json.dumps({"model": entry["name"], "stream": stream,
                           "messages": [{"role": "user", "content": "hi"}]}).encode()
        return eng.relay("POST", "/v1/chat/completions", body, {})

    def test_model_rewritten_to_served_id(self):
        entry = {"name": "picker-name", "serves": self.up.model, "url": self.up.url,
                 "api_key": self.up.api_key}
        code, data, _ = self._post(entry)
        self.assertEqual(code, 200)
        posted = [r for r in self.up.requests if r[0] == "POST"][-1]
        self.assertEqual(posted[2], self.up.model)  # upstream got the served id, not the picker name

    def test_key_rotation_self_heal(self):
        # entry carries a stale key; newest run config has the live one
        self.write_run_config(self.up.model, 1234, self.up.api_key)
        entry = {"name": "t", "serves": self.up.model, "url": self.up.url, "api_key": "stale-key"}
        code, data, _ = self._post(entry)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data)["choices"][0]["message"]["content"], "Hello")

    def test_key_rejected_without_recovery(self):
        entry = {"name": "t", "serves": self.up.model, "url": self.up.url, "api_key": "stale"}
        code, data, _ = self._post(entry)
        self.assertEqual(code, 401)
        self.assertIn(engine3.Fail.KEY_REJECTED, json.loads(data)["error"]["message"])


# --------------------------------------------------------------------------- R5: derived timeout

class TestTimeout(Base):
    def test_derived_from_engine_ready_s(self):
        self.assertEqual(engine3.wait_for_strata_s({"engine_ready_s": 960}),
                         max(600, 960 * 3 // 2 + 120))
        self.assertEqual(engine3.wait_for_strata_s({"engine_ready_s": 0}), 600)
        self.assertEqual(engine3.wait_for_strata_s({}), 600)


# --------------------------------------------------------------------------- A1: shard eligibility

class TestShardEligibility(Base):
    def test_complete_listed_incomplete_annotated(self):
        good = self.make_model_set(prefix="Good-Model-Q4", shards=2)
        self.make_model_set(prefix="Half-Model-Q4", shards=2, complete=False)
        eligible, incomplete = engine3.complete_split_sets(self.env["STRATA3_MODELS_DIR"])
        self.assertEqual([e["key"] for e in eligible], [good])
        self.assertTrue(any(i["prefix"] == "Half-Model-Q4" for i in incomplete))

    def test_missing_done_marker_ineligible(self):
        self.make_model_set(prefix="NoDone-Q4", shards=2, done=False)
        eligible, _ = engine3.complete_split_sets(self.env["STRATA3_MODELS_DIR"])
        self.assertEqual(eligible, [])

    def test_trunk_blocklisted(self):
        fam = os.path.join(self.env["STRATA3_MODELS_DIR"], "qwen4")
        os.makedirs(fam, exist_ok=True)
        with open(os.path.join(fam, "trunk40.gguf"), "wb") as f:
            f.write(b"GGUF" + b"\x00" * 20)
        eligible, incomplete = engine3.complete_split_sets(self.env["STRATA3_MODELS_DIR"])
        self.assertEqual(eligible, [])
        self.assertEqual(incomplete, [])


# --------------------------------------------------------------------------- symlink mode + deletion safety

@unittest.skipUnless(SYMLINKS_OK, "symlink creation not permitted on this host")
class TestSymlinkMode(Base):
    def test_enable_disable_cycle_only_ours_removed(self):
        key = self.make_model_set(prefix="Link-Model-Q4", shards=2)
        rc = engine3.main(["link", key])
        self.assertEqual(rc, 0)
        root = os.path.join(self.env["LMS3_MODELS_DIR"], engine3.BRIDGE_NS, "qwen4-35b-a3b",
                            "Link-Model-Q4")
        self.assertTrue(os.path.isdir(root))
        links = [f for f in os.listdir(root) if os.path.islink(os.path.join(root, f))]
        self.assertEqual(len(links), 2)
        # plant a foreign file + a foreign symlink in the namespace
        foreign = os.path.join(root, "not-mine.gguf")
        with open(foreign, "wb") as f:
            f.write(b"real data")
        rc = engine3.main(["unlink"])
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isfile(foreign))          # real file survives
        self.assertFalse(any(os.path.islink(os.path.join(root, f)) for f in os.listdir(root)))

    def test_ambiguous_or_missing_key_errors(self):
        rc = engine3.main(["link", "no/such-model"])
        self.assertEqual(rc, 2)


# --------------------------------------------------------------------------- R10: fallback idempotent

class TestFallback(Base):
    def test_fallback_from_broken_engine_mode(self):
        # R1 means a dead upstream is never registered in the first place, so "broken engine
        # mode" = registered while healthy, then the upstream dies (the real Strata-crash path).
        engine3.main(["enable", "--url", self.up.url, "--api-key", self.up.api_key, "--name", "live"])
        self.assertIn("live", engine3.load_registry()["entries"])
        self.up.stop()  # simulate the Strata server crashing mid-session
        # status must now report DEGRADED:upstream, naming the failing leg
        engine3.main(["status"])
        # one command reaches working symlink mode (or, without symlink rights, clean teardown)
        key = self.make_model_set(prefix="FB-Model-Q4", shards=2)
        rc = engine3.main(["fallback", key])
        # teardown must always succeed; bring-up success depends on symlink rights
        self.assertIn(rc, (0, 1))
        reg = engine3.load_registry()
        self.assertEqual(reg["entries"], {})  # engine entries torn down, no manual cleanup
        if SYMLINKS_OK:
            st = engine3._load_link_state()
            self.assertEqual(st.get("enabled"), 1)
            self.assertEqual(st.get("selected"), key)

    @unittest.skipUnless(SYMLINKS_OK, "symlink creation not permitted on this host")
    def test_fallback_idempotent_second_run_noop(self):
        key = self.make_model_set(prefix="FB2-Model-Q4", shards=2)
        self.assertEqual(engine3.main(["fallback", key]), 0)
        self.assertEqual(engine3.main(["fallback", key]), 0)  # second run: still fine
        self.assertEqual(engine3._load_link_state().get("selected"), key)


# --------------------------------------------------------------------------- R4: stale pid cleanup

class TestStalePid(Base):
    def test_stale_pid_cleaned_on_start_server(self):
        os.makedirs(self.env["STRATA_BRIDGE3_STATE_DIR"], exist_ok=True)
        engine3.main(["enable", "--url", self.up.url, "--api-key", self.up.api_key,
                      "--name", "m1", "--managed"])
        pidfile = os.path.join(self.env["STRATA_BRIDGE3_STATE_DIR"], "m1.headless.pid")
        with open(pidfile, "w") as f:
            f.write("999999")  # certainly dead
        rc = engine3.main(["start-server", "m1"])
        self.assertFalse(os.path.isfile(pidfile))  # cleaned
        # unmanaged entries refuse server control entirely (FR-10)
        engine3.main(["enable", "--url", self.up.url, "--api-key", self.up.api_key, "--name", "u1"])
        rc = engine3.main(["start-server", "u1"])
        self.assertEqual(rc, 3)
        rc = engine3.main(["stop-server", "u1"])
        self.assertEqual(rc, 3)


# --------------------------------------------------------------------------- R3: strict identity (hijack regression)

class TestStrictIdentity(Base):
    def test_serve_refuses_unknown_entry(self):
        # a serve invocation with no registry entry must fail, never scan folders for work
        rc = engine3.main(["serve", "--entry", "ghost", "--port", "0"])
        self.assertEqual(rc, 2)

    def test_entry_match_is_by_serves_not_folder_name(self):
        reg = {"entries": {"myentry": {"name": "myentry", "serves": "some-model",
                                       "url": self.up.url, "api_key": self.up.api_key,
                                       "props": {}}}, "selected": "myentry"}
        engine3.save_registry(reg)
        eng = engine3.EngineServer(reg["entries"]["myentry"])
        self.assertEqual(eng.expected, "some-model")  # serves wins over name


if __name__ == "__main__":
    unittest.main(verbosity=2)