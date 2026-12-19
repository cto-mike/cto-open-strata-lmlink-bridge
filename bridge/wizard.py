"""wizard.py: guided setup for the Strata bridge - questions instead of commands.

For users who would rather answer a few questions than remember invocations. Everything the
wizard does, it does through the same code paths as the scripts (bridge.installer install,
the probe in TROUBLESHOOTING): the wizard only decides WHICH answers to give them.

    .\\wizard.ps1                       # Windows: right-click -> Run with PowerShell
    python wizard.py                    # any platform (macOS/Linux: python3 wizard.py)
    python -m bridge.wizard [options]

Two situations, detected from what is on this machine:
  * Strata's run configs are here (the standard case) -> the regular install, as install.ps1.
  * They are not (split host) -> the wizard asks for the server's address, port and api key,
    probes the server and offers the model names it serves, asks where the GGUF is (or installs
    the backend only, --no-models), writes the stand-in run config TROUBLESHOOTING.md documents,
    installs, and verifies with a probe.

After a successful install the wizard offers to run `lms runtime select` for you (without it LM
Studio hands the strata GGUF to the native llama.cpp engine, which cannot read every
architecture) and saves a **known-good record** of the configuration that worked - a split-host
address + key you typed once can be reloaded from a list instead of re-typed.

Options (anything else is passed through to `install`, e.g. --manage, --select, --fallback):
    --lmstudio-home DIR   LM Studio's folder (default $LMS_LMSTUDIO_HOME or ~/.lmstudio)
    --instances DIR       Windows: Strata's instances folder (detection only)
    --strata-dir DIR      the Strata folder (detection only; Linux)
    --standin PATH        where the split-host stand-in run config is written
                          (default client-model.json in the current folder)
"""
import json
import os
import re
import subprocess
import sys
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from . import config, installer


# --------------------------------------------------------------------------------------------- detection

def lms_home(arg: str | None) -> Path:
    """installer.lms_home's resolution, without its exit: the wizard reports, install decides."""
    return Path(arg or os.environ.get("LMS_LMSTUDIO_HOME") or Path.home() / ".lmstudio").expanduser()


def find_runtime(home: Path) -> str | None:
    """A llama.cpp backend the bridge could borrow libraries from (fallback_backend's check,
    without the exit), by manifest - or None."""
    b = installer.backends(home)
    if not b.is_dir():
        return None
    for d in sorted(b.iterdir()):
        try:
            m = json.loads((d / "backend-manifest.json").read_text())
        except (OSError, ValueError):
            continue
        if (m.get("engine") == "llama.cpp" and m.get("engine_protocol_server", {}).get("runtime_kind")
                == "llama-server" and (d / installer.SERVER_EXE).is_file()):
            return d.name
    return None


def find_run_configs(instances: str | None = None, strata_dir: str | None = None) -> list[Path]:
    """Strata's run configs on this machine - run_configs' discovery + filter, without its exit:
    Windows: the instances folder; Linux: strata-*.json in the Strata folder."""
    if installer.IS_WINDOWS:
        d = Path(instances or os.environ.get("STRATA_INSTANCES_DIR")
                 or Path.home() / ".strata" / "data" / "native-instances")
        files = sorted(d.glob("*.json")) if d.is_dir() else []
    else:
        s = Path(strata_dir or os.environ.get("STRATA_DIR") or Path.home() / "Strata")
        files = sorted(s.glob("strata-*.json")) if s.is_dir() else []
    out = []
    for f in files:
        try:
            c = json.loads(f.read_text(encoding="utf-8-sig"))     # tolerate a BOM, as run_configs does
        except (OSError, ValueError):
            continue
        if c.get("model_name") and "--native" in (c.get("args") or []):
            out.append(f)
    return out


def newest_run_config(configs: list[Path]) -> Path | None:
    """The config Strata wrote most recently - on a shared port that is the live instance's, so it
    is the one whose model_name and api_key describe what Strata is serving right now."""
    try:
        return max(configs, key=lambda f: (f.stat().st_mtime, f.name))
    except OSError:
        return None


def config_model_name(f: Path) -> str:
    try:
        return json.loads(f.read_text(encoding="utf-8-sig")).get("model_name") or ""
    except (OSError, ValueError):
        return ""


# --------------------------------------------------------------------------------------------- stand-in config

