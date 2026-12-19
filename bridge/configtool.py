"""bridge.configtool: the `config` subcommand — inspect, validate and edit the project's JSON files.

Every JSON this project touches is labelled with the machine it belongs to, because the model server and
the client are often two different computers:

  [SERVER]  the computer where Strata runs the model (the "model server"): Strata run configs
            (Windows: %USERPROFILE%\\.strata\\data\\native-instances\\*.json, Linux: $STRATA_DIR\\strata-*.json)
  [CLIENT]  the computer running LM Studio / LM Link / Bionic (where the bridge installs): bridge.json,
            strata-launch.json, backend-manifest.json, LM Studio's settings.json

Subcommands:
  validate [PATH...]   check JSON syntax + per-type rules; no PATH = the standard locations on this machine
  show PATH            print one file with its side label and a short reading of it
  add-model ...        add/update a model entry in bridge.json without hand-editing JSON
  remove-model NAME    remove a model entry from bridge.json
  checklist [--side]   the setup guide, split by machine (what the Strata box does vs the LM Studio box)
  probe URL            ask an upstream which model it serves (/health + /v1/models) — run this on either
                       machine to confirm what a client's bridge.json entry actually points at
  sync [options]       register everything the upstream is CURRENTLY serving - entries, placeholder +
                       picker links, vision projectors - so a server-side change needs no wizard
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .config import normalize_url

SERVER = "SERVER"      # the Strata machine (the model server)
CLIENT = "CLIENT"      # the LM Studio / Bionic machine
UNKNOWN = "?"

RUN_CONFIG_TYPES = ("Strata run config",)


# --------------------------------------------------------------------------------------------- type detection + rules

def _load(path: Path):
    """(content, error): the parsed JSON, or (None, why-it-failed). Tolerates a BOM (Windows tools write one)."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except FileNotFoundError:
        return None, "file not found"
    except ValueError as e:
        return None, f"not valid JSON: {e}"


def detect(path: Path) -> tuple[str, str]:
    """(kind, side) for a JSON file, by name first, then content."""
    name = path.name.lower()
    if name == "bridge.json":
        return "bridge registry", CLIENT
    if name == "strata-launch.json":
        return "strata launch record", CLIENT
    if name == "backend-manifest.json":
        return "backend manifest", CLIENT
    if name == "settings.json":
        return "LM Studio settings", CLIENT
    c, err = _load(path)
    if isinstance(c, dict) and c.get("model_name") and "--native" in (c.get("args") or []):
        return "Strata run config", SERVER        # the installer's own rule (run_configs)
    return "unknown", UNKNOWN


def _check_bridge(c: dict) -> list[str]:
    problems = []
    models = c.get("models")
    if not isinstance(models, list):
        return ["no 'models' list at the top level"]
    for i, m in enumerate(models):
        if not isinstance(m, dict):
            problems.append(f"models[{i}]: not an object")
            continue
        name = m.get("name", f"models[{i}]")
        if not isinstance(m.get("name"), str) or not m["name"]:
            problems.append(f"models[{i}]: 'name' missing")
        url = m.get("url", "")
        if not url.startswith(("http://", "https://")):
            problems.append(f"{name}: 'url' missing or not http(s)")
        if not m.get("match_all") and not m.get("gguf"):
            problems.append(f"{name}: needs 'gguf' (the model file) or 'match_all': true")
        if m.get("kind") is not None and m["kind"] not in ("strata", "openai"):
            problems.append(f"{name}: 'kind' must be 'strata' or 'openai'")
        if m.get("link_name") is not None and (not isinstance(m["link_name"], str) or not m["link_name"].strip()):
            problems.append(f"{name}: 'link_name' must be a non-empty string (the name LM Studio shows)")
        start = m.get("start")
        if start is not None:
            if not (isinstance(start, dict) and isinstance(start.get("argv"), list) and start["argv"]):
                problems.append(f"{name}: 'start' must be {{\"argv\": [...], \"cwd\": ...}} or absent")
    ports = c.get("protected_ports")
    if ports is not None and (not isinstance(ports, list) or any(not isinstance(p, int) for p in ports)):
        problems.append("'protected_ports' must be a list of ports")
    np = c.get("name_prefix")
    if np is not None and not isinstance(np, str):
        problems.append("'name_prefix' must be a string - the prefix bridge-served models show in "
                        "the picker (cslb- by default; \"\" disables the prefix)")
    return problems


