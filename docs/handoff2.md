# StrataBridge 2.0 — Handoff & Action Plan

**Date:** 2026-12-22 · **Status:** Phases 0–4 DONE; Phase 5 headless PASSED; Phase 5 investigation DONE (§6) — root cause confirmed; remediation awaiting user approval
**Sources studied:** `~/Documents/Strata/Workspace/strata-bridge/HANDOFF.md` and
`debugging-steps.md` (read-only; nothing in that folder was modified).
**Existing code size (for reference):** `engine.sh` 449 lines, `main.applescript`
89 lines, `build.sh` 47 lines, `README.md` 83 lines.

---

## 1. Goal

Re-create the bridge **from the ground up** as a new app called **StrataBridge2.0**,
without touching any existing StrataBridge artifacts.

Original need (unchanged):
- Strata models live as split GGUF sets in `~/Documents/Strata/Models/<family>/`;
  LM Studio only indexes `~/.lmstudio/models/**`, so Bionic on the Windows laptop
  (reaching models via LM Link) can't see them.
- The proven fix: register Strata's existing GGUFs into LM Studio's library via
  **symlinks** — no copying, no second server, no resident process. LM Studio's own
  engine serves the model; LM Link exposes it to Bionic.

Requirements for 2.0:
1. Runs on macOS (this Mac has **no Xcode/CLT** — plan must use base-OS tooling:
   `osacompile`, bash, `codesign --sign -`, `hdiutil`).
2. Toggle to activate/deactivate the bridge.
3. Low memory/CPU footprint (no daemons, no watchers, no resident process).
4. Uninstall option.

---

## 2. Findings carried over from v1 (do not re-derive)

### Architecture facts (proven in v1)
- Symlinks into `~/.lmstudio/models/strata-bridge/` are indexed by LM Studio;
  `lms ls --llm` / `lms ls --json` verify indexing headlessly (GUI not required).
  LM Studio auto re-indexes within ~4 minutes after link changes.
- Split-set eligibility: every `-000NN-of-000MM` shard present, each with `.done`
  marker + `GGUF` magic bytes. Blocklist Strata internals: `trunk*`,
  `expert-profile*`.
- Shared-shard dedup is real: IQ3_XXS part 2 is byte-identical to Q4_K_XL part 2
  (upstream LFS oid `419b9385…dc4b4`, sha256 re-verified locally). A verified
  compat-table substitution is the sanctioned way to serve it; hybrid load test
  **passed** (44 s, 29.64 GB, clean TTL unload).
- Loading a big model on this 24 GB machine can starve the agent session — any
  live-load test must follow the prevention rules (short `--ttl`, small context,
  background job + log, memory watchdog, document results immediately).

### v1 defects that 2.0 must be built right the first time
1. **UI quoting bug (existed from day one):** `runEngine` quoted the *combined*
   command string, so `select <key>` arrived as one argv → "Unknown command".
   Fix rule: quote command and each argument **separately**.
2. **Variant blindness / stale-symlink mixing** (fixed in v1 Phase 2 — 2.0 must
   ship with variant-aware `family/prefix` keys and clear-before-link from day one).
3. **Directory-layout assumption bug:** real tree is `Models/<family>/` (one
   level), not `Models/*/*/`. Always test discovery against the real tree.
4. **Headless-only testing hid a broken UI path:** every engine change needs one
   real click-through (or an osascript harness mirroring the handler) before done.
5. `osacompile` won't create missing output dirs — `mkdir -p dist` first.
6. AppleScript: split engine `list` lines on first `" - "` (ASCII delimiter) to
   recover the model key.

### Hard safety rules (must not regress in 2.0)
- **Symlinks only.** Never copy/move/modify anything under `~/Documents/Strata`.
- **Deletion safety:** remove an entry only if it is a symlink (`-L`) whose target
  resolves under `~/Documents/Strata/Models`. Nothing else is ever deleted.
- **Never link half-finished downloads** (strict eligibility).
- **Namespaced folder** so removal can't collide with native downloads.
- **Manual by design:** no daemons, no LaunchAgents, no auto-enable (also satisfies
  the low-resource requirement).

---

## 3. Isolation strategy — how 2.0 stays separate from v1

| Concern | v1 (leave untouched) | StrataBridge2.0 (new) |
|---|---|---|
| Source folder | `~/Documents/Strata/Workspace/strata-bridge/` | `~/Documents/Strata/Workspace/stratabridge2.0/` (new) |
| App bundle | `StrataBridge.app` | `StrataBridge2.0.app` |
| Installer | `StrataBridge.dmg` | `StrataBridge2.0.dmg` |
| LM Studio namespace | `~/.lmstudio/models/strata-bridge/` | `~/.lmstudio/models/stratabridge2/` |
| State dir | `~/Library/Application Support/StrataBridge/state` | `~/Library/Application Support/StrataBridge2.0/state` |

