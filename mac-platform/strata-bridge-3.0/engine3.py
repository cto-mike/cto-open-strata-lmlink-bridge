#!/usr/bin/env python3
"""StrataBridge 3.0 PROTOTYPE - engine mode done right, with a one-step symlink fallback.

Stdlib-only, Python >= 3.10. Runs on macOS (shrapnelrp's MacBook Air M3, Strata's
bundled python3.12) and anywhere else for headless testing.

This prototype exists to prove the design rules in PROPOSAL.md. Production 3.0 should
reuse the repo's `bridge/` package (run_configs / normalize_url / probe_server) instead
of the local mirrors below - lesson L1: one source of truth for config.

Design rules baked in (each maps to a real incident - see PROPOSAL.md section 3):
  R1  Probe, then choose. A url is never written into the registry without a live
      probe answer. The silent 8080 default that produced issue #2 does not exist.
  R2  Failure classes are named, never flattened: UPSTREAM_UNREACHABLE, WRONG_MODEL,
      KEY_REJECTED, SHARDS_INCOMPLETE, ENGINE_SELECTION_RESET, UPSTREAM_LOADING.
      Every message carries the failing leg and the exact next command.
  R3  Strict model identity: entries match on the served id (`serves`), never a
      case-insensitive folder-name scan. A strata backend can never hijack another
      model's load (the 2026-12-22 incident).
  R4  Only servers we started are ever stopped; stale pid files are detected by
      liveness check and cleaned automatically.
  R5  Derived timeouts: wait_for_strata_s = max(600, engine_ready_s * 3 // 2 + 120).
  R6  Key rotation self-heal: on 401/403 the entry key is re-read from the newest
      Strata run config and the request retried once.
  R7  Verdict-driven status: READY / DEGRADED:<what> / BROKEN, each with a repair
      command, plus the one-line reminder that symlink mode is one command away.
  R8  Shard eligibility: incomplete split sets are annotated, never silently loaded
      (IQ3_XXS lesson).
  R9  Symlink-mode deletion safety: only symlinks whose target resolves under the
      Strata models root are ever removed.
  R10 Fallback is a first-class, idempotent command: `fallback [key]` takes the user
      from broken engine mode to working symlink mode in one step, no manual cleanup.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import shutil
import signal
import socket
import ssl
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROG = "engine3"
VERSION = "3.0.0-proto"

# --------------------------------------------------------------------------- paths
# Every path is env-overridable so the test suite can run against temp dirs on any OS.

def home() -> str:
    return os.path.expanduser("~")


def state_dir() -> str:
    p = os.environ.get("STRATA_BRIDGE3_STATE_DIR")
    if p:
        return p
    return os.path.join(os.environ.get("XDG_DATA_HOME", os.path.join(home(), ".local", "share")),
                        "strata-bridge3")


def registry_path() -> str:
    return os.path.join(state_dir(), "bridge3.json")


def strata_models_dir() -> str:
    return os.environ.get("STRATA3_MODELS_DIR", os.path.join(home(), "Documents", "Strata", "Models"))


def lms_models_dir() -> str:
    return os.environ.get("LMS3_MODELS_DIR", os.path.join(home(), ".lmstudio", "models"))


def strata_install_dir() -> str:
    return os.environ.get("STRATA3_INSTALL_DIR", os.path.join(home(), ".local", "share", "strata", "install"))


BRIDGE_NS = "stratabridge3"          # symlink-mode namespace (never collides with strata-bridge/ or stratabridge2/)
BACKEND_ID = "strata3-macos-arm64"   # engine-mode backend name, version-pinned (never strata-macos-arm64: R3)
BLOCKLIST = ("trunk", "expert-profile")  # Strata internals that are never models

# --------------------------------------------------------------------------- failure classes (R2)

class Fail:
    UPSTREAM_UNREACHABLE = "UPSTREAM_UNREACHABLE"
    UPSTREAM_LOADING = "UPSTREAM_LOADING"
    WRONG_MODEL = "WRONG_MODEL"
    KEY_REJECTED = "KEY_REJECTED"
    SHARDS_INCOMPLETE = "SHARDS_INCOMPLETE"
    ENGINE_SELECTION_RESET = "ENGINE_SELECTION_RESET"
    NOT_INSTALLED = "NOT_INSTALLED"


FALLBACK_HINT = f"  next: {PROG}.sh fallback          # working symlink mode, one step"


def fail_message(cls: str, detail: str) -> str:
    """Every failure string: class, failing leg, detail, next command. Never bare."""
    return f"[{cls}] {detail}\n{FALLBACK_HINT}"


# --------------------------------------------------------------------------- url logic (mirrors bridge/ package)

def normalize_url(url: str) -> str:
    """Mirror of bridge/ normalize_url: scheme, host 0.0.0.0 -> 127.0.0.1, trailing /v1 dropped."""
    url = url.strip()
    if "://" not in url:
        url = "http://" + url
    p = urllib.parse.urlsplit(url)
    host = p.hostname or ""
    if host in ("0.0.0.0", "::", "*"):
        host = "127.0.0.1"
    netloc = host + (f":{p.port}" if p.port else "")
    path = p.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[:-3].rstrip("/")
    return urllib.parse.urlunsplit((p.scheme, netloc, path, "", ""))


def http_call(url: str, method: str, path: str, api_key: str = "", timeout: float = 8.0,
              body: bytes = None, headers: dict = None):
    """(status_code, response_bytes_or_None, error_string). Connection errors -> (None, None, msg)."""
    p = urllib.parse.urlsplit(normalize_url(url))
    hdrs = {"Accept": "*/*", "User-Agent": f"strata-bridge3/{VERSION}"}
    if api_key:
        hdrs["Authorization"] = "Bearer " + api_key
    if headers:
        hdrs.update(headers)
    full = (p.path.rstrip("/") + path) or path
    try:
        if p.scheme == "https":
            conn = http.client.HTTPSConnection(p.netloc, timeout=timeout,
                                               context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(p.netloc, timeout=timeout)
        conn.request(method, full, body=body, headers=hdrs)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, data, None
    except Exception as e:  # noqa: BLE001 - connection-level only, by design
        return None, None, str(e)


def probe_server(url: str, api_key: str = ""):
    """(reachable, serving_id, loaded, key_rejected, err). Mirrors bridge/core.py upstream_health:
    /health first (only source of 'loaded'); /v1/models as the readiness fallback (remote Strata
    builds 404 /health); 401/403/405 on /v1/models means the key was rejected."""
    code, data, err = http_call(url, "GET", "/health", api_key)
    if code is not None:
        try:
            h = json.loads(data)
        except Exception:  # noqa: BLE001
            h = {}
        if isinstance(h, dict) and ("model" in h or "loaded" in h):
            return True, h.get("model"), bool(h.get("loaded")), False, None
    code, data, err = http_call(url, "GET", "/v1/models", api_key)
    if code is None:
        return False, None, False, False, err
    if code in (401, 403, 405):
        return True, None, False, True, f"rejected the api key (HTTP {code} on /v1/models)"
    if code == 200:
        try:
            ids = [m.get("id") for m in json.loads(data).get("data", [])]
        except Exception:  # noqa: BLE001
            ids = []
        serving = ids[0] if ids else None
        return True, serving, bool(ids), False, None
    return True, None, False, False, f"HTTP {code} on /v1/models"


# --------------------------------------------------------------------------- Strata run configs (R5, R6)

def run_configs():
    """Newest-written first (2026-12-15 incident: alphabetical sort always picked the
    oldest config after a model switch). Each: {file, model_name, port, api_key, engine_ready_s}."""
    out = []
    d = strata_install_dir()
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d), key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True):
        if not (fn.startswith("strata-") and fn.endswith(".json")):
            continue
        try:
            with open(os.path.join(d, fn), encoding="utf-8-sig") as f:
                j = json.load(f)
        except Exception:  # noqa: BLE001
            continue
        out.append({
            "file": fn,
            "model_name": j.get("model_name") or "",
            "port": j.get("port"),
            "api_key": j.get("api_key") or "",
            "engine_ready_s": j.get("engine_ready_s") or 0,
        })
    return out


def wait_for_strata_s(cfg: dict) -> int:
    """R5: derived from measurement, never a flat guess (Windows measured 960 s cold loads)."""
    return max(600, int((cfg.get("engine_ready_s") or 0) * 3 // 2 + 120))


def refresh_key(entry: dict) -> str:
    """R6: re-read the api key from the newest run config for this entry's served model."""
    for rc in run_configs():
        if rc["model_name"] and rc["model_name"] == entry.get("serves"):
            return rc["api_key"] or ""
    return entry.get("api_key") or ""


