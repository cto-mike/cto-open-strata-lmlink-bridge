# StrataBridge 2.0

Bridges Strata-installed GGUF models into LM Studio on macOS so that Bionic on a
Windows laptop can use them over LM Link.

## How it works
- Exposes selected Strata models to LM Studio via symlinks in a dedicated
  namespace (`~/.lmstudio/models/stratabridge2/`). Loads route through LM
  Studio's native llama.cpp backend — no custom backend extension.
- Thin AppleScript menu controller (`main.applescript`) over a POSIX engine
  (`engine.sh`). Zero idle footprint: the applet only runs while its menu is
  open; the engine is pure file operations.

## Features
1. Runs on macOS (menu-driven applet, built from source with `build.sh`).
2. Enable/disable toggle for the Strata <-> LM Studio bridge.
3. Lightweight: ~5 MB RAM, 0% CPU at idle.
4. Uninstall option — removes only the 2.0 namespace, state, and app.

## Install
1. Open `dist/StrataBridge2.0.dmg` and copy `StrataBridge2.0.app` to
   Applications (or anywhere you like).
2. Launch the app and use the menu: **Enable bridge**, **Choose active model…**,
   **Status**, **Re-scan now**, **Uninstall StrataBridge2.0…**.

## Requirements
- macOS with LM Studio installed (`lms` CLI on PATH).
- Strata models under `~/Documents/Strata/Models/` (complete split sets with
  `.done` sha256 manifests, or compat-table suppliers).

## Build from source
```sh
./build.sh   # produces dist/StrataBridge2.0.app and dist/StrataBridge2.0.dmg
```

## Documentation
- `docs/handoff2.md` — full design handoff, investigation findings, and
  remediation record (including the stale-v1-backend root cause and the
  verified fix).

## Verified
- Bridge load + LM Link access from Bionic on Windows: **passing**.
- Smoke test (toggle, model switch, idle footprint, integrity): **passing**.