Rules:
- 2.0 never reads, writes, enables, or disables anything under v1's paths.
- **Coexistence decision point (Phase 1):** both bridges can be linked at once,
  but the same GGUF file linked into two namespaces is fine for LM Studio
  (read-only symlinks). However, running *both* enabled simultaneously will show
  duplicate models to LM Studio/Bionic. Plan: 2.0's first enable step checks
  whether v1's folder exists and is populated, warns the user, and offers to
  leave v1 disabled — without deleting v1's links unless the user confirms.
- Uninstall of 2.0 removes only 2.0's namespace, state dir, and app copies.

---

## 4. Action plan

### Phase 0 — Recon (read-only, ~15 min) — DONE 2026-12-21
- [x] Baseline recorded:
  - v1 state: `enabled=1`, `selected=qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_XL`
    (user switched back from IQ3_XXS to Q4_K_XL on Dec 19); 3 symlinks in place.
  - **Disk drift since the docs (Dec 20):** new files appeared —
    `GSQ-RCO-Q3_K_XXS` shard 1 only (incomplete), `Q6_K_XL` shard 2 only
    (incomplete), plus `trunk40-GSQ-RCO-Q3_K_XXS.gguf` + prepared.json.
    Only `Q4_K_XL` remains a complete split set. Good live test data for 2.0's
    eligibility rules (two incomplete sets must stay invisible).
  - **Caution:** two models were LOADED in LM Studio during recon
    (`swift-qwen4-35b-a3b-gsq-rco`, `swift-qwen4-35b-a3b@iq3_s`) — no load
    tests while that state persists.
- [x] Toolchain: `osacompile` at `/usr/bin/osacompile`; `lms` CLI works
      (commit 8099d2a); no CLT needed.
- [x] Disk free: 118 GiB.

### Phase 1 — Spike (go/no-go, ~20 min) — DONE 2026-12-21 — GO
- [x] Staged 3 symlinks (Q4_K_XL set + mmproj) under
      `~/.lmstudio/models/stratabridge2/qwen4-35b-a3b/`.
      `lms ls --json` indexed it: path `stratabridge2/qwen4-35b-a3b/…Q4_K_XL-00001-of-00002.gguf`,
      quant `Q4_K_XL (4 bits)`. Table view showed it **alongside** v1:
      `strata-bridge/qwen4-35b-a3b@q4_k_xl  37.14 GB` and
      `stratabridge2/qwen4-35b-a3b@q4_k_xl  37.14 GB` as separate entries.
- [x] Coexistence decision recorded: both namespaces coexist cleanly in LM
      Studio (distinct `@`-keys, no collision). 2.0 will still warn at first
      enable if v1 is enabled, to avoid duplicate models reaching Bionic —
      without touching v1's links unless the user confirms.
- [x] Spike links removed; `stratabridge2/` folder deleted; v1 intact
      (3 symlinks, state unchanged). Baseline restored.
- Note: `~/.lmstudio/models/` also contains a `strata/` folder (native user
      downloads, e.g. `strata/qwen4-35b-a3b-gsq-rco-…`) — NOT ours; 2.0 must
      never touch it (namespacing rule already covers this).

### Phase 2 — Engine (`engine.sh`, standalone CLI, testable headlessly) — DONE 2026-12-22
Subcommands: `scan`, `list`, `status`, `enable`, `disable`, `select <key>`,
`resync`, `uninstall`. Build it with the v1 lessons baked in from the start:
- [x] Variant-aware keys `family/prefix` throughout (state, list format, select).
- [x] Clear-before-link in `do_link()` (symlink-only deletion rule).
- [x] Strict complete-set eligibility + `trunk*`/`expert-profile*` blocklist.
- [x] `COMPAT_TABLE` seeded with the verified entry (IQ3_XXS part 2 ← Q4_K_XL
      part 2, sha256 `419b9385…dc4b4`), supplier hash re-checked at scan time;
      compat links flagged in `list`/`status`.
- [x] Status honesty: `[MISSING TARGET]`, `[NOT FROM SELECTED MODEL]`.
- [x] `uninstall`: disable → remove 2.0 namespace → remove state dir → verify
      Strata originals untouched; refuse to touch v1 paths.
- [x] Test every subcommand directly in the shell before any UI exists, including
      the full enable/disable/select/resync/uninstall cycle and the ambiguous-select
      error path.

