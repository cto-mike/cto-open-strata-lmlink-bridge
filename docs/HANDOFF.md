# StrataBridge — Handoff Document

**Date:** 2026-12-14, updated 2026-12-15 · **Status:** Built, tested, delivered
(bridge left ON). 2026-12-15 update: variant-aware keys, clear-before-link,
verified compat sets, status honesty checks, and a `resync` command (Phase 2 of
`debugging-steps.md`); headless end-to-end re-tested.
**Project folder:** `~/Documents/Strata/Workspace/strata-bridge/`
**Installer:** `dist/StrataBridge.dmg` · **App:** `dist/StrataBridge.app`

---

## 1. What this project solves

Strata installs local models as split GGUF files under
`~/Documents/Strata/Models/<family>/`. LM Studio only indexes models under
`~/.lmstudio/models/<publisher>/<repo>/`, so Strata's models were invisible to LM
Studio — and therefore invisible to Bionic on the Windows laptop, which reaches
models only through LM Link (an encrypted mesh between LM Studio/Bionic devices).

**Solution:** a tiny macOS app that *registers* Strata's existing GGUFs into LM
Studio's library via symlinks — no copying, no second inference server, no resident
process. LM Studio's own engine then serves the model, exactly as Bionic expects.

## 2. Workflow that was followed

### Phase 0 — Ground the design in reality (recon)
1. Inspected installed apps and data locations: found Strata's model store at
   `~/Documents/Strata/Models/qwen4-35b-a3b/` and LM Studio's at
   `~/.lmstudio/models/`.
2. Classified every file in Strata's folder: which are usable GGUFs (the two
   `…-00001/00002-of-00002` shards + `mmproj-BF16.gguf` vision projector) and which
   are Strata-internal (`.strata`, `trunk40.gguf`, `expert-profile-*.bin`, `metal/`,
   `mtp/`, `tokenizer/`). Verified GGUF validity by checking the `GGUF` magic bytes
   at offset 0 with `xxd`/`head -c 4`.
3. Researched LM Link to confirm the integration point: LM Link exposes
   *LM Studio–indexed* models remotely, so the fix had to be at LM Studio's library
   level, not a new server.

**Lesson:** the decisive design choice ("register, don't re-serve") fell out of two
facts discovered by inspection, not assumption: (a) Strata's files are real GGUFs,
(b) LM Studio indexes by folder, and symlinks are followed.

### Phase 1 — Spike before building (go/no-go)
Created the symlinks by hand and verified with LM Studio's headless CLI:

```bash
ln -s "<strata shard>" ~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/
~/.lmstudio/bin/lms ls --llm     # → qwen4-35b-a3b  256x23B  qwen4exp  37.14 GB  Local
```

**Lesson:** a 10-minute manual spike de-risked the entire project. `lms ls`
(lists models *on disk*) is the key headless verification tool — the GUI is not
required to prove indexing. Also note: `lms ls` with no subcommand args errors
("missing required property"); use `lms ls --llm` or `lms ls <modelKey>`.

### Phase 2 — Adapt to the actual toolchain
The spec assumed a Swift menu bar app, but this Mac has **no Xcode/Command Line
Tools** (`swiftc`, `clang` are non-functional shims; installing CLT needs an
interactive GUI dialog + gigabytes). Pivoted to base-macOS tooling that needs
nothing installed:

| Need | Chosen tool |
|---|---|
| App UI | `osacompile` → AppleScript applet with a `choose from list` menu loop |
| Logic | `engine.sh` (bash), embedded in the app bundle's Resources |
| Icon | Copied `Strata.icns` from the installed Strata.app |
| Signing | `codesign --force --sign -` (ad-hoc / self-signed) |
| Installer | `hdiutil create -format UDZO` with an Applications symlink staged |

**Lesson:** when the planned toolchain is missing, check what the base OS already
provides before asking for big installs. The pivot also *improved* the result: an
applet has zero idle footprint because no process runs until its menu is opened —
better than the resident Swift app the spec described.

### Phase 3 — Build the engine, test the logic headlessly
`engine.sh` subcommands: `scan` (machine-readable), `list`, `status`, `enable
[family]`, `disable`, `select <family>`, `uninstall`. Tested each directly in the
shell before wiring any UI, including the full cycle:

