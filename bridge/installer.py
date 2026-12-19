"""bridge.installer: install, remove or check the "Strata" engine in LM Studio (cross-platform port).

Ported from upstream lmstudio_backend.py (StephenGenusa/strata-lmstudio-bridge, MIT), generalized for this
project's profile registry (bridge/config.py) and Windows (D7/D8/D9):

- the backend folder gets a real engine program: on Windows a .exe (a .cmd/.bat launcher fails LM Studio's
  spawn with EINVAL — proven in the Phase 0 spike), on Linux the shebang'd Python bridge script;
- Strata models come from the platform's run configs (Windows: ~/.strata/data/native-instances/*.json,
  Linux: strata-*.json in the Strata folder) and are linked (Windows: NTFS hard links, copy across volumes;
  Linux: symlinks) into <LM Studio home>/models/strata/<name>/;
- the registry the engine reads is bridge.json (see bridge/config.py); strata-launch.json records the
  per-platform start/stop commands but stays disabled ("managed": false) by default (FR-10); enabling is
  the deliberate --manage flag;
- ports whose upstream is already running (and answering /health with the expected model) are protected
  automatically (FR-10): the engine never stops or swaps them;
- the installer never changes the engine selection on its own (D9): it prints the exact `lms runtime
  select` command; --select remains an explicit opt-in.

Every command is idempotent: it changes only what differs, says what it did, and a second run reports
"Nothing to change". Nothing outside LM Studio's backend folder and models/strata/ is written, except the
engine selection (only with --select / on uninstall restore) and Strata's serve/server.py (the optional
/v1/models patch; --no-patch-strata skips it).
"""
from __future__ import annotations

import filecmp
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import config, shim, strata_server_patch
from .__init__ import __version__ as VERSION

HERE = Path(__file__).resolve().parent
IS_WINDOWS = shim.IS_WINDOWS
IS_MACOS = sys.platform == "darwin"
NAME = ("strata-windows-x86_64" if IS_WINDOWS else
        "strata-macos-arm64" if IS_MACOS else
        "strata-linux-x86_64-nvidia-cuda12")
NAME_PREFIX = "cslb-"                        # picker-name prefix for bridge-served models (bridge.json "name_prefix")
ENGINE = "strata-bridge.exe" if IS_WINDOWS else "strata-bridge"        # the program LM Studio starts
SERVER_EXE = "llama-server.exe" if IS_WINDOWS else "llama-server"      # the fallback's program
FALLBACK_EXE = "llama-server-fallback" + (".exe" if IS_WINDOWS else "")
OWN_FILES = ("backend-manifest.json", "display-data.json", "engine-protocol-server-artifacts.json", ENGINE,
             "bridge.json", "strata-launch.json", "strata-bridge.log", "run")
changes = 0


def say(what: str, path: Path | str, quiet: bool = False) -> None:
    global changes
    if what != "unchanged":
        changes += 1
    if what != "unchanged" or not quiet:
        print(f"  {what:9} {path}")


# --------------------------------------------------------------------------------------------- idempotent writes

def write(path: Path, data: bytes, mode: int = 0o644) -> None:
    old = path.read_bytes() if path.is_file() and not path.is_symlink() else None
    if old == data:
        return say("unchanged", path, True)
    if path.is_symlink():
        path.unlink()
    path.write_bytes(data)
    if not IS_WINDOWS:
        path.chmod(mode)
    say("written" if old is None else "updated", path)


def link(path: Path, target: Path) -> None:
    """Symlink (Linux model links)."""
    if path.is_symlink():
        if os.readlink(path) == str(target):
            return say("unchanged", path, True)
        path.unlink()
        path.symlink_to(target)
        return say("relinked", path)
    if path.exists():
        sys.exit(f"{path} exists and is not a link: not touching it")
    path.symlink_to(target)
    say("linked", path)


def share_lib(path: Path, src: Path) -> None:
    """Make path a copy of a fallback llama.cpp file that does not depend on that folder: a hard link (no extra
    space, survives LM Studio deleting that version after an update), a real copy across file systems, or for a
    symlink (libfoo.so -> libfoo.so.0.6.0) the same relative symlink."""
    there = path.exists() or path.is_symlink()
    if src.is_symlink():
        if path.is_symlink() and os.readlink(path) == os.readlink(src):
            return say("unchanged", path, True)
        if there:
            path.unlink()
        path.symlink_to(os.readlink(src))
        return say("updated" if there else "linked", path)
    if path.is_file() and not path.is_symlink() and (os.path.samefile(path, src) or filecmp.cmp(path, src, False)):
        return say("unchanged", path, True)
    if there:
        path.unlink()
    try:
        os.link(src, path)
    except OSError:                                         # another file system
        shutil.copy2(src, path)
    say("updated" if there else "linked", path)


def share_model(path: Path, src: Path) -> None:
    """Like share_lib, but for multi-GB model files: identity is decided by inode when both live on the same
    volume (a hard link stays valid forever), and by size + freshness when the copy sits on another volume
    (comparing contents would mean reading gigabytes on every run)."""
    if path.exists():
        try:
            if os.path.samefile(path, src):
                return say("unchanged", path, True)
        except OSError:
            pass
        if path.is_file() and not path.is_symlink():
            if path.stat().st_size == src.stat().st_size and path.stat().st_mtime >= src.stat().st_mtime:
                return say("unchanged", path, True)        # cross-volume copy of the current file
    if path.exists() or path.is_symlink():
        path.unlink()
    try:
        os.link(src, path)
    except OSError:
        shutil.copy2(src, path)
    say("linked" if not path.is_symlink() else "updated", path)