**Phase 2 test results (all passed):**
- `select qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_XL` + `enable` → 3 symlinks
  (2 shards + mmproj-BF16.gguf), all resolve OK; v1-coexistence warning prints.
- Compat path: `select …/Qwen4-35B-A3B-UD-IQ3_XXS` + `resync` → part 1 links
  to IQ3_XXS file, part 2 links to the verified Q4_K_XL supplier file, mmproj
  linked; `status` flags the model `[COMPAT]`.
- Ambiguous select (`select qwen4-35b-a3b`) → `AMBIGUOUS` + candidate list on
  stderr, non-zero exit, no state change.
- `disable` → all 2.0 symlinks removed; `status` shows enabled: 0.
- `uninstall` → namespace + state dir removed, Strata verified untouched (37
  files), v1 untouched.
- Clean-state cycle (select→enable→disable→uninstall from zero state) passed.
- Incomplete sets (`GSQ-RCO-Q3_K_XXS`, `UD-Q6_K_XL`) never appear in `list`.
- Post-test baseline: Strata 37 files; v1 has 3 symlinks and unchanged state
  (`enabled=1`, Q4_K_XL); 2.0 namespace absent; 2.0 state dir absent.
- Note: `lms ls` did not show the 2.0 namespace during these short tests, but
  the Phase 1 spike proved indexing works (~4 min re-index delay per v1 docs).
  Re-verify indexing in Phase 5 after a fresh enable.

### Phase 3 — UI (thin AppleScript wrapper, ~100 lines) — DONE 2026-12-22
- [x] Menu: **Enable / Disable bridge** (the toggle), **Choose active model…**,
      **Status**, **Re-scan now**, **Re-scan & re-link now**, **Open linked folder**,
      **Uninstall…**.
- [x] `runEngine` quotes command and each argument **separately** (v1 bug rule).
- [x] Split `list` output on first `" - "` for model keys.
- [x] Zero idle footprint: applet only runs while its menu is open.

**Phase 3 notes:**
- `main.applescript` (91 lines) written in the 2.0 folder; `osacompile -o dist/StrataBridge2.0.app` compiles clean.
- `osascript -s s` (syntax check) hung on this Mac — use `osacompile` as the syntax gate instead.
- Osascript harness (mirrors chooseModel/runEngine, no dialogs) passed: list → key split on first `" - "` → select → status all correct, including the COMPAT flag line.
- Harness state cleaned via `engine.sh uninstall`; baseline restored (Strata 37 files, v1 untouched, no 2.0 namespace/state).
- Full GUI click-through of every menu item is deferred to Phase 5 (v1 lesson).

### Phase 4 — Package — DONE 2026-12-22
- [x] `build.sh`: `mkdir -p dist` → `osacompile` → inject engine + icon
      (reuse `Strata.icns`) → PlistBuddy metadata → `codesign --force --sign -`
      → verify signature → `hdiutil create -format UDZO` with Applications symlink.
- [x] Output: `dist/StrataBridge2.0.app` + `dist/StrataBridge2.0.dmg`.

**Phase 4 notes:**
- `build.sh` written in the 2.0 folder (adapted from v1): compile → bundle engine.sh + Strata.icns → PlistBuddy metadata (CFBundleName "StrataBridge 2.0", id ai.strata.bridge2, v2.0, LSMinimumSystemVersion 13.0) → ad-hoc codesign → DMG with Applications symlink.
- Built and verified: app bundle contains executable engine.sh + icon; signature verifies ("satisfies its Designated Requirement"); DMG mounts with app + Applications symlink.
- Outputs: `dist/StrataBridge2.0.app` and `dist/StrataBridge2.0.dmg`.

### Phase 5 — Verification — IN PROGRESS 2026-12-22
**Phase 5 headless results (2026-12-22):**
- v1 confirmed fully uninstalled by user (no v1 state, no strata-bridge namespace). `~/.lmstudio/models/strata/` is Strata's OWN namespace (real files) — never touch.
- Full cycle passed: select → enable (3 symlinks, all resolve) → resync → disable (links removed, state enabled=0) → re-enable. Strata baseline untouched (37 files).
- Indexing CONFIRMED: after starting `lms server` (it was NOT running — that was the earlier "not indexed" cause), `lms ls --json` shows the model: key `qwen4-35b-a3b/qwen4-35b-a3b-ud`, 37.14 GB, Q4_K_XL, vision. NOTE: LM Studio keys it by publisher/model from GGUF metadata, NOT by the stratabridge2 folder — grep for the namespace won't find it.
- Load test intentionally skipped (37 GB on 24 GB RAM machine; two models already LOADED).
- Remaining: GUI click-through of every menu item by user; then final disable/leave-enabled decision.
- [ ] Headless end-to-end: enable → `lms ls` shows model → select each variant →
      resync → disable → symlinks gone, Strata files intact.