def _check_run_config(c: dict) -> list[str]:
    problems = []
    if not isinstance(c.get("model_name"), str) or not c["model_name"]:
        problems.append("'model_name' missing")
    args = c.get("args")
    if not isinstance(args, list) or "--native" not in args:
        problems.append("'args' has no --native <model.gguf> (Strata would skip this config)")
    else:
        i = args.index("--native")
        if i + 1 >= len(args) or not isinstance(args[i + 1], str):
            problems.append("'--native' has no path after it")
    if c.get("port") is not None and not isinstance(c["port"], int):
        problems.append("'port' must be a number")
    if c.get("api_key") is not None and not isinstance(c["api_key"], str):
        problems.append("'api_key' must be a string")
    return problems


def _check_launch(c: dict) -> list[str]:
    problems = []
    models = c.get("models")
    if not isinstance(models, dict):
        return ["no 'models' object at the top level"]
    for name, e in models.items():
        if not isinstance(e, dict):
            problems.append(f"models.{name}: not an object")
            continue
        start = e.get("start")
        if start is not None and not (isinstance(start, dict) and isinstance(start.get("argv"), list)):
            problems.append(f"models.{name}: 'start' must be {{\"argv\": [...], ...}} or absent")
    return problems


def _check_manifest(c: dict) -> list[str]:
    problems = []
    for key in ("name", "engine"):
        if not c.get(key):
            problems.append(f"'{key}' missing")
    eps = c.get("engine_protocol_server")
    if not (isinstance(eps, dict) and eps.get("runtime_kind") and eps.get("executable_relative_path")):
        problems.append("'engine_protocol_server' must declare runtime_kind + executable_relative_path")
    return problems


def check(path: Path) -> tuple[str, str, list[str]]:
    """(kind, side, problems) for one JSON file: syntax first, then the rules of its type."""
    kind, side = detect(path)
    c, err = _load(path)
    if err:
        return kind, side, [err]
    if kind == "bridge registry":
        return kind, side, _check_bridge(c) if isinstance(c, dict) else ["top level is not an object"]
    if kind == "Strata run config":
        return kind, side, _check_run_config(c)
    if kind == "strata launch record":
        return kind, side, _check_launch(c) if isinstance(c, dict) else ["top level is not an object"]
    if kind == "backend manifest":
        return kind, side, _check_manifest(c) if isinstance(c, dict) else ["top level is not an object"]
    return kind, side, []                            # LM Studio settings / unknown: syntax only


# --------------------------------------------------------------------------------------------- validate / show

def discover() -> list[Path]:
    """The standard config locations that exist on this machine (installer's own folders)."""
    from . import installer
    found: list[Path] = []
    try:
        home = installer.lms_home(None)
        for d in installer.our_backends(home):
            found += [p for p in (d / "bridge.json", d / "strata-launch.json", d / "backend-manifest.json")
                      if p.is_file()]
        if (home / "settings.json").is_file():
            found.append(home / "settings.json")
    except SystemExit:
        pass
    try:
        found += sorted(installer.instances_dir(None).glob("*.json"))
    except SystemExit:
        pass
    return sorted(set(found))


