# Strata Bridge

Makes Strata-installed local models appear in LM Studio — so Bionic on your Windows
laptop can use them over LM Link — with a simple on/off toggle.

## How it works

Strata stores models as split GGUF files in `~/Documents/Strata/Models/<family>/`.
LM Studio only indexes models under `~/.lmstudio/models/`, which is why it never saw
them. Strata Bridge creates **symlinks** from LM Studio's library into Strata's
existing files:

- **No copying** — 0 extra disk space (verified: 37 GB model indexed instantly).
- **No extra process** — the app does nothing until you click a menu item; 0 MB RAM,
  0% CPU at idle. (The original spec envisioned a resident Swift menu bar app; this
  machine has no Xcode toolchain, so the app is built with base-macOS `osacompile`.
  The result meets the low-resource requirement even better.)
- **Safe** — only symlinks are created; only symlinks pointing inside
  `~/Documents/Strata/Models` are ever removed. Strata files are never touched.

## Install

1. Open `dist/StrataBridge.dmg`.
2. Drag **Strata Bridge** to **Applications**.
3. Launch it from Applications (built locally, so no Gatekeeper warning is expected;
   if one appears: right-click → Open).

## Use

Click the app icon → a menu appears:

| Item | What it does |
|---|---|
| **Enable bridge** | Links the active Strata model (shards + vision projector) into LM Studio |
| **Disable bridge** | Removes the bridge symlinks (bridge is manual — nothing happens unless you toggle) |
| **Choose active model…** | Switches which Strata model/variant is bridged (re-links immediately if enabled) |
| **Status** | Shows bridge state, linked files (with warnings for stale/dangling links), and all eligible Strata models |
| **Re-scan now** | Re-discovers models (e.g. after Strata finishes an install) |
| **Re-scan & re-link now** | Re-scans and re-creates the active model's symlinks (cheap re-sync after Strata changes) |
| **Open linked folder** | Opens `~/.lmstudio/models/strata-bridge` in Finder |
| **Uninstall Strata Bridge…** | Turns bridge off, deletes settings, moves the app to Trash |

After **Enable**: if LM Studio is open, refresh its model list (toggle *My Models* or
restart LM Studio). The model then shows in LM Studio and, through LM Link, in Bionic
on your Windows laptop.

## Verified on this Mac (2026-12-14)

- `lms ls` shows `qwen4-35b-a3b` (37.14 GB) **only while the bridge is enabled**;
  disabling removes it from LM Studio's index immediately.
- Enable → disable → enable cycle leaves Strata's originals untouched.
- Strata-internal artifacts (`trunk40.gguf`, `.strata`, expert profiles) are excluded
  by validation (complete split-set + `.done` markers + GGUF magic + blocklist).

## Notes & limitations

- The bridge controls **visibility, not loading**: if you run the model in Strata and
  in Bionic at the same time, you pay roughly double the RAM/GPU.
- Vision: `mmproj-BF16.gguf` is linked alongside the model. Whether LM Studio 0.4.30
  auto-pairs it for the split GGUF runtime should be confirmed in the LM Studio UI.
- Only split-shard GGUF sets are bridged (all current Strata installs use this
  format). Single-file GGUF installs would need a small engine update.
- Engine can also be driven headlessly:
  `bash engine.sh status|enable|disable|list|select <family/prefix>|resync`.

## Variants & shared shards (2026-12-15)

- A family folder can hold several variants (e.g. `Q4_K_XL` and `IQ3_XXS` of
  `qwen4-35b-a3b`). Models are addressed by a variant-aware key
  `family/prefix`; enabling one variant **replaces** the other's links, so LM
  Studio never sees a mixed set.
- Strata's downloader deduplicates byte-identical shards across variants
  (IQ3_XXS's part 2 is the same Git-LFS object as Q4_K_XL's part 2), so the
  "complete split set" file for IQ3_XXS never exists on disk. The engine's
  **compat table** handles this: a missing part may be served from another
  set's file *only* when its `.done` sha256 matches a hash recorded after an
  upstream verification. Compat links are always flagged (`COMPAT` in
  list/status) — nothing is silently faked.

## Files

- `engine.sh` — discovery, validation, link/unlink engine (also embedded in the app)
- `main.applescript` — the menu UI
- `build.sh` — rebuilds `dist/StrataBridge.app` + `dist/StrataBridge.dmg`