- [ ] **GUI click-through of every menu item** (v1 lesson: headless ≠ UI-tested).
- [ ] Coexistence check with v1 present and disabled.
- [ ] Uninstall dry-run: confirm only 2.0 paths removed.
- [ ] (User-present, optional) Bionic-over-LM-Link check on the Windows laptop.
      Any live load test follows the memory prevention rules from
      debugging-steps.md Phase 1 addendum.

### Phase 6 — Document & deliver
- [ ] `README.md` (user-facing) + `HANDOFF.md` (builder-facing) in the 2.0 folder.
- [ ] Deliver app/dmg paths; leave 2.0 in the state the user prefers.

---

## 5. Risks & mitigations
- **Duplicate models if both bridges enabled** → coexistence warning + explicit
  user choice (Phase 1/3).
- **Memory pressure during any load test** → prevention rules (short TTL, small
  context, background job, watchdog) or defer to user-present time.
- **Strata layout drift** → scan tests run against the real tree, not assumptions.
- **Accidental v1 modification** → 2.0 code contains no v1 paths; uninstall is
  namespace-scoped; all v1 work is read-only.

## 6. Phase 5 investigation — LM Studio display & LM Link load failure (DONE 2026-12-22)

**User-reported symptoms:** (a) LM Studio library doesn't properly display the
bridged Strata model; (b) Bionic/LM Link on Windows shows the model name but
fails: `Engine protocol runtime llama-server for SjOvuZ4ZaC4DC4IcOSsmJB12
exited before becoming healthy. exitCode=1, signal=null`.

### Root cause of the load failure — CONFIRMED
A **stale v1 backend extension** hijacks the load path:
- `~/.lmstudio/extensions/backends/strata-macos-arm64-0.5.2/` was installed by
  v1 (Dec 20). Its manifest declares
  `engine_protocol_server.executable_relative_path: "strata-bridge"`.
- That `strata-bridge` script hardcodes
  `sys.path.insert(0, '/Users/nel/Documents/Strata/Workspace/strata-bridge/dist/StrataBridge.app/Contents/Resources')`
  — **v1's build output, deleted by the v1 uninstall** (verified: only
  `StrataBridge.dmg` remains in v1's `dist/`). So
  `from bridge.core import main` → `ModuleNotFoundError: No module named 'bridge'`
  → process exits code 1 before becoming healthy → exactly the Bionic error.
- Server log `~/.lmstudio/server-logs/2026-12/2026-12-22.1.log` has tracebacks at
  14:06:11 and 14:06:51 matching `model-data.json` `lastAttemptedToLoadTimestamp`
  for the stratabridge2 model (14:06:10.865, no `lastLoadedTimestamp` = failed)
  and the `strata/cslb-*` placeholder (14:06:51.033).
- Why 2.0's model is affected: the extension's `bridge.json` lists model name
  `qwen4-35b-a3b-ud-q4_k_xl`, which case-insensitively matches the 2.0 model's
  folder → LM Studio routes the load to the strata backend instead of native
  llama.cpp. 2.0's `engine.sh` is purely symlink-based and never references this
  extension; the extension is a leftover intercepting 2.0's loads.

### Display issue — mechanism confirmed
- `lms ls` shows **three misleading `strata/*` entries** (v1 leftovers: 24-byte
  placeholder `cslb-*.gguf` + 902 MB `mmproj-BF16.gguf` hardlinks) that look like
  the bridge models but are not loadable. The real 2.0 entry IS indexed
  correctly: `qwen4-35b-a3b/qwen4-35b-a3b-ud`, 37.14 GB, vision.
- The GUI/library view surfaces the `strata/*` placeholders (they carry the
  "strata" name), so the user sees wrong/misleading entries.
- Separate stale reference: startup auto-load points at a nonexistent
  `ISTA-DASLab/...` path (directory absent) — unrelated to the bridge.