def cmd_validate(a) -> None:
    paths = [Path(p) for p in a.paths] if a.paths else discover()
    if not paths:
        print("no config files found (no LM Studio backend installed and no Strata run configs?)")
        sys.exit(1)
    problems = 0
    for p in paths:
        kind, side, probs = check(p)
        print(f"{'PROBLEM' if probs else 'OK     '}  [{side:6}] {p}  ({kind})")
        problems += len(probs)
        for x in probs:
            print(f"          - {x}")
    print(f"\n{len(paths)} file(s), {problems} problem(s)" + (" - fix the above" if problems else " - all good"))
    if problems:
        sys.exit(1)


def cmd_show(a) -> None:
    p = Path(a.path)
    kind, side, probs = check(p)
    print(f"[{side}] {p}\n  type: {kind}" + (f"\n  problems: {'; '.join(probs)}" if probs else ""))
    c, err = _load(p)
    if err:
        sys.exit(err)
    print(json.dumps(c, indent=2, ensure_ascii=False))
    if kind == "bridge registry":                                   # a short reading of the important parts
        for m in c.get("models", []):
            extra = ("match-all" if m.get("match_all") else m.get("gguf", "no gguf"))
            managed = "bridge-managed" if m.get("start") else "upstream started by you"
            print(f"  -> {m.get('name')}: {m.get('url')}  ({extra}; {managed})")
    elif kind == "Strata run config":
        host = c.get("host") or "127.0.0.1"
        print(f"  -> Strata listens on {host}:{c.get('port', 8080)} and serves '{c.get('model_name')}'")
        if host in ("0.0.0.0", "*"):
            print(f"  -> 0.0.0.0: reachable from other computers (a split host needs this + a firewall rule)")


# --------------------------------------------------------------------------------------------- add/remove model entries

def default_bridge() -> Path | None:
    """The bridge.json of the installed backend, if any."""
    from . import installer
    try:
        home = installer.lms_home(None)
    except SystemExit:
        return None
    for d in reversed(installer.our_backends(home)):
        if (d / "bridge.json").is_file():
            return d / "bridge.json"
    return None


def _set_nested(d: dict, key: str, value) -> None:
    parts = key.split(".")
    cur = d
    for part in parts[:-1]:
        nxt = cur.setdefault(part, {})
        if not isinstance(nxt, dict):
            sys.exit(f"--set {key}: '{part}' exists but is not an object")
        cur = nxt
    cur[parts[-1]] = value


def _parse_value(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return text


def cmd_add_model(a) -> None:
    path = Path(a.bridge) if a.bridge else default_bridge()
    if path is None or not path.is_file():
        sys.exit("no installed bridge.json found: run install first, or pass --bridge <path>")
    c, err = _load(path)
    if err:
        sys.exit(f"{path}: {err}")
    models = c.setdefault("models", [])
    entry = next((m for m in models if isinstance(m, dict) and m.get("name") == a.name), None)
    existed = entry is not None
    if not existed:
        entry = {"name": a.name}
        models.append(entry)
    if a.url:
        entry["url"] = normalize_url(a.url)      # trailing /v1 (Strata's UI shows it attached) dropped
    if a.api_key:
        entry["api_key"] = a.api_key
        entry.pop("api_key_env", None)
    if a.api_key_env:
        entry["api_key_env"] = a.api_key_env
        entry.pop("api_key", None)
    if a.gguf:
        entry["gguf"] = a.gguf
        entry.pop("match_all", None)
    if getattr(a, "mmproj", None):
        entry["mmproj"] = a.mmproj
    if a.kind:
        entry["kind"] = a.kind
    if a.match_all:
        entry["match_all"] = True
        entry.pop("gguf", None)
        entry.setdefault("kind", "openai")
    if a.protected:
        entry["protected"] = True
    if a.unmanaged:
        entry.pop("start", None)
    for kv in a.set or []:
        if "=" not in kv:
            sys.exit(f"--set wants KEY=VALUE, got: {kv}")
        key, _, value = kv.partition("=")
        _set_nested(entry, key.strip(), _parse_value(value.strip()))
    if existed:
        print(f"updated [{CLIENT}] {path}: {a.name}")
    else:
        print(f"added   [{CLIENT}] {path}: {a.name}")
    if entry.get("url"):
        print(f"  {a.name} -> {entry['url']}")
    if entry.get("start"):
        print("  note: this entry still has a start recipe (the bridge may start/stop Strata for it); "
              "for a remote-only entry pass --unmanaged")
    path.write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")   # no BOM


def cmd_remove_model(a) -> None:
    path = Path(a.bridge) if a.bridge else default_bridge()
    if path is None or not path.is_file():
        sys.exit("no installed bridge.json found: pass --bridge <path>")
    c, err = _load(path)
    if err:
        sys.exit(f"{path}: {err}")
    models = c.get("models", [])
    kept = [m for m in models if not (isinstance(m, dict) and m.get("name") == a.name)]
    if len(kept) == len(models):
        sys.exit(f"no model named '{a.name}' in {path}")
    c["models"] = kept
    path.write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"removed [{CLIENT}] {path}: {a.name}")