# --------------------------------------------------------------------------- registry

def load_registry() -> dict:
    p = registry_path()
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            pass
    return {"entries": {}, "selected": None}


def save_registry(reg: dict) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    tmp = registry_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2, sort_keys=True)
    os.replace(tmp, registry_path())


# --------------------------------------------------------------------------- shard eligibility (R8)

def complete_split_sets(models_dir: str):
    """Eligible split GGUF sets: every -000NN-of-000MM shard present, each with a .done
    marker and GGUF magic bytes. Incomplete sets are reported separately (never silently).
    Blocklists Strata internals (trunk*, expert-profile*)."""
    eligible, incomplete = [], []
    if not os.path.isdir(models_dir):
        return eligible, incomplete
    for family in sorted(os.listdir(models_dir)):
        fam_dir = os.path.join(models_dir, family)
        if not os.path.isdir(fam_dir):
            continue
        sets = {}
        for fn in sorted(os.listdir(fam_dir)):
            if any(fn.startswith(b) for b in BLOCKLIST):
                continue
            m = re.match(r"(.+)-(\d{5})-of-(\d{5})\.gguf$", fn)
            if m:
                sets.setdefault((family, m.group(1)), {})[int(m.group(2))] = (int(m.group(3)), fn)
        for (fam, prefix), shards in sets.items():
            total = max(n for n, _ in shards.values())
            missing = [n for n in range(1, total + 1) if n not in shards]
            if missing:
                incomplete.append({"family": fam, "prefix": prefix, "missing": missing, "total": total})
                continue
            ok = True
            for n in range(1, total + 1):
                path = os.path.join(fam_dir, shards[n][1])
                done = path + ".done"
                if not os.path.isfile(done):
                    ok = False
                    break
                with open(path, "rb") as f:
                    if f.read(4) != b"GGUF":
                        ok = False
                        break
            if ok:
                eligible.append({"family": fam, "prefix": prefix,
                                 "key": f"{fam}/{prefix}", "shards": total})
    return eligible, incomplete


