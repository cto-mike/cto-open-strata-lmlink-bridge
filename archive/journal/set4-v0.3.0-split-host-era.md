# Journal archive — Set 4: v0.3.0 & split-host era (2026-12-15 → 2026-12-16)
> Moved verbatim out of PROGRESS.md on 2026-12-18 to keep the working journal small. Append-only history: do not edit entries here.

### 2026-12-16 06:25 EST (GMT-5) - v0.3.0 release completed on both forges

Follows the 06:10 entry (docs closure + bump). Everything below verified, not just executed:

- **Commits:** `d8d1af0` (docs: Phase 4b closure + `docs/VALIDATION.md`) and `6d8e33b` (release:
  version bump 0.2.0 -> 0.3.0, CHANGELOG cut, README current; suite **127 passed** on the bump).
  Annotated tag **`v0.3.0`** on `6d8e33b`; pushed to Forgejo (main `28e4d9b..6d8e33b` + tag).
- **Mirror:** `make_public_mirror.ps1` re-run clean (90 commits parsed; zero [redacted]/[redacted]/
  [redacted-account]/[redacted-domain] hits in content, messages or identities) — GitHub main `0ccb8bf..0a62ca5`
  + tag `v0.3.0`.
- **Artifacts:** canonical zip built from the tagged tree
  (`dist/strata-lmlink-bridge-0.3.0-windows-x86_64.zip`, 235,785 B) -> Forgejo release **id 3**;
  redacted zip built inside a fresh clone of the GitHub mirror (233,122 B) -> GitHub release
  **`484671485`** (uploaded via the legacy `uploads.github.com` host — the `api.github.com` asset
  route still 404s for this account). `StrataBridge-0.2.0-macos-universal.dmg` (393,794 B, the
  0.2.0 universal build) attached to **both**, keeping its version-explicit name as an honest
  signal; release body + GitHub asset label say "macOS side unchanged since 0.2.0" (mikeomni's
  call — the mac side was untouched this release; a fresh dmg needs shrapnelrp's Mac).
- **Release bodies** carry the "Downloads - pick your platform" table (Windows row + macOS row);
  the GitHub copy keeps the read-only-mirror footer last.
- **Forgejo quirk hit again and worked around:** no per-asset rename/delete route, so the first
  upload (dmg named `StrataBridge.dmg`) was fixed by deleting and recreating the release (id
  happened to stay 3) and re-uploading with the OS-explicit filename.
- **Anonymous verification (GitHub):** repo GET 200, `private=false`, Windows asset download 200
  (233,122 B). Forgejo release verified via authenticated tag lookup (both assets listed).

### 2026-12-16 06:10 EST (GMT-5) - Phase 4b closed; documentation finalized; v0.3.0 release prep

User asked for a documentation pass and whether the plan had reached the end: "Have we completed
Phase 4B? Meaning we have covered up to Phase 5." Status check and outcome:

- **Phase 4b verdict:** the exit criterion (AC-2/AC-3 demonstrated and logged on real hardware)
  is met in substance — the split-host topology ran live across two physical machines on Dec 15–16
  (Bionic + bridge on the dev machine → remote Strata at `strata-server.local:47832`): load,
  streamed multi-turn chat, tool sessions (30 tools forwarded), `n_ctx=131072` accepted by Bionic,
  and vision (OQ-5) confirmed by the user and by a real task (Bionic regenerated an SVG from an
  attached image, screenshot 06:00 EST). Two drills were never run and are recorded as optional:
  (1) restarting the upstream mid-session to watch the one-retry behavior live (the retry path
  exists in the engine — `core.py` "retry: upstream answered … before the reply" — and is
  unit-tested); (2) a second-device LM Link swap-semantics test *with* the bridge in the loop (the
  no-bridge variant was proven in Phase 5; the wrong-model guard was seen live 02:49 EST). SPEC
  already treats full second-host AC-11 as non-blocking for shipping; mikeomni confirmed: mark 4b
  complete with the drills noted.
- **Docs finalized:** new `docs/VALIDATION.md` (the Phase 4b step-4 record PLAN asked for);
  PROGRESS phase checkbox + Resume-here + this entry; PLAN 4b marked complete; README status
  section brought current (it still said "Phases 0–4a complete … awaits a second machine") and the
  quickstart alias bumped; CHANGELOG `[Unreleased]` cut as `[0.3.0]`; TESTED.md gained the vision
  task PASS row and its "Not tested yet" section updated.
- **v0.3.0 release (mikeomni's request):** version bump (pyproject + `bridge/__init__.py` +
  uv.lock), full suite, push both forges, annotated tag, fresh Windows zip + the 0.2.0 macOS dmg
  labeled "unchanged since 0.2.0" (mac side untouched this release; mikeomni's call). Details in
  the release journal entry that follows once cut.

### 2026-12-16 06:00 EST (GMT-5) - Self-contained vision: entry mmproj points in-folder; installer keeps it when source is gone

- User asked to minimize end-user dependencies. Two changes close the 05:55 caveat:
  - **Live entry:** `mmproj` repointed from `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-
    GGUF\mmproj-F32.gguf` to the picker-folder copy `models\strata\pc2-inkling-2-mini-sq-20\
    mmproj-Inkling-2-Mini-F32.gguf` (verified: path exists). The hard link shares the same
    inode, so this costs nothing and the entry survives deletion/moving of the `unsloth\` folder.
  - **Installer:** in the mmproj block, a missing source path no longer means "skipped → pruned".
    If the picker folder already carries an `mmproj-*.gguf`, the re-run keeps it and reports
    `keeping <path>: <source> is missing, but the folder already carries a projector` - so a
    self-contained setup survives even if someone records an external path that later disappears.
- Test: `test_self_contained_projector_kept_when_source_missing` (install, delete the source,
  re-install, the in-folder projector must still be there). Installer tests 37 passed; suite 127.
- Docs: TROUBLESHOOTING projector steps now record the **picker-folder copy** in the entry and
  state the file is detection-only (inference stays on the Strata server); CHANGELOG [Unreleased].

### 2026-12-16 05:55 EST (GMT-5) - Bionic vision confirmed working; mmproj is detection-only, inference stays remote

- User: "Bionic reports it can see now." The 05:50 fix (projector hard-link + entry `mmproj`)
  closes the vision gap; TESTED row flipped to PASS. This completes the 05:17 report end to end:
  context (131072) PASS, vision PASS.
- Question answered for the user: does the linked `mmproj-F32.gguf` need to be present locally, or
  is vision served by Strata? Both/neither-precisely: **inference is entirely remote** (Strata's
  inkling model has its own vision encoder; the bridge forwards the image payload unchanged), and
  the local projector file is **never loaded** for this entry — LM Studio only checks that an
  `mmproj-*.gguf` exists next to the model GGUF to offer the image button. It's a hard link, so no
  extra disk. Caveat recorded: the entry's `mmproj` points at the `unsloth\Inkling-2-Mini-GGUF\`
  copy, so if that folder is removed a future install run would print "skipped … missing" and
  prune the picker-folder link. Self-contained alternative (repoint `mmproj` at the picker-folder
  copy) offered; not done until asked.

### 2026-12-16 05:50 EST (GMT-5) - Bionic vision: real lever is the mmproj projector file; live fix linked

- User applied the props fix and reloaded: bridge.json verified (`props.modalities.vision: true`),
  engine restarted 05:41:51 (`props: n_ctx=131072`), and the 05:42:27 chat even carried an attached
  PNG - yet Bionic still refused with "The current model can't view images … enable the vision
  subagent". So Bionic's image capability does **not** come from the backend's `/props`.
- Root cause: LM Studio marks a model vision-capable when an **`mmproj-*.gguf` sits next to the
  model GGUF** in its models folder (installer.py L560 says exactly this for local installs; the
  entry's `mmproj` field feeds that linking). Split-host entries have `mmproj: null` and nothing in
  the picker folder, so the model reads as text-only regardless of props. Probed the machine for
  LM Studio's own API ports as an alternative explanation - 1234 refused, 41343 404-everything,
  61298 is the websocket (LM Link) endpoint; no HTTP `/v1/models` to inspect, and the mmproj rule
  already explains the screenshot.
- Live fix: hard-linked `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf` (1.27
  GB, same model family the bridge serves) into
  `D:\AI\lmstudio\models\strata\pc2-inkling-2-mini-sq-20\mmproj-Inkling-2-Mini-F32.gguf`, then
  `.\config.ps1 add-model --name pc2-inkling-2-mini-sq-20 --set "mmproj=<projector>"` (verified in
  bridge.json; the installer's prune keeps the link because the entry now names the projector).
- Durable: wizard split-host flow prints a projector hint when the probe detects vision ("LM
  Studio's image-upload button keys off an mmproj-*.gguf next to the picker GGUF…"); TROUBLESHOOTING
  vision section restructured into the two levers (projector file + props); end-to-end guide
  updated. Tooling note: `python -m bridge.configtool` has no `__main__` and silently exits 0 -
  use `config.ps1` (this bit me once this session).
- Test: awaiting user reload + fresh Bionic chat with an image (TESTED row PENDING).

### 2026-12-16 05:35 EST (GMT-5) - Context fix PASS; wizard captures modalities (vision); docs sanitized + end-to-end guide

- The user confirmed the context fix live: "It seems to have worked" - bridge log 05:03:11 `props:
  n_ctx=131072 slots=1`, three chat turns (33/2/1 messages) through 05:04:06, Bionic accepts the
  larger window. TESTED.md row flipped to PASS. The red box in LM Studio's load settings is just
  its UI flagging the value on the placeholder GGUF - the bridge reads `props.context_length`.
- **New gap (user-reported 05:17 EST):** during a Bionic test generating an SVG, the bridge-served
  model showed no tool-use/vision capability. Root cause: the synthesized `/props` defaults
  `modalities` to all-false and nothing overrode it - even though a read-only probe re-verified
  05:26 EST that upstream reports `architecture.input_modalities: ["text", "image"]` (plus
  `output_modalities: ["text"]`) for `inkling-2-mini-sq-20`.
- Durable fix (this commit): `probe_server` parses `input_modalities` when every listing that
  reports it agrees and something beyond text is present -> `Probe.mods`; `build_standin` writes
  `props.modalities`; both install paths (Q&A + known-good reload, which prefers a fresh probe)
  carry it; the known-good record stores it; the wizard's probe report prints what it records
  (`records: context_length=..., modalities=vision`). No bridge-runtime change needed: both
  runtimes already merge the entry's modalities over the all-false defaults. Existing entries:
  `config add-model --set props.modalities.vision=true` + reload (`--set` handles nested keys).
  **Tool-use:** chat requests' `tools` array is forwarded unchanged (log shows `tools=N`); this
  stack has no `/props` field for tool support, so a client hiding tool options is doing
  client-side detection - documented, not fixable bridge-side.
- Tests: `_HandlerMods`/`_HandlerTextOnlyMods` + `test_probe_captures_modalities` /
  `test_probe_ignores_text_only_modalities` / `test_build_standin_modalities` - **suite 126 green**.
  Live verification PENDING (TESTED row): reload or re-run the wizard, then check Bionic offers
  image input for the entry.
- Same session, before this: internal LAN address `192.168.x.x` substituted with
  `strata-server.local` across PROGRESS/TESTED/TROUBLESHOOTING/docs + the flow SVG (commit
  f6da1ec) so nothing internal is pushed to GitHub; scanned for real api keys - none in tracked
  files. New `docs/END-TO-END-EXAMPLE.md` (install -> wizard -> LM Studio -> chat -> Bionic ->
  SVG test) with three SVG diagrams built from the user's screenshots (commit bdfdda2).

**Next action:** user reloads the model (or re-runs the wizard) and confirms Bionic shows the image
capability; then flip the TESTED row. GitHub mirror still waiting on repo creation - repo is now
safe to push.

### 2026-12-16 05:10 EST (GMT-5) - Bionic context: live fix applied (props.context_length=131072); wizard auto-captures it

- The user tried the LM Studio-side fix: typed 131072 into the load settings' Context Length
  (field outlined red), reloaded (engine restarted 04:46:34) - no effect. Evidence: the engine
  launched with `--ctx-size 1310` (LM Studio clamped the value it didn't accept) and the log still
  read `props: n_ctx=4096`. **The 04:45 diagnosis was half wrong:** the advertised window does not
  come from `--ctx-size` at all - the bridge synthesizes `/props` from the bridge.json entry's
  `props.context_length`, defaulting to 4096 (`bridge/core.py` synth_props; C# engine mirror).
  LM Studio's slider only feeds `--ctx-size`, which the bridge ignores for props.
- Live fix applied with the project's own tooling: `config add-model --name pc2-inkling-2-mini-sq-20
  --set props.context_length=131072` (upsert; verified in bridge.json). Upstream truth re-confirmed
  read-only: `/v1/models` → `context_length: 131072`. User must **reload the model in LM Studio**
  (engine caches the entry at startup) and start a fresh Bionic chat; log should then show
  `props: n_ctx=131072`. TESTED row awaits that confirmation.
- Durable code: split-host wizard now captures the window automatically -
  `probe_server` returns `ctx` (the agreed `context_length` across listed models), `build_standin`
  writes it as `props`, `run_configs` carries `props` into the entry, the known-good record saves
  it (reload prefers a fresh probe over a stale record), and `config probe` prints a `context:`
  line so existing entries have a documented fix path. Tests: probe ctx capture + None case,
  standin props, run_configs props passthrough/absence, config-probe output (suite 120 → 123, all
  green). Note for future sessions: `python -m bridge.configtool` exits 0 silently (no main
  guard) - always go through `python -m bridge.installer config ...` / `config.ps1`.
- Docs: TROUBLESHOOTING "Not enough context space" section rewritten around the real lever
  (probe → add-model --set → reload → fresh chat; wizard auto-capture; stub metadata demoted to
  red herring); CHANGELOG [Unreleased] Added entry.

### 2026-12-16 04:45 EST (GMT-5) - Prefix live PASS; Bionic "Not enough context space" root-caused (advertised ctx 4096)

- User re-ran the installer/wizard after the prefix commit: picker folder now holds
  `cslb-pc2-inkling-2-mini-sq-20.gguf` (24-byte stub), bridge.json carries `"name_prefix": "cslb-"`
  and entry `pc2-inkling-2-mini-sq-20` with `serves: inkling-2-mini-sq-20`. Bridge log 04:18:29
  start on the cslb link → 04:18:30 ready; LM Studio chat confirmed working (user screenshot).
  **Rename verified live - feature done.**
- New failure: Bionic errors "Not enough context space …" on every message. Read-only evidence:
  engine cmdline `strata-bridge.exe ... --ctx-size 4096` (LM Studio's per-model context setting;
  the stub has no GGUF metadata so LM Studio uses its small default) and log `props: n_ctx=4096`;
  upstream `/v1/models` (authenticated, read-only) reports `context_length: 131072` for
  `inkling-2-mini-sq-20`. Chats do reach the bridge (04:19/04:25/04:29 log lines) - the refusal is
  Bionic's client-side pre-check against the advertised 4K. LM Studio copes at 4096 by trimming
  history, which is why it chats fine.
- Fixes offered to the user: raise Context Length in LM Studio's model load settings (reload +
  fresh chat), and/or Bionic Settings → Context Override. Duplicate Bionic entries (same name,
  local icon vs network icon) explained as two providers exposing the same LM Studio - cosmetic.
  Durable code fix if the LM Studio slider is capped for metadata-less stubs: embed
  `general.architecture` + `<arch>.context_length` in `GGUF_STUB` - **not done yet**, pending the
  user's slider outcome (don't disturb a working load speculatively).
- Docs: TROUBLESHOOTING new section "Bionic says 'Not enough context space …' while LM Studio
  chats fine" (also covers the duplicate-entry cosmetics); TESTED row flipped to PARTIAL with the
  evidence above. No code changes; suite still 120.

### 2026-12-16 04:15 EST (GMT-5) - `cslb-` picker-name prefix for bridge-served models

- Implemented the user's request (confirmed by questions: prefix `cslb-`, all bridge-served
  entries, existing entries renamed on reinstall). Design: the prefix lands on the **picker link
  filename only** (`link_base`), which is what LM Studio indexes and Bionic shows; the entry
  `name`, the `strata/<name>` folder, the routing rules and `serves` are untouched, so engine
  matching (folder rule / gguf realpath) is unaffected and the serves-offer comparison stays
  honest. An explicit `link_name` wins as-is (no prefix, no double-prefix); top-level
  `"name_prefix"` in bridge.json changes or disables the prefix (`""`), is written by install and
  carried across reinstalls; `_check_bridge` validates it. The wizard placeholder keeps its bare
  name (a source file, never shown in the picker). Existing entries rename by re-running the
  installer: the old link is pruned by the existing keep-set logic, the new prefixed link made.
- Tests: link_base rules (default/empty/double-prefix/sanitization/explicit link_name), install
  prefixes + routing unchanged + reinstall idempotent, custom/empty-prefix relink + prune,
  configtool validation. Updated 11 existing assertions to the prefixed names. Suite: **120
  passed** (was 116).
- Docs: CHANGELOG [Unreleased]; TROUBLESHOOTING naming-table row + Bionic paragraph rewritten (the
  automatic prefix replaces the manual `via-strata-bridge` marker advice, which stays available as
  `link_name`); README link_name paragraph. TESTED.md gains a PENDING row for the live rename
  verification.

### 2026-12-16 03:50 EST (GMT-5) - Split-host re-test PASS (user-confirmed); `clean --all` used live; name-prefix request

- The user confirmed the split-host re-test: after `clean.ps1 --all` + wizard re-run, the entry
  `inkling-2-mini-sq-20` (registered under the served name) loaded with **no delay** and chatted.
  Bridge-log evidence: 02:49 wrong-model give-ups (pre-fix shape, `pc2-...` vs served id), then
  03:40:10 start → 03:40:11 "ready: upstream serves inkling-2-mini-sq-20" (synthesized props,
  n_ctx=4096 slots=1) → 3 streamed chat turns with tools through 03:41:37. TESTED.md PENDING row
  flipped to PASS; the "Not tested yet" split-host bullet is closed (remaining: long sessions,
  several bridge-served entries at once).
- `clean` used for real: `--all` removed both known-good records (plaintext keys gone) and the
  `pc2-...` dummy. Rough edge noted: the user typed `--lists`, which is not an option (the bare
  invocation lists); argparse rejects unknown flags with usage — acceptable, no change.
- Answered in chat: one LM Link connection multiplexes every configured model (routing is
  per-request by name inside the bridge), and one bridge already supports multiple simultaneous
  upstreams — each `bridge.json` entry carries its own `url` + `api_key`.
- New request: an automatic distinctive prefix on bridge-served picker names (user suggested
  `cslb`) so Bionic's list distinguishes them from real local GGUFs (screenshot: "Inkling 2 Mini
  Sq 20" with a plain GGUF icon, indistinguishable from local files). Design questions sent to
  the user (prefix string, scope, migration of existing entries); implementation follows answers.

### 2026-12-16 03:05 EST (GMT-5) - `clean` command: saved connections + dummy models, listing by default

User request: "add a tool or config option to clear previously saved connections and dummy models
in case the bridge needs cleaning." Scope confirmed with the user up front: dummies get removed
**fully** (placeholder file + picker link + registry entry), connections = known-good records only
(the live `bridge.json` and the installed engine are not touched by that part).

- `bridge/installer.py`: new `clean` subcommand + `_placeholder_gguf` helper. No flags = **list
  only** (safe by default): counts and describes the known-good records (`wizard.list_known_goods` /
  `describe_good`) and the dummy models - registry entries whose `gguf` file byte-equals
  `wizard.GGUF_STUB` (the 24-byte placeholder; a real GGUF never matches). `--connections` deletes
  the record files (+ the folder when empty); `--dummies` deletes each placeholder, its
  `models\strata\<name>` picker files and folder, and rewrites `bridge.json` without those entries;
  `--all` = both. `wizard` is imported **inside** the function (wizard imports installer at module
  level - a top-level import would be circular). Thin wrappers `clean.py` / `clean.ps1` mirror the
  uninstall pattern; `clean` joins the changes-summary in `main`. Also added to
  `tools/make_release.ps1` so the release zip carries it.
- Tests: 5 new in `tests/test_installer.py` (nothing-to-clean edge; listing removes nothing;
  `--connections` keeps dummies; `--dummies` full removal keeps the real model; `--all`).
  **116 green** (full run ~3 min; the pytest-asyncio stderr warning is pre-existing noise).
- Live check (read-only by design): `python clean.py` on the dev machine found 2 known-good records
  (both split-host `http://strata-server.local:47832`, plaintext api key inside - deleting them is a
  key-hygiene win) and 1 dummy (`pc2-inkling-2-mini-sq-20`, placeholder + picker under
  `D:\AI\lmstudio\models\strata\`). Nothing removed. **Caution:** the PENDING split-host re-test
  loads that very placeholder entry - do not run `clean --dummies` before it.
- Docs: README command list, CHANGELOG [Unreleased] Added, TROUBLESHOOTING "leftover state"
  section, TESTED.md row.

### 2026-12-16 02:16 EST (GMT-5) - Split-host load stall: /health fallback, /props synthesis, `serves` rename mapping

**Symptom (user's live test, ~02:00 EST).** Split-host installed via the wizard (placeholder GGUF),
remote Strata `http://strata-server.local:47832` serving `inkling-2-mini-sq-20`, picker entry
`pc2-inkling-2-mini-sq-20`. LM Studio's load bar stalled at ~97%, then "Server stopped." and the
model unloaded. Question asked: does LM Studio do extra preparation before 100%, and did something
break?

**Diagnosis (read-only probes against the remote; the live local server was never touched).**
Nothing was broken remotely, and nothing extra happens in LM Studio before 100% - the bridge engine
gave up on readiness:

1. The engine's ready gate (`ensure_upstream`/`watch`, mirrored in `strata-bridge.cs`) treated only
   a `/health` answer with `loaded: true` as "upstream ready". This remote Strata build **404s
   `/health`** (probes at 00:47/00:59 confirmed), so the gate never opened: LM Studio polled the
   engine's `/health` (503 "Loading model"), stalled near the end, and eventually aborted the load,
   killing the engine (LM Studio server log: `[19MS] Server stopped.`).
2. Latent second bug: the entry `Name` (`pc2-inkling-2-mini-sq-20`) != the served id
   (`inkling-2-mini-sq-20`), so even with readiness fixed the wrong-model give-up would have fired.
3. The remote also 404s `/props`; the engine relayed that 404, which LM Studio reads as a failed
   load.

**Fix (both implementations: `bridge/core.py` and `engine/strata-bridge.cs`, exe rebuilt).**

- `upstream_health()` now returns `(reachable, serving, loaded, key_rejected)`: `/health` is used
  only when its JSON carries `model`/`loaded` keys; otherwise the engine falls back to
  `/v1/models` - a 200 with a `data` list means "up and serving" (serving = the entry's expected id
  when listed, else the first id). A 401/403/405 there is reported as `key_rejected`, so `watch()`
  gives up immediately with a "push a new key" hint instead of hanging to the deadline.
- `/props`: when the upstream 404s (or answers non-200/partial), the engine synthesizes props for
  **any** kind, not just `openai` - a relayed 404 read as a failed load.
- New optional **`serves`** field in bridge.json entries: the id the upstream actually serves when
  the picker `name` is a display rename. The engine matches on `serves or name`, rewrites chat
  requests to the served id, and the wrong-model message names both ids and mentions `serves` when
  the entry is renamed. `installer.run_configs` carries `serves` from stand-in configs into
  registry entries; protection/status/doctor comparisons use `serves or name`.
- Wizard: after the model-name question it offers to record the mapping when the name differs from
  what the server serves (single id -> Y/n confirm; several ids -> numbered pick), passes it into
  the stand-in and the known-good record; `install_saved_split` and `notice_after_install` are
  serves-aware.

**Tests.** Suite 101 -> **111 green**: core (health-fallback readiness, serves preference + chat
rewrite, renamed-entry wrong model, serves-hint message, rejected-key fast give-up, /props
synthesis on a Strata-kind upstream), wizard (stand-in `serves`, run-config passthrough,
`_offer_serves` unit, end-to-end renamed split-host flow), installer (serves carried into entries).

**Docs.** TROUBLESHOOTING new symptom section ("load stalls near the end, then Server stopped") +
serves note under "wrong model shown"; CHANGELOG [Unreleased] Fixed section; TESTED.md: FAIL
(diagnosed) row for the live attempt + PENDING re-test row.

**Live re-test:** PENDING - re-run the wizard against `strata-server.local:47832` (accept placeholder +
serves offer), restart LM Studio, load + chat.

### 2026-12-16 01:40 EST (GMT-5) - Split-host: wizard generates a placeholder GGUF; picker entry without a 24 GB copy

- User re-ran the wizard against the remote server and pressed Enter at the GGUF prompt (the
  documented backend-only path); after an `lms` refresh the remote model still did not appear in
  LM Studio's picker (screenshot ~01:24 EST). That is the flag working as designed — `--no-models`
  registers no entries, and LM Studio lists only models it has indexed, and index entries come from
  files — but it showed the flow forces a choice between a 24 GB copy and no picker entry at all.
- Fix (user's suggestion: "a default suggested dummy based on the model name ... stored [in the]
  bridge working directory"): the GGUF prompt's empty answer now offers to *generate* a placeholder
  — 24 bytes, a structurally valid GGUF (magic + v3 + zero tensors + zero metadata KVs) — in the
  bridge's working directory (`extensions/backends/strata-<arch>-<ver>/<model>.gguf`, named via the
  existing `link_base` slug), then the full install proceeds (stand-in → store link → bridge.json
  → picker entry). The bridge never reads the file's contents (`FindEntry` matches the path), so
  this is safe by design; the real header keeps the stub harmless if anything sniffs it.
  Declining (`n`) keeps the old backend-only behaviour.
- Found while testing: the installer's "files left from another llama.cpp version" cleanup deleted
  any non-OWN_FILES file in the bridge dir — including the fresh placeholder. The cleanup now
  spares `.gguf` (a runtime never ships one; only wizard placeholders live there). Regression test
  added (leftover `.dll` still removed, placeholder survives).
- Also: known-good records that carry a model but no gguf are now labelled "[no local file:
  restores the backend only, registers no model]" so a one-pick reload cannot silently repeat the
  backend-only trap.
- Tests: wizard placeholder flow (stub bytes, stand-in `--native`, bridge.json gguf, store link,
  "wrote placeholder" message), backend-only flow updated (decline → no placeholder file), installer
  cleanup keeps `.gguf`, describe_good labelling. **101 tests green.**
- Not yet verified live: whether LM Studio indexes a 24-byte placeholder (the one unproven link —
  PLAN.md's "confirm LM Studio loads a placeholder GGUF"). The next wizard run + load test settles
  it; TROUBLESHOOTING will record the outcome.
- **Next:** re-run the wizard (accept the placeholder), restart LM Studio, load + chat through the
  bridge — Phase 4b's remaining gap.

### 2026-12-16 00:59 EST (GMT-5) - Remote Strata api key verified live; server serves inkling-2-mini-sq-20

- User ran `.\config.ps1 probe http://strata-server.local:47832 --api-key <key>` on the dev machine:
  `health: (no /health endpoint - 404; that's fine, /v1/models below is the real test)` then
  `serves: inkling-2-mini-sq-20`, exit 0. The reworked probe + `/health`-404 tolerance work
  end-to-end against the live remote server, and the user's api key is valid (no REJECTED/401).
- This closes the "could not reach" investigation from the 00:47 entry: the server was reachable
  all along; the wizard/probe now say so. TESTED.md PARTIAL row updated (key + model list
  verified; chat/inference still pending).
- **Next:** re-run the wizard to install the split-host config against
  `http://strata-server.local:47832`, then a load/chat test through the bridge - the remaining
  Phase 4b gap.

### 2026-12-16 00:47 EST (GMT-5) - Wizard probe: "reachable" ≠ "rejected"; api-key paste fingerprint; config probe health-404 tolerance

- User set up a **new remote Strata server** at `http://strata-server.local:47832` and ran the wizard. It
  said "could not reach http://strata-server.local:47832 (health: <urlopen error timed out>)"; pasting the
  API key with CTRL-V/right-click showed nothing; and a browser at the bare `/v1` path said "Not
  found". The user aborted the wizard install and asked to **verify the connection first**.
- **Live read-only probes** against the remote box (never the protected local server): `GET /health`
  → **404** fast; `GET /v1/models` → **401** without a key. So the server **is reachable** and simply
  wants a key — and `/health` is not a route on this build. The browser "Not found" on bare `/v1` is
  expected (not a route). The wizard's "timed out" was a transient/strict-probe artifact, not a dead
  server.
- **Root cause in `wizard.probe_server`:** it treated a non-200 `/health` (here 404) as "unreachable",
  so a perfectly reachable server that 404s `/health` read as dead. Rewritten to a
  `Probe(reachable, health, ids, err, status)` namedtuple: `reachable` = *any* HTTP answer (even
  4xx/5xx); `err` = connection-level failure only (timeout/refused); `status` = the HTTP code of the
  `/v1/models` answer. Auth rejection (401/403/405) is now reported as "reachable but rejected the api
  key", never "could not reach". `/health` 404 tolerated. Timeout default 5 s → 8 s. No retry logic.
- **`config.ps1 probe` had the same bug** (`cmd_probe`): a `/health` 404 set `ok=False` → exit 1 even
  when `/v1/models` worked. Since the remote server 404s `/health`, the recommended verification
  command would have falsely failed. Fixed: a `/health` 404 now prints a tolerant note and the
  `/v1/models` check is the gate; other `/health` errors stay fatal.
- **Key-paste feedback:** `_ask_key` now prints a fingerprint after reading — `key received: N
  characters (ab...xy)` (masked if ≤ 6 chars) — so a pasted key can be confirmed without revealing it.
  Empty input says "no key entered - proceeding without one". Also fixed a `save_known_good` collision:
  two saves on the same coarse clock tick bump the microsecond part so names stay unique **and** sort
  newest-first (a `-2` suffix would break the sort).
- **Tests:** three new wizard tests (probe reachable-when-`/health`-missing, probe auth-rejection-is-not-
  unreachable, `_ask_key` fingerprint) + one configtool test (probe tolerates missing health). Flow
  tests untouched (they assert "could not reach" for genuinely dead ports, which still holds).
  **Full suite 99 passed** (was 95 at `f8717fc`; +4). Wizard subset 16.
- **Docs:** TROUBLESHOOTING new "Verifying a remote Strata address" subsection (browser `/v1` "Not
  found" is expected; 401 = reachable; "could not reach" is connection-level only; the probe command
  and how to read it); CHANGELOG [Unreleased]; TESTED.md connectivity row.
- **Note:** the 2026-12-15 22:30 entry had been misplaced in this newest-first block; it is now
  moved to its correct position (top, directly after this entry).
- **Next:** the user verifies the remote key with `.\config.ps1 probe http://strata-server.local:47832
  --api-key <key>` (should list the served model + exit 0), then re-runs the wizard to install.

### 2026-12-15 22:30 EST (GMT-5) - Wizard: runtime-select offer + known-good records; user's load PASS

- **The failure explained:** after the LM Studio restart the load failed with
  `check_tensor_dims: tensor 'per_layer_token_embd.weight' not found` even though the registry had
  just been repaired. Cause: the strata runtime was not the *selected* engine, so LM Studio handed
  the GGUF to the native llama.cpp loader. User stopped LM Studio, re-ran `wizard.py`, then
  `lms runtime select strata-windows-x86_64@0.2.0` → **successful load + hello response**
  (~22:13 EST). TESTED.md PENDING row flipped to PASS.
- **Wizard change 1 — offer the select:** `offer_runtime_select()` runs at the end of both normal
  branches: asks "Make Strata LM Studio's default engine?" (default Y), then runs
  `lms runtime select <alias>` through the installer's own `lms_exe`/`lms` helpers; skips silently
  (with a note) when already selected. If `lms` is missing or the call fails, the command goes to
  the clipboard (Set-Clipboard / pbcopy / wl-copy / xclip) and a `-NoExit` PowerShell window opens
  holding it, for copy-paste. `closing()` no longer lists the lms line. Consistent with D9: the
  installer never selects on its own; the wizard question IS the opt-in.
- **Wizard change 2 — known-good records:** every clean install saves
  `extensions/strata-bridge-known-good/<UTC-timestamp>-<µs>.json` (microseconds so two saves in one
  second can't collide; `saved_at` carries its local UTC offset). Split-host records hold
  url/host/port/api_key/model/gguf; same-machine records are informational only (Strata rotates the
  key on every switch — the live registry is the truth). Next run the wizard lists the records and,
  for a split-host pick, confirms then restores: probes the saved url first (warns if unreachable or
  now serving a different model), drops a missing GGUF to `--no-models`, otherwise installs from
  the saved values via the shared `install_split_values()` (refactor: `run_split_host` and the
  restore path now install through one function).
- **Tests:** three new — known-good save/list roundtrip (newest-first, no same-second collision),
  runtime-select skip + run (lms mocked, asserts the exact argv), saved split-host restore through
  `main()` (backend-only + honest probe warning). The three existing flow scripts gained a trailing
  `"n"` so they never answer the new question with Y (a real `lms` exists on this machine).
  Wizard subset 13 passed; **full suite 95 passed**.
- **Docs:** TROUBLESHOOTING check_tensor_dims bullet (fresh registry + unselected engine case,
  22:13 EST confirmation) + split-host wizard callout (known-good); README wizard paragraph;
  CHANGELOG [Unreleased] bullet. macOS path still not re-tested (wizard module is cross-platform;
  `wizard.ps1` is Windows-only).

### 2026-12-15 22:05 EST (GMT-5) - TESTED.md: living table of models & platforms; rule 6 added

- User asked that every test run note the models loaded so a tested-models/platforms table can be
  kept. New root file `TESTED.md`: living table (newest first, explicit UTC offsets), backfilled
  from the journal: Qwen4-35B-A3B-UD-Q4_K_XL via bridge on Windows (AC-8, PASS); Inkling-2-Mini-
  SQv2-20 via managed spare on Windows (OQ-9 lifecycle, PASS); Qwen4 35B UD-Q4_K_XL cross-host on
  MacBook Air M3 via StrataBridge + LM Link (PASS, RAM-bound) + IQ3_XXS on the Mac (PASS, ~22
  tok/s); Inkling-2-Mini live-switch attempt on Windows (FAIL, native llama.cpp loader cannot load
  the GGUF); one PENDING row for the post-repair registry restart test. "Not tested yet" list:
  split-host topology, macOS wizard path, models beyond these.
- PROGRESS rule 6: every test run updates TESTED.md in the same commit as the journal entry.
  README Status links the table; CHANGELOG [Unreleased] records it.

### 2026-12-15 21:59 EST (GMT-5) - fragility warnings: README top note + TROUBLESHOOTING "no changes from the Strata end"

- User-supplied facts recorded in docs: on Windows Strata you can only mix CPU with GPU, or AMD
  with NVIDIA — one engine at a time; the tested scenarios are **Qwen4-35B-A3B variants** only.
- README: new top-of-file note — the bridge is still fragile; tested scenarios; Strata engine
  mixing limits; and the rule that after any Strata-side change you re-run wizard/install and
  restart LM Studio before trusting the bridge.
- TROUBLESHOOTING: new section "The bridge assumes no changes from the Strata end" — the registry
  is an install-time snapshot; model switches rotate the api key, engine changes rewrite run
  configs; re-run wizard/install after any Strata-side change or the bridge works from stale data.
- Docs only; no code or test changes (suite unchanged at 92 green).

### 2026-12-15 21:55 EST (GMT-5) - Strata model-switch incident: root cause found (stale run-config pick) + fixed

- User switched Strata to Inkling-2-Mini and re-ran `Wizard.ps1`; LM Studio kept the old Qwen4
  entry; loading it died with "Engine protocol runtime llama-server … exited before becoming
  healthy. exitCode=1"; after switching Strata back, a "hello" failed with `check_tensor_dims:
  tensor 'per_layer_token_embd.weight' not found`.
- Evidence (all read-only, FR-10 honored): `strata-bridge.log` shows 21:22:12 `exiting: upstream
  now serves 'inkling-2-mini-sq-20'` and 21:22:44–21:24:59 repeated `giving up: Strata is serving
  'inkling-2-mini-sq-20', not 'qwen4-…'` — the bridge's by-design give-up, which LM Studio renders
  as exitCode=1. Nothing in the log after 21:24:59, so the tensor error came from LM Studio's
  **native llama.cpp loader**, never the bridge. Instance configs: four files, all port 18500;
  `a3c72882…` rewritten 21:30:05 (the switch back) with a **rotated api key**; `bridge.json` +
  `strata-launch.json` still carried the oldest instance's stale key/pointer.
- Root cause in code: `run_configs` sorted discovery **alphabetically** and took the first config
  per shared port → always the oldest UUID file → after any model switch the registry and launch
  pointer kept a stale key and stale model. Fix: discovery is now **newest-written first** (the
  newest config per port is the live one; losers print as skipped). Wizard now prints the newest
  config's model name at detection and probes upstream after a same-machine install (mismatch /
  stale key / unreachable → plain-words note). Two new tests; **92 green**.
- Docs: TROUBLESHOOTING "switched the model in Strata — LM Studio errors afterwards" (the give-up,
  picker-needs-restart, native-loader tensor error, key rotation); CHANGELOG [Unreleased].
- Remaining for the user: refresh the live registry by re-running `Wizard.ps1` once Strata has
  settled, restart LM Studio; do not load strata GGUFs through the native llama.cpp runtime (the
  installed 2.87.0 can't load Inkling's architecture). Live Strata server untouched throughout.