# --------------------------------------------------------------------------------------------- checklist

def cmd_checklist(a) -> None:
    from . import installer
    side = getattr(a, "side", "all")
    win = installer.IS_WINDOWS
    alias = installer.as_alias(f"{installer.NAME}-{installer.VERSION}")
    install_cmd = ".\\install.ps1" if win else "python install.py"
    cfg_cmd = ".\\config.ps1" if win else "python -m bridge.installer config"
    wiz_cmd = ".\\wizard.ps1" if win else "python wizard.py"
    instances = ("%USERPROFILE%\\.strata\\data\\native-instances\\*.json" if win
                 else "$STRATA_DIR/strata-*.json")
    backend = "<LM Studio home>\\extensions\\backends" if win else "<LM Studio home>/extensions/backends"

    print("""Strata bridge - who sets up what
================================
Two roles, often two computers:
  SERVER   the computer where Strata runs the model (the "model server")
  CLIENT   the computer running LM Studio / LM Link / Bionic (where this bridge installs)

JSON files, by side - check any of them with:  <config> validate <path>""")
    print(f"  [SERVER] Strata run config      {instances}   (Strata writes these)")
    print(f"  [CLIENT] bridge.json            {backend}\\<backend>\\bridge.json   (the registry the bridge reads)")
    print(f"  [CLIENT] strata-launch.json     same folder   (start/stop recipes; used only when managed: true)")
    print(f"  [CLIENT] backend-manifest.json, LM Studio settings.json")

    if side in ("all", "server"):
        print(f"""
On the SERVER machine (Strata)
  1. Strata Desktop: load the model you want served. Strata writes a run config per instance
     ({instances}). Nothing else is needed on this machine unless the bridge runs here too.
  2. Note the address it listens on (run config 'host' + 'port') and the api key if it has one:
       {cfg_cmd} show <run config path>
  3. Confirm it answers - this is also how you check which model a client really uses:
       python -m bridge.installer config probe http://<host>:<port>
  4. Split host? The run config's host must be 0.0.0.0 (not 127.0.0.1), and the firewall must allow
     inbound TCP <port> from the client machine.""")

    if side in ("all", "client"):
        print(f"""
On the CLIENT machine (LM Studio / Bionic)
  1. Unzip this package. LM Studio must be installed here (joined to the LM Link mesh), with at
     least one llama.cpp runtime present - the installer borrows that runtime's libraries.
  2. Strata on the SAME machine:  {install_cmd}
       the installer reads the run configs, links the GGUFs, and points bridge.json at them.
       Prefer questions to commands? {wiz_cmd} - it detects the situation, asks what it cannot
       know, and runs this install for you.
  3. Strata on ANOTHER machine: its run configs do not exist here, so the installer cannot read
     them - write a minimal stand-in (fields: model_name, host = the server's real address,
     port, api_key, and args containing --native plus a local GGUF path) and install with:
       {install_cmd} --config client-model.json
     The GGUF must exist on this machine too: LM Studio only exposes models it has indexed
     (the bridge is a pure proxy and never reads the file's contents). Note: host 0.0.0.0 is
     rewritten to 127.0.0.1 by the installer - a same-machine convenience, never for split hosts.
     No GGUF on this machine yet? Install the runtime first with {install_cmd} --no-models
     (backend only, empty registry) and add the model later: copy the GGUF into the
     models\\strata\\<name>\\ folder of LM Studio's models directory, then add-model (below),
     or re-run the --config install once the GGUF is in place.
     Entries can be retargeted later (no start recipe = the bridge never starts Strata here):
       python -m bridge.installer config add-model --name <model> --url http://<server>:<port> [--api-key KEY]
     {wiz_cmd} does this case interactively: asks for the server's address/port/api key, probes
     it, offers the model names it serves, writes the stand-in, installs, and verifies.
      Models changed on the server since the install? No wizard needed - one command registers
      everything the server serves right now (entries + picker links + vision projectors):
        python -m bridge.installer config sync [--prune]
  4. Check the registry and the server:
       python -m bridge.installer config validate
       python -m bridge.installer config probe <the url above>
  5. lms runtime select {alias}   then restart LM Studio (backends are scanned at startup).
  6. LM Studio: load the model from the "strata" folder - the bridge forwards to the server.
     Bionic: connect through LM Link (in LM Studio, "Allow loading models on this machine" must be on
     when the model is loaded from the other side).
  7. Confirm end to end: LM Studio/Bionic shows the model, and config probe shows the same model id.""")

    print("""
Rule of thumb: bridge.json lives on the CLIENT; Strata run configs live on the SERVER.
127.0.0.1 always means "the machine you are on" - a split host must use real addresses.""")