def build_standin(model_name: str, host: str, port: int, api_key: str | None, gguf: Path,
                  serves: str | None = None, context_length: int | None = None,
                  modalities: dict | None = None, url: str | None = None) -> dict:
    """The minimal stand-in run config TROUBLESHOOTING.md documents; `install --config` accepts it.
    `host` must be the server's REAL address (the installer rewrites 0.0.0.0 to 127.0.0.1, a
    same-machine convenience that would point a split host at itself). `url`: a full upstream URL
    (scheme included) - Cloudflare/Pangolin tunnels are https and carry no plain host/port; when
    given it wins over host/port and the installer keeps it as the entry's url.
    `serves`: the id the upstream actually serves when the picker name is a rename - install keeps
    it in bridge.json so the bridge matches the entry against the served id, not the display name.
    `context_length`: the window the upstream reports for the model - install keeps it as the
    entry's `props.context_length`, which the bridge advertises through its synthesized /props
    when the upstream has none (without it the advertised window is the 4096 fallback and
    Bionic refuses longer chats: TROUBLESHOOTING "Not enough context space").
    `modalities`: {"vision": bool, ...} the upstream's architecture reports - kept as
    `props.modalities`; the bridge merges entry modalities over its {"vision": false, ...}
    defaults, so this is what makes Bionic show the vision (image) capability."""
    d = {"model_name": model_name}
    if url:
        d["url"] = url
    else:
        d["host"] = host
        d["port"] = port
    d["api_key"] = api_key or None
    d["args"] = ["--native", str(gguf)]
    if serves:
        d["serves"] = serves
    props = {}
    if context_length:
        props["context_length"] = int(context_length)
    if modalities:
        props["modalities"] = dict(modalities)
    if props:
        d["props"] = props
    return d


# --------------------------------------------------------------------------------------------- probe

Probe = namedtuple("Probe", "reachable health ids err status ctx mods", defaults=(None,))


def probe_server(url: str, api_key: str | None = None, timeout: float = 8.0) -> Probe:
    """Probe an OpenAI-compatible server; never raises.

    Returns Probe(reachable, health, ids, err, status, ctx, mods):
      reachable - any HTTP answer (even 4xx/5xx) proves the server is there; only
                  connection-level failures (timeout / refused / DNS) mean unreachable.
      health    - parsed /health body, when that endpoint exists (optional on some builds:
                  a 404 here is NOT "unreachable").
      ids       - model ids from /v1/models, when it answered with a parseable list.
      err       - connection-level failure message (only meaningful when unreachable).
      status    - HTTP status of the /v1/models answer (200, 401, ...), else None.
      ctx       - the context_length all listed models agree on (an int), else None: Strata's
                  /v1/models reports it per model, and the wizard records it as the entry's
                  props.context_length so the bridge's synthesized /props advertises the real
                  window instead of the 4096 fallback (Bionic refuses chats over that).
      mods      - {"vision", "video", "audio"} booleans from the models' architecture
                  .input_modalities, else None: recorded as the entry's props.modalities, which
                  the bridge merges over its vision:false defaults (without it Bionic hides the
                  image capability the model actually has). Only reported when the listed models
                  agree and at least one non-text modality is present.

    Deliberately gentler than `config probe` (configtool.cmd_probe): the wizard asks questions,
    it does not exit - an unreachable server is a warning here, a failure there."""
    url = config.normalize_url(url)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def fetch(path):
        """(body, HTTPError, connection-error): distinguishes an answer from no answer."""
        try:
            with urlopen(Request(url + path, headers=headers), timeout=timeout) as r:
                return r.read(), None, None
        except HTTPError as e:
            return None, e, None
        except (OSError, ValueError) as e:
            return None, None, e

    body, h_err, h_conn = fetch("/health")
    health = None
    if body is not None:
        try:
            health = json.loads(body)
        except ValueError:
            pass
    body, m_err, m_conn = fetch("/v1/models")
    ids, ctx, mods, status = None, None, None, None
    if body is not None:
        try:
            data = json.loads(body).get("data", [])
            ids = [x.get("id") for x in data if isinstance(x, dict)]
            ctxs = {x["context_length"] for x in data if isinstance(x, dict)
                    and isinstance(x.get("context_length"), int)}
            if len(ctxs) == 1:
                ctx = ctxs.pop()
            # architecture.input_modalities, e.g. ["text", "image"] -> vision; only when the
            # models that report it agree, and only when something beyond text is present
            # (text-only models match the bridge's defaults - nothing to record).
            mod_sets = {frozenset(x["architecture"]["input_modalities"]) for x in data
                        if isinstance(x, dict) and isinstance(x.get("architecture"), dict)
                        and isinstance(x["architecture"].get("input_modalities"), list)}
            if len(mod_sets) == 1:
                ins = mod_sets.pop()
                cand = {"vision": "image" in ins, "video": "video" in ins, "audio": "audio" in ins}
                mods = cand if any(cand.values()) else None
        except (ValueError, KeyError, TypeError):
            pass
        status = 200
    elif m_err is not None:
        status = m_err.code
    reachable = body is not None or h_err is not None or m_err is not None
    err = f"health: {h_conn or m_conn}" if not reachable else None
    return Probe(reachable, health, ids, err, status, ctx, mods)