```
disable → lms ls drops to 2 models (bridge model de-indexed)
enable  → lms ls back to 3 models (37.14 GB), symlinks recreated
select unknown-family → clean error, exit 1
uninstall → state dir removed; Strata originals verified untouched (4 gguf files)
```

**Lesson:** keeping the engine a standalone CLI made every behavior testable with
one command, and let the UI stay a thin wrapper (~100 lines of AppleScript).

### Phase 4 — Package and smoke-test
`build.sh` compiles the applet, injects `engine.sh` + icon, sets bundle metadata
via `PlistBuddy`, ad-hoc signs, verifies the signature, and produces the .dmg.
Final smoke test: `open dist/StrataBridge.app` and confirmed the process runs.

### Phase 5 — Document and deliver
README (user-facing) + this handoff (builder-facing). Bridge left **ON** so the
model is immediately usable.

## 3. Instructions

### Install (once)
1. Open `dist/StrataBridge.dmg`; drag **Strata Bridge** to **Applications**.
2. Launch it. (Built locally → no quarantine attribute → no Gatekeeper prompt. If
   one ever appears: right-click → Open.)

### Daily use
Click the app → menu: **Enable / Disable bridge**, **Choose active model…**,
**Status**, **Re-scan now**, **Re-scan & re-link now**, **Open linked folder**,
**Uninstall…**.
After Enable, refresh LM Studio's *My Models* list (or restart LM Studio) if it was
already open. Then the model appears in Bionic over LM Link on the Windows laptop.

### Rebuild after changes
```bash
cd ~/Documents/Strata/Workspace/strata-bridge
# edit engine.sh / main.applescript, then:
./build.sh          # regenerates dist/StrataBridge.app and dist/StrataBridge.dmg
```

### Headless operation (no UI)
```bash
bash engine.sh status               # state + linked files (+ warnings) + models
bash engine.sh enable               # link the selected model
bash engine.sh disable              # remove all bridge symlinks
bash engine.sh select family/prefix # switch active variant (full key)
bash engine.sh resync               # re-scan + re-link the selection
```

### Verify it's working
```bash
~/.lmstudio/bin/lms ls --llm | grep qwen4   # present iff bridge is ON
ls ~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/
```

## 4. Key design rules baked into the engine (do not regress)

1. **Symlinks only.** Never copy or move model files; never modify Strata's folder.
2. **Deletion safety.** `disable` removes an entry only if it is a symlink (`-L`)
   *and* its target is under `~/Documents/Strata/Models`. Nothing else is ever
   deleted.
3. **Eligibility = complete split set.** All `-000NN-of-000MM` shards present, each
   with a `.done` marker, each starting with the `GGUF` magic. Prevents linking
   half-finished Strata downloads.
3a. **Variant-aware keys.** A model is `family/prefix` (e.g.
   `qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS`); `selected` state stores the full
   key. Bare family/prefix arguments are accepted only when unambiguous.
3b. **Clear-before-link.** `do_link()` removes the family folder's existing
   symlinks first (same deletion-safety rule as `disable`), so only the selected
   variant is ever visible to LM Studio — no mixed/stale sets.
3c. **Verified compat sets.** A missing shard may be served from another set's
   file *only* via an explicit `COMPAT_TABLE` entry whose sha256 was verified
   against the upstream Git-LFS object id, and only when the supplier's `.done`
   hash matches at scan time. Compat links are flagged in `list`/`status`.
   Never add a table entry without a hash proof.
3d. **Status honesty.** `status` flags dangling links (`MISSING TARGET`) and
   links not belonging to the selected model (`NOT FROM SELECTED MODEL`,
   compat suppliers excepted).
4. **Internal-artifact blocklist.** `trunk*`, `expert-profile*` prefixes are skipped
   even though `trunk40.gguf` is a technically valid GGUF — it is Strata-internal.
5. **Vision pairing.** Any `mmproj-*.gguf` with `.done` + valid magic in the same
   family folder is linked alongside the shards.
6. **Namespaced bridge folder.** Everything lives under
   `~/.lmstudio/models/strata-bridge/`, so removal can never collide with the
   user's native downloads.