# --------------------------------------------------------------------------------------------- probe

def cmd_probe(a) -> None:
    """Ask an upstream (Strata or any OpenAI-compatible server) what it is: /health + /v1/models."""
    url = normalize_url(a.url)
    host = urlsplit(url).hostname or ""
    if host in ("127.0.0.1", "localhost", "::1"):
        print("note: 127.0.0.1 means THIS computer - on the client machine, probe the server's address")
    headers = {"Authorization": f"Bearer {a.api_key}"} if a.api_key else {}

    def failed(step: str, e: Exception) -> None:
        hint = ""
        if isinstance(e, HTTPError):
            body = ""
            try:
                body = e.read().decode("utf-8", "replace").lower()
            except Exception:
                pass
            auth = e.code in (401, 403) or (e.code == 405 and ("api key" in body or "authentication" in body))
            if auth and not a.api_key:
                hint = ("  (this server wants an api key: pass --api-key; it is in the run config or "
                        "Strata's UI)")
            elif auth and a.api_key:
                hint = ("  (the key you sent was REJECTED: it is stale or wrong. Same machine: re-run "
                        "install.ps1. Remote: get the server's current key from its admin, then "
                        "`config.ps1 add-model --name <model> --api-key <key>` and reload in LM Studio)")
        print(f"{step}: FAILED ({e}){hint}")

    ok = True
    try:
        with urlopen(Request(url + "/health", headers=headers), timeout=a.timeout) as r:
            h = json.loads(r.read())
        print(f"health: {json.dumps(h, ensure_ascii=False)[:300]}")
    except HTTPError as e:
        if e.code == 404:
            # Some Strata builds do not expose /health. The 404 still proves the server is
            # reachable, so this is not a failure - the /v1/models check below is the real test.
            print("health: (no /health endpoint - 404; that's fine, /v1/models below is the real test)")
        else:
            failed("health", e)
            ok = False
    except (OSError, ValueError) as e:
        failed("health", e)
        ok = False
    try:
        with urlopen(Request(url + "/v1/models", headers=headers), timeout=a.timeout) as r:
            m = json.loads(r.read())
        ids = [x.get("id") for x in m.get("data", []) if isinstance(x, dict)]
        print("serves: " + (", ".join(str(i) for i in ids) if ids else "(empty model list)"))
        ctxs = {x.get("context_length") for x in m.get("data", []) if isinstance(x, dict)
                and isinstance(x.get("context_length"), int)}
        if len(ctxs) == 1:
            print(f"context: {ctxs.pop()} tokens - the wizard records this as the entry's "
                  f"props.context_length so the bridge advertises the real window")
    except (OSError, ValueError) as e:
        failed("models", e)
        ok = False
    if not ok:
        sys.exit(1)