def remove_tree(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
        say("removed", path)


# --------------------------------------------------------------------------------------------- LM Studio

def lms_home(arg: str | None) -> Path:
    home = Path(arg or os.environ.get("LMS_LMSTUDIO_HOME") or Path.home() / ".lmstudio").expanduser()
    if not (home / "extensions" / "backends").is_dir():
        sys.exit(f"no LM Studio backends folder under {home}: is LM Studio installed? (--lmstudio-home)")
    return home


def backends(home: Path) -> Path:
    return home / "extensions" / "backends"


def dest_dir(home: Path) -> Path:
    return backends(home) / f"{NAME}-{VERSION}"


def our_backends(home: Path) -> list[Path]:
    """Every Strata backend folder (this version and older ones), recognised by the manifest's name."""
    found = []
    for d in backends(home).glob(f"{NAME}-*"):
        try:
            if json.loads((d / "backend-manifest.json").read_text()).get("name") == NAME:
                found.append(d)
        except (OSError, ValueError):
            pass
    return sorted(found)


def selected_gguf(home: Path) -> str | None:
    """The GGUF engine LM Studio has selected, as a backend folder name (name-version).

    LM Studio 0.4.x writes ``.internal/backend-preferences-v2.json`` (a ``formatDefaults`` +
    ``versions`` map); older builds wrote the v1 list. Read v2 first and fall back to v1, so the
    engine-selection guard stays honest on current LM Studio instead of reporting a stale choice."""
    try:
        v2 = json.loads((home / ".internal" / "backend-preferences-v2.json").read_text())
        name = (v2.get("formatDefaults") or {}).get("gguf")
        if name:
            version = (v2.get("versions") or {}).get(name)
            return f"{name}-{version}" if version else name
    except (OSError, ValueError):
        pass
    try:
        prefs = json.loads((home / ".internal" / "backend-preferences-v1.json").read_text())
    except (OSError, ValueError):
        return None
    for p in prefs:
        if p.get("model_format") == "gguf":
            return f"{p['name']}-{p['version']}"
    return None


def models_root(home: Path) -> Path:
    """Where LM Studio keeps its models: the configured downloadsFolder, else <home>/models.

    LM Studio writes the chosen store into settings.json ("downloadsFolder"); linking into the
    default folder instead would leave the model invisible to the app's scanner.
    """
    try:
        s = json.loads((home / "settings.json").read_text(encoding="utf-8-sig"))
        d = s.get("downloadsFolder")
        if d and Path(d).is_dir():
            return Path(d)
    except (OSError, ValueError):
        pass
    return home / "models"


def version_key(d: Path) -> list[int]:
    return [int(x) for x in d.name.rsplit("-", 1)[-1].split(".") if x.isdigit()]


def fallback_backend(home: Path, arg: str | None) -> Path:
    """The llama.cpp backend that runs every non-Strata model (and lends the Strata backend its libraries)."""
    if arg:
        cand = Path(arg) if os.sep in arg else backends(home) / arg
    else:
        sel = selected_gguf(home)
        cand = backends(home) / sel if sel and not sel.startswith(NAME) else None
        if cand is None:                           # Strata is selected (a re-run): keep the fallback it has
            try:
                cand = Path(json.loads((dest_dir(home) / "bridge.json").read_text())["fallback_backend"])
            except (OSError, ValueError, KeyError):
                cand = None
        if cand is None or not cand.is_dir():      # else the newest matching llama.cpp for this platform
            found = None
            if IS_WINDOWS:
                for family in ("llama.cpp-win-x86_64-nvidia-cuda13-avx2", "llama.cpp-win-x86_64-nvidia-cuda12-avx2",
                               "llama.cpp-win-x86_64-nvidia-cuda-avx2", "llama.cpp-win-x86_64-avx2",
                               "llama.cpp-win-x86_64-vulkan-avx2"):
                    found = sorted(backends(home).glob(family + "-*"), key=version_key)
                    if found:
                        break
            elif IS_MACOS:
                found = sorted(backends(home).glob("llama.cpp-mac-arm64-apple-metal-advsimd-*"), key=version_key)
            else:
                found = sorted(backends(home).glob("llama.cpp-linux-x86_64-nvidia-cuda12-avx2-*"), key=version_key)
            cand = found[-1] if found else None
    if cand is None or not (cand / "backend-manifest.json").is_file():
        sys.exit("no llama.cpp backend found to fall back to: install one in LM Studio, or pick one with --fallback")
    m = json.loads((cand / "backend-manifest.json").read_text())
    if m.get("engine") != "llama.cpp" or m.get("engine_protocol_server", {}).get("runtime_kind") != "llama-server":
        sys.exit(f"{cand.name} is not a llama.cpp engine-protocol backend")
    if not (cand / SERVER_EXE).is_file() or (cand / SERVER_EXE).stat().st_size < 4096:
        sys.exit(f"{cand / SERVER_EXE} is missing or is not LM Studio's program: reinstall that runtime "
                 f"(lms runtime remove / lms runtime get)")
    return cand


def newer_llama(home: Path, fb: Path) -> Path | None:
    """A newer version of the fallback's llama.cpp that LM Studio has installed (after one of its updates)."""
    family = fb.name.rsplit("-", 1)[0]
    found = [d for d in backends(home).glob(f"{family}-*") if d.name.rsplit("-", 1)[0] == family
             and (d / SERVER_EXE).is_file()]
    best = max(found, key=version_key, default=None)
    return best if best is not None and version_key(best) > version_key(fb) else None


def lms_exe(home: Path, arg: str | None) -> str:
    default = str(home / "bin" / ("lms.exe" if IS_WINDOWS else "lms"))
    return arg or shutil.which("lms" + (".exe" if IS_WINDOWS else "")) or default


def lms(exe: str, *a: str) -> None:
    print(f"  running   lms {' '.join(a)}")
    subprocess.run([exe, *a], check=True)


def as_alias(folder: str) -> str:
    name, version = folder.rsplit("-", 1)                  # backend folder name-version -> lms alias name@version
    return f"{name}@{version}"


# --------------------------------------------------------------------------------------------- Strata models

def strata_dir(arg: str | None) -> Path:
    if arg is None and not os.environ.get("STRATA_DIR") and IS_MACOS:
        control = Path("/Applications/Strata.app/Contents/Resources/control")   # the app's source lives there
        if (control / "serve" / "server.py").is_file():
            return control
    d = Path(arg or os.environ.get("STRATA_DIR") or Path.home() / "Strata").expanduser().resolve()
    if not d.is_dir():
        sys.exit(f"Strata folder {d} not found: pass --strata-dir or set STRATA_DIR")
    return d


def instances_dir(arg: str | None) -> Path:
    """Windows: where Strata's desktop app keeps its per-instance run configs."""
    d = Path(arg or os.environ.get("STRATA_INSTANCES_DIR")
             or Path.home() / ".strata" / "data" / "native-instances").expanduser()
    if not d.is_dir():
        sys.exit(f"Strata instances folder {d} not found: pass --instances-dir or set STRATA_INSTANCES_DIR")
    return d


def control_component() -> tuple[Path, Path] | None:
    """(component dir, bundled python.exe) of the newest installed Strata control component, if any."""
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Strata" / "components" / "control"
    if not root.is_dir():
        return None
    best = None
    for d in root.iterdir():
        if d.is_dir() and (d / "python" / "python.exe").is_file():
            key = [int(x) for x in d.name.split(".") if x.isdigit()]
            if best is None or key > best[0]:
                best = (key, d)
    return (best[1], best[1] / "python" / "python.exe") if best else None


def start_command_win(cfg: Path, port: int) -> dict | None:
    """How Strata is started for this instance on Windows: the bundled control component's Python running
    -m serve.server with the instance config (the headless launch proven in the Phase 0 spike)."""
    cc = control_component()
    if cc is None:
        return None
    cdir, py = cc
    return {"argv": [str(py), "-m", "serve.server", "--engine", "strata", "--config", str(cfg),
                     "--host", "127.0.0.1", "--port", str(port)],
            "cwd": str(cdir), "from": "built (Strata control component)"}


def start_command_linux(sdir: Path, cfg: Path, port: int) -> dict:
    """Upstream: the run-<model>.sh Strata's setup wrote next to the config, else the same command built from
    the Strata folder's .venv."""
    script = sdir / ("run-" + cfg.stem[len("strata-"):] + ".sh")
    if script.is_file():
        cwd, argv = str(sdir), None
        for line in script.read_text().splitlines():
            w = shlex.split(line)
            if w[:1] == ["cd"] and len(w) == 2:
                cwd = w[1]
            elif w[:1] == ["exec"]:
                argv = [x for x in w[1:] if x != "--open"]
        if argv:
            return {"argv": argv, "cwd": cwd, "from": str(script)}
    py = sdir / ".venv" / "bin" / "python"
    return {"argv": [str(py), str(sdir / "serve" / "server.py"), "--engine", "strata", "--config", str(cfg),
                     "--port", str(port)], "cwd": str(sdir), "from": "built (no run script)"}


def start_command_macos(sdir: Path, cfg: Path, port: int) -> dict | None:
    """macOS: the run-<model>.sh Strata wrote next to the config, else the same command built from the Strata
    app's control component (its bundled python3.12 running serve/server.py). None when neither exists
    (install() then treats Strata as started by you, like start_command_win)."""
    script = sdir / ("run-" + cfg.stem[len("strata-"):] + ".sh")
    if script.is_file():
        cwd, argv = str(sdir), None
        for line in script.read_text().splitlines():
            w = shlex.split(line)
            if w[:1] == ["cd"] and len(w) == 2:
                cwd = w[1]
            elif w[:1] == ["exec"]:
                argv = [x for x in w[1:] if x != "--open"]
        if argv:
            return {"argv": argv, "cwd": cwd, "from": str(script)}
    control = Path("/Applications/Strata.app/Contents/Resources/control")
    py = control / "python" / "bin" / "python3.12"
    if not py.is_file():
        return None
    return {"argv": [str(py), str(control / "serve" / "server.py"), "--engine", "strata", "--config", str(cfg),
                     "--port", str(port)], "cwd": str(control), "from": "built (Strata app control component)"}


def run_configs(paths: list[str], manage: bool, dest: Path, instances: str | None = None) -> list[dict]:
    """The Strata models, from the run configs Strata's setup writes. Windows: every *.json in the instances
    folder; macOS: every strata-*.json in ~/.local/share/strata/install/; Linux: every strata-*.json in the
    Strata folder. Several configs may share one port - Strata runs one model per port - so discovery takes
    them NEWEST-WRITTEN first: Strata rewrites the live instance's config (and rotates its api key)
    whenever the served model changes, so the newest file
    describes what is actually running and the older ones are stale. Explicit --config paths keep the
    order given; the losers are noted, never silently dropped."""
    def newest_first(files) -> list[Path]:
        return sorted(files, key=lambda f: (f.stat().st_mtime, f.name), reverse=True)
    if IS_WINDOWS:
        files = [Path(p).resolve() for p in paths] if paths else newest_first(instances_dir(instances).glob("*.json"))
        start = lambda f, port: start_command_win(f, port)
    elif IS_MACOS:
        # macOS: Strata's app writes its run configs to ~/.local/share/strata/install/ (Strata's own
        # source-checkout layout does not apply; strata_dir() would point at the app's control dir).
        idir = Path.home() / ".local" / "share" / "strata" / "install"
        files = ([Path(p).resolve() for p in paths] if paths
                 else newest_first(f for f in idir.glob("strata-*.json") if not f.name.endswith(".bak")))
        start = lambda f, port: start_command_macos(f.parent, f, port)
    else:
        sdir = strata_dir(None)
        files = [Path(p).resolve() for p in paths] if paths else newest_first(sdir.glob("strata-*.json"))
        start = lambda f, port: start_command_linux(sdir, f, port)
    models, seen = [], set()
    for f in files:
        c = json.loads(f.read_text(encoding="utf-8-sig"))  # tolerate a BOM (Windows tools write one)
        a = c.get("args", [])
        if "--native" not in a or not c.get("model_name"):
            print(f"  skipped   {f} (no --native model or model_name)")
            continue
        # The upstream address: an explicit "url" wins (scheme included - https tunnels work), a
        # host field carrying "://" is the same thing, else http://host:port as always. A trailing
        # /v1 is dropped (the bridge appends the API paths itself; Strata's UI shows /v1 attached).
        host = c.get("host") or "127.0.0.1"
        url = c.get("url") or (host if "://" in str(host) else None)
        if url:
            url = config.normalize_url(str(url))
            port = urlsplit(url).port or (443 if url.startswith("https") else 80)
        else:
            port = int(c.get("port", 8080))
            url = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}"
        if url in seen:
            print(f"  skipped   {f} (this upstream is served by a newer config - Strata runs one "
                  f"model per upstream)")
            continue
        seen.add(url)
        mmproj = (a[a.index("--mmproj") + 1] if "--mmproj" in a
                  else (c.get("vision") or {}).get("mmproj"))   # Strata keeps it in the vision block too
        ready = str(dest / "run" / f"{c['model_name']}.ready") if manage else None
        models.append({"name": c["model_name"], "gguf": a[a.index("--native") + 1],
                       "url": url,
                       "api_key": c.get("api_key"), "config": str(f), "mmproj": mmproj,
                       "ready_s": int(c.get("engine_ready_s") or 0),
                       "start": start(f, port) if manage else None, "ready": ready,
                       **({"serves": c["serves"]} if c.get("serves") else {}),
                       **({"props": c["props"]} if c.get("props") else {})})
    if not models:
        sys.exit(f"no Strata run configs found ({files[0].parent if files else 'the run configs folder'}): "
                 f"run Strata's setup first, or pass --config")
    return models