def notice_after_install(home: Path) -> None:
    """Same-machine sanity check, so a model switch in Strata never looks like a mysterious crash.
    Strata runs one model per port and rotates its api key when it switches: right after a switch
    the registry can lag (stale key) or the entry can name a model Strata no longer serves. Both
    fail in LM Studio with cryptic errors ('exited before becoming healthy', an auth rejection),
    so check what upstream actually serves now and say it in plain words (TROUBLESHOOTING.md)."""
    try:
        reg = json.loads((installer.dest_dir(home) / "bridge.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    for m in reg.get("models", []):
        url, name = m.get("url"), m.get("name")
        if not url:
            continue
        p = probe_server(url, m.get("api_key"))
        if p.status in (401, 403, 405):
            print(f"\n  note: {url} rejected the registered api key (stale?). Re-run this wizard "
                  f"(or install.ps1) to refresh it from Strata's run config; see TROUBLESHOOTING.md.")
        elif not p.reachable:
            print(f"\n  note: could not reach {url} ({p.err}). The entry will load once Strata is "
                  f"running and serving '{name}'.")
        elif p.ids and (m.get("serves") or name) not in p.ids:
            print(f"\n  note: {url} currently serves {', '.join(p.ids)}, not "
                  f"'{m.get('serves') or name}'. Strata runs one "
                  f"model per port: switch Strata back to '{m.get('serves') or name}', or let it settle on the new model, "
                  f"re-run this wizard, then restart LM Studio. Loading '{name}' until then fails by "
                  f"design - the bridge gives up, see TROUBLESHOOTING.md.")


# --------------------------------------------------------------------------------------------- runtime selection

def runtime_select_command(home: Path) -> str:
    """The one command LM Studio needs to load strata GGUFs through the bridge (D9 keeps the
    installer from running it on its own; the wizard's question is the explicit opt-in)."""
    return f"lms runtime select {installer.as_alias(installer.dest_dir(home).name)}"


def copy_to_clipboard(text: str) -> bool:
    """Best-effort clipboard copy, so the lms command can be pasted anywhere."""
    data = text.encode("utf-8")
    try:
        if installer.IS_WINDOWS:
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard"],
                           input=data, check=True)
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=data, check=True)
        else:
            for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
                try:
                    subprocess.run(cmd, input=data, check=True)
                    return True
                except (OSError, subprocess.CalledProcessError):
                    continue
            return False
        return True
    except (OSError, subprocess.CalledProcessError):
        return False


def spawn_powershell_window(command: str) -> bool:
    """Windows: open a window showing the command, ready to select-copy-paste."""
    try:
        subprocess.Popen(["powershell", "-NoExit", "-Command",
                          f"Write-Host 'Copy-paste this command into any terminal that has lms:';"
                          f" Write-Host '{command}'; Read-Host 'press Enter to close'"])
        return True
    except OSError:
        return False


def offer_runtime_select(home: Path, input_fn=input) -> None:
    """Run `lms runtime select` for the user. Without a selection LM Studio loads the strata
    GGUF with its native llama.cpp engine, which cannot read every model architecture
    ('check_tensor_dims ... not found') - the error users see when this step is forgotten."""
    dest = installer.dest_dir(home)
    if not dest.is_dir():
        return
    if installer.selected_gguf(home) == dest.name:
        print("\n  Strata is already LM Studio's selected engine - nothing to do.")
        return
    print("\n  Without a runtime selection, LM Studio loads the strata GGUF with its native")
    print("  llama.cpp engine, which cannot read every model architecture.")
    if _ask("Make Strata LM Studio's default engine (lms runtime select)?", default="Y",
            input_fn=input_fn).lower() not in ("y", "yes", ""):
        print(f"  skipped - to do it later:  {runtime_select_command(home)}")
        return
    alias = installer.as_alias(dest.name)
    try:
        installer.lms(installer.lms_exe(home, None), "runtime", "select", alias)
        print("  selected. Restart LM Studio to pick it up.")
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"  could not run lms here ({e}). The command, copied for you:")
        cmd = runtime_select_command(home)
        print(f"    {cmd}" + ("   (on the clipboard)" if copy_to_clipboard(cmd) else ""))
        if installer.IS_WINDOWS and spawn_powershell_window(cmd):
            print("    (a PowerShell window is open with the command, ready to copy)")


# --------------------------------------------------------------------------------------------- vision projector

def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^0-9a-z]+", text.lower()) if t}


def find_projector(root: Path, model_id: str) -> Path | None:
    """Look for an mmproj-*.gguf on this machine that looks like it belongs to this model family:
    the file's folder name must contain the model's first token and share at least two more
    ('qwen4-35b-a3b-gsq-...' matches Qwen4-35B-A3B-GGUF; 'Inkling-2-Mini-GGUF' matches
    'inkling-2-mini-...'). A projector from a DIFFERENT family loads or misbehaves silently, so
    the match is deliberately conservative - returning None is a fine answer."""
    toks = [t for t in re.split(r"[^0-9a-z]+", model_id.lower()) if t]
    if not toks:
        return None
    want = set(toks)
    best, best_score = None, 0
    try:
        cands = list(root.rglob("mmproj*.gguf"))
    except OSError:
        return None
    for c in cands:
        parent = _tokens(str(c.parent))
        if toks[0] not in parent or "strata" in parent:   # the picker folder's own copy is already in place
            continue
        score = len(want & parent)
        if score > best_score:
            best, best_score = c, score
    return best if best_score >= 3 else None