7. **Manual by design.** No daemons, no LaunchAgents, no auto-enable. State is a
   two-line file in `~/Library/Application Support/StrataBridge/state`.

## 5. Lessons learned

1. **Inspect before spec-ing.** Every hard question (can we reuse the files? where
   does LM Studio look? what does LM Link actually expose?) had an answer available
   from the filesystem and docs in minutes. The spec's recommended approach was
   only obvious after that recon.
2. **Spike first, build second.** The manual symlink + `lms ls` check took minutes
   and proved the architecture. Building the app before that check would have risked
   shipping something that indexes but doesn't load.
3. **Toolchain reality beats toolchain preference.** No Xcode on the machine → the
   osascript approach was not a downgrade; it eliminated the resident process the
   spec had to budget RAM for. Check `swiftc --version` / CLT presence early; its
   error message ("requesting install") reveals a GUI prompt is pending.
4. **Directory-layout assumptions are bugs.** The first engine version globbed
   `Models/*/*/` (two levels, per the spec) but real files sit at `Models/<family>/`
   (one level). Symptom: scan silently found nothing. Fix: iterate one level and
   treat every subdirectory as a family. **Always test discovery against the real
   tree, not the documented one.**
5. **`osacompile` won't create missing output directories** — `mkdir -p dist`
   first (error: `coreFoundationUnknownErr (-4960)`).
6. **Headless verification tools are gold.** `lms ls` proved indexing both ways
   without touching the GUI. Find the CLI equivalent of any GUI behavior before
   building visual tests.
7. **Ad-hoc signing is enough for local distribution.** `codesign --sign -` +
   `hdiutil` produce an installer that opens cleanly on the build machine (no
   quarantine xattr). For distribution to *other* Macs you'd need a real
   Developer ID cert + notarization.
8. **AppleScript parsing tip:** when the engine emits `family - description` lines,
   split on the first `" - "` with text item delimiters to recover the family key;
   keep the delimiter ASCII to avoid encoding surprises between editor and
   `osacompile`.

## 6. Known limitations / future work

- **Split-shard GGUF sets only.** Single-file GGUF installs by future Strata versions
  would need a new eligibility branch in `scan()`/`do_link()`.
- **Vision pairing unconfirmed in the GUI.** The mmproj is linked; whether LM Studio
  0.4.30 auto-pairs it for this runtime should be checked in the app's model card.
- **Loading is not bridged.** The bridge controls *visibility*; loading into RAM is
  the user's choice in LM Studio/Bionic. Warn users about double RAM usage if the
  same model runs in Strata and Bionic simultaneously.
- **No auto-refresh hook** (soft limitation). After Enable, an already-open LM
  Studio was observed to re-index automatically within ~4 minutes — no manual
  refresh needed in practice (2026-12-15). The `resync` command / "Re-scan &
  re-link now" menu item gives a cheap manual re-sync if it ever lags.
- **Shared-shard dedup is handled, not eliminated.** Strata's downloader will
  never materialize a byte-identical duplicate shard (e.g. IQ3_XXS part 2 =
  Q4_K_XL part 2, same LFS object); the compat table is the sanctioned bridge
  for that case. Future variants that share shards need a new `COMPAT_TABLE`
  entry with a verified sha256.
- **Bionic end-to-end unverified** — requires the Windows laptop; the Mac side is
  fully proven via `lms ls`.
- **If the machine later gets Xcode CLT**, the spec's Swift menu bar app remains a
  valid upgrade path; `engine.sh` ports directly (same subcommands, same safety
  rules).

## 7. File map

```
strata-bridge/
├── engine.sh          # discovery, validation, link/unlink engine (the brain)
├── main.applescript   # menu UI (thin wrapper around engine.sh)
├── build.sh           # rebuilds .app + .dmg
├── README.md          # user-facing guide
├── HANDOFF.md         # this document
└── dist/
    ├── StrataBridge.app   # built, ad-hoc signed
    └── StrataBridge.dmg   # installer (drag to Applications)
```

Runtime artifacts created by the app (safe to delete when bridge is off):
- `~/.lmstudio/models/strata-bridge/` — the symlinks themselves
- `~/Library/Application Support/StrataBridge/state` — enabled flag + selected model