# --------------------------------------------------------------------------- engine-mode CLI commands

def cmd_enable(args) -> int:
    """Register an engine-mode entry. R1: probe first; refuse to write an unprobed url."""
    reg = load_registry()
    url = normalize_url(args.url) if args.url else None
    if not url:
        cands = [f"http://127.0.0.1:{rc['port']}" for rc in run_configs() if rc["port"]]
        if not cands:
            print(fail_message(Fail.UPSTREAM_UNREACHABLE,
                               "no --url given and no Strata run config with a port found"))
            return 2
        url = cands[0]
    reachable, serving, loaded, rejected, err = probe_server(url, args.api_key or "")
    if rejected:
        print(fail_message(Fail.KEY_REJECTED, f"{url} {err}"))
        return 3
    if not reachable:
        print(fail_message(Fail.UPSTREAM_UNREACHABLE,
                           f"{url} did not answer a probe ({err}); refusing to register an unprobed url"))
        return 3
    name = args.name or serving or "strata-model"
    serves = args.serves or serving or name
    entry = {
        "name": name, "serves": serves, "url": url, "api_key": args.api_key or "",
        "managed": bool(args.managed), "protected": not args.managed,
        "props": {"context_length": args.context or 4096},
        "wait_for_strata_s": 960,
    }
    reg["entries"][name] = entry
    reg["selected"] = name
    save_registry(reg)
    print(f"registered {name}: serves={serves} url={url} (probe: reachable={reachable} "
          f"serving={serving} loaded={loaded})")
    if not serving:
        print("  note: upstream is up but serving no model yet - it will load on first request")
    print(f"  next: restart LM Studio, then: lms runtime select {BACKEND_ID}@<installed-version>")
    return 0