# --------------------------------------------------------------------------------------------- sync

def cmd_sync(a) -> None:
    """Register everything the upstream is CURRENTLY serving - no wizard, no hand-editing.

    Probes /v1/models and, per model id: creates or updates its bridge.json entry (url, api key,
    props.context_length, props.modalities), makes sure a placeholder GGUF + picker link exist so
    LM Studio can index it, and - when the server reports vision and the entry has no projector
    yet - links a family-matched mmproj-*.gguf from this machine. Entries whose gguf is a real
    file are never touched. --prune also removes placeholder-only entries the server no longer
    serves; --dry-run shows the plan without writing anything."""
    from . import installer, wizard
    path = Path(a.bridge) if getattr(a, "bridge", None) else default_bridge()
    if path is None or not path.is_file():
        sys.exit("no installed bridge.json found: run install first, or pass --bridge <path>")
    c, err = _load(path)
    if err:
        sys.exit(f"{path}: {err}")
    models = c.setdefault("models", [])

    # where to sync from: flags win, else the first entry that has a url
    seed = next((m for m in models if isinstance(m, dict) and m.get("url")), None)
    url = normalize_url(getattr(a, "url", None) or (seed or {}).get("url") or "")
    key = getattr(a, "api_key", None)
    if key is None and seed is not None:
        if seed.get("api_key_env"):
            import os
            key = os.environ.get(seed["api_key_env"]) or None
        else:
            key = seed.get("api_key")
    if not url:
        sys.exit("no upstream to sync from: pass --url, or give an existing entry a url")

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        with urlopen(Request(url + "/v1/models", headers=headers),
                     timeout=getattr(a, "timeout", 8.0)) as r:
            payload = json.loads(r.read())
    except HTTPError as e:
        tail = " (the api key was rejected - pass --api-key)" if e.code in (401, 403) else ""
        sys.exit(f"{url}/v1/models: HTTP {e.code}{tail}")
    except (OSError, ValueError) as e:
        sys.exit(f"{url}/v1/models: {e}")
    served = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(served, list) or not served:
        sys.exit(f"{url}/v1/models listed no models - nothing to sync")

    backend_dir = path.parent                      # bridge.json lives IN the backend folder
    home = installer.lms_home(getattr(a, "lmstudio_home", None))
    root = installer.models_root(home)
    prefix = c.get("name_prefix", installer.NAME_PREFIX)
    dry = getattr(a, "dry_run", False)
    seen, changed = set(), False
    for m in served:
        if not isinstance(m, dict) or not isinstance(m.get("id"), str):
            continue
        name = m["id"]
        seen.add(name)
        entry = next((x for x in models if isinstance(x, dict) and x.get("name") == name), None)
        existed = entry is not None
        old_props = dict((entry or {}).get("props") or {})
        if not existed:
            entry = {"name": name}
            models.append(entry)
        entry["url"] = url
        if key is not None and not (entry.get("api_key") or entry.get("api_key_env")):
            entry["api_key"] = key
        props = entry.setdefault("props", {})
        if isinstance(m.get("context_length"), int) and m["context_length"] > 0:
            props["context_length"] = m["context_length"]
        arch = m.get("architecture") or {}
        kinds = {str(x).lower() for x in (arch.get("input_modalities") or [])}
        modalities = {"vision": "image" in kinds, "video": "video" in kinds,
                      "audio": "audio" in kinds}
        if any(modalities[k] for k in ("vision", "video", "audio")):
            props["modalities"] = modalities
        note = ""                                    # what actually changed, for existing entries
        if existed:
            bits = []
            if props.get("context_length") != old_props.get("context_length"):
                bits.append(f"ctx {old_props.get('context_length')} -> {props.get('context_length')}")
            if props.get("modalities") != old_props.get("modalities"):
                bits.append("modalities updated")
            if bits:
                note = " (" + ", ".join(bits) + ")"

        # placeholder GGUF (backend folder) + picker link - unless the entry has a real model file
        gguf = entry.get("gguf")
        real = (isinstance(gguf, str) and Path(gguf).is_file()
                and not installer._placeholder_gguf(Path(gguf)))
        if real:
            if not dry:
                changed = True
            print(f"  {'updated' if existed else 'added  '} {name} -> {url}"
                  f" (props refreshed; the real gguf is untouched)")
            continue
        ph = backend_dir / (installer.link_base({"name": name}, prefix="") + ".gguf")
        folder = root / "strata" / name
        link = folder / (installer.link_base(entry) + ".gguf")
        if dry:
            print(f"  would {'update' if existed else 'add   '} {name} -> {url}{note}"
                  f"\n            placeholder {ph}\n            picker link {link}")
        else:
            if not ph.is_file():
                ph.write_bytes(wizard.GGUF_STUB)
            folder.mkdir(parents=True, exist_ok=True)
            installer.share_model(link, ph)
            entry["gguf"] = str(ph)
            changed = True
            print(f"  {'updated' if existed else 'added  '} {name} -> {url}{note}")

        # vision: link a family-matched projector when the entry has none recorded yet
        if not entry.get("mmproj") and (props.get("modalities") or {}).get("vision"):
            src = wizard.find_projector(root, name)
            if src is not None:
                tgt = folder / (src.name if src.name.startswith("mmproj") else "mmproj-" + src.name)
                print(f"    vision: family match {src} -> {tgt}")
                if not dry:
                    installer.share_model(tgt, src)
                    entry["mmproj"] = str(tgt)
            else:
                print(f"    {name}: the server reports vision, but no mmproj-*.gguf for it was found "
                      f"on this machine - set one with: config add-model --name {name} --mmproj <path>")

    # --prune: drop placeholder-only entries the server no longer serves (never match_all, never real files)
    if getattr(a, "prune", False):
        for entry in [x for x in models if isinstance(x, dict) and x.get("name") not in seen]:
            name = entry.get("name", "?")
            g = entry.get("gguf")
            if entry.get("match_all") or not isinstance(g, str) or not g:
                print(f"  prune: keeping {name} (match_all entries are never pruned)")
                continue
            if not installer._placeholder_gguf(Path(g)):
                print(f"  prune: keeping {name} - its gguf is a real file "
                      f"(remove it by hand, or with: config remove-model {name})")
                continue
            print(f"  pruned  {name} (the server no longer serves it)")
            models.remove(entry)
            changed = True
            if dry:
                continue
            try:
                Path(g).unlink()
            except OSError:
                pass
            folder = root / "strata" / name
            base = installer.link_base(entry)
            if folder.is_dir():          # only our own files go; anything else keeps the folder
                for f in folder.iterdir():
                    if f.is_file() and (f.name == base + ".gguf" or f.name.startswith("mmproj")):
                        try:
                            f.unlink()
                        except OSError:
                            pass
                try:
                    folder.rmdir()       # fails silently when foreign files remain
                except OSError:
                    pass

    if dry:
        print(f"\ndry run - nothing written ({url} serves {len(seen)} model(s))")
        return
    if not changed:
        print(f"\nnothing to change: {url} serves {', '.join(sorted(seen))} and bridge.json matches")
        return
    path.write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")   # no BOM
    print(f"\nsynced {len(seen)} model(s) from {url} into {path}")
    print('  next: restart LM Studio (backends are scanned at startup); for each NEW model run')
    print('        "lms runtime select" on the bridge alias, then load it from the "strata" folder.')