def shards(gguf: Path) -> list[Path]:
    """A split GGUF's parts (name-00001-of-0000N.gguf), else the file itself."""
    if "-00001-of-" in gguf.name:
        base = gguf.name.split("-00001-of-")[0]
        return sorted(gguf.parent.glob(f"{base}-*-of-*.gguf"))
    return [gguf]


def link_base(x: dict, prefix: str = NAME_PREFIX) -> str:
    """The base name of the linked GGUF - what LM Studio indexes and Bionic shows. The run config's
    model_name (or the entry's optional link_name override), never the source file's name: an internal
    codename in the file (trunk40.gguf) would otherwise become the model's public name. Without an
    explicit link_name the picker name gets the bridge's distinctive prefix (cslb- by default), so
    bridge-served models are not mistaken for real local GGUFs; an explicit link_name wins as-is."""
    if x.get("link_name"):
        base = re.sub(r"[^\w.-]+", "-", str(x["link_name"])).strip("-")
        return base or str(x["name"])
    base = re.sub(r"[^\w.-]+", "-", str(x["name"])).strip("-") or str(x["name"])
    return prefix + base if prefix and not base.startswith(prefix) else base


def key_status(url: str, api_key: str | None, timeout: float = 3.0) -> str | None:
    """Whether the upstream accepts this model's api key: 'ok', 'missing' (required, none sent),
    'rejected' (sent, refused - stale after a Strata rewrite?), or None (server not answering, or
    nothing to ask). Strata rejects a stale key with 405 + an authentication_error body."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    req = urllib.request.Request(url + "/v1/models", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return "ok" if r.status == 200 else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace").lower()
        if e.code in (401, 403) or (e.code == 405 and ("api key" in body or "authentication" in body)):
            return "missing" if not api_key else "rejected"
        return None
    except (OSError, ValueError):
        return None


def upstream_serving(url: str, name: str, timeout: float = 2.0) -> str | None:
    """The model name a Strata server at url reports, if it answers with that model. /health first
    (the only source of "loaded"); remote Strata builds 404 it, so fall back to /v1/models - an id
    in the served list means the server is up (2026-12-16 diagnosis: engine hung waiting for a
    /health the remote build does not have)."""
    try:
        with urllib.request.urlopen(url + "/health", timeout=timeout) as r:
            h = json.loads(r.read())
        if isinstance(h, dict) and ("model" in h or "loaded" in h):
            return name if h.get("model") == name else None
    except (OSError, ValueError):
        pass
    try:
        with urllib.request.urlopen(url + "/v1/models", timeout=timeout) as r:
            ids = [m.get("id") for m in json.loads(r.read()).get("data", []) if isinstance(m, dict)]
        return name if name in ids else None
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------------------------- install / uninstall / status

def prior_registry(home: Path, dest: Path) -> tuple[list[dict], dict, list[Path]]:
    """(entries, top-level record, backend dirs) of the OTHER Strata backend folders - the versions
    this install replaces. An upgrade deletes those folders with their bridge.json; carrying the
    entries over is what keeps known connections alive across a version bump (the picker links are
    hard links and outlive the folder - the registry did not). `dest` itself is excluded; the
    caller lets dest's own registry win. The dirs let the caller recognise carried placeholders
    whose stub lived in a folder about to be deleted."""
    entries, top, dirs = [], {}, []
    for old in sorted(our_backends(home), key=lambda p: p.name):
        if old == dest:
            continue
        dirs.append(old)
        try:
            reg = json.loads((old / "bridge.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not top and isinstance(reg.get("name_prefix"), str):
            top = reg
        for m in reg.get("models", []):
            if isinstance(m, dict) and m.get("name"):
                entries.append(dict(m))
    return entries, top, dirs


def install(a) -> None:
    home = lms_home(a.lmstudio_home)
    fb = fallback_backend(home, a.fallback)
    dest = dest_dir(home)
    if a.no_models and a.config:
        sys.exit("--no-models registers no models: drop --config, or drop --no-models")
    # --no-models: the model side is read-only. An existing registry (from an earlier --config or
    # add-model run) is kept as it is; on a fresh machine there is nothing to register.
    prev = read_json(dest / "bridge.json")
    # Known connections from previous backend versions ride along: the folders they live in are
    # about to be deleted, and the picker links (hard links) outlive them - the registry did not.
    prior, prior_top, prior_dirs = prior_registry(home, dest)
    if a.no_models:
        merged = {m["name"]: m for m in prior}
        merged.update({m["name"]: m for m in prev.get("models", [])
                       if isinstance(m, dict) and m.get("name")})
        models = list(merged.values())
    else:
        models = run_configs(a.config, a.manage, dest, a.instances)
        known = {m["name"] for m in models}
        carried = [m for m in prior if m["name"] not in known]
        if carried:
            models.extend(carried)
            print(f"  carried  {len(carried)} known connection(s) from previous backend "
                  f"version(s): {', '.join(m['name'] for m in carried)}")
        if a.config:
            # --config installs/updates ONE entry (the wizard's stand-in, a hand-written config):
            # the rest of the installed registry is not run configs - split-host entries from
            # earlier wizard/add-model runs. They ride along instead of being pruned: adding an
            # entry must never delete the folders of the known-good configurations already in
            # bridge.json (2026-12-18 live run: a fresh tunnel entry's install pruned the three
            # existing strata/<name> folders with their links).
            own = {m["name"] for m in models}
            extra = [dict(m) for m in prev.get("models", [])
                     if isinstance(m, dict) and m.get("name") and m["name"] not in own]
            if extra:
                models.extend(extra)
                print(f"  carried  {len(extra)} entr(y/ies) from the installed registry: "
                      f"{', '.join(m['name'] for m in extra)}")

    # The picker name is a client-side choice: keep a link_name already set in the installed
    # bridge.json (matched by model name) so a reinstall does not reset it.
    prev_links = {m.get("name"): m["link_name"]
                  for m in list(prev.get("models", [])) + prior
                  if isinstance(m, dict) and m.get("link_name")}
    for x in models:
        if not x.get("link_name") and prev_links.get(x["name"]):
            x["link_name"] = prev_links[x["name"]]
    # Bridge-served models get a distinctive picker prefix so Bionic/LM Studio can tell them apart
    # from real local GGUFs ("name_prefix" in bridge.json; "" disables the prefix). An upgrade
    # inherits the prefix the previous backend had when the new registry does not set one.
    name_prefix = str(prev.get("name_prefix", prior_top.get("name_prefix", NAME_PREFIX)))

    engine_src = Path(a.engine_exe) if a.engine_exe else (HERE.parent / "engine" / ENGINE)
    if IS_WINDOWS and (not engine_src.is_file() or engine_src.stat().st_size < 1024):
        if not a.allow_missing_engine:
            sys.exit(f"engine program {engine_src} is missing: build it (see README) or pass --engine-exe "
                     f"(--allow-missing-engine writes the install anyway)")
        print(f"  warning   engine program {engine_src} is missing: LM Studio cannot start this backend "
              f"until it exists")

    print(f"backend {dest}\n  (llama.cpp for other models: {fb.name})")
    for old in our_backends(home):
        if old != dest:                                     # a Strata backend of another version
            remove_tree(old)
    dest.mkdir(exist_ok=True)
    (dest / "run").mkdir(exist_ok=True)

    # Carried placeholders whose stub lived in a backend folder just deleted get a fresh one in
    # the new folder (the engine routes by folder name either way; this keeps the registry
    # self-describing and `config sync`'s placeholder checks honest). A real model file that
    # happens to be gone is left alone - the link loop below reports it.
    for x in models:
        g = x.get("gguf")
        if not isinstance(g, str) or not g or Path(g).is_file():
            continue
        gp = Path(g)
        if not any(d in gp.parents for d in prior_dirs):
            continue
        from . import wizard
        ph = dest / (link_base({"name": x["name"]}, prefix="") + ".gguf")
        if not ph.is_file():
            ph.write_bytes(wizard.GGUF_STUB)
        x["gguf"] = str(ph)
        say("recreated", f"placeholder for {x['name']} (was {g})")

    m = json.loads((fb / "backend-manifest.json").read_text())
    m.update(name=NAME, version=VERSION, domains=["llm"],
             engine_protocol_server={"runtime_kind": "llama-server", "executable_relative_path": ENGINE})
    write(dest / "backend-manifest.json", (json.dumps(m, indent=2) + "\n").encode())
    write(dest / "display-data.json", (json.dumps([["en", {
        "langKey": "en", "displayName": "Strata",
        "description": f"Runs Strata models on a running Strata server; other GGUF models go to llama.cpp ({fb.name})",
        "releaseNotes": [{"version": VERSION, "releaseNotes": "- Strata bridge\n"}]}]]) + "\n").encode())

    def is_lib(p: Path) -> bool:
        if p.name in OWN_FILES or p.name == SERVER_EXE or p.name.startswith(("llama-server.", ENGINE)):
            return False
        return (p.name.endswith((".dll", ".node", ".so")) or ".so." in p.name) if IS_WINDOWS \
            else (p.name.endswith((".so", ".node")) or ".so." in p.name)

    libs = sorted(p.name for p in fb.iterdir() if is_lib(p))
    art = {"schema_version": 1, "runtime_kind": "llama-server", "executable_relative_path": ENGINE,
           "files": [{"relative_path": n, "executable": False} for n in libs]
                    + ([{"relative_path": ENGINE, "executable": True}] if engine_src.is_file() else [])}
    write(dest / "engine-protocol-server-artifacts.json", (json.dumps(art, indent=2) + "\n").encode())

    if IS_WINDOWS:
        if engine_src.is_file():
            share_lib(dest / ENGINE, engine_src)
    else:
        python = a.python
        if not python and IS_MACOS:                       # the system python3 may be too old (>= 3.10 needed)
            bundled = Path("/Applications/Strata.app/Contents/Resources/control/python/bin/python3.12")
            if bundled.is_file():
                python = str(bundled)
        python = python or str(HERE.parent / ".venv" / "bin" / "python")
        if not Path(python).is_file():
            sys.exit(f"{python} not found: run ./install (it creates the venv with uv)")
        launcher = ("import sys\n"
                    f"sys.path.insert(0, {str(HERE.parent)!r})\n"
                    "from bridge.core import main\n"
                    "main()\n")
        write(dest / ENGINE, f"#!{python} -I\n{launcher}".encode(), 0o755)

    protected_ports = list(a.protect_port or [])
    for x in models:                                       # FR-10: an upstream already serving its model is protected
        if x.get("url") and upstream_serving(x["url"], x.get("serves") or x["name"]):
            x["protected"] = True
            try:
                p = urlsplit(x["url"]).port                # explicit port only; a bare tunnel host
            except ValueError:                             # has none to protect locally
                p = None
            if p and p not in protected_ports:
                protected_ports.append(p)
    # A cold Strata load of a big model can outlast any fixed guess (the live one measured 960 s here),
    # so default the wait to what Strata itself measured, with a floor.
    wait = a.wait_for_strata or max([600] + [int(x.get("ready_s") or 0) * 3 // 2 + 120 for x in models])
    cfg = {"version": 1, "fallback_backend": str(fb), "log_dir": str(dest),
           "wait_for_strata_s": wait, "lock_timeout_s": a.lock_timeout,
           "stop_on_unload": not a.keep_strata_running,
           "managed": bool(a.manage), "protected_ports": protected_ports, "name_prefix": name_prefix,
           "models": [{k: v for k, v in x.items() if k not in ("config", "ready", "ready_s")} for x in models]}
    write(dest / "bridge.json", (json.dumps(cfg, indent=2) + "\n").encode())
    launch = {"version": 1, "managed": bool(a.manage),
              "note": "start/stop recipes for each model; the engine only acts on them when bridge.json "
                      "has managed: true (FR-10)",
              "models": {x["name"]: {k: x[k] for k in ("start", "ready", "config", "url")
                                     if x.get(k) is not None} for x in models}}
    if not (a.no_models and (dest / "strata-launch.json").is_file()):
        write(dest / "strata-launch.json", (json.dumps(launch, indent=2) + "\n").encode())

    for n in libs:                                          # the libraries LM Studio may load for this engine
        share_lib(dest / n, fb / n)
    share_lib(dest / FALLBACK_EXE, fb / SERVER_EXE)         # runs the other models, with those libraries
    for p in dest.iterdir():                                # files left from another llama.cpp version
        # .gguf files are spared: they never come from a runtime, and the wizard puts its
        # placeholder model here (wizard.placeholder_path) - the store links are made from it.
        if not p.is_dir() and p.name not in libs and p.name not in OWN_FILES and p.name != FALLBACK_EXE \
                and not p.name.endswith(".gguf"):
            p.unlink()
            say("removed", p)

    wanted = set()
    for x in ([] if a.no_models else models):              # --no-models: never create or change model links
        folder = models_root(home) / "strata" / x["name"]
        print(f"model {x['name']} -> {x['url']}\n  ({x.get('config') or 'carried over from a previous install'}; "
              + (f"started with {x['start']['from']})" if x.get("start") else "Strata started by you)"))
        parts = shards(Path(x["gguf"]))
        missing = [p for p in parts if not p.is_file()] or ([] if parts else [Path(x["gguf"])])
        if missing:
            print(f"  skipped   {folder}: {missing[0]} is missing")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        wanted.add(folder)
        base = link_base(x, name_prefix)
        renamed = []
        for p in parts:
            # The link takes the model's name, not the source file's: LM Studio indexes (and Bionic
            # shows) the filename, so a source codename (trunk40.gguf) must not become the picker
            # name. Split parts keep their numbering: <base>-00001-of-00004.gguf
            m = re.search(r"-\d+-of-", p.name)
            tgt = folder / (base + (p.name[m.start():] if m else ".gguf"))
            renamed.append(tgt.name)
            (share_model if IS_WINDOWS else link)(tgt, p)
        proj_name = None
        if x.get("mmproj"):                # LM Studio takes images for a model with an mmproj-*.gguf next to it
            proj = Path(x["mmproj"])
            if proj.is_file():
                proj_name = proj.name if proj.name.startswith("mmproj") else "mmproj-" + proj.name
                (share_model if IS_WINDOWS else link)(folder / proj_name, proj)
            else:
                # Self-contained setups: the projector already sits in this folder (the entry
                # may name an external copy that moved or was deleted). Keep the in-folder copy
                # rather than pruning the model's only vision trigger.
                existing = next((p for p in sorted(folder.iterdir()) if p.name.startswith("mmproj")), None)
                if existing:
                    proj_name = existing.name
                    say("keeping", f"{existing}: {proj} is missing, but the folder already carries a projector")
                else:
                    print(f"  skipped   {proj}: missing, so LM Studio will not send this model images")
        keep = set(renamed) | ({proj_name} if proj_name else set())
        for p in folder.iterdir():         # a link that is no longer wanted (a dropped vision projector)
            if p.name not in keep:
                p.unlink()
                say("removed", p)
    if not a.no_models:                                          # --no-models: existing links are never touched
        prune_models(home, keep=wanted)

    if not a.no_patch_strata:
        patch_strata(a.strata_dir)

    if a.select:
        if selected_gguf(home) == dest.name:
            say("unchanged", "engine selection (Strata)", True)
        else:
            lms(lms_exe(home, a.lms), "runtime", "select", as_alias(dest.name))
            say("selected", "engine selection: Strata for GGUF")
    else:
        sel = selected_gguf(home)
        if sel == dest.name:
            say("unchanged", "engine selection (Strata)", True)
        else:
            print(f"\n  WARNING   Strata is NOT LM Studio's selected GGUF engine (currently selected: "
                  f"{sel or 'none'}).")
            print(f"            LM Studio would load strata GGUFs with native llama.cpp and fail with")
            print(f"            \"error loading model: unknown model architecture: ''\".")
            print(f"            Fix:  lms runtime select {as_alias(dest.name)}")
            print(f"            then restart LM Studio (backends are scanned at startup)\n")
    print_settings(home, models, only_problems=True)
    if newer := newer_llama(home, fb):
        print(f"note: LM Studio has a newer llama.cpp ({newer.name}); other models keep running on {fb.name}. "
              f"To move them: install --fallback {newer.name}")
    if a.no_models:
        print("""
  note      backend installed; the model registry and its links are untouched (kept as they are,
            or empty on a fresh machine). To add a model:
            - Strata runs on this machine after all?   re-run install without --no-models
            - Strata on another machine?   copy its GGUF into the strata subfolder of LM Studio's
              models directory (models\\strata\\<name>\\), write a minimal stand-in run config
              (model_name, host = the server's real address, port, api_key, args containing
              --native), then run:  install --config client-model.json
            - or by hand:  config add-model --name <model> --url http://<server>:<port>
              [--api-key KEY]  - the engine matches a GGUF inside models\\strata\\<name>\\ to the
              entry of that name (the bridge never reads the file's contents)
            then verify with:  config probe http://<server>:<port>
            (full procedure: TROUBLESHOOTING.md, "Split-host setup: Strata on another machine")""")


def patch_strata(strata_arg: str | None) -> None:
    """Strata's /v1/models gets the two fields strict OpenAI clients need (strata_server_patch)."""
    path = strata_server_patch.server_py(strata_arg)
    print(f"Strata {path}")
    if not path.is_file():
        print(f"  skipped   {path} not found")
        return
    what = strata_server_patch.apply(path)
    if what in ("patched", "unchanged"):
        say(what, f"{path.name}: /v1/models lists created and owned_by", what == "unchanged")
    else:
        print(f"  {'skipped':9} {strata_server_patch.EXPLAIN[what]}")


def prune_models(home: Path, keep: set[Path]) -> None:
    """Remove the model links (only links) under models/strata/ that are not wanted, and emptied folders."""
    root = models_root(home) / "strata"
    if not root.is_dir():
        return
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        if folder in keep:
            continue
        for p in folder.iterdir():
            if p.is_dir():
                continue
            if IS_WINDOWS or p.is_symlink():        # Windows: hard links/copies; Linux: only symlinks
                p.unlink()
                say("removed", p)
        if not any(folder.iterdir()):
            folder.rmdir()
            say("removed", folder)
    if not any(root.iterdir()):
        root.rmdir()
        say("removed", root)


def read_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text())
        return d.get("json", d) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gib(n: float) -> str:
    return f"{n / 2 ** 30:.1f}"