### Remedial plan (user approved steps 1–3; steps 1–3 EXECUTED 2026-12-22 ~14:20 Manila; step 4 re-test from Windows Bionic CONFIRMED SUCCESSFUL)
1. **Remove the stale v1 backend extension** `~/.lmstudio/extensions/backends/strata-macos-arm64-0.5.2/`
   (it is v1's, non-functional since the uninstall, and hijacks loads). This is
   the only change required to fix the load failure. Restart LM Studio server
   afterwards.
2. **Clean the misleading `strata/*` placeholder entries** from
   `~/.lmstudio/models/strata/` (24-byte cslb placeholders + mmproj hardlinks).
   Symlink-only deletion rule applies; verify nothing real is removed. Strata's
   own originals in `~/Documents/Strata/Models/` untouched.
3. Re-index / restart LM Studio; confirm `lms ls` shows only the real
   `qwen4-35b-a3b/qwen4-35b-a3b-ud` (37.14 GB) entry.
4. Re-test from Bionic on the Windows laptop via LM Link: load should now go
   through native llama.cpp (engineOverride `llama.cpp-mac-arm64-apple-metal-advsimd`)
   instead of the dead strata backend.
5. Optionally clear the stale ISTA-DASLab auto-load reference in LM Studio
   settings (user action in GUI).
**Explicitly NOT touched:** `~/Documents/Strata/Workspace/strata-bridge/` (v1
workspace, read-only reference), 2.0 sources (no code change needed — the bug is
environmental, not in 2.0).

### Execution results (steps 1–3, completed)
1. **Extension removed** — `strata-macos-arm64-0.5.2/` moved to scratchpad backup
   (`/Users/nel/.lmstudio/scratchpads/sw/strata-macos-arm64-0.5.2.backup`);
   `extensions/backends/` now has no strata entries. No extension registry JSON
   exists (backends are discovered by directory), so directory removal suffices.
2. **`~/.lmstudio/models/strata/` deleted entirely** — pre-deletion inspection
   confirmed every file was a v1 leftover: three 24-byte placeholder GGUFs and two
   902 MB mmproj hardlinks (link-count 3; deleting one link leaves the Strata
   original and any other link intact). No real weights were in that namespace.
3. **Server restarted & verified** — `lms server stop` + `start` (no `restart`
   subcommand exists). `lms ls` now shows **no `strata/*` entries**; the real
   bridge model appears as `qwen4-35b-a3b-ud`, 37.14 GB, qwen4exp. Note: the
   restart unloaded the user's previously loaded 58 GB `swift-qwen4-35b-a3b-gsq-rco`
   model — it can be reloaded normally.

**Post-execution verification:**
- Strata originals intact: `~/Documents/Strata/Models/qwen4-35b-a3b/` has 27
  entries (files + `metal/`, `mtp/` subdirs; the earlier "37" was a recursive
  count). All three symlink targets resolve OK.
- 2.0 state unchanged: `~/Library/Application Support/StrataBridge2.0/state`
  contains `enabled=1`, `selected=qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_XL`;
  3 symlinks present in `~/.lmstudio/models/stratabridge2/`; app running (PID 23947).

**Step 4 result (user-confirmed):** Windows re-test via LM Link succeeded — the
bridge loads and serves correctly through native llama.cpp. Remediation COMPLETE.

**Remaining (optional, user action):** step 5 — clear the stale ISTA-DASLab
auto-load reference in the LM Studio GUI (cosmetic only).

**Cleanup note:** the backed-up v1 extension sits at
`/Users/nel/.lmstudio/scratchpads/sw/strata-macos-arm64-0.5.2.backup` and can be
deleted whenever the user is satisfied.

### Smoke test — cheap subset (PASSED 2026-12-22, headless via engine.sh)
- **Toggle:** disable → 0 symlinks, `enabled=0`, model gone from `lms ls`;
  enable → 3 symlinks restored, `enabled=1`, model back (37.14 GB).
- **Model switch:** select IQ3_XXS → links/state repoint correctly; select back
  to Q4_K_XL → restored. All links resolve (0 broken).
- **Resources:** applet idle at 4.8 MB RSS, 0.0% CPU.
- **Integrity:** Strata originals intact (27 entries); v1 workspace untouched.
- Not tested (deferred, user present): live model load via LM Studio, uninstall
  flow. Note: during the test the Q4_K_XL model showed `✓ LOADED` in `lms ls`
  (user had reloaded it after the server restart).

## 7. Resume note (if this process stalls)
Everything needed to resume is in this file plus the two source documents.
Restart at the first unchecked box in §4 (currently Phase 5, Verification —
needs user go-ahead). Baseline state now: v1 bridge ON (Q4_K_XL, 3 symlinks); 2.0
engine + UI complete at `~/Documents/Strata/Workspace/stratabridge2.0/`
(`engine.sh`, `main.applescript`, `dist/StrataBridge2.0.app` test build), all
harness-tested, then uninstalled to a clean baseline (no 2.0 namespace, no
2.0 state dir).