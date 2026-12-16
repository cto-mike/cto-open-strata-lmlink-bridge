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

Options (anything else is passed through to `install`, e.g. --manage, --select, --fallback):
    --lmstudio-home DIR   LM Studio's folder (default $LMS_LMSTUDIO_HOME or ~/.lmstudio)
    --instances DIR       Windows: Strata's instances folder (detection only)
    --strata-dir DIR      the Strata folder (detection only; Linux)
    --standin PATH        where the split-host stand-in run config is written
                          (default client-model.json in the current folder)
"""
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from . import installer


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

def build_standin(model_name: str, host: str, port: int, api_key: str | None, gguf: Path) -> dict:
    """The minimal stand-in run config TROUBLESHOOTING.md documents; `install --config` accepts it.
    `host` must be the server's REAL address (the installer rewrites 0.0.0.0 to 127.0.0.1, a
    same-machine convenience that would point a split host at itself)."""
    return {"model_name": model_name, "host": host, "port": port,
            "api_key": api_key or None, "args": ["--native", str(gguf)]}


# --------------------------------------------------------------------------------------------- probe

def probe_server(url: str, api_key: str | None = None, timeout: float = 5.0):
    """(health, model ids, error) from an OpenAI-compatible server; never raises. Deliberately
    gentler than `config probe` (configtool.cmd_probe): the wizard asks questions, it does not
    exit - an unreachable server is a warning here, a failure there."""
    url = url.rstrip("/")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    health, ids, err = None, None, None
    try:
        with urlopen(Request(url + "/health", headers=headers), timeout=timeout) as r:
            health = json.loads(r.read())
    except (OSError, ValueError) as e:
        err = f"health: {e}"
    try:
        with urlopen(Request(url + "/v1/models", headers=headers), timeout=timeout) as r:
            ids = [x.get("id") for x in json.loads(r.read()).get("data", []) if isinstance(x, dict)]
    except (OSError, ValueError) as e:
        err = err or f"models: {e}"
    return health, ids, err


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
        health, ids, err = probe_server(url, m.get("api_key"))
        if err and any(c in err for c in ("401", "403", "405")):
            print(f"\n  note: {url} rejected the registered api key (stale?). Re-run this wizard "
                  f"(or install.ps1) to refresh it from Strata's run config; see TROUBLESHOOTING.md.")
        elif ids is None:
            print(f"\n  note: could not reach {url} ({err}). The entry will load once Strata is "
                  f"running and serving '{name}'.")
        elif ids and name not in ids:
            print(f"\n  note: {url} currently serves {', '.join(ids)}, not '{name}'. Strata runs one "
                  f"model per port: switch Strata back to '{name}', or let it settle on the new model, "
                  f"re-run this wizard, then restart LM Studio. Loading '{name}' until then fails by "
                  f"design - the bridge gives up, see TROUBLESHOOTING.md.")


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
    if sys.stdin.isatty():                          # hide the key while typing; pasting still works
        import getpass
        return getpass.getpass(f"  {prompt} (Enter if the server has none): ").strip()
    return input_fn(f"  {prompt} (Enter if the server has none): ").strip()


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
    return rc, None


def run_split_host(home: Path, standin: Path, passthrough: list[str], fwd: list[str],
                   input_fn=input) -> tuple[int, str | None]:
    """Returns (exit code, the server's url for the closing hint)."""
    print("""
No Strata run configs found on this machine: this looks like a SPLIT HOST - Strata runs on
another computer, and LM Studio here talks to it over the network. The wizard needs four things:
the server's address, its port, its api key, and where the model file (GGUF) is on THIS machine
(LM Studio only exposes models it has indexed; the bridge itself never reads the file).""")
    host = _ask("Strata server address (the machine Strata runs on, e.g. 192.168.1.50)",
                required=True, input_fn=input_fn)
    while True:
        port_text = _ask("Port", default="18500", input_fn=input_fn)
        try:
            port = int(port_text)
            if 0 < port < 65536:
                break
        except ValueError:
            pass
        print("    (a number between 1 and 65535)")
    key = _ask_key("API key", input_fn)
    url = f"http://{host}:{port}"

    health, ids, err = probe_server(url, key or None)
    if err:
        print(f"\n  could not reach {url} ({err})")
        if any(code in (err or "") for code in ("401", "403", "405")):
            print("  the server answered but rejected the request: the api key is likely stale or wrong.")
        print("  The server must be running for the bridge to work (TROUBLESHOOTING.md: 'upstream")
        print("  not reachable'). You can still install now and start the server later.")
    else:
        print(f"\n  {url} answers." + (" Served models: " + ", ".join(str(i) for i in ids) if ids else ""))
    default_name = str(ids[0]) if ids else None
    name = _ask("Model name to register (what LM Studio and Bionic will show)",
                default=default_name, required=default_name is None, input_fn=input_fn)

    gguf_arg = _ask("Path to the model file (GGUF) on THIS machine", input_fn=input_fn)
    gguf = Path(gguf_arg).expanduser() if gguf_arg else None
    while gguf is not None and not gguf.is_file():
        print(f"    {gguf} not found.")
        gguf_arg = _ask("Path to the model file (GGUF) on THIS machine (Enter for backend-only)",
                        input_fn=input_fn)
        gguf = Path(gguf_arg).expanduser() if gguf_arg else None

    if gguf is None:
        print("""
  No model file: installing the BACKEND ONLY (--no-models). To add the model later, either
  re-run this wizard once the GGUF is on this machine, or copy it into LM Studio's models
  folder under models\\strata\\<name>\\ and register it with:
    .\\config.ps1 add-model --name <model> --url %s%s""" % (url, f" --api-key <key>" if key else ""))
        return (installer.main(["install", "--no-models", "--lmstudio-home", str(home),
                                *fwd, *passthrough]), url)

    standin.write_text(json.dumps(build_standin(name, host, port, key or None, gguf), indent=2) + "\n",
                       encoding="utf-8")
    print(f"\n  wrote {standin} - the stand-in run config (keep it: re-running `install --config` "
          f"with it updates the entry without the questions)")
    return (installer.main(["install", "--config", str(standin), "--lmstudio-home", str(home),
                            *fwd, *passthrough]), url)


def closing(url: str | None) -> None:
    alias = installer.as_alias(f"{installer.NAME}-{installer.VERSION}")
    print(f"""
Done. Next steps:
  1. lms runtime select {alias}
  2. Restart LM Studio (backends are scanned at startup).
  3. Load the model from the "strata" folder; Bionic connects through LM Link.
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

    if configs and _ask("Is Strata running on THIS machine? (the standard case)", default="Y",
                        input_fn=input_fn).lower() in ("y", "yes", ""):
        rc, url = run_same_machine(home, passthrough, fwd)
        closing(url)
        return rc

    rc, url = run_split_host(home, Path(args.standin), passthrough, fwd, input_fn)
    closing(url)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())