def lmstudio_settings(home: Path, models: list[dict]) -> list[tuple[bool, str, str]]:
    """LM Studio's settings that matter for the Strata engine, as (ok, name, explanation). Read only: LM Studio
    owns these files and rewrites them while it runs, so they are changed in LM Studio (see the README)."""
    s = read_json(home / "settings.json")
    out = []

    on = s.get("useLlamaCppEngineProtocolRuntime3", True)    # LM Studio 0.4.26's default is on
    out.append((on is not False, "engine protocol",
                "on: LM Studio starts each engine as its own program, so it starts the Strata bridge" if on is not False else
                "OFF (useLlamaCppEngineProtocolRuntime3 in settings.json): LM Studio then runs llama.cpp inside its "
                "own process and never starts the bridge. Turn on 'Use engine protocol runtimes' (Developer "
                "settings) or set it to true while LM Studio is closed"))

    sizes = []
    for x in models:
        try:
            proj = [Path(x["mmproj"])] if x.get("mmproj") else []    # LM Studio counts the projector too
            sizes.append((sum(p.stat().st_size for p in shards(Path(x["gguf"])) + proj), x["name"]))
        except (OSError, KeyError):
            pass
    g = s.get("modelLoadingGuardrails") or {}
    mode = g.get("mode", "?")
    if sizes:
        big, name = max(sizes)
        need = f"the biggest Strata model ({name}) is {gib(big)} GB on disk"
        if mode == "off":
            out.append((True, "load guardrail", f"off; {need}"))
        elif mode == "custom":
            limit = int(g.get("customThresholdBytes") or 0)
            ok = limit >= big
            out.append((ok, "load guardrail", f"custom, Memory Limit {gib(limit)} GB; {need}" + (
                "" if ok else f": LM Studio refuses it. Set Model Loading Guardrails > Custom > Memory Limit to at "
                              f"least {int(big / 2 ** 30) + 1} GB")))
        else:
            anyway = g.get("alwaysAllowLoadAnyway")
            out.append((False, "load guardrail", f"{mode}; {need}, and LM Studio refuses a load that big here "
                        f"unless you {'click' if anyway else 'hold Alt and click'} Load Anyway. Set Model Loading "
                        f"Guardrails > Custom > Memory Limit to at least {int(big / 2 ** 30) + 1} GB"))

    link = read_json(home / ".internal" / "lm-link-config.json")
    if link:
        ok = link.get("allowLoadingModelsOnThisMachine") is not False and not link.get("forceDisabled")
        out.append((ok, "LM Link", ("other devices may load models on this PC" if ok else
                                    "'Allow loading models on this machine' is off: other devices cannot use the "
                                    "Strata models") + f" (device name {link.get('deviceName', '?')})"))

    srv = read_json(home / ".internal" / "http-server-config.json")
    ttl = (s.get("developer") or {}).get("jitModelTTL") or {}
    if srv.get("justInTimeModelLoading") and ttl.get("enabled"):
        out.append((True, "JIT unload", f"a model loaded on demand by an API request is unloaded after "
                    f"{ttl.get('ttlSeconds', '?')} s unused, and with it a Strata the bridge started"))
    return out