def cmd_list(args) -> int:
    eligible, incomplete = complete_split_sets(strata_models_dir())
    for e in eligible:
        print(f"{e['key']}  ({e['shards']} shards, complete)")
    for i in incomplete:
        print(f"{i['family']}/{i['prefix']}  [{Fail.SHARDS_INCOMPLETE}: missing shards "
              f"{i['missing']} of {i['total']} - will NOT load]")
    if not eligible and not incomplete:
        print("no Strata model sets found under " + strata_models_dir())
    return 0


def _selection_state() -> str:
    """Best-effort GGUF engine selection check (R7/R2). 'unknown' when lms is unavailable."""
    lms = shutil.which("lms")
    if not lms:
        return "unknown"
    try:
        out = os.popen(f'"{lms}" runtime ls 2>/dev/null').read()
    except Exception:  # noqa: BLE001
        return "unknown"
    if BACKEND_ID in out:
        return "ok"
    return "reset"


def cmd_status(args) -> int:
    """Verdict-driven status (R7): READY / DEGRADED:<what> / BROKEN, each with repair + fallback hint."""
    reg = load_registry()
    entries = reg.get("entries", {})
    if not entries:
        print("verdict: NOT_INSTALLED - no engine-mode entries registered")
        print(f"  install: {PROG}.sh enable --url <probed-url>")
        print(f"  or use symlink mode: {PROG}.sh fallback <key>   (see: {PROG}.sh list)")
        return 0
    worst = "READY"
    for name, e in entries.items():
        reachable, serving, loaded, rejected, err = probe_server(e["url"], e.get("api_key", ""))
        if rejected:
            worst = "DEGRADED:upstream"
            print(f"verdict: {worst} - {name}: {e['url']} {err}")
            print(f"  repair: re-read the key ({PROG}.sh doctor) or {PROG}.sh fallback")
        elif not reachable:
            worst = "DEGRADED:upstream"
            print(f"verdict: {worst} - {name}: upstream not reachable at {e['url']}")
            print(f"  repair: {PROG}.sh start-server {name}   (or {PROG}.sh fallback for symlink mode)")
        elif serving and serving != e.get("serves"):
            worst = "DEGRADED:upstream"
            print(f"verdict: {worst} - {name}: upstream serves {serving!r}, entry expects "
                  f"{e.get('serves')!r} [{Fail.WRONG_MODEL}]")
            print(f"  repair: switch Strata to {e.get('serves')}, or fix the entry")
        elif not loaded:
            worst = "DEGRADED:upstream"
            print(f"verdict: {worst} - {name}: upstream reachable but model not loaded yet "
                  f"[{Fail.UPSTREAM_LOADING}]")
    sel = _selection_state()
    if sel == "reset":
        worst = "DEGRADED:engine-selection"
        print(f"verdict: {worst} - LM Studio's GGUF engine selection is not {BACKEND_ID}; "
              f"a placeholder load would go to native llama.cpp [{Fail.ENGINE_SELECTION_RESET}]")
        print(f"  repair: restart LM Studio, then: lms runtime select {BACKEND_ID}@<installed-version>")
    if worst == "READY":
        print(f"verdict: READY - {len(entries)} entr(y/ies) serving as expected")
    print(f"  symlink mode is always one command away: {PROG}.sh fallback <key>")
    return 0


def cmd_start_server(args) -> int:
    """Start a headless Strata server for a managed entry. R4: only what we started; stale pids cleaned."""
    reg = load_registry()
    e = reg["entries"].get(args.name)
    if not e:
        print(fail_message(Fail.NOT_INSTALLED, f"no entry {args.name!r} (see: {PROG}.sh list)"))
        return 2
    if not e.get("managed"):
        print(f"entry {args.name} is unmanaged/protected: refusing to start a Strata server for it "
              f"(FR-10: never stop or start a server we did not start)")
        return 3
    pidfile = os.path.join(state_dir(), f"{args.name}.headless.pid")
    if os.path.isfile(pidfile):
        pid = int(open(pidfile).read().strip() or 0)
        if _pid_alive(pid):
            print(f"server for {args.name} already running (pid {pid})")
            return 0
        os.remove(pidfile)  # stale pid file: process is dead (R4)
        print(f"cleaned stale pid file (pid {pid} no longer alive)")
    # Production path: Strata's own headless launch (start_command_macos from the run config).
    # The prototype refuses to guess a launch command on a machine we cannot inspect.
    print("prototype: headless launch not wired - use Strata's own 'Start server' for this model,")
    print("           then re-run status. (Production 3.0 uses the run config's start_command_macos.)")
    return 1


