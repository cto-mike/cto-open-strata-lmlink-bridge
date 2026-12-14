# Strata ⇄ LM Studio Bridge — Spec & Plan

**Codename:** `strata-link` (menu bar app for macOS)
**Date:** 2026-12-14
**Status:** Draft v1 — for review

---

## 1. Background & Problem

Current setup:

| Machine | Software | Role |
|---|---|---|
| MacBook | Strata, LM Studio 0.4.30 | Model host |
| Windows laptop | Bionic | Client |
| — | LM Link | Encrypted mesh between LM Studio/Bionic devices ([lmstudio.ai/link](https://lmstudio.ai/link)) |

Strata stores its installed model at `~/Documents/Strata/Models/<family>/`. For the
installed `qwen4-35b-a3b` family this contains:

| File | Size | Usable by LM Studio? |
|---|---|---|
| `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` | 23 GB | ✅ valid GGUF v3, shard 1/2 |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` | 11 GB | ✅ valid GGUF v3, shard 2/2 |
| `mmproj-BF16.gguf` | 861 MB | ✅ vision projector (optional) |
| `Qwen4-35B-A3B-Compact.strata` / `-MTP.strata` / `-Vision.strata` | — | ❌ Strata-proprietary |
| `trunk40.gguf`, `expert-profile-40x256.bin`, `metal/`, `mtp/`, `tokenizer/` | — | ❌ Strata-internal artifacts |

LM Studio only indexes models under `~/.lmstudio/models/<publisher>/<repo>/`, so it
never sees Strata's GGUFs. LM Link can therefore only expose LM Studio–indexed models
to Bionic — the Strata model is invisible end-to-end.

## 2. Goal

A tiny macOS app that makes Strata-installed GGUF models appear in LM Studio's model
library — and therefore to Bionic through LM Link — with a single toggle.

**Approach (recommended): register, don't re-serve.**
The bridge creates *symlinks* from LM Studio's models folder into Strata's existing
files. No copying (0 extra disk), no second inference server (0 extra RAM/CPU while
idle), and LM Studio's own engine does all the loading — the exact same engine Bionic
already talks to over LM Link.

**Rejected alternative:** a standalone OpenAI-compatible proxy that loads the model
itself. It would duplicate ~34 GB of RAM per loaded model, conflict with Strata over
GPU memory, and still wouldn't appear in LM Studio's library for LM Link to select.
Fails requirements 1–3.

## 3. Requirements

| # | Requirement (from user) | How it's met |
|---|---|---|
| 1 | Runs on macOS | Native Swift/SwiftUI menu bar app, macOS 13+ |
| 2 | Toggle bridge on/off | Menu bar toggle; ON = symlinks created + LM Studio refresh hint; OFF = symlinks removed |
| 3 | Low memory/CPU | ~10–20 MB RSS idle; FSEvents-driven, no polling when nothing changes; app holds no model data |
| 4 | Uninstall option | Built-in "Uninstall…" menu item: removes symlinks, launch-agent plist, and the app itself |

### Non-goals
- Not a model downloader (Strata installs models; bridge only exposes them).
- Not a network proxy — LM Link already handles the Windows ⇄ Mac leg.
- No support for Strata-proprietary `.strata`, `trunk*.gguf`, or MTP/vision-adapter
  internals (documented as skipped).

## 4. Functional Spec

### 4.1 Discovery
- Scan `~/Documents/Strata/Models/*/*/` for GGUF candidates.
- A model is **eligible** when:
  - It is a single `.gguf`, or a complete split set (`*-0000X-of-0000N.gguf`, all N
    parts present, each with its `.done` marker).
  - GGUF header validation passes (magic `GGUF`, version ≤ current, has a
    `general.architecture` and tokenizer keys) — this excludes `trunk40.gguf` and
    other Strata-internal GGUFs.
  - Filename is not in the internal blocklist (`trunk*`, `expert-profile*`, `mmproj*`
    when not attached to a main model).
- `mmproj-*.gguf` in the same folder is offered as an optional **vision attachment**
  for that model (LM Studio pairs projectors by proximity in newer builds; if the
  installed version ignores it, the file is simply skipped and noted).

### 4.2 Registration (toggle = ON)
- For each eligible model, create:
  `~/.lmstudio/models/strata-bridge/<Model-Name>/<original filename>` → symlink to
  the file in `~/Documents/Strata/Models/...`.
- Publisher folder `strata-bridge` namespaced so the bridge never collides with
  user/HF downloads and is trivially removable.
- Write a small `manifest.json` (in app support dir, not LM Studio's folder) recording
  what was linked, for clean removal.
- Trigger LM Studio to re-scan: touch the models directory and, if LM Studio is
  running, surface a "Refresh model list in LM Studio" hint (most builds watch the
  directory live; verify in testing — fallback is asking the user to toggle My Models
  or restart LM Studio).

### 4.3 Toggle (OFF)
- Remove every symlink recorded in the manifest (never touch targets).
- Remove the `strata-bridge` folder if now empty.
- Idempotent: OFF when already OFF is a no-op.

### 4.4 Live updates
- Watch Strata's Models dir with FSEvents. When Strata finishes installing/updating a
  model (`.done` marker appears / shards change), and the bridge is ON, re-run
  discovery and update symlinks automatically.
- Guard against linking files Strata is actively writing: require `.done` marker and
  file size stable for 10 s.

### 4.5 Safety rails
- **Never copy or move** Strata files; symlinks only. Refuse to operate on a target
  that is not under `~/Documents/Strata/Models/`.
- Warn (once, non-blocking) if the same model family is also indexed natively by LM
  Studio, to avoid duplicate entries.
- Warn in-app that loading the model in both Strata and LM Studio/Bionic at once
  doubles RAM/GPU usage — the bridge controls *visibility*, not loading.
- All operations user-scoped; no sudo, no LaunchDaemons, no SIP-touching paths.

### 4.6 Uninstall (menu item "Uninstall…")
1. Turn bridge OFF (remove all symlinks + `strata-bridge` folder).
2. Remove app-support state and, if installed, the login item / LaunchAgent plist.
3. Show a one-click confirmation dialog listing exactly what will be deleted
   (symlinks only — the message reassures that no model files are touched).
4. Delete the app bundle itself (move to Trash via Finder API, not `unlink`).

## 5. Technical Design

- **Stack:** Swift 5 / SwiftUI, `NSStatusItem` menu bar app (no Dock icon),
  `DispatchSource`/FSEvents for watching, `URLSession` unused (no network at all).
- **Binary size:** target < 5 MB; **idle RAM:** target ≤ 20 MB; **CPU:** ~0% idle
  (event-driven; work happens only on file-system events or toggle).
- **Persistence:** `~/Library/Application Support/StrataBridge/manifest.json`
  (state), `~/Library/Preferences/ai.strata.bridge.plist` (toggle position,
  vision-attachment preference).
- **Login item:** optional "Start at login" checkbox using `SMAppService`
  (no handwritten LaunchAgent needed; uninstall removes it via the same API).
- **Distribution:** unsigned `.app` inside a `.dmg` (Gatekeeper: right-click → Open
  the first time), or a Homebrew tap later. No App Store (needs folder access).
- **Permissions:** none beyond normal user file access to the two model folders.
  (If macOS prompts for "Files and Folders" access to Documents, accept once.)

### UI (one menu, minimal)
```
Strata Bridge            [status line: "3 model(s) linked"]
────────────────────────
[✓] Bridge enabled
    qwen4-35b-a3b  (UD-Q4_K_XL, 2 shards, 34 GB)  ● linked
    qwen4-35b-a3b  vision (mmproj)                ● linked
────────────────────────
Start at login           ✓
Open LM Studio models folder
Re-scan now
Uninstall…
```

## 6. End-to-end flow after bridge is ON

1. Mac: Strata installs model → bridge symlinks it into LM Studio's library.
2. Mac: LM Studio indexes it (My Models list) and can serve it locally.
3. LM Link already meshes Mac ⇄ Windows laptop.
4. Windows: Bionic's model picker shows the remote Strata model via LM Link and uses
   it as if local.

## 7. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| LM Studio version changes model-index layout or ignores symlinks | Phase 0 spike verifies symlink indexing on 0.4.30 before building UI; fallback = hard-link (same volume, still 0 extra disk) |
| LM Studio doesn't auto-refresh | Detect running instance; provide "nudge refresh" + hint text |
| Strata renames/updates files under a live symlink | Require `.done` + stable size; re-link atomically (write temp symlink, `rename()`) |
| Duplicate model entries (same model in both publishers) | Detect and warn; user can disable one |
| User loads model in Strata *and* Bionic simultaneously → OOM | Documented warning in-app + README; loading remains the user's choice |
| `trunk40.gguf`-style internal GGUFs falsely exposed | GGUF metadata validation + blocklist; Phase 1 test fixture |

## 8. Plan

**Phase 0 — Spike (½ day, go/no-go)**
- Manually symlink the two UD-Q4_K_XL shards + mmproj into
  `~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/`.
- Confirm LM Studio indexes, loads, and serves it; confirm it appears over LM Link
  to Bionic on the Windows laptop. Also confirm split-shard GGUF loading and whether
  mmproj is picked up on 0.4.30.
- *Exit criteria:* Bionic can chat with the Strata model through LM Link. If symlinks
  fail, evaluate hardlinks; if both fail, escalate design (see §4 alternative note).

**Phase 1 — Core daemon logic (1–2 days)**
- Discovery + GGUF validation + blocklist, manifest, link/unlink engine, FSEvents
  watcher, unit tests with a fake Strata tree (fixtures: complete split set, partial
  set, missing `.done`, internal-artifact decoys).
- CLI harness (`strata-bridge --status/--enable/--disable`) so logic is testable
  without UI.

**Phase 2 — Menu bar app (1–2 days)**
- SwiftUI status item, toggle, model list with linked state, start-at-login,
  re-scan, uninstall flow (§4.6). Packaging as `.app` + `.dmg`.

**Phase 3 — Hardening & docs (½–1 day)**
- Edge cases: Strata model deleted while linked, LM Studio updated, disk volume
  changes, two Strata families installed.
- README: install, first-run Gatekeeper note, LM Link pairing reminder, RAM warning.

**Total: ~3–5 focused days.** Phase 0 gates everything else.

## 9. Acceptance Criteria

- [ ] With toggle ON, the Strata-installed model appears in LM Studio's model list
      within ~30 s of enabling, without copying any bytes (`df` unchanged).
- [ ] Bionic on the Windows laptop can select and use the model via LM Link.
- [ ] Toggle OFF removes only bridge-created symlinks; LM Studio and Strata are
      unaffected; re-enabling restores links.
- [ ] Idle app usage ≤ 20 MB RAM and ~0% CPU (verified in Activity Monitor).
- [ ] Uninstall removes all bridge artifacts including the app, leaving Strata files
      and native LM Studio models untouched.
- [ ] Strata-internal files (`.strata`, `trunk40.gguf`, expert profiles) are never
      linked.

## 10. Open Questions

1. Should the bridge auto-enable at Strata model-install completion, or stay manual?
   (Spec assumes: auto-link when ON, user controls ON/OFF.)
2. Is vision (mmproj) needed for the Bionic use case? If not, skip it in v1.
3. Do you want multiple Strata families bridged simultaneously, or one active model?
4. Preference for distribution: self-signed `.dmg` you install manually, or a
   Homebrew tap?