def print_settings(home: Path, models: list[dict], only_problems: bool) -> None:
    rows = lmstudio_settings(home, models)
    rows = [r for r in rows if not r[0]] if only_problems else rows
    if rows:
        print("LM Studio settings" + (" to change:" if only_problems else ""))
    for ok, name, text in rows:
        print(f"  {'ok  ' if ok else 'WARN'} {name:15} {text}")


def managed_strata(d: Path) -> dict | None:
    """The Strata server the bridge started (run/managed.json), if it still runs."""
    try:
        m = json.loads((d / "run" / "managed.json").read_text())
        cmd = " ".join(shim.proc_cmdline(m["pid"]))
        return m if ("serve/server.py" in cmd or "serve.server" in cmd) and shim.pid_alive(m["pid"]) else None
    except (OSError, ValueError, KeyError):
        return None


def stop_managed(d: Path) -> None:
    m = managed_strata(d)
    if not m:
        return
    shim.stop_pid(m["pid"], grace_s=60, own_process_group=True)
    say("stopped", f"Strata (pid {m['pid']}, {m['model']}) that the bridge started")


def uninstall(a) -> None:
    home = lms_home(a.lmstudio_home)
    sel = selected_gguf(home)
    if sel and sel.startswith(NAME):                         # LM Studio needs a GGUF engine: give llama.cpp back
        try:
            fb = Path(json.loads((backends(home) / sel / "bridge.json").read_text())["fallback_backend"])
        except (OSError, ValueError, KeyError):
            fb = None
        if fb is None or not fb.is_dir():
            fb = fallback_backend(home, a.fallback)
        lms(lms_exe(home, a.lms), "runtime", "select", as_alias(fb.name))
        say("selected", f"engine selection: {fb.name} for GGUF")
    for d in our_backends(home):
        stop_managed(d)                                     # a Strata you started yourself is not touched
        remove_tree(d)
    prune_models(home, keep=set())
    path = strata_server_patch.server_py(a.strata_dir)      # only this project's own patch is taken out
    if path.is_file() and strata_server_patch.revert(path) == "reverted":
        say("reverted", f"{path}: the /v1/models patch")


