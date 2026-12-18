# Strata Bridge

Makes Strata-installed local models usable in LM Studio — so Bionic on your Windows
laptop can reach them over LM Link.

**Version 2.0 — engine mode.** Strata *is* the inference engine: a bridge backend
registered in LM Studio forwards requests to the running Strata server (the same
architecture as the Windows version). Measured on this Mac (2026-12-18 A/B test,
Q4_K_XL, see `~/Documents/Strata/Workspace/upgrade.md`):

| | Engine mode (Strata serves) | Legacy mode (symlinks, llama.cpp serves) |
|---|---|---|
| generation | **9.3–15.4 tok/s** | 5.5 tok/s |
| time to first token | **3.9 s** | 15.1 s |
| time to ready | **~0.3 s** (server resident) | 5m 13s cold load |
| idle footprint | Strata server resident (~12–14 GB) | ~0 (nothing resident) |

Engine mode wins on speed; legacy mode wins on idle RAM and independence from the
Strata server. Both coexist — pick per situation.

## Engine mode — how it works

1. **Enable** installs the `strata-macos-arm64` backend into LM Studio
   (`~/.lmstudio/extensions/backends/`), registers the chosen Strata model as a
   placeholder picker entry under `~/.lmstudio/models/strata/<model>/`, and selects
   the backend as LM Studio's GGUF engine.
2. A **headless Strata server** serves the model (menu: *Start Strata server…*, or
   `engine.sh engine-start <model>`; loading takes 1–3 minutes).
3. LM Studio (and Bionic via LM Link) talk to the bridge, which forwards to Strata.
   Non-Strata GGUF models keep working: the backend falls back to llama.cpp for them.

Safety: model files are never copied, moved, or modified; the bridge never stops or
swaps a Strata server it did not start (protected ports); Strata's app state is not
touched. The bridge engine is the repo's stdlib-only `bridge/` package, bundled into
the app and run with Strata's own bundled Python 3.12.

### Menu

| Item | What it does |
|---|---|
| **Status** | Backend installed? GGUF engine selected correctly? Is Strata serving each entry? Legacy state |
| **Enable — Strata engine (recommended)** | Install backend + register model(s) + select the runtime |
| **Disable engine mode** | Unload entries, hand the GGUF engine back to llama.cpp (backend stays installed) |
| **Start Strata server…** | Start a headless Strata server for the chosen model (background; 1–3 min load) |
| **Choose Strata model…** | Register/switch which Strata model the bridge serves |
| **Re-sync entries** | Re-register entries from Strata's run configs; drop stale ones |
| **Enable/Disable — legacy symlinks** | The old proxy mode (below) |
| **Uninstall Strata Bridge…** | Remove backend + entries + legacy links + settings, trash the app |

### Headless use

```bash
bash engine.sh engine-status          # everything at a glance
bash engine.sh engine-list            # Strata run configs + serving state
bash engine.sh engine-enable          # install + register (name a model if several)
bash engine.sh engine-start <model>   # start the headless server
bash engine.sh engine-resync          # after Strata adds/changes models
bash engine.sh engine-disable         # back to llama.cpp
bash engine.sh engine-uninstall       # full removal
```

## Legacy mode (symlink proxy) — kept as fallback

Strata stores models as split GGUF files in `~/Documents/Strata/Models/<family>/`.
LM Studio only indexes `~/.lmstudio/models/`. Legacy mode symlinks the shards (and
vision projector) into LM Studio's library so its own llama.cpp engine serves them:
zero resident processes, but slower generation and a multi-minute cold load on 24 GB
machines. The old menu items (*Enable — legacy symlinks*, *Disable legacy symlinks*)
and engine commands (`scan`, `list`, `status`, `enable`, `disable`, `select`,
`resync`, `uninstall`) still work exactly as before, including the variant-aware
keys (`family/prefix`) and the sha256-verified compat table for shared shards.

## Install

1. Open `dist/StrataBridge.dmg`.
2. Drag **Strata Bridge** to **Applications** (replace any 1.x copy — same bundle id;
   no need to uninstall first, but do not run the 1.x app afterwards).
3. Launch it (built locally, so no Gatekeeper warning is expected; if one appears:
   right-click → Open).

## Verified on this Mac

- 2026-12-18: engine mode end-to-end — backend installed via the app's bundled
  bridge package, entry loaded in 0.3 s, chat completions streamed through
  LM Studio → bridge → Strata (15.4 tok/s); `engine-status/list/enable/start/
  resync/disable` all exercised. See `TESTED.md` (repo root) for the recorded row.
- 2026-12-14/15: legacy symlink mode — `lms ls` shows the 37 GB model only while
  enabled; enable/disable cycles leave Strata's originals untouched; compat table
  verified against upstream Git-LFS hashes.

## Notes & limitations

- Engine mode needs the Strata server resident (~12–14 GB for Q4_K_XL). If you want
  ~0 idle RAM, use legacy mode instead.
- If LM Studio resets its GGUF engine selection (updates/reinstalls), bridge entries
  fail with `llama_model_loader: failed to load model` — fix: *Enable — Strata
  engine* again, or `lms runtime select strata-macos-arm64@0.4.0`.
- Strata rotates its api key on model switches; the bridge self-heals by re-reading
  the run config on auth rejection (Windows behavior, same code path).
- Engine mode registers models by name from Strata's run configs
  (`~/.local/share/strata/install/strata-*.json`); IQ3_XXS needs its missing shard
  downloaded before it can serve.

## Files

- `engine.sh` — engine-mode controller + legacy link engine (also embedded in the app)
- `main.applescript` — the menu UI
- `build.sh` — rebuilds `dist/StrataBridge.app` + `dist/StrataBridge.dmg`
  (bundles the repo's `bridge/` package into the app)