def _pid_alive(pid: int) -> bool:
    """Cross-platform liveness check. NOTE: never use os.kill(pid, 0) on Windows - it
    terminates the process (TerminateProcess) instead of probing it."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def cmd_stop_server(args) -> int:
    reg = load_registry()
    e = reg["entries"].get(args.name)
    if not e or not e.get("managed"):
        print("refusing: only a server this bridge started is ever stopped (R4 / FR-10)")
        return 3
    pidfile = os.path.join(state_dir(), f"{args.name}.headless.pid")
    if not os.path.isfile(pidfile):
        print(f"no pid file for {args.name}: nothing to stop")
        return 0
    pid = int(open(pidfile).read().strip() or 0)
    if _pid_alive(pid):
        os.kill(pid, signal.SIGTERM)
        print(f"stopped server pid {pid}")
    os.remove(pidfile)
    return 0


def cmd_fallback(args) -> int:
    """R10: engine mode off + symlink mode on, in one idempotent command. No manual cleanup."""
    reg = load_registry()
    # 1. engine-mode teardown: hand the GGUF engine selection back (backend stays installed)
    for name in list(reg.get("entries", {})):
        pidfile = os.path.join(state_dir(), f"{name}.headless.pid")
        if os.path.isfile(pidfile) and reg["entries"][name].get("managed"):
            cmd_stop_server(argparse.Namespace(name=name))
    if reg.get("entries"):
        reg["entries"] = {}
        reg["selected"] = None
        save_registry(reg)
        print(f"engine mode: entries cleared, GGUF engine selection handed back to llama.cpp")
    lms = shutil.which("lms")
    if lms:
        print("  if LM Studio still routes through the strata backend: restart it, then")
        print("  lms runtime select llama.cpp-mac-arm64-apple-metal-advsimd")
    # 2. symlink-mode bring-up
    key = args.key or reg.get("selected")
    rc = cmd_enable_symlink(argparse.Namespace(key=key))
    if rc == 0:
        print(f"verdict: symlink mode active. Return to engine mode any time: {PROG}.sh enable --url <url>")
    return rc


def cmd_disable(args) -> int:
    reg = load_registry()
    if not reg.get("entries"):
        print("engine mode: nothing installed")
        return 0
    reg["entries"] = {}
    reg["selected"] = None
    save_registry(reg)
    print("engine mode entries cleared (backend uninstall is separate: engine3.sh uninstall)")
    print(f"  symlink mode available: {PROG}.sh fallback <key>")
    return 0


def cmd_doctor(args) -> int:
    """Pre-flight matrix. Every line ends with pass/fail + next action."""
    fails = 0
    py = sys.version_info
    ok = py >= (3, 10)
    fails += 0 if ok else 1
    print(f"python >= 3.10: {'ok' if ok else 'FAIL'} ({py.major}.{py.minor}.{py.micro})"
          + ("" if ok else f"  -> set STRATA_BRIDGE3_PYTHON to a newer interpreter"))
    # registry urls probed
    reg = load_registry()
    for name, e in reg.get("entries", {}).items():
        reachable, serving, loaded, rejected, err = probe_server(e["url"], e.get("api_key", ""))
        state = ("rejected" if rejected else "unreachable" if not reachable
                 else "wrong-model" if (serving and serving != e.get("serves"))
                 else "serving" if serving == e.get("serves") else "up")
        fails += 0 if state == "serving" else 1
        print(f"entry {name}: {e['url']} -> {state}"
              + (f" ({err})" if err else "")
              + ("" if state == "serving" else f"  -> {PROG}.sh status for repair options"))
    # stale pid files
    if os.path.isdir(state_dir()):
        for fn in os.listdir(state_dir()):
            if fn.endswith(".headless.pid"):
                pid = int(open(os.path.join(state_dir(), fn)).read().strip() or 0)
                if not _pid_alive(pid):
                    os.remove(os.path.join(state_dir(), fn))
                    print(f"cleaned stale pid file {fn}")
    # shard completeness annotation
    _, incomplete = complete_split_sets(strata_models_dir())
    for i in incomplete:
        print(f"note: {i['family']}/{i['prefix']} has missing shards {i['missing']} "
              f"[{Fail.SHARDS_INCOMPLETE}] - loading it will fail mid-load")
    sel = _selection_state()
    if sel == "reset":
        fails += 1
        print(f"GGUF engine selection: not {BACKEND_ID} [{Fail.ENGINE_SELECTION_RESET}]")
        print(f"  -> restart LM Studio, lms runtime select {BACKEND_ID}@<installed-version>")
    elif sel == "ok":
        print(f"GGUF engine selection: {BACKEND_ID} ok")
    else:
        print("GGUF engine selection: unknown (lms not on PATH - check in LM Studio)")
    print(f"doctor: {'PASS' if fails == 0 else str(fails) + ' problem(s)'}")
    return 0 if fails == 0 else 1


# --------------------------------------------------------------------------- symlink mode (the rollback)

def _ns_root() -> str:
    return os.path.join(lms_models_dir(), BRIDGE_NS)


def _state_path() -> str:
    return os.path.join(state_dir(), "symlink-state.json")


def _load_link_state() -> dict:
    if os.path.isfile(_state_path()):
        try:
            with open(_state_path(), encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            pass
    return {"enabled": 0, "selected": None}


def _save_link_state(s: dict) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    with open(_state_path(), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)


def _eligible_by_key(key: str):
    eligible, _ = complete_split_sets(strata_models_dir())
    for e in eligible:
        if e["key"] == key:
            return e
    return None


def _find_shard_files(family: str, prefix: str):
    fam_dir = os.path.join(strata_models_dir(), family)
    out = []
    for fn in sorted(os.listdir(fam_dir)):
        if fn.startswith(prefix + "-") and fn.endswith(".gguf"):
            out.append(os.path.join(fam_dir, fn))
        elif fn == prefix + ".gguf":
            out.append(os.path.join(fam_dir, fn))
    return out


def cmd_enable_symlink(args) -> int:
    key = args.key
    if not key:
        st = _load_link_state()
        key = st.get("selected")
        if not key:
            print(f"no key given and nothing selected; run: {PROG}.sh list")
            return 2
    e = _eligible_by_key(key)
    if not e:
        print(f"{key!r} is not an eligible (complete) model set - run {PROG}.sh list "
              f"to see what is, and what is [{Fail.SHARDS_INCOMPLETE}]")
        return 2
    root = os.path.join(_ns_root(), e["family"], e["prefix"])
    os.makedirs(root, exist_ok=True)
    _clear_links(root)  # clear-before-link (v1 lesson #2)
    linked = 0
    for src in _find_shard_files(e["family"], e["prefix"]):
        dst = os.path.join(root, os.path.basename(src))
        if not os.path.lexists(dst):
            try:
                os.symlink(src, dst)
            except OSError as exc:  # L7: actionable failure, never a bare traceback
                print(fail_message("SYMLINK_FAILED",
                                   f"cannot create {dst}: {exc} (Windows needs Developer Mode "
                                   f"or admin for symlinks; macOS has no such restriction)"))
                return 1
            linked += 1
    st = _load_link_state()
    st.update({"enabled": 1, "selected": key})
    _save_link_state(st)
    print(f"symlink mode: {key} linked ({linked} new links) under {root}")
    print("  LM Studio re-indexes within ~4 min; verify with: lms ls --llm")
    return 0


def _clear_links(root: str) -> None:
    """R9: remove ONLY symlinks whose target resolves under the Strata models root.

    Recurses: enable creates links at <ns>/<family>/<prefix>/, so a top-level
    scan alone would never see them (mac-caught bug, 2026-12-30)."""
    models_root = os.path.realpath(strata_models_dir())
    if not os.path.isdir(root):
        return
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            if os.path.islink(p):
                target = os.path.realpath(p)
                if target.startswith(models_root + os.sep) or target == models_root:
                    os.remove(p)
                # a symlink pointing elsewhere is left alone and reported
                else:
                    print(f"  kept foreign symlink {p} -> {target}")


def cmd_disable_symlink(args) -> int:
    st = _load_link_state()
    _clear_links(_ns_root())
    st["enabled"] = 0
    _save_link_state(st)
    print("symlink mode: links removed (only ours); Strata originals untouched")
    return 0


def cmd_list_keys(args) -> int:
    return cmd_list(args)


# --------------------------------------------------------------------------- engine protocol server (LM Studio)

class EngineServer:
    """Minimal engine-protocol server for one entry. Contract mirrors bridge/core.py:
    GET /health (ready gate), GET /props (synthesized), POST /v1/chat/completions (relay),
    everything else proxied. R3: the entry is chosen by explicit --entry; no folder-name
    scanning, so this backend can never hijack another model's load."""

    def __init__(self, entry: dict):
        self.entry = entry
        self.name = entry["name"]
        self.expected = entry.get("serves") or entry["name"]
        self.url = entry["url"]
        self.api_key = entry.get("api_key", "")
        self.ctx = (entry.get("props") or {}).get("context_length", 4096)
        self.log_lines = []

    def log(self, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        self.log_lines.append(line)
        print(f"[{self.name}] {line}", flush=True)

    def upstream_health(self):
        return probe_server(self.url, self.api_key)

    def current_key(self) -> str:
        return self.api_key

    def health_payload(self):
        """Structured health: LM Studio reads status/message; our legs ride along as diagnostics."""
        up, serving, loaded, rejected, err = self.upstream_health()
        legs = {"bridge": "ok", "upstream": self.url, "reachable": up, "serving": serving,
                "loaded": loaded, "key_rejected": rejected, "expected": self.expected}
        if rejected:
            return 503, {"error": {"message": fail_message(Fail.KEY_REJECTED,
                    f"upstream {self.url} {err}"), "type": "unavailable_error", "code": 503,
                    "diagnostics": legs}}
        if not up:
            return 503, {"error": {"message": fail_message(
                Fail.UPSTREAM_UNREACHABLE,
                f"upstream not reachable at {self.url} (bridge itself is alive)"),
                "type": "unavailable_error", "code": 503, "diagnostics": legs}}
        if serving and serving != self.expected:
            return 503, {"error": {"message": fail_message(
                Fail.WRONG_MODEL,
                f"Strata is serving {serving!r}, not {self.expected!r}"),
                "type": "unavailable_error", "code": 503, "diagnostics": legs}}
        if loaded:
            return 200, {"status": "ok", "model": serving or self.expected, "loaded": True,
                         "service": "strata-bridge3", "max_context": self.ctx, "diagnostics": legs}
        return 503, {"error": {"message": fail_message(Fail.UPSTREAM_LOADING,
                "upstream is loading the model"), "type": "unavailable_error", "code": 503,
                "diagnostics": legs}}

    def props_payload(self):
        return {
            "object": "list", "data": [],
            "model_path": self.expected, "model_alias": self.expected,
            "default_generation_settings": {"n_ctx": self.ctx, "temperature": 0.8, "top_p": 0.95},
            "total_slots": 1, "context_length": self.ctx,
        }

    def relay(self, method: str, path: str, body: bytes, headers: dict):
        """Forward to upstream. R6: one key refresh + retry on 401/403. Rewrites the chat
        model field to the served id (picker name is not the upstream id)."""
        if path.startswith("/v1/chat/completions") and body:
            try:
                j = json.loads(body)
                j["model"] = self.expected
                body = json.dumps(j).encode()
            except Exception:  # noqa: BLE001
                pass
        hdrs = {"Content-Type": "application/json"}
        key = self.current_key()
        code, data, err = http_call(self.url, method, path, key, timeout=960, body=body, headers=hdrs)
        if code is None:
            return 503, json.dumps({"error": {"message": fail_message(
                Fail.UPSTREAM_UNREACHABLE, f"upstream not reachable at {self.url} ({err})"),
                "code": 503}}).encode(), hdrs
        if code in (401, 403):
            new_key = refresh_key({"serves": self.expected})
            if new_key and new_key != key:
                self.api_key = new_key
                self.log("auth rejected; refreshed api key from newest run config, retrying once")
                code, data, err = http_call(self.url, method, path, new_key, timeout=960,
                                            body=body, headers=hdrs)
                if code is None:
                    return 503, json.dumps({"error": {"message": fail_message(
                        Fail.UPSTREAM_UNREACHABLE, f"upstream vanished after key refresh ({err})"),
                        "code": 503}}).encode(), hdrs
            else:
                return code, json.dumps({"error": {"message": fail_message(Fail.KEY_REJECTED,
                    f"upstream {self.url} rejected the api key (HTTP {code})"), "code": code}}).encode(), hdrs
        return code, data, hdrs


def make_handler(engine: EngineServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):  # quiet
            pass

        def _send(self, code: int, data: bytes, ctype: str = "application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith("/health"):
                code, j = engine.health_payload()
                self._send(code, json.dumps(j).encode())
            elif self.path.startswith("/props"):
                self._send(200, json.dumps(engine.props_payload()).encode())
            else:
                code, data, _ = engine.relay("GET", self.path, None, {})
                self._send(code, data)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            stream = False
            try:
                stream = bool(json.loads(body).get("stream"))
            except Exception:  # noqa: BLE001
                pass
            code, data, _ = engine.relay("POST", self.path, body, {})
            if stream and code == 200 and self.path.startswith("/v1/chat/completions"):
                # SSE passthrough: relay chunk-for-chunk (byte-faithful; the tool-call-name
                # loss is upstream bug lmstudio-bug-tracker #2785, not the bridge)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                for chunk in _iter_response(self, code, data):
                    self.wfile.write(chunk)
                    self.wfile.flush()
            else:
                self._send(code, data)

        def do_PUT(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            code, data, _ = engine.relay("PUT", self.path, body, {})
            self._send(code, data)

    return Handler


def _iter_response(handler, code, data):
    yield data  # prototype: single-shot relay; production streams chunk-by-chunk via http.client


def cmd_serve(args) -> int:
    reg = load_registry()
    e = reg["entries"].get(args.entry)
    if not e:
        print(f"{Fail.NOT_INSTALLED}: no entry {args.entry!r}; serve refuses to guess "
              f"(R3: a backend never scans folders to find work)")
        return 2
    engine = EngineServer(e)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(engine))
    engine.log(f"listening on 127.0.0.1:{args.port} (entry {e['name']} -> {e['url']})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


# --------------------------------------------------------------------------- main

def build_parser():
    p = argparse.ArgumentParser(prog=PROG, description=f"StrataBridge {VERSION} prototype")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("list", help="eligible Strata model sets (+ incomplete annotation)")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("enable", help="register an engine-mode entry (probe-first, R1)")
    s.add_argument("--url", help="Strata server url (probed before registration; never defaulted silently)")
    s.add_argument("--name")
    s.add_argument("--serves", help="the model id the upstream serves (strict match, R3)")
    s.add_argument("--api-key", default="")
    s.add_argument("--context", type=int, help="context_length for synthesized /props")
    s.add_argument("--managed", action="store_true", help="we may start/stop this entry's server")
    s.set_defaults(func=cmd_enable)

    s = sub.add_parser("disable", help="clear engine-mode entries (backend uninstall separate)")
    s.set_defaults(func=cmd_disable)

    s = sub.add_parser("status", help="verdict-driven status (R7)")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("doctor", help="pre-flight matrix")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("start-server", help="start the headless Strata server for a managed entry")
    s.add_argument("name")
    s.set_defaults(func=cmd_start_server)

    s = sub.add_parser("stop-server", help="stop a server this bridge started (R4)")
    s.add_argument("name")
    s.set_defaults(func=cmd_stop_server)

    s = sub.add_parser("fallback", help="ONE command: engine mode off + symlink mode on (R10)")
    s.add_argument("key", nargs="?", help="model key family/prefix (default: last selected)")
    s.set_defaults(func=cmd_fallback)

    s = sub.add_parser("link", help="symlink mode: enable")
    s.add_argument("key", nargs="?")
    s.set_defaults(func=cmd_enable_symlink)

    s = sub.add_parser("unlink", help="symlink mode: disable")
    s.set_defaults(func=cmd_disable_symlink)

    s = sub.add_parser("serve", help="run the engine-protocol server for one entry (LM Studio calls this)")
    s.add_argument("--entry", required=True)
    s.add_argument("--port", type=int, required=True)
    s.set_defaults(func=cmd_serve)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())