def _placeholder_gguf(p: Path) -> bool:
    """True if p is a wizard-generated placeholder model: the 24-byte structural GGUF stub
    (wizard.GGUF_STUB) that wizard.make_placeholder writes. The bridge never reads a model file's
    contents, so the stub exists only so LM Studio indexes a picker entry - these are the "dummy"
    models `clean` removes."""
    from . import wizard
    try:
        return p.is_file() and p.stat().st_size == len(wizard.GGUF_STUB) \
            and p.read_bytes() == wizard.GGUF_STUB
    except OSError:
        return False


def clean(a) -> None:
    """Remove leftover state the wizard and installer leave behind, so a messy experiment can be
    reset without uninstalling the whole engine:

      * saved connections - the known-good records (wizard.known_good_dir): snapshots of
        configurations that worked. A split-host record stores the server address AND the api key
        in plaintext, so clearing them is also a key-hygiene step.
      * dummy models - bridge.json entries whose local file is a placeholder GGUF. Each is removed
        fully: the placeholder file, its picker link under models/strata/<name>/, and the registry
        entry itself.

    With no --connections / --dummies / --all flag it only LISTS what is there and deletes nothing,
    so it is safe to run at any time. Real (non-placeholder) models and the installed engine are
    never touched; strata-launch.json and stand-in run configs are left alone."""
    home = lms_home(a.lmstudio_home)
    from . import wizard

    goods = wizard.list_known_goods(home)
    kg_dir = wizard.known_good_dir(home)

    reg_path = dest_dir(home) / "bridge.json"
    cfg = read_json(reg_path)
    models = cfg.get("models", []) if isinstance(cfg, dict) else []
    dummies = [(m.get("name", "?"), Path(m["gguf"])) for m in models
               if isinstance(m, dict) and m.get("gguf") and _placeholder_gguf(Path(m["gguf"]))]

    print(f"LM Studio home     {home}")
    n = len(goods)
    print(f"Saved connections  {n} known-good record" + ("s" if n != 1 else "")
          + (f"  ({kg_dir})" if n else ""))
    for _, prof in goods:
        print(f"    {wizard.describe_good(prof)}")
    n = len(dummies)
    print(f"Dummy models       {n} placeholder-backed registry entr" + ("y" if n == 1 else "ies"))
    for name, g in dummies:
        print(f"    {name}  (placeholder {g.name}; picker {models_root(home) / 'strata' / name})")

    if not (a.connections or a.dummies or a.all):
        print("\nNothing removed (listing only). Re-run with --connections, --dummies or --all to delete.")
        return

    if a.connections or a.all:
        for f, _ in goods:
            try:
                f.unlink()
                say("removed", f)
            except OSError as e:
                print(f"  could not remove {f}: {e}")
        if kg_dir.is_dir() and not any(kg_dir.iterdir()):
            kg_dir.rmdir()
            say("removed", kg_dir)

    if a.dummies or a.all:
        kept = [m for m in models
                if not (isinstance(m, dict) and m.get("gguf") and _placeholder_gguf(Path(m["gguf"])))]
        for name, g in dummies:
            if g.is_file():                                     # the placeholder file itself
                try:
                    g.unlink()
                    say("removed", g)
                except OSError as e:
                    print(f"  could not remove {g}: {e}")
            folder = models_root(home) / "strata" / name        # its picker link
            if folder.is_dir():
                for p in sorted(folder.iterdir()):
                    if p.is_dir():
                        continue
                    try:
                        p.unlink()
                        say("removed", p)
                    except OSError as e:
                        print(f"  could not remove {p}: {e}")
                if not any(folder.iterdir()):
                    folder.rmdir()
                    say("removed", folder)
        if isinstance(cfg, dict) and len(kept) != len(models):   # drop the entries from the registry
            cfg["models"] = kept
            write(reg_path, (json.dumps(cfg, indent=2) + "\n").encode())