# --------------------------------------------------------------------------------------------- CLI

def add_parser(p) -> None:
    sub = p.add_subparsers(dest="config_cmd", required=True)

    v = sub.add_parser("validate", help="check JSON syntax + per-type rules (no PATH: this machine's "
                     "standard locations)")
    v.add_argument("paths", nargs="*", help="JSON file(s); default: the installed bridge.json, launch record, "
                   "manifest, LM Studio settings and Strata run configs")

    s = sub.add_parser("show", help="print one JSON file with its side label (SERVER/CLIENT)")
    s.add_argument("path")

    am = sub.add_parser("add-model", help="add or update a model entry in bridge.json (no hand-editing)")
    am.add_argument("--bridge", help="bridge.json to edit (default: the installed backend's)")
    am.add_argument("--name", required=True, help="the model name (matches the folder LM Studio loads from)")
    am.add_argument("--url", help="upstream address, e.g. http://192.168.1.50:8000")
    am.add_argument("--api-key", help="the upstream's api key")
    am.add_argument("--api-key-env", help="read the api key from this environment variable instead")
    am.add_argument("--gguf", help="the model file LM Studio loads (a remote entry may omit it)")
    am.add_argument("--mmproj", help="the vision projector file for this entry (an mmproj-*.gguf - "
                   "Bionic's image button keys off it sitting next to the picker GGUF, not the props)")
    am.add_argument("--kind", choices=["strata", "openai"], help="profile kind (default: strata, or openai "
                   "with --match-all)")
    am.add_argument("--match-all", action="store_true", help="catch every model not otherwise listed")
    am.add_argument("--protected", action="store_true", help="never stop/swap this upstream (FR-10)")
    am.add_argument("--unmanaged", action="store_true", help="drop any start recipe (remote-only entry)")
    am.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="set any field, e.g. --set props.context_length=8192 (repeatable; VALUE is JSON "
                         "or a string)")

    rm = sub.add_parser("remove-model", help="remove a model entry from bridge.json")
    rm.add_argument("name")
    rm.add_argument("--bridge", help="bridge.json to edit (default: the installed backend's)")

    ch = sub.add_parser("checklist", help="the setup guide, split by machine (Strata server vs LM Studio "
                       "/ Bionic client)")
    ch.add_argument("--side", choices=["all", "server", "client"], default="all")

    pr = sub.add_parser("probe", help="ask an upstream which model it serves (/health + /v1/models)")
    pr.add_argument("url", help="e.g. http://127.0.0.1:18500 or http://<server>:<port>")
    pr.add_argument("--api-key", help="the upstream's api key, if it has one")
    pr.add_argument("--timeout", type=float, default=5.0, help="seconds per request (default 5)")

    sy = sub.add_parser("sync", help="register everything the upstream is currently serving "
                       "(entries + placeholders + picker links + vision projectors) - no wizard")
    sy.add_argument("--bridge", help="bridge.json to edit (default: the installed backend's)")
    sy.add_argument("--url", help="upstream address (default: the first entry's url)")
    sy.add_argument("--api-key", help="the upstream's api key (default: the entry's)")
    sy.add_argument("--prune", action="store_true", help="also remove placeholder-only entries the "
                   "server no longer serves")
    sy.add_argument("--dry-run", action="store_true", help="show the plan; write nothing")
    sy.add_argument("--timeout", type=float, default=8.0, help="seconds for the probe (default 8)")


def run(a) -> None:
    {"validate": cmd_validate, "show": cmd_show, "add-model": cmd_add_model,
     "remove-model": cmd_remove_model, "checklist": cmd_checklist, "probe": cmd_probe,
     "sync": cmd_sync}[a.config_cmd](a)