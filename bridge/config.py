"""bridge.config: the profile registry (bridge.json) — FR-9.

Everything the upstream hardcoded for Strata lives here as data:

    {
      "version": 1,
      "fallback_backend": "C:/Users/.../backends/llama.cpp-win-x86_64-nvidia-cuda12-2.83.0",
      "log_dir": null,                      // default: next to the engine
      "wait_for_strata_s": 600,
      "stop_on_unload": true,
      "protected_ports": [18500],           // never stop/swap whatever listens here (FR-10)
      "models": [
        {
          "name": "qwen4-35b-a3b-ud-q4_k_xl",   // the model name the upstream reports
          "gguf": "D:/models/.../model.gguf",   // LM Studio matches the loaded file against this
          "url": "http://127.0.0.1:18500",
          "api_key": "...",                     // optional; or api_key_env
          "serves": null,                       // optional: the id the upstream actually serves when
                                                // "name" is a display rename (split-host Bionic naming)
          "kind": "strata",                     // or "openai" for generic profiles (GUFO/Halogen/remote)
          "protected": true,                    // never stop or swap this upstream
          "start": null                         // {"argv": [...], "cwd": "..."} when bridge-managed
        }
      ]
    }

A generic OpenAI profile (kind "openai") may omit "gguf" and set "match_all": true to catch
any model LM Studio loads; it may carry a "props" object used to synthesize /props when the
upstream has none (context_length, total_slots, chat_template, ...).

The optional top-level "name_prefix" (string, "cslb-" by default) prefixes the picker names of
models the installer links - so bridge-served models are recognizable in LM Studio/Bionic and
never mistaken for real local GGUFs. Entries with an explicit link_name keep that name as-is;
"" disables the prefix. The prefix is display-only: "name" (routing, folder rules, "serves")
is never changed by it.
"""
import json
import os
from urllib.parse import urlsplit


def load_config(path):
    with open(path, encoding="utf-8-sig") as f:  # utf-8-sig: tolerate a BOM from hand-edited configs
        CFG = json.load(f)
    for m in CFG.get("models", []):
        if not m.get("api_key") and m.get("api_key_env"):
            m["api_key"] = os.environ.get(m["api_key_env"], "")
        m.setdefault("kind", "openai" if m.get("match_all") else "strata")
    return CFG


def find_entry(CFG, model_path):
    """The config entry for the model file LM Studio is loading, or None (-> fallback llama-server).

    A model matches when (in entry order):
      1. it has ``match_all`` (generic profiles catch anything),
      2. its realpath equals the entry's gguf realpath (symlinks resolve, so the Linux
         models/strata/<name>/ links work), or
      3. it sits under ``.../strata/<entry name>/`` — the folder the installer links/copies into.
         Windows hard links and cross-volume copies do NOT resolve to the original path, so
         without this rule a hardlinked or copied model would fall through to llama-server.
    """
    if not model_path:
        return None
    real = os.path.realpath(model_path)
    for m in CFG.get("models", []):
        if m.get("match_all"):
            return m
        gguf = m.get("gguf")
        if gguf and os.path.realpath(gguf) == real:
            return m
        parent, last = os.path.split(os.path.dirname(real))
        if last == m.get("name") and os.path.basename(parent) == "strata":
            return m
    return None


def port_of(entry):
    """The TCP port of an entry's upstream url."""
    p = urlsplit(entry.get("url", "http://127.0.0.1:8080")).port
    return p if p else (443 if entry.get("url", "").startswith("https") else 80)


def normalize_url(url):
    """The upstream's base url: scheme + host[:port], trailing slashes removed - and a trailing
    ``/v1`` dropped too. The bridge appends the API paths itself (``/v1/models``,
    ``/v1/chat/completions``, ...), so a url pasted with the ``/v1`` Strata shows would otherwise
    produce ``/v1/v1/...``. This is the common case for tunnel urls (Cloudflare quick tunnels,
    Pangolin), which users copy from Strata's UI with the ``/v1`` attached. A deeper path prefix
    (``https://host/strata``) is kept as-is: the engine concatenates onto it, which is what a
    path-preserving proxy wants. https is accepted everywhere (the engine uses HttpWebRequest and
    the tools urllib, both speak TLS with normal certificate validation)."""
    u = str(url or "").strip().rstrip("/")
    if u.lower().endswith("/v1"):
        u = u[:-3].rstrip("/")
    return u