def status(a) -> None:
    home = lms_home(a.lmstudio_home)
    print(f"LM Studio home   {home}")
    found = our_backends(home)
    print(f"Strata backend   {', '.join(d.name for d in found) if found else 'not installed'}")
    sel = selected_gguf(home)
    print(f"GGUF engine      {sel or '?'}{'  (Strata)' if sel and sel.startswith(NAME) else ''}")
    for d in found:
        try:
            cfg = json.loads((d / "bridge.json").read_text())
        except (OSError, ValueError):
            print("  bridge.json missing: run install")
            continue
        fb = Path(cfg["fallback_backend"])
        own = d / FALLBACK_EXE
        ok = own.is_file() and own.stat().st_size >= 4096
        print(f"fallback         {fb.name} for other GGUF models "
              + ("(own copy ok" + ("" if fb.is_dir() else "; LM Studio has since deleted that folder") + ")"
                 if ok else "(own copy missing: run install)"))
        if newer := newer_llama(home, fb):
            print(f"  newer llama.cpp {newer.name}: install --fallback {newer.name} moves other models to it")
        broken = [p.name for p in d.iterdir() if p.is_symlink() and not p.exists()]
        if broken:
            print(f"  broken links   {', '.join(broken)}: run install")
        exe = d / ENGINE
        print(f"engine program   {ENGINE} ({'ok' if exe.is_file() else 'missing: build it or re-run install'})")
        mode = ("not managed (you start Strata)" if not cfg.get("managed") else
                "started and swapped by the bridge" + ("" if cfg.get("stop_on_unload", True) else
                                                       ", kept running after unload"))
        m = managed_strata(d)
        print(f"Strata           {mode}"
              + (f"; running: pid {m['pid']} for {m['model']} (started by the bridge)" if m else ""))
        for x in cfg["models"]:
            link_dir = models_root(home) / "strata" / x["name"]
            try:
                with urllib.request.urlopen(x["url"] + "/health", timeout=2) as r:
                    h = json.loads(r.read())
                up = (f"serving {h.get('model')}" + ("" if h.get("loaded") else " (loading)")
                      if h.get("model") == (x.get("serves") or x["name"]) else f"serving another model ({h.get('model')})")
            except (OSError, ValueError):
                served = upstream_serving(x["url"], x.get("serves") or x["name"], timeout=2)
                up = (f"serving {x.get('serves') or x['name']} (via /v1/models; no /health on this build)"
                      if served else "not running")
            print(f"model            {x['name']}: {'linked' if link_dir.is_dir() else 'not linked'}; "
                  f"Strata at {x['url']} {up}" + ("  [protected]" if x.get("protected") else ""))
        print_settings(home, cfg["models"], only_problems=False)
        path = strata_server_patch.server_py(a.strata_dir)
        if path.is_file():
            print(f"server.py        {strata_server_patch.EXPLAIN[strata_server_patch.state(path.read_text())]}")
        log = d / "strata-bridge.log"
        if log.is_file():
            tail = log.read_text().splitlines()[-3:]
            print("bridge log       " + "\n                 ".join(tail))