def record_projector(home: Path, name: str, src: Path) -> bool:
    """Link a projector file into the model's picker folder and record it in bridge.json - the
    self-contained setup the installer expects: a re-install keeps working even if the original
    folder moves. Returns True when the entry was found and updated."""
    for d in installer.our_backends(home):
        cfg_path = d / "bridge.json"
        c = installer.read_json(cfg_path)
        entry = next((m for m in c.get("models", [])
                      if isinstance(m, dict) and m.get("name") == name), None)
        if entry is None:
            continue
        folder = installer.models_root(home) / "strata" / name
        folder.mkdir(parents=True, exist_ok=True)
        tgt = folder / (src.name if src.name.startswith("mmproj") else "mmproj-" + src.name)
        installer.share_model(tgt, src)
        entry["mmproj"] = str(tgt)
        cfg_path.write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return True
    return False


def ask_projector_override(home: Path, name: str, input_fn=input) -> bool:
    """The wizard's explicit answer to 'which projector file?': a full path, or a bare file name
    to search for under LM Studio's models folder. Enter skips - the conservative auto-lookup in
    offer_projector_link still gets its chance. Returns True when one was recorded."""
    spec = _ask("Vision projector file - full path, or a file name to search for "
                "(Enter = auto-lookup / skip)", input_fn=input_fn)
    if not spec.strip():
        return False
    p = Path(spec.strip()).expanduser()
    if not p.is_file():
        hits = [q for q in installer.models_root(home).rglob(p.name) if q.is_file()]
        if len(hits) == 1:
            p = hits[0]
        else:
            print(f"    {p.name}: {len(hits)} matches on this machine" if hits
                  else f"    {p} not found")
            print("    skipping the override - the auto-lookup below still gets a chance.")
            return False
    if record_projector(home, name, p):
        print(f"  recorded: {p} - reload the model in LM Studio; Bionic should now offer images.")
        return True
    print("    no registry entry for this model - nothing recorded.")
    return False


def find_projector_for_entry(root: Path, entry: dict, name: str) -> Path | None:
    """find_projector over the names this entry is known by, most authoritative first: the id the
    server actually serves, then the registered name. A display name carrying a prefix the family
    folders do not know ('ambassador-qwen4-...') must not hide the model's family from the match -
    the served id ('qwen4-35b-a3b-ud-q4_k_xl') does (2026-12-18 live run: the auto-lookup asked
    for the wrong first token and found nothing although the projector was on the machine)."""
    for cand in (entry.get("serves"), name):
        if isinstance(cand, str) and cand:
            src = find_projector(root, cand)
            if src is not None:
                return src
    return None


def offer_projector_link(home: Path, name: str, input_fn=input) -> None:
    """The remote model advertises vision but the entry records no projector: Bionic keys its
    image button off an mmproj-*.gguf file next to the picker GGUF, not off the props. Find a
    family match on this machine and offer the self-contained setup the installer expects - link
    it into strata/<name>/ and record THAT copy, so a re-install keeps working even if the
    original folder moves."""
    cfg_path = cfg = entry = None
    for d in installer.our_backends(home):
        c = installer.read_json(d / "bridge.json")
        e = next((m for m in c.get("models", [])
                  if isinstance(m, dict) and m.get("name") == name), None)
        if e is not None:
            cfg_path, cfg, entry = d / "bridge.json", c, e
            break
    if entry is None or entry.get("mmproj"):
        return
    if not (((entry.get("props") or {}).get("modalities") or {}).get("vision")):
        return
    root = installer.models_root(home)
    folder = root / "strata" / name
    if not folder.is_dir():
        return
    src = find_projector_for_entry(root, entry, name)
    if src is None:
        print("\n  The model advertises vision, but no projector file for it was found on this")
        print("  machine. Bionic will not offer an image option until an mmproj-*.gguf sits next")
        print("  to the picker GGUF - copy one in, then record it (TROUBLESHOOTING.md, the")
        print("  'vision (image input) not offered' section).")
        return
    print("\n  The model advertises vision. Bionic's image button keys off an mmproj-*.gguf")
    print("  next to the picker GGUF (not the props). A family match on this machine:")
    print(f"    {src}")
    if _ask("Link it into the model's folder and record it?", default="Y",
            input_fn=input_fn).lower() not in ("y", "yes", ""):
        print("  skipped - TROUBLESHOOTING.md 'vision (image input) not offered' shows how later.")
        return
    if record_projector(home, name, src):
        print("  recorded. Reload the model in LM Studio - Bionic should now offer images.")


# --------------------------------------------------------------------------------------------- known-good configs

def known_good_dir(home: Path) -> Path:
    """Where the wizard keeps snapshots of configurations that worked. Lives beside the backends
    folder (not inside a versioned backend), so records survive runtime upgrades."""
    return installer.dest_dir(home).parent / "strata-bridge-known-good"


def registry_model_names(home: Path) -> list[str]:
    try:
        reg = json.loads((installer.dest_dir(home) / "bridge.json").read_text(encoding="utf-8-sig"))
        return [m.get("name", "") for m in reg.get("models", [])]
    except (OSError, ValueError):
        return []


def save_known_good(home: Path, profile: dict) -> Path | None:
    """Snapshot a configuration that installed cleanly. Second + microsecond in the name keeps two
    saves in the same second apart; if the clock is coarse enough that they land on the same tick,
    the microsecond part is bumped until the name is free - so records are never overwritten and
    the names still sort newest-first."""
    d = known_good_dir(home)
    try:
        d.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        stamp, micro = f"{now:%Y%m%dT%H%M%S}", now.microsecond
        p = d / f"{stamp}-{micro:06d}.json"
        while p.exists():
            micro += 1
            p = d / f"{stamp}-{micro:06d}.json"
        p.write_text(json.dumps({"saved_at": now.astimezone().isoformat(timespec="seconds"),
                                 **profile}, indent=2) + "\n", encoding="utf-8")
        return p
    except OSError:
        return None


def list_known_goods(home: Path) -> list[tuple[Path, dict]]:
    """Saved configurations, newest first."""
    d = known_good_dir(home)
    if not d.is_dir():
        return []
    out = []
    for f in d.glob("*.json"):
        try:
            out.append((f, json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda t: (t[1].get("saved_at", ""), t[0].name), reverse=True)


def describe_good(prof: dict) -> str:
    if prof.get("kind") == "split-host":
        model = prof.get("model") or "(backend only)"
        if prof.get("model") and not prof.get("gguf"):
            model += "  [no local file: restores the backend only, registers no model]"
        return (f"{prof.get('saved_at', '?')}  split-host  {prof.get('url', '?')}"
                f"  model: {model}")
    return (f"{prof.get('saved_at', '?')}  same-machine  models: "
            f"{', '.join(prof.get('models', [])) or '(none)'}")


# --------------------------------------------------------------------------------------------- questions

def _ask(prompt: str, default: str | None = None, required: bool = False, input_fn=input) -> str:
    while True:
        text = input_fn(f"  {prompt} [{default}]: " if default else f"  {prompt}: ").strip()
        if text:
            return text
        if default:
            return default
        if required:
            print("    (a value is required)")
            continue
        return ""


def _ask_key(prompt: str, input_fn=input) -> str:
    """Hidden input (the key should not scroll by in plain sight), but a paste you cannot confirm
    is a paste you cannot trust: print a fingerprint - length plus first/last two chars - so the
    user can verify CTRL-V / right-click landed without revealing the key."""
    hint = "Enter if the server has none; hidden, paste works, fingerprint shown after"
    if sys.stdin.isatty():
        import getpass
        key = getpass.getpass(f"  {prompt} ({hint}): ").strip()
    else:
        key = input_fn(f"  {prompt} ({hint}): ").strip()
    if key:
        fp = f"{key[:2]}...{key[-2:]}" if len(key) > 6 else "*" * len(key)
        print(f"  key received: {len(key)} characters ({fp})")
    else:
        print("  no key entered - proceeding without one")
    return key


def _offer_serves(name: str, ids, input_fn=input) -> str | None:
    """When the picker name differs from what the server actually serves (a split-host rename for
    Bionic), offer to record the served id as "serves": install keeps it in bridge.json and the
    bridge then matches the entry against the served id instead of the display name. Without it
    the load fails with a wrong-model give-up (2026-12-16 live test: entry pc2-inkling-2-mini-sq-20
    vs served inkling-2-mini-sq-20)."""
    served = [str(i) for i in (ids or [])]
    if not served or name in served:
        return None
    if len(served) == 1:
        a = _ask(f'The server serves "{served[0]}", not "{name}". Record that mapping '
                 f'(written as "serves" so the bridge matches them)?',
                 default="Y", input_fn=input_fn)
        return served[0] if a.strip().lower() in ("y", "yes", "") else None
    print(f"\n  The server serves several models: {', '.join(served)}")
    a = _ask(f'Which one should "{name}" use? (Enter for none - loading then fails by design)',
             input_fn=input_fn)
    for i, s in enumerate(served, 1):
        if a == str(i):
            return s
    return None


# --------------------------------------------------------------------------------------------- placeholder GGUF

# The smallest *structurally valid* GGUF: magic + version 3 + zero tensors + zero metadata KVs.
# The bridge never reads a model file's contents - it proxies inference upstream and matches the
# loaded file's PATH against bridge.json - so the local file exists only for LM Studio to index.
# A real header keeps the stub harmless if anything ever sniffs it.
GGUF_STUB = b"GGUF" + (3).to_bytes(4, "little") + (0).to_bytes(8, "little") + (0).to_bytes(8, "little")


def placeholder_path(home: Path, name: str) -> Path:
    """Where a generated placeholder lives: the bridge's working directory (where bridge.json and
    the engine live), named after the model. The picker name comes from the linked copy in LM
    Studio's model store (link_base), never from this file - so no cslb- prefix here; the prefix
    is applied when the picker link is made."""
    return installer.dest_dir(home) / (installer.link_base({"name": name}, prefix="") + ".gguf")


def make_placeholder(home: Path, name: str) -> Path | None:
    """Create the placeholder GGUF; an existing file at the path is reused (idempotent)."""
    p = placeholder_path(home, name)
    if p.is_file():
        print(f"  reusing the existing placeholder: {p}")
        return p
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(GGUF_STUB)
    except OSError as e:
        print(f"    could not write {p} ({e})")
        return None
    print(f"  wrote placeholder: {p} ({len(GGUF_STUB)} bytes)")
    return p


def offer_placeholder(home: Path, name: str, input_fn=input) -> Path | None:
    """The no-GGUF branch: LM Studio lists only the models it has indexed, and index entries come
    from files - but the bridge never reads the file's contents, so a generated placeholder is
    enough to get the picker entry. Returns the placeholder path, or None when the user wants
    backend-only instead."""
    if not name:
        return None
    print("""
  No model file given. The bridge never reads the local file's contents - inference is proxied
  to the server and the file's PATH is only the match key - but LM Studio lists just the models
  it has indexed, and index entries come from files. So *some* file has to exist here, and a
  tiny placeholder works:""")
    print(f"    {placeholder_path(home, name)}")
    if _ask("Create it and register the model?", default="Y", input_fn=input_fn).lower() in ("y", "yes", ""):
        return make_placeholder(home, name)
    return None


# --------------------------------------------------------------------------------------------- the flow

BANNER = """
Strata bridge - guided setup
============================
This wizard installs the Strata bridge backend into LM Studio. It detects what is on this
machine and asks for what it cannot know; at the end it prints what to do in LM Studio.
Nothing is changed until you answer the questions.
"""


def run_same_machine(home: Path, passthrough: list[str], fwd: list[str]) -> tuple[int, None]:
    print("""
Strata's run configs are on this machine - the standard case. Proceeding with the regular
install (the same job install.ps1 does). Advanced users: re-run with --manage to let the bridge
start/stop Strata itself, or --select to make Strata LM Studio's default engine.""")
    # fwd: the detection flags (--instances/--strata-dir), so install reads the SAME configs
    # the wizard detected - never the user's default folder by accident.
    rc = installer.main(["install", "--lmstudio-home", str(home), *fwd, *passthrough])
    notice_after_install(home)
    if rc == 0:
        names = registry_model_names(home)
        p = save_known_good(home, {"kind": "same-machine", "models": names,
                                   "runtime": installer.as_alias(installer.dest_dir(home).name)})
        if p:
            print(f"\n  saved a known-good record: {p.name} ({', '.join(names) or 'no models'}) - "
                  f"the wizard offers it next time.")
    return rc, None


def run_split_host(home: Path, standin: Path, passthrough: list[str], fwd: list[str],
                   input_fn=input) -> tuple[int, str | None]:
    """Returns (exit code, the server's url for the closing hint)."""
    print("""
No Strata run configs found on this machine: this looks like a SPLIT HOST - Strata runs on
another computer, and LM Studio here talks to it over the network. The wizard needs four things:
the server's address, its port, its api key, and where the model file (GGUF) is on THIS machine
(LM Studio only exposes models it has indexed; the bridge itself never reads the file).""")
    host = _ask("Strata server address (the machine Strata runs on, e.g. 192.168.1.50 - or a full\n"
                "     https:// URL for a Cloudflare/Pangolin tunnel)", required=True, input_fn=input_fn)
    tunnel_url = None                       # set only when the answer was a full URL (a tunnel)
    if "://" in host:
        # A tunnel url: scheme + host (+ optional port/path); no plain port question. A trailing
        # /v1 Strata's UI shows is dropped - the bridge appends the API paths itself.
        url = config.normalize_url(host)
        port = urlsplit(url).port or (443 if url.startswith("https") else 80)
        host = urlsplit(url).hostname or host
        tunnel_url = url
    else:
        while True:
            port_text = _ask("Port", default="18500", input_fn=input_fn)
            try:
                port = int(port_text)
                if 0 < port < 65536:
                    break
            except ValueError:
                pass
            print("    (a number between 1 and 65535)")
        url = f"http://{host}:{port}"
    key = _ask_key("API key", input_fn)

    p = probe_server(url, key or None)
    if p.ids is not None:
        print(f"\n  {url} answers." + (" Served models: " + ", ".join(str(i) for i in p.ids)
                                      if p.ids else " (no models listed)"))
        recorded = []
        if p.ctx:
            recorded.append(f"context_length={p.ctx}")
        if p.mods:
            recorded.append("modalities=" + "+".join(k for k in ("vision", "video", "audio")
                                                      if p.mods.get(k)))
        if recorded:
            print("  records: " + ", ".join(recorded) +
                  " (entry props - the bridge advertises them to LM Studio and Bionic)")
        if p.mods and p.mods.get("vision"):
            print("  note: LM Studio's image-upload button keys off an mmproj-*.gguf file next to the")
            print("        picker GGUF, not the props. If Bionic offers no image option, link the model's")
            print("        projector file into its strata/<name> folder and record it (see TROUBLESHOOTING")
            print("        'vision (image input) not offered').")
    elif p.status in (401, 403, 405):
        print(f"\n  {url} answered but rejected the api key (HTTP {p.status}): the server IS "
              f"reachable - the key is stale, wrong, or the server expects a different one. Get the")
        print("  current key from the server admin, then re-run the wizard.")
    elif not p.reachable:
        print(f"\n  could not reach {url} ({p.err})")
        if "timed out" in (p.err or ""):
            print("  no answer within the timeout: the server may still be starting, or Strata may be")
            print("  loading a model (its HTTP layer can be unresponsive during a large load).")
        else:
            print("  nothing answered on that port: check that Strata is running on that machine and")
            print("  that the port/firewall allows it.")
        print("  The bridge waits for upstream at load time, so you can still install now and start")
        print("  the server later (TROUBLESHOOTING.md: 'upstream not reachable').")
    else:
        print(f"\n  {url} answered (HTTP {p.status}) but has no model list - check that this is the")
        print("  Strata OpenAI-compatible port.")
    default_name = str(p.ids[0]) if p.ids else None
    name = _ask("Model name to register (what LM Studio and Bionic will show)",
                default=default_name, required=default_name is None, input_fn=input_fn)
    serves = _offer_serves(name, p.ids, input_fn)

    gguf_arg = _ask("Path to the model file (GGUF) on THIS machine (Enter for a placeholder)",
                    input_fn=input_fn)
    gguf = Path(gguf_arg).expanduser() if gguf_arg else None
    while gguf is not None and not gguf.is_file():
        print(f"    {gguf} not found.")
        gguf_arg = _ask("Path to the model file (GGUF) on THIS machine (Enter for a placeholder)",
                        input_fn=input_fn)
        gguf = Path(gguf_arg).expanduser() if gguf_arg else None

    if gguf is None:
        gguf = offer_placeholder(home, name, input_fn)
    if gguf is None:
        print("""
  No model file: installing the BACKEND ONLY (--no-models) - the runtime installs, but no model
  is registered: LM Studio will not list it and Bionic will not see it. To add the model later,
  either re-run this wizard once the GGUF is on this machine, or copy it into LM Studio's models
  folder under models\\strata\\<name>\\ and register it with:
    .\\config.ps1 add-model --name <model> --url %s%s""" % (url, f" --api-key <key>" if key else ""))
    ctx_now = p.ctx                       # p is reused below for the saved record
    mods_now = p.mods
    rc = install_split_values(home, host, port, key or None, name, gguf, standin, passthrough, fwd,
                              serves, ctx_now, mods_now, url=tunnel_url)
    if rc == 0:
        p = save_known_good(home, {"kind": "split-host", "url": url, "host": host, "port": port,
                                   "api_key": key or None, "model": name, "serves": serves,
                                   "context_length": ctx_now, "modalities": mods_now,
                                   "gguf": str(gguf) if gguf else None})
        if p:
            print(f"\n  saved a known-good record: {p.name} - the wizard offers it for a "
                  f"one-keystroke reload next time.")
        # vision advertised? an explicit override first (path or file name); the conservative
        # auto-lookup still runs as a fallback - it returns early once a projector is recorded.
        if mods_now and mods_now.get("vision"):
            ask_projector_override(home, name, input_fn)
        offer_projector_link(home, name, input_fn)     # vision advertised but no projector recorded?
    return rc, url


def install_split_values(home: Path, host: str, port: int, key: str | None, name: str,
                         gguf: Path | None, standin: Path, passthrough: list[str],
                         fwd: list[str], serves: str | None = None,
                         context_length: int | None = None,
                         modalities: dict | None = None, url: str | None = None) -> int:
    """Install a split-host entry from already-answered values (no questions in here).
    `url`: a full upstream URL (https tunnels) - wins over host/port in the stand-in."""
    if gguf is None:
        return installer.main(["install", "--no-models", "--lmstudio-home", str(home),
                               *fwd, *passthrough])
    standin.write_text(json.dumps(build_standin(name, host, port, key, gguf, serves,
                                                context_length, modalities, url),
                                  indent=2) + "\n",
                       encoding="utf-8")
    print(f"\n  wrote {standin} - the stand-in run config (keep it: re-running `install --config` "
          f"with it updates the entry without the questions)")
    return installer.main(["install", "--config", str(standin), "--lmstudio-home", str(home),
                           *fwd, *passthrough])


def install_saved_split(home: Path, prof: dict, standin: Path, passthrough: list[str],
                        fwd: list[str]) -> tuple[int, str | None]:
    """Reload a saved split-host configuration without the questions: probe first (the key may be
    stale, the server may serve something else now), then install from the saved values."""
    url = prof.get("url") or None
    probed_ctx, probed_mods = None, None
    if url:
        p = probe_server(url, prof.get("api_key") or None)
        probed_ctx, probed_mods = p.ctx, p.mods
        if p.status in (401, 403, 405):
            print(f"\n  probe: {url} answered but rejected the saved api key (stale?) - installing "
                  f"anyway; refresh the key by re-running the wizard on the server machine.")
        elif not p.reachable:
            print(f"\n  probe: could not reach {url} ({p.err}) - installing anyway; the entry loads "
                  f"once the server is running (TROUBLESHOOTING.md: 'upstream not reachable').")
        elif p.ids and (wanted := prof.get("serves") or prof.get("model")) and \
                str(wanted) not in [str(i) for i in p.ids]:
            print(f"\n  probe: {url} now serves {', '.join(str(i) for i in p.ids)}, not "
                  f"'{wanted}'. Loading fails by design until it is switched back.")
    gguf = Path(prof["gguf"]).expanduser() if prof.get("gguf") else None
    if gguf is not None and not gguf.is_file():
        print(f"\n  the saved GGUF path {gguf} is gone - installing the backend only.")
        gguf = None
    rc = install_split_values(home, prof.get("host") or "127.0.0.1", int(prof.get("port") or 18500),
                              prof.get("api_key"), prof.get("model") or "", gguf,
                              standin, passthrough, fwd, prof.get("serves"),
                              prof.get("context_length") or probed_ctx,
                              prof.get("modalities") or probed_mods, url=url)
    return rc, url


def closing(url: str | None) -> None:
    print(f"""
Done. Next steps:
  1. Restart LM Studio (backends are scanned at startup).
  2. Load the model from the "strata" folder; Bionic connects through LM Link.
""" + (f"  Verify any time:  .\\config.ps1 probe {url} --api-key <key>\n" if url else "")
      + "  Full guide: .\\config.ps1 checklist   |   problems: TROUBLESHOOTING.md")


def main(argv: list[str] | None = None, input_fn=input) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="wizard", description="Guided setup for the Strata bridge: "
                             "asks questions, then installs through the regular code paths.")
    ap.add_argument("--lmstudio-home", help="LM Studio's folder (default $LMS_LMSTUDIO_HOME or ~/.lmstudio)")
    ap.add_argument("--instances", help="Windows: Strata's instances folder (detection only)")
    ap.add_argument("--strata-dir", help="the Strata folder (detection only; Linux)")
    ap.add_argument("--standin", default="client-model.json",
                    help="where the split-host stand-in run config is written (default: "
                         "client-model.json in the current folder)")
    args, passthrough = ap.parse_known_args(argv)
    fwd = []                                    # detection flags, forwarded to install (see run_same_machine)
    if args.instances:
        fwd += ["--instances", args.instances]
    if args.strata_dir:
        fwd += ["--strata-dir", args.strata_dir]
    print(BANNER)

    home = lms_home(args.lmstudio_home)
    runtime = find_runtime(home) if (home / "extensions" / "backends").is_dir() else None
    configs = find_run_configs(args.instances, args.strata_dir)

    print("This machine:")
    print(f"  LM Studio:          {home}" if (home / "extensions" / "backends").is_dir()
          else f"  LM Studio:          NOT FOUND under {home}")
    print(f"  llama.cpp runtime:  {runtime}" if runtime else
          "  llama.cpp runtime:  NONE")
    if configs:
        newest = newest_run_config(configs)
        print(f"  Strata run configs: {len(configs)} found" +
              (f"; newest: {config_model_name(newest)}" if newest else ""))
    else:
        print("  Strata run configs: none found")

    if not (home / "extensions" / "backends").is_dir():
        sys.exit("\nLM Studio was not found. Install it (https://lmstudio.ai), join it to the LM Link\n"
                 "mesh, then re-run this wizard.")
    if runtime is None:
        sys.exit("\nNo llama.cpp runtime was found in LM Studio's backends. The Strata backend borrows\n"
                 "that runtime's libraries: install one in LM Studio first (e.g. `lms runtime get`),\n"
                 "then re-run this wizard.")

    goods = list_known_goods(home)
    if goods:
        print("\nKnown-good configurations saved by earlier wizard runs:")
        for i, (_, prof) in enumerate(goods, 1):
            print(f"  {i}. {describe_good(prof)}")
        pick = _ask("Restore one? (a number, or Enter to skip)", input_fn=input_fn)
        if pick.isdigit() and 0 < int(pick) <= len(goods):
            prof = goods[int(pick) - 1][1]
            if prof.get("kind") == "split-host" and _ask(
                    "Install from this saved configuration? (the wizard probes it first)",
                    default="Y", input_fn=input_fn).lower() in ("y", "yes", ""):
                rc, url = install_saved_split(home, prof, Path(args.standin), passthrough, fwd)
                offer_runtime_select(home, input_fn)
                if rc == 0 and prof.get("model"):
                    offer_projector_link(home, prof["model"], input_fn)
                closing(url)
                return rc
            if prof.get("kind") == "same-machine":
                print("  same-machine records are informational: the live detection above is the")
                print("  truth - Strata rotates its api key on every model switch.")

    if configs and _ask("Is Strata running on THIS machine? (the standard case)", default="Y",
                        input_fn=input_fn).lower() in ("y", "yes", ""):
        rc, url = run_same_machine(home, passthrough, fwd)
        offer_runtime_select(home, input_fn)
        closing(url)
        return rc

    rc, url = run_split_host(home, Path(args.standin), passthrough, fwd, input_fn)
    offer_runtime_select(home, input_fn)
    closing(url)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())