def doctor(a) -> None:
    """The whole health picture in one place (SPEC FR-8): install state, selection, settings, protection."""
    home = lms_home(a.lmstudio_home)
    problems = 0

    def row(ok: bool, name: str, text: str) -> None:
        nonlocal problems
        problems += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'WARN'} {name:18} {text}")

    found = our_backends(home)
    row(bool(found), "backend installed",
        ", ".join(d.name for d in found) if found else "not installed: run install")
    for d in found:
        cfg = read_json(d / "bridge.json")
        if not cfg:
            row(False, f"{d.name}/bridge.json", "missing: run install")
            continue
        exe = d / ENGINE
        row(exe.is_file(), "engine program", f"{ENGINE} {'present' if exe.is_file() else 'MISSING'}")
        own = d / FALLBACK_EXE
        row(own.is_file() and own.stat().st_size >= 4096, "fallback copy",
            f"{FALLBACK_EXE} present" if own.is_file() else "MISSING: run install")
        for x in cfg.get("models", []):
            up = upstream_serving(x["url"], x.get("serves") or x["name"], timeout=2)
            row(True, f"upstream {x['name']}",
                (f"running at {x['url']}" + ("  [protected]" if x.get("protected") else "")) if up
                else f"not running at {x['url']} (fine: the bridge can wait for it)")
            ks = key_status(x["url"], x.get("api_key")) if up else None
            if up and x.get("api_key"):
                row(ks == "ok", f"api key {x['name']}",
                    "accepted" if ks == "ok" else
                    ("REJECTED - stale or wrong. Same machine: re-run install.ps1. Remote: get the "
                     "server's current key from its admin, then config.ps1 add-model --api-key <key>, "
                     "and reload the model in LM Studio" if ks == "rejected" else
                     "not verified (the server answered unexpectedly)"))
            elif up:
                row(ks != "missing", f"api key {x['name']}",
                    "none needed (the upstream accepted no key)" if ks == "ok" else
                    ("MISSING - the upstream wants one. Same machine: re-run install.ps1. Remote: "
                     "config.ps1 add-model --api-key <key>" if ks == "missing" else
                     "none configured; could not verify"))
    sel = selected_gguf(home)
    want = found[-1].name if found else None
    row(bool(found) and sel == want, "engine selection",
        f"{sel or 'none'}" + ("  (Strata)" if sel and sel.startswith(NAME) else
                              ("  (not Strata — GGUF models will not use the bridge; see the install note)"
                               if found else "")))
    row(True, "lms", lms_exe(home, a.lms))
    row(True, "unload warning", "lms unload --all stops loaded models; a bridge-managed Strata is stopped with "
        "them and restarted on the next load")
    models = []
    for d in found:
        models += read_json(d / "bridge.json").get("models", [])
    for ok, name, text in lmstudio_settings(home, models):
        row(ok, name, text)
    path = strata_server_patch.server_py(a.strata_dir)
    if path.is_file():
        st = strata_server_patch.state(path.read_text())
        row(st in ("applied", "upstream"), "/v1/models fields", strata_server_patch.EXPLAIN[st])
    print(f"doctor: {'OK' if not problems else str(problems) + ' warning(s)'}")


# --------------------------------------------------------------------------------------------- CLI

def add_common(p, need_select: bool = False) -> None:
    p.add_argument("--lmstudio-home", help="LM Studio's folder (default $LMS_LMSTUDIO_HOME or ~/.lmstudio)")
    p.add_argument("--lms", help="the lms command (default: on PATH, else <LM Studio home>/bin/lms)")
    p.add_argument("--fallback", help="the llama.cpp backend folder for other models (default: the one selected "
                   "in LM Studio, else the newest CUDA backend)")
    p.add_argument("--strata-dir", help="the Strata folder (default $STRATA_DIR)")


def build_parser():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("install", "uninstall", "status", "doctor"):
        p = sub.add_parser(name)
        add_common(p)
        if name == "install":
            p.add_argument("--config", action="append", default=[],
                           help="a Strata run config (repeatable; default: the platform's run configs)")
            p.add_argument("--instances", help="Windows: the Strata instances folder "
                           "(default $STRATA_INSTANCES_DIR or ~/.strata/data/native-instances)")
            p.add_argument("--no-models", action="store_true",
                           help="install the backend only, without registering models: for split-host "
                                "clients that do not have Strata's run configs on this machine. Add "
                                "models later with --config <stand-in> or config add-model")
            p.add_argument("--engine-exe", help="the engine program to install (Windows: a .exe; default: "
                           "engine/" + ENGINE + " in the project folder)")
            p.add_argument("--allow-missing-engine", action="store_true",
                           help="install even when the engine program is missing (development)")
            p.add_argument("--python", help="Linux: the interpreter the bridge script runs with")
            p.add_argument("--select", action="store_true",
                           help="make Strata the engine LM Studio uses for GGUF (off by default: the installer "
                                "only prints the command — D9)")
            p.add_argument("--manage", action="store_true",
                           help="let the bridge start/stop/swap Strata (writes start recipes; FR-10 protection "
                                "still applies to protected ports)")
            p.add_argument("--protect-port", type=int, action="append", default=[], metavar="PORT",
                           help="a port the bridge must never stop or swap (repeatable; running upstreams are "
                                "protected automatically)")
            p.add_argument("--wait-for-strata", type=int, default=None, metavar="SECONDS",
                           help="how long a load waits for Strata to be ready before it fails "
                                "(default: Strata's own measured load time x 1.5, min 600 s)")
            p.add_argument("--lock-timeout", type=int, default=300, metavar="SECONDS",
                           help="how long a bridge waits for the swap lock before it fails (default 300)")
            p.add_argument("--keep-strata-running", action="store_true",
                           help="leave a Strata the bridge started running when LM Studio unloads the model")
            p.add_argument("--no-patch-strata", action="store_true",
                           help="leave Strata's serve/server.py alone (the /v1/models patch)")
    p = sub.add_parser("clean", help="remove leftover state: saved connection records (known-good "
                       "snapshots, incl. any stored api key) and dummy models (placeholder-backed "
                       "entries). With no delete flag it only lists what is there.")
    add_common(p)
    p.add_argument("--connections", action="store_true",
                   help="delete the saved connection records (the known-good snapshots)")
    p.add_argument("--dummies", action="store_true",
                   help="delete each dummy model fully: its placeholder GGUF, its picker link and "
                        "its bridge.json registry entry")
    p.add_argument("--all", action="store_true", help="delete both saved connections and dummy models")
    from . import configtool
    p = sub.add_parser("config", help="inspect, validate and edit the project's JSON configs; each file is "
                      "labelled SERVER (the Strata machine) or CLIENT (the LM Studio / Bionic machine)")
    configtool.add_parser(p)
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    from . import configtool
    {"install": install, "uninstall": uninstall, "status": status, "doctor": doctor,
     "clean": clean, "config": configtool.run}[a.cmd](a)
    if a.cmd in ("install", "uninstall", "clean"):
        print(f"{changes} change(s)." if changes else "Nothing to change.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())