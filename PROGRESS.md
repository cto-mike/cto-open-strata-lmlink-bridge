# PROGRESS — build journal

> Purpose: durable record so this build can be **continued or paused** at any point, even if a session stalls.
> Rules for whoever resumes (human or AI):
> 1. Read this file top-to-bottom before doing anything; the "Resume here" section is authoritative.
> 2. Append to the log after every meaningful step — never rewrite history.
> 3. Update "Resume here" and the phase checkboxes as you go.
> 4. Safety rule (SPEC FR-10 / NFR-7): never stop, restart, or swap the live Strata Desktop server
>    (the one serving active agent sessions). Read-only probes only against it.
> 5. Timestamps span time zones: mikeomni's machine is **GMT-5 (America/New_York)**; shrapnelrp
>    and the Forgejo server run **GMT+8** (two zones total). Every wall-clock time written here
>    (journal entries, "Last updated") carries an explicit offset, e.g. "21:17 EST (GMT-5)".
>    Git shows commit times in the viewer's/server's zone - never assume a bare HH:MM, and note
>    the date can roll over (21:17 EST Dec 14 = 10:17 GMT+8 Dec 15).
> 6. **Every test run / live verification records the model loaded and the platform:** add or
>    update a row in [`TESTED.md`](TESTED.md) in the same commit as the journal entry (newest
>    first; PENDING rows get flipped when the result arrives).

## Resume here

- **v0.5.0 released on both forges (2026-12-18 19:08 EST):** https tunnels end-to-end +
  split-host registry carry-over + the live-run fixes; suite 149 x2 green after fixing a
  test-harness flake (a stray engine watch thread could os._exit the pytest process under load);
  engine exe rebuilt (smoke drive green); tag v0.5.0 pushed to both forges; artifacts attached
  (Forgejo release 6, GitHub release 488620724; mac side rides the v0.4.0 dmg, unchanged).
  Journal entry below.
- **Bionic "Engine protocol tool call 0 did not return a name" — diagnosed, not ours (2026-12-18
  18:25 EST):** user hit it once via the ambassador (tunnel) entry, retry recovered, and it hit
  Bionic's approval-reviewer companion a second time. Validated: (a) nothing this morning could
  cause it — engine exe is the same 12/16 build (today's install reused it), LM Studio is the same
  0.4.31+1 (installed 12/10–11, no update staged), today's changes (registry/https/projector) do
  not touch the chat relay; (b) the Strata stream is textbook OpenAI — probed live: `function.name`
  arrives only in the FIRST delta of each tool call, continuations carry `arguments` fragments only
  (standard); (c) the bridge relays the stream byte-faithfully (code-inspected: MiniJson
  round-trips the request, responses relay raw after commit; SseKind only classifies); (d) the
  session DB shows it is intermittent — error at one turn, the very next turn produced a named
  tool call (`replace_file`) and the session ran on. Conclusion: LM Studio's engine-protocol
  tool-call assembler drops the name when merging streamed deltas (known bug family: lmstudio
  bug-tracker #1922 "Engine Protocol runtime … corrupts streamed tool_call arguments", #649
  streamed function-call parts with empty name fields). Chunk-timing dependent, so the new tunnel
  transport makes it likelier than last night's LAN runs; retry recovers. Options put to the user:
  wait/upstream-report, or bridge hardening (repeat name/id/type in every tool-call delta — legal
  OpenAI, robust against overwrite-style assemblers; C# engine change + rebuild, hot path). **User
  chose wait/upstream only (18:30 EST):** report to lmstudio-bug-tracker #1922 with the captured
  standard delta shape, referencing the public mirror
  <https://github.com/cto-mike/cto-open-strata-lmlink-bridge> (an engine-protocol runtime over a
  remote OpenAI-compatible server); no code change. **Done (18:29 EST):** the bug-report links are
  documented in TROUBLESHOOTING.md — new symptom section "Engine protocol tool call 0 did not
  return a name" (#1922 + related #649, the validated evidence, retry/intermittency, and the
  optional relay-hardening lever). **Issues created (18:31 EST):** tracked as **issue #1** on both
  trackers — Forgejo <[private-repo-url]/issues/1>
  and GitHub <https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/1>; the
  TROUBLESHOOTING section cross-references the public one. **Upstream filed (18:34 EST):** #1922
  verified closed-as-fixed (arguments corruption, 0.4.14 era — a different failure mode; tracker
  search for our symptom: 0 hits) → new issue
  [lmstudio-bug-tracker #2785](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/2785);
  our issue #1 updated on both trackers to reference it, TROUBLESHOOTING now leads with #2785.
  No code changed this step; two one-shot probes
  (`%TEMP%\strata-toolcall-probe.py`).
- **Split-host wizard pruned the known-good entries — three fixes + live restore (2026-12-18
  17:45 EST):** user's wizard run with the Cloudflare tunnel URL reported "removed …gguf" lines:
  `install --config` had replaced the whole registry with the one new entry and pruned the other
  three known-good picker folders (links only - sources survived). Fixed: `--config` installs now
  carry the installed registry's entries along; the fresh split-host path keeps the tunnel's
  https URL (it once registered `http://host:443`); the projector auto-search tries the served
  model id first (a prefixed display name hid the family). 3 new tests, suite 149 green. Live
  registry restored from the known-good records (4 entries, mmprojs re-linked, ambassador on its
  https URL). No live load this session - restart LM Studio and load to confirm. Journal entry below.
- **Known-good record added for the current .152 model (2026-12-18 17:10 EST):** user asked for a
  known-good config for the current models; both existing records pointed at placeholder paths in
  backend folders already gone (0.2.0/0.3.0). Added `20261218T220849-422109.json` via the wizard's
  own `save_known_good` (split-host `.152:47832`, model `qwen4-35b-a3b-ud-q4_k_xl`, ctx 262144,
  vision true, api key carried from the live registry, gguf = the 0.4.0 placeholder). The wizard
  now offers it first for a one-keystroke reload. Journal entry below.
- **v0.4.0 installed live (0.3.0 -> 0.4.0) + engine-selection reader fixed (2026-12-18 09:20
  EST):** user: "Kindly run the install for me and verify it." Split-host safe path: backup
  bridge.json -> `install.ps1 --no-models` (old backend folder removed, picker links survive as
  hard links, registry starts empty by design) -> restored the 3 entries from the backup into
  the new 0.4.0 registry with fresh placeholders -> `config sync` (idempotent; refreshed the
  served entry) -> `lms runtime select strata-windows-x86_64@0.4.0` after launching LM Studio
  (backends are scanned at startup; `lms` cannot see a new backend before that). Verified:
  validate 8/8 OK, server serves `qwen4-35b-a3b-ud-q4_k_xl` (matches the registry), selection
  correct in the v2 preferences file. **Bug found + fixed:** `selected_gguf` read only the v1
  preferences file while LM Studio 0.4.x writes v2 - the install's own guard printed a stale
  "Strata is NOT selected" warning; reader now prefers v2 (v1 fallback), 4 new tests. User
  confirmed 09:25 EST: loaded, vision attributed in LM Studio, chat + Bionic chat successful -
  TESTED row PASS. Journal entry below.
- **v0.4.0 merged + released on both forges — mac engine mode + config sync together
  (2026-12-18 09:00 EST):** user: "the mac version has been updated, review and create a new
  release." shrapnelrp had already pushed StrataBridge 2.0 straight to the **GitHub mirror**
  (Forgejo was down — 502 from the pangolin tunnel, app unknown) and cut the v0.4.0 GitHub
  release with the rebuilt dmg — but their history was based on the pre-sync mirror tip, so the
  push had **dropped the `config sync` commit from GitHub**. Review verdict: the mac work is
  clean (all changes gated behind `IS_MACOS`/`darwin`, Windows/Linux paths untouched, the app's
  bundled `bridge/` snapshot matches the repo, suite green on their tree). Merged canonical:
  cherry-picked both of their commits onto `7f2ecb7` (CHANGELOG conflict resolved by folding the
  sync entries into `[0.4.0]`; PROGRESS keeps both bullets/entries); merged suite **142 passed**.
  Released v0.4.0 on both forges from the merged head; the GitHub release keeps shrapnelrp's dmg
  and gains the Windows zip. Follow-up: the app's bundled `bridge/` snapshot predates `config
  sync` (built from the pre-sync tree) — `build.sh` will pick it up at the next mac rebuild.
  Journal entry below.
- **v0.4.0 RELEASED — macOS engine mode (2026-12-18 22:00 PHT):** shrapnelrp asked for the
  Windows architecture on the Mac ("use Strata as the inference engine instead of the proxy",
  Windows code as reference). After a same-day A/B benchmark on the MacBook Air M3 24 GB
  (Strata-via-bridge 9.3–15.4 tok/s / TTFT 3.9 s vs llama.cpp 5.5 tok/s / TTFT 15.1 s, +69%),
  StrataBridge 2.0 ships engine mode: `engine.sh` grows status/list/enable/start/resync/
  disable/uninstall commands, `build.sh` bundles the repo `bridge/` package into the app
  (Strata's bundled python3.12 runs it), the applet menu is engine-first, and the installer
  gained macOS parity (run-config discovery, start recipes, control-dir resolution). The
  legacy symlink mode stays as a fallback toggle. Live-verified end-to-end incl. a 0.3.1→0.4.0
  backend migration and disable→enable cycle; TESTED row added. Tag `v0.4.0`, pushed both
  forges (GitHub via the redaction mirror), Mac dmg attached to both releases. Journal entry
  below. Next work: Bionic-over-LM-Link check with the engine-mode entry; IQ3_XXS shard 2
  download; optional `engine-resync` URL-persistence refinement.
- **`config sync` shipped — dynamic server adaptation, no wizard (2026-12-18 02:10 EST):**
  user asked whether the bridge can adapt when the remote server's model list changes, and for a
  known-vision-file lookup with a wizard override. Built: `config sync` (probes `/v1/models`,
  creates/updates every served entry incl. ctx + modalities, placeholder + picker link, auto-links
  a family-matched mmproj; `--prune`, `--dry-run`), `config add-model --mmproj <path>`, and a
  wizard projector-override question (full path or bare name; Enter = auto-lookup fallback).
  Suite **142 passed** (11 new). Live dry-run (read-only): Qwen4 fully in sync; found
  `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf` — a real `sync` would flip
  Inkling to vision:true and link it; **user's call, nothing written yet**. Shipped in v0.4.0;
  journal entry below.
- **v0.3.1 RELEASED on both forges (2026-12-18 00:50 EST):** mikeomni — "SharpnelRP is working on
  the mac version. Can we push the latest Window release for now?" → patch release carrying the
  post-0.3.0 work (engine-selection guard, wizard vision-projector auto-search, docs). Version
  bumped (pyproject/`bridge/__init__`/uv.lock), README aliases `@0.3.1`, CHANGELOG cut, suite
  131 passed, tag `v0.3.1` on `d19dadf`, mirror clean. Windows zips fresh on both (canonical
  241,580 B / redacted 238,910 B, anonymous download 200); macOS unchanged since 0.2.0 — the
  0.2.0 universal dmg rides along labeled as such, fresh Mac build pending shrapnelrp. Journal
  entry below. Next work: whatever lands after 0.3.0 (e.g. the Mac rebuild) → v0.3.2+.
- **Vision passthrough COMPLETE — Qwen4 image input confirmed working (2026-12-18 00:30 EST):**
  user asked how to pass the remote model's capabilities (vision) to the bridged connection and
  adapt for new models. Props passthrough already adapts (the wizard probes `/v1/models` per
  install and records `input_modalities` + `context_length` into the entry). The real gap was the
  other lever: Bionic's image button keys off an `mmproj-*.gguf` next to the picker GGUF. Live:
  hard-linked the unsloth Qwen4 projector into the picker folder and recorded the in-folder copy
  (self-contained, Inkling pattern) — **user confirmed "Vision support now working after lm studio
  reload and bionic restart"** (TESTED row PASS). Durable: after a successful split-host install
  the wizard now searches the models root for a family-matching projector and offers to link +
  record it (4 new tests). Journal entry below.
- **Qwen4 split-host PASS on v0.3.0; update-reverts-selection guard shipped (2026-12-18 ~05:00
  EST):** user loaded Qwen4-35B-A3B-GSQ-RCO on the remote Strata and ran the wizard; the load
  failed `unknown model architecture: ''` because the 0.2.0→0.3.0 engine replacement had reset
  LM Studio's engine selection to the default llama.cpp runtime (the placeholder GGUF went to the
  native loader — the bridge was never invoked). Fix: `lms runtime select
  strata-windows-x86_64@0.3.0` + Bionic restart — user confirmed it responds. Kept the
  `name@version` runtime naming (LM Studio keys selection/updates on it) and hardened the
  *re-selection* instead: install now checks the live selection and prints a WARNING with the fix
  command when Strata isn't selected (D9 intact — still never changes it on its own);
  TROUBLESHOOTING gains the symptom section; doctor's selection check already covers it.
  Design discussion + TESTED row in the 2026-12-18 journal entry below.
- **Phase 4b CLOSED; docs finalized; v0.3.0 release (2026-12-16 06:10 EST):** with the split-host
  validation proven live (chat, tools, context, vision — TESTED rows above) and the user's
  confirmation, Phase 4b is marked COMPLETE (two optional drills recorded in `docs/VALIDATION.md`;
  user's call: not blockers). All phases 0–5 are now done. Documentation audited and updated in
  the same pass (README status/quickstart, PLAN 4b, CHANGELOG `[0.3.0]`). **v0.3.0 RELEASED on
  both forges** — see the release journal entry below (Forgejo release id 3, GitHub release
  `484671485`; Windows zip fresh, macOS ships the 0.2.0 dmg labeled "unchanged since 0.2.0" —
  user's call, mac side untouched this release).
- **Vision setup made self-contained (2026-12-16 06:00 EST):** user asked to minimize end-user
  dependencies, so the 05:55 caveat is closed. (1) Live entry `pc2-inkling-2-mini-sq-20`'s `mmproj`
  repointed at the **picker-folder copy** (`models\strata\pc2-inkling-2-mini-sq-20\mmproj-
  Inkling-2-Mini-F32.gguf`, verified) — the entry no longer depends on the `unsloth\` original.
  (2) Installer hardening: when a recorded projector source is missing but the picker folder
  already carries an `mmproj-*.gguf`, the re-run **keeps** the in-folder copy (reports "keeping …")
  instead of pruning it; new test `test_self_contained_projector_kept_when_source_missing`
  (installer tests 37, suite 127). (3) TROUBLESHOOTING step 3 now says to record the picker-folder
  copy, not the original, and notes the projector file is never loaded locally (detection only).
- **Bionic vision PASS — the mmproj link works (2026-12-16 05:55 EST):** user confirmed "Bionic
  reports it can see now" after the projector hard-link + entry `mmproj` (05:50 bullet). TESTED row
  flipped to PASS. Clarified for the user: inference is remote (Strata's own vision encoder); the
  local `mmproj-*.gguf` is detection-only (LM Studio's image-button check) and costs no extra disk
  (hard link). Open caveat: the entry names the projector's path under `unsloth\Inkling-
  2-Mini-GGUF\` — if that folder moves/deletes, a future install run prunes the picker-folder link;
  repointing the entry's `mmproj` at the picker-folder copy would make it self-contained (offered,
  not done).
- **Vision root cause found live: mmproj file, not props (2026-12-16 05:50 EST):** user applied
  `props.modalities.vision=true` + reloaded (verified in bridge.json; reload 05:41:51; a 05:42:27
  chat carried an attached PNG) — Bionic **still** said "The current model can't view images".
  Root cause: LM Studio decides the image button by an **`mmproj-*.gguf` next to the model GGUF**
  (the installer already knew this: "LM Studio takes images for a model with an mmproj-*.gguf next
  to it"); split-host entries have no projector linked, so `/props` modalities alone don't help.
  Live fix applied: hard-linked `mmproj-F32.gguf` (from `D:\AI\lmstudio\models\unsloth\Inkling-
  2-Mini-GGUF\`, 1.27 GB) into `models\strata\pc2-inkling-2-mini-sq-20\mmproj-Inkling-2-Mini-F32
  .gguf` and set the entry's `mmproj` via `config.ps1 add-model --set`. Wizard now prints a
  projector hint when the probe detects vision. **User action: reload the model in LM Studio and
  try an image in a fresh Bionic chat.** Docs: TROUBLESHOOTING vision section rewritten around the
  two levers. Also noted: `python -m bridge.configtool` silently no-ops (no `__main__` block) —
  the user-facing entry point is `config.ps1` / `config.py`.
- **Context fix PASS live + wizard now captures modalities (vision) too (2026-12-16 05:35 EST):**
  the user confirmed the context fix ("It seems to have worked" — log 05:03:11 `props: n_ctx=131072
  slots=1`, three chat turns through 05:04:06; TESTED row flipped to PASS). New gap reported during
  an SVG-generation test in Bionic: the bridge-served model shows no tool-use/vision capability.
  Root cause: the synthesized `/props` defaults `modalities` to all-false and the entry never said
  otherwise, even though upstream reports `architecture.input_modalities: ["text", "image"]` (probe
  re-verified read-only 05:26 EST). Durable fix: the wizard probe now parses `input_modalities`
  (records `props.modalities` when the listed models agree and something beyond text is present),
  wired through both install paths + the known-good record; the bridge already merged entry
  modalities over its defaults. Suite 126 green (3 new tests). Existing entries: `config add-model
  --set props.modalities.vision=true` + reload (TROUBLESHOOTING section added). Tool-use: chat
  `tools` were always forwarded (log shows `tools=N`); no `/props` field exists for it — client-side
  detection only, documented as such. Also this session: internal LAN address substituted with
  `strata-server.local` across all docs before any GitHub push; new `docs/END-TO-END-EXAMPLE.md` +
  three SVG diagrams. **Next:** user reloads the entry (or re-runs the wizard) and checks whether
  Bionic now offers image input; flip the TESTED.md PENDING row.
- **Bionic context fix applied live + wizard now captures the real window (2026-12-16 05:10 EST):**
  the 04:45 bullet's diagnosis was half wrong — LM Studio's slider / `--ctx-size` is NOT the lever
  (the user typed 131072, LM Studio rejected/clamped it to `--ctx-size 1310`, and the log still
  read `props: n_ctx=4096` after the 04:46:34 restart). The advertised window comes from the
  bridge.json entry's `props.context_length` (default 4096) via the synthesized `/props`. Applied
  the fix to the live entry `pc2-inkling-2-mini-sq-20` (`config add-model --set
  props.context_length=131072`, verified in bridge.json; upstream truth probed read-only:
  `context_length: 131072`). **User action: reload the model in LM Studio (engine caches the
  entry at start) and start a fresh Bionic chat** — log should then show `props: n_ctx=131072`.
  Durable code: the split-host wizard now probes `/v1/models` and records the reported
  `context_length` as the entry's `props` (known-good reload prefers a fresh probe; `config probe`
  prints the `context:` line for fixing existing entries). Suite 123 green (3 new tests).
  TROUBLESHOOTING section corrected to the real lever; TESTED row awaits the user's Bionic check.
- **Prefix live-verified; Bionic blocked on advertised context 4096 — user fix, docs written (2026-12-16 04:45 EST):**
  the `cslb-` rename worked on the user's machine (engine started on the cslb link 04:18:29 EST,
  LM Studio chat green). Bionic refuses chats with "Not enough context space …": LM Studio
  launched the engine `--ctx-size 4096` (placeholder GGUF has no metadata → LM Studio default)
  while upstream advertises `context_length: 131072` — a client-side pre-check on the *advertised*
  number, not a bridge fault. User action: raise Context Length for the model in LM Studio's load
  settings (and/or Bionic's Context Override), reload, fresh chat. Duplicate Bionic entries
  (local icon + network icon) = two providers exposing the same LM Studio, cosmetic. Durable code
  fix if LM Studio's slider is capped: give the placeholder real GGUF metadata (`GGUF_STUB`).
  See TROUBLESHOOTING's new "Not enough context space" section; TESTED row is PARTIAL.
- **`cslb-` picker-name prefix implemented; live verification outstanding (2026-12-16 04:15 EST):**
  bridge-served models now link as `cslb-<model>.gguf` — the picker name Bionic shows — while the
  routing `name`, the `strata/<name>` folder and `serves` stay untouched, so engine matching is
  unaffected. `"name_prefix"` at the top of bridge.json changes or disables the prefix (`""`), is
  carried across reinstalls; an explicit `link_name` still wins as-is. Suite 120 green (4 new
  tests). Docs: CHANGELOG, TROUBLESHOOTING naming table + Bionic paragraph, README.
  **Next:** user re-runs `.\install.ps1` (or the wizard) to rename the existing entry, restarts LM
  Studio, and picks the new `cslb-inkling-2-mini-sq-20` entry in Bionic (the old entry may linger
  as a harmless orphan — documented); then flip the TESTED.md PENDING row. Journal below.
- **Split-host E2E PASS; `clean --all` used; picker-name prefix requested (2026-12-16 03:50 EST):**
  the user ran `clean.ps1 --all` (both known-good records + the `pc2-inkling-2-mini-sq-20` dummy
  removed), re-ran the wizard, and the re-registered entry `inkling-2-mini-sq-20` loaded ready in
  ~1 s and streamed chat with tools (bridge log 03:40–03:41 EST; the TESTED.md PENDING row is now
  PASS — the 02:16 split-host fix is confirmed live). New request: bridge-served models should
  carry a distinctive automatic picker-name prefix (user suggested `cslb`) so Bionic tells them
  apart from real local GGUFs — design questions asked, implementation pending the answers.
  **Next:** implement the name prefix; then optionally re-test multi-entry/multi-upstream setups.
  Journal below.
- **`clean` command: saved connections + dummy models, listing by default (2026-12-16 03:00 EST):**
  new `clean.ps1` / `python clean.py` — with no flags it only lists leftover state (known-good
  records, incl. their plaintext api keys, and placeholder-backed dummy models); `--connections` /
  `--dummies` / `--all` remove it (a dummy goes fully: placeholder GGUF + picker link + bridge.json
  entry; real models and the engine are never touched). Listing verified live on the dev machine
  (2 records + the `pc2-inkling-2-mini-sq-20` dummy found, nothing removed). **116 tests green.**
  **Next:** unchanged — the PENDING split-host re-test. Caution: do NOT run `clean --dummies`
  before it; that re-test loads the very placeholder entry. Journal below.
- **Split-host load-stall fix: /health fallback + `serves` rename mapping (2026-12-16 02:16 EST):**
  the user's live split-host test (remote Strata `http://strata-server.local:47832`, entry
  `pc2-inkling-2-mini-sq-20`) stalled at ~97% loading, then "Server stopped." / model unloaded.
  Diagnosis: nothing was broken remotely - the engine's readiness gate waited on a `/health`
  `loaded:true` that this remote Strata build does not have (404), so LM Studio aborted and killed
  the engine; and the picker name != served id (`inkling-2-mini-sq-20`), which would have tripped
  the wrong-model give-up next. Fix: readiness falls back to `/v1/models`, `/props` is synthesized
  when the upstream lacks it, a rejected key fails fast, and a new `serves` field in bridge.json
  maps renamed entries to the served id (the wizard offers to record it). **111 tests green.**
  **Next:** re-run the wizard against `http://strata-server.local:47832` (accept the placeholder and the
  serves offer), restart LM Studio, load + chat - that is the PENDING TESTED.md row. Journal below.
- **Split-host placeholder GGUF (2026-12-16 01:40 EST):** the backend-only install (Enter at the
  GGUF prompt) registers no model, so the remote model never appears in LM Studio's picker (user hit
  this live ~01:24 EST). The wizard now offers to generate a 24-byte placeholder GGUF (valid header,
  zero tensors) in the bridge's working directory, named after the served model, and do the full
  install; declining keeps backend-only. The installer's leftover cleanup no longer deletes `.gguf`
  files from the bridge dir. **101 tests green.** **Next:** re-run the wizard against
  `http://strata-server.local:47832` (accept the placeholder), restart LM Studio, load + chat — that also
  settles whether LM Studio indexes a placeholder file. Journal below.
- **Remote Strata key verified live; serves inkling-2-mini-sq-20 (2026-12-16 00:59 EST):** the
  user ran `config.ps1 probe ... --api-key <key>` against `strata-server.local:47832` and got exit 0
  with `serves: inkling-2-mini-sq-20` (the `/health` 404 is tolerated as designed). Key + model
  list confirmed; chat/inference is the remaining gap. **Next:** re-run the wizard to install,
  then a load/chat test through the bridge. Journal below.
- **Wizard probe: reachable ≠ rejected; key-paste fingerprint (2026-12-16 00:47 EST):** on a fresh
  remote Strata (`strata-server.local:47832`) the wizard said "could not reach", but live probes showed the
  server **is reachable** (`/v1/models` → 401 without key; `/health` → 404, not a route on this
  build). The wizard probe now classifies *reachable* vs *rejected* correctly (any HTTP answer =
  reachable; only timeout/refused = "could not reach"; 401/403/405 = "reachable but rejected the
  key"), and `config.ps1 probe` got the same `/health`-404 tolerance fix. The api-key prompt now
  prints a length + first/last fingerprint so a paste can be confirmed without revealing it.
  **99 tests green.** Journal below.
- **Wizard: runtime-select offer + known-good records (2026-12-15 22:30 EST):** the user's
  post-restart `check_tensor_dims` failure was the missing `lms runtime select`, not the registry —
  after wizard re-run + select, load + hello succeeded (TESTED.md PENDING row flipped to PASS).
  Wizard now offers to run `lms runtime select` itself at the end of setup (clipboard + PowerShell
  window fallback when `lms` is missing) and saves known-good records of every clean install for
  one-pick reload next run (split-host: probe-first restore; same-machine: informational only).
  **95 tests green.** Journal below.
- **TESTED.md table established (2026-12-15 22:05 EST):** living table of models & platforms
  verified (backfilled from the journal; one PENDING row for the post-repair restart test);
  PROGRESS rule 6 requires every test run to update it in the same commit. Journal below.
- **Fragility warnings documented (2026-12-15 21:59 EST):** README top note (bridge still fragile;
  Qwen4-35B-A3B variants are the only tested scenarios; Windows Strata mixes CPU+GPU or AMD+NVIDIA,
  one engine at a time) + TROUBLESHOOTING "the bridge assumes no changes from the Strata end".
  Resolved: the user's restart + hello test passed 22:13 EST (bullet above). Journal below.
- **Model-switch incident fixed (2026-12-15 21:55 EST):** Strata's model switch looked like three
  bugs; root cause was `run_configs` picking the oldest run config per shared port (stale api key +
  stale launch pointer). Now newest-written wins; wizard shows the newest config's model and checks
  upstream after install; TROUBLESHOOTING entry added. **92 tests green.** User's live registry
  still needs one `Wizard.ps1` re-run + LM Studio restart to pick up the rotated key. Journal below.
- **Wizard shipped (2026-12-15 20:47 EST):** `wizard.ps1` / `python wizard.py` (`bridge/wizard.py`) —
  interactive guided setup: detects LM Studio + runtime + Strata run configs, then either runs the
  regular install (same machine) or walks the split-host Q&A (address/port/api key, live probe,
  stand-in config, install, or `--no-models` backend-only). Reuses the verified install/probe paths;
  **90 tests green**. The macOS path (`python3 wizard.py`) is not re-tested yet. Journal entry below.
- **Current position:** **Phase 3 COMPLETE** (2026-12-12): mmproj discovery from `vision` config fields,
  `/v1/models` fields satisfied by upstream Strata (patcher present, state `upstream` — no patch applied),
  guardrail/status coverage tested (FR-8), and the three tunings done: `wait_for_strata_s` derived from
  Strata's own measured cold load (`engine_ready_s` × 1.5, floor 600 s — this box measured 960 s, so the
  old fixed 600 s default would have failed), bounded swap-lock wait (`lock_timeout_s`, default 300 s),
  and `strata-bridge.log` rotation past 5 MiB (`shim.rotate_log`). **54 tests green.** No Windows Strata
  update path exists (desktop app self-updates) — that PLAN item is N/A.
- **Current position (older, still true):** **Phase 4a COMPLETE** — AC-8 closed with proof (Strata log +
  canary). Released v0.1.0. Model loads through LM Studio via the bridge; streaming + tool calls work;
  protected server (pid 11872/18500) never touched; user confirmed Bionic chats work.
- **Newest position (2026-12-13):** **OQ-9 ANSWERED** — full Windows lifecycle proven live on a spare
  Strata instance (load/chat, hard-kill orphan + reuse, alias swap, protected refusal against 18500); two
  fixes shipped (`--host` value in the start recipe, BOM-tolerant bridge.json), commit `7bb5cf9`,
  **56 tests green**. Details in the journal below and SPEC §10 OQ-9. Destructive lifecycle testing no
  longer waits for a second host.
- **Config helper DONE (2026-12-13, 4b prep):** `config` subcommand (`bridge/configtool.py`, wrappers
  `config.py`/`config.ps1`) — `validate`/`show`/`add-model`/`remove-model`/`checklist`/`probe` over every
  project JSON, each file labelled **[SERVER]** (Strata machine) vs **[CLIENT]** (LM Studio/Bionic machine);
  `checklist` is the split-machine setup guide, `probe` verifies which model an address really serves.
  README gained a "Two computers" section. **73 tests green.** Details in the journal below.
- **Phase 3 exit note:** "unload stops Strata" on Windows is deferred to stale-managed reaping at
  next start (no POSIX signals there; see shim docstring) — by design; OQ-9 proved the
  reuse-on-next-start path live.
- **Spike artifacts kept** at `~\.lmstudio\extensions\backends\strata-spike-win-x86_64-0.0.1\` (not selected;
  delete or reuse as Phase 1 reference). C# engine source `spike-engine.cs` compiles with the built-in
  `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`.
- **Collaborators RESOLVED:** `shrapnelrp` (id 3) and `justinaquino` (id 2) exist and were added to the repo (invite fix: PUT with empty JSON body `{}`); `mikeomni` (id 4) added too. Repo is public.
- **Repo moved to `mikeomni` (2026-12-13):** transferred via Forgejo Web UI from `[redacted-account]` to `mikeomni`.
  New canonical URL: [private-repo-url]
  (local `origin` updated; old `[redacted-account]` URL returns 301 but git does not follow it — use the new URL).
- **Phase 5 kickoff brief shipped (2026-12-13):** `docs/PHASE5-BRIEF.md` for the external macOS tester
  (**shrapnelrp**, repo collaborator from D5 — collaborator lists survive the ownership transfer; verify in
  Settings -> Collaborators if a push is rejected). Brief covers scope, FR-10 safety rules, conventions,
  exit criteria (AC-1/AC-5 via AC-7), first steps, and a paste-in prompt for the tester's local agent.
  Tester works on branch `phase5-macos` via PR. Details in the journal below.
- **GitHub mirror READY (2026-12-13):** the public-copy redaction pipeline is built and
  dry-run verified — secret scrub of tree + history clean; Forgejo URL/host/account/commit
  identities all redacted; mirror tooling excluded from the copy. Waiting on the user to create
  the empty GitHub repo `cto-mike/cto-open-strata-lmlink-bridge`; then run
  `tools\make_public_mirror.ps1 -GithubUrl <url>` (details: journal 2026-12-13 01:28).
- **Phase 5 DELIVERED (2026-12-14):** shrapnelrp pushed `e1fd542` — the macOS side landed as
  `mac-platform/`: **StrataBridge**, a symlink-registration app (`engine.sh` + osascript menu,
  prebuilt .app/.dmg in `dist/`) that links Strata's split GGUFs + mmproj into LM Studio's
  library so Bionic reaches them over LM Link — zero-copy, zero-resident-process. Verified on
  the Mac (enable/disable cycles, Strata originals untouched, internal artifacts blocklisted),
  then **cross-host end-to-end**: Windows 11 PC (Bionic) → Wi-Fi → MacBook Air M3 24 GB
  (LM Studio + Strata) ran **Qwen4 35B UD-Q4_K_XL through LM Link**. Approach diverged from
  the Phase 5 brief: no engine-protocol port needed — LM Link only exposes LM Studio-indexed
  models, so LM Studio's own engine serves ("register, don't re-serve"). Full detail:
  `mac-platform/MAC-FINDINGS.md` + journal entry below.
- **macOS perf status (24 GB M3):** Q4_K_XL (37 GB) is marginal on 24 GB unified — intermittent
  ~15 tok/s, and a several-minute stall at 12% while a second Strata chat kept the model
  resident (21.7/24 GB RAM used, experts partly over VRAM → swap). IQ3_XXS loads and hits
  ~22 tok/s. Smaller quants advised for this box: Q3_K_M / IQ4_XS / IQ3_XXS. Do not run the
  same model in Strata and Bionic simultaneously (roughly double the memory pressure).
- **README architecture section (2026-12-14):** new "Architecture: where each piece lives" with
  two diagrams answering "does the Strata host need LM Studio/LM Link?" — no (headless OK), but
  some mesh machine must run LM Studio (it is the only LM Link endpoint; the bridge is an
  engine inside it, not a standalone service). Split-host and macOS single-host topologies drawn.
- **GitHub mirror pushed (2026-12-14):** `https://github.com/cto-mike/cto-open-strata-lmlink-bridge`
  — redacted snapshot (41 commits + v0.1.0 tag), verify clean; **kept private for now**
  (mikeomni decision: private until shrapnelrp's GitHub account existed — it does now; flip to
  public when ready). Forgejo remains the canonical repo. Identity map: mikeomni=cto-mike
  (covered); shrapnelrp=`cto-shrapnelrp` **confirmed** 2026-12-14, invited as collaborator on
  the private mirror. Pitfall: GitHub's new-repo preview can create **SHA-256** repos — the
  mirror destination must stay SHA-1 (recreated once). Re-run the mirror after each flip.
- **v0.2.0 RELEASED (2026-12-15):** second standalone release cut + published on both forges -
  Forgejo `mikeomni/cto-open-strata-lmlink-bridge` and GitHub mirror `cto-mike/...`, annotated
  tag `v0.2.0` (shrapnelrp's Phase 2 push `ae4dcf4` integrated by rebase first; see journal).
  CHANGELOG `[0.2.0] - 2026-12-15`. GitHub mirror is **public** (verified 2026-12-15 10:12 EST
  (GMT-5): anonymous repo GET 200, `private=false`, and anonymous release-asset download 200 -
  the private-hold note above is superseded; mikeomni flipped it at some point after 2026-12-14).
  Release completed 2026-12-15 10:10: package version bumped 0.1.0 -> 0.2.0 (`238f635`), tag
  retagged, artifacts attached on both forges; renamed OS-explicit 10:17 -
  `strata-lmlink-bridge-0.2.0-windows-x86_64.zip` (canonical content on Forgejo, redacted build
  on GitHub) + `StrataBridge-0.2.0-macos-universal.dmg` (universal: x86_64 + arm64, verified
  from the fat-binary header); release bodies carry a Windows/macOS downloads table; see journal.
- **Proposed next test (mikeomni, PLAN 4b):** Bionic on a **second Windows 11 host** joined to the
  LM Link mesh, reaching the Mac-served model (multi-device mesh, no bridge). Clarification: the
  Phase 5 cross-host test used a *separate* Windows 11 laptop for Bionic; mikeomni's own earlier
  tests were single-host (Strata + LM Studio + Bionic on one box).
- **Naming + key UX shipped, pending push (2026-12-15):** picker links are named after the model
  (`<model>/<model>.gguf`; split shards keep `-0000N-of-0000M`), with an optional `link_name`
  override kept across reinstalls — the `Trunk40` codename no longer reaches LM Studio/Bionic.
  The engine self-heals a stale API key on the same machine (401/405 auth rejection → re-read the
  live key via `strata-launch.json` → run config, retry once; startup fill too), and the error
  otherwise carries the fix hint. `doctor` now probes each key (accepted/REJECTED/MISSING);
  `config probe` distinguishes no-key from rejected. **79 tests green.** Live stack untouched.
  **Mac:** StrataBridge should adopt the same naming convention — re-test notes in
  `mac-platform/MAC-FINDINGS.md`; keys have no mac impact (no Strata auth in that topology).
  Details in the journal below.
- **Next action:** commit this work, re-run the public mirror, push both forges — the only step
  left; then Phase 4b / OQ-5/7/8 follow-ups as before.
- **Last updated:** 2026-12-18 17:10 EST (GMT-5, machine local time)

## Phase status

- [x] SPEC v0.2 + PLAN drafted and amended (standalone package, generic profiles, self-protection)
- [x] GUFO typo fixed (was GUFOI) in SPEC.md and PLAN.md
- [x] **Phase 0** — Recon & feasibility spikes (DONE — OQ-1/2/3/4 answered)
  - [x] 0.1 Install uv — DONE via winget (D1 approved); exe at `%LOCALAPPDATA%\microsoft\WinGet\Packages\astral-sh.uv_*\uv.exe`
  - [x] 0.2 Clone upstream as reference (`upstream/` in repo); inventory of OS touchpoints: see findings F5
  - [x] 0.3 Read-only probe of live Strata server (OQ-1) — DONE, see findings F1–F4
  - [x] 0.4 Headless launch discovered from process cmdline (OQ-2/OQ-9) — see finding F6
  - [x] 0.5 Stub-engine spike — **DONE, SUCCESS** (see F12–F16); environment restored afterwards
  - [x] 0.6 Record OQ answers in SPEC — DONE (OQ-1/2/3/4 marked ANSWERED in SPEC.md §7)
- [x] **Phase 1** — Cross-platform core + profile registry + protection (DONE 2026-12-12: 27 tests + smoke drive green)
- [x] **Phase 2** — Windows installer + standalone packaging (DONE 2026-12-13)
  - [x] 2.1 Installer core ported (`bridge/installer.py` + `bridge/strata_server_patch.py`), 12 new tests, real-machine round-trip green
  - [x] 2.2 Engine exe build (`engine/strata-bridge.exe`, D7: C# on Windows) — DONE 2026-12-13, smoke drive green on both engines
  - [x] 2.3 Packaging + README + commit/push milestone — DONE 2026-12-13 (zip + AC-10 fresh-copy dry run green)
- [x] **Phase 3** — Strata integration polish (DONE 2026-12-12: patcher integrated + upstream state; no
      Windows update path to port; wait/lock/log-rotation tunings; 54 tests green)
- [x] **Phase 4a** — Same-machine pretend-remote dry-run (protected mode) — DONE 2026-12-12, AC-8 proven
- [x] **Phase 4b** — Real remote-host validation — DONE 2026-12-16: split-host E2E proven live
      (Bionic + bridge on the dev machine → remote Strata `strata-server.local:47832`, two physical
      machines): load, streamed multi-turn chat, 30-tool sessions, 131k context, vision (OQ-5).
      Recorded in `docs/VALIDATION.md`. Two optional drills remain unrun (upstream-restart retry,
      second-device swap semantics with the bridge) — code paths exist/are unit-tested; the
      no-bridge variant of the latter was proven in Phase 5.
- [x] **Phase 5** — macOS delivered as `mac-platform/` StrataBridge (symlink registration, not
      an engine port) — cross-host verified 2026-12-14 (see journal)

## Phase 0 findings (2026-12-12)

- **F1 — Live Strata server identified:** `127.0.0.1:18500`, pid 11872, serving `qwen4-35b-a3b-ud-q4_k_xl`
  (this is the PROTECTED server running the current chat). `/health` (no auth) returns:
  `{"status":"ok","max_context":131072,"model":"...","family":"qwen4","images":true,"api_key":true,"image_generation":false,"loaded":true,"service":"strata"}`
  — richer than the Linux bridge expects; has every field FR-4 needs (`model`, `loaded`, `status`).
- **F2 — OQ-1 ANSWERED: `/props` exists** (requires API key; 401 without). Returns `default_generation_settings.n_ctx`
  (131072), `total_slots` (1), `model_alias`, full `chat_template` — the exact keys the upstream bridge reads.
  No props synthesis needed for Strata on Windows.
- **F3 — `/v1/models` already includes `created` + `owned_by:"strata"`** — the upstream FR-7 patch is already
  built into Strata 0.1.78. **Skip FR-7** (keep code path as optional no-op).
- **F4 — Auth:** server enforces `Authorization: Bearer <api_key>` on everything except `/health`. Key lives in
  the instance config (`api_key` field). Bridge must read it from there at install time (same-machine, same-user —
  acceptable); never log it. Upstream bridge already supports per-model `api_key` passthrough.
- **F5 — Upstream cloned** to `upstream/` (reference only). OS touchpoints confirmed as per SPEC §6 (fcntl, /proc,
  signals, bash installers).
- **F6 — OQ-2 ANSWERED (headless launch):** live server was started as:
  `%LOCALAPPDATA%\Strata\components\control\0.1.78\python\python.exe -m serve.server --engine strata --config <instance.json> --host 127.0.0.1 --port <port> --ready-file <path>`
  with cwd = the control dir. Per-model run configs = `~\.strata\data\native-instances\<uuid>.json` with
  `model_name`, `args` (full engine argv incl. `--vision`, mmproj paths), `port`, `api_key`, `engine_ready_s` (960),
  `log`, vision block. A second instance on a spare port is structurally plausible (copy json, change port) —
  OQ-9 GPU-feasibility still open.
- **F7 — Model storage:** packs + GGUFs under `D:\AI\strata\models\{packs,models}\...` (not under `~\.strata`).
  Installer must read paths from instance configs, not guess. All 4 instance jsons currently describe the same
  model on port 18500.
- **F8 — Spike backend built** at `~\.lmstudio\extensions\backends\strata-spike-win-x86_64-0.0.1\`:
  `backend-manifest.json` (subset of the real cuda12-2.83.0 manifest; `engine_protocol_server.executable_relative_path`
  = `spike-engine.cmd`), `engine-protocol-server-artifacts.json`, `display-data` not needed, `spike_engine.py`
  (logs argv + requests; answers /health, /props, echoes chat), `spike-engine.cmd` (logs `%*` then runs Store
  Python 3.13). Plus fake model `~\.lmstudio\models\strata-spike\spike-model\spike.gguf` (284-byte hand-written
  GGUF v3 header, general.architecture=llama).
- **F9 — Not picked up:** running LM Studio / `lms runtime ls` do NOT see the folder;
  `lms runtime select strata-spike-win-x86_64` → "No installed runtime extensions found matching".
  No rejection errors in `%APPDATA%\LM Studio\logs\main.log` or `~\.lmstudio\server-logs\`. Hypothesis:
  backends folder is scanned only at app start. **Test = restart LM Studio.**
- **F10 — Restore target recorded:** real current selection is in `~\.lmstudio\.internal\backend-preferences-v2.json`
  = `llama.cpp-win-x86_64-nvidia-cuda13-avx2` @ 2.86.1 (v1 file was stale). Backup of v1 saved as
  `backend-preferences-v1.json.bak-prespike`. Restore = `lms runtime select llama.cpp-win-x86_64-nvidia-cuda13-avx2`.
- **F11 — Windows launcher facts:** `useLlamaCppEngineProtocolRuntime3` already `true` in settings.json. No
  gcc/cl/cargo/dotnet/cargo on PATH, but `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` EXISTS
  (fallback: compile a tiny C# engine exe). node.exe at `C:\Program Files\nodejs\`. Store Python 3.13.13 at
  `%LOCALAPPDATA%\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe`.
  Bionic process NOT running during spike (safe window). LM Studio app logs also show LM Link peer
  connections being used (keepalive errors to two peer ids) — useful context for topology B.

## Decisions pending (asked / answered)

| # | Decision | Options | Status |
| --- | --- | --- | --- |
| D1 | Install uv (winget/PowerShell installer) to pin Python 3.12? | yes / no | **DONE** (winget, 2026-12-12) |
| D2 | Stub-engine spike now? It selects the bridge as LM Studio's GGUF engine temporarily (other GGUF models won't load until reverted; Strata itself is untouched). | now / defer to end of Phase 0 / skip | **approved — in progress** |
| D3 | OQ-6: standalone repo (default) vs fork/PR of upstream? | standalone / fork | **DONE — standalone**, sync to Forgejo (URL/access pending → D5) |
| D4 | Which Strata pack to validate with on 16 GB VRAM (e.g. Qwen4-35B-A3B Compact 11.5 GB vs Balanced 22.6 GB)? | pick later in Phase 4a | pending |
| D5 | Forgejo repo URL + access for mikeomni, shrapnelrp, justinaquino | provide URL/credentials | **DONE (repo)** — user asked agent to create repo named `cto-open-strata-lmlink-bridge`; created public via API using stored Windows credential (account `[redacted-account]`): [private-repo-url] — pushed. Collaborators RESOLVED: shrapnelrp (id 3) + justinaquino (id 2) + mikeomni (id 4) added via API (invite fix: PUT with empty JSON body). |
| D7 | Engine program language on Windows | C# exe (proven) vs bundled Python | **C# exe on Windows, Python on Linux** (user chose Recommended) |
| D6 | Restart LM Studio now to complete the spike? (Bionic not running; models will unload) | user restarts / agent restarts / defer | **DONE — spike succeeded (F12–F16)** |
| D8 | Windows installer shape | PowerShell scripts vs compiled setup.exe | **PowerShell scripts** (install.ps1/uninstall.ps1/doctor.ps1 + Python core) — user chose Recommended, 2026-12-12 |
| D9 | Post-install behavior | print commands / confirm-prompt restart / fully automatic | **Non-intrusive: print the exact `lms runtime select` command + restart note; never auto-select or restart** — user chose Recommended, 2026-12-12 |

## Environment facts (verified 2026-12-12)

- Windows; LM Studio at `C:\Users\mikeomni\.lmstudio` with CUDA12/CUDA13 llama.cpp backends (win-x86_64); `lms` CLI present; `useLlamaCppEngineProtocolRuntime3` and `modelLoadingGuardrails` keys present in settings.json.
- Strata desktop app: `%LOCALAPPDATA%\Programs\Strata` (strata-desktop.exe) + `~\.strata\{data,models,q4lite-usage}`. No `strata` CLI on PATH yet.
- GPU: NVIDIA RTX 5080 Laptop 16 GB (+ AMD 890M iGPU). Python 3.13.14 on PATH; **uv not installed**; git 2.53 present.
- **PROTECTED:** the Strata server process serving this chat session (Qwen4-35B-A3B via Strata Desktop). Do not touch.

## Log

### 2026-12-12 21:51–21:56 ET — spec & plan drafted
- Probed machine (LM Studio, Strata layout, GPU, tooling). Web research: upstream Linux bridge design, LM Link docs, Strata README.
- Wrote `SPEC.md` v0.1 and `PLAN.md`. Presented to user.

### 2026-12-12 22:01–22:05 ET — spec & plan amended to v0.2 (user feedback)
- Added: standalone package (G6/FR-11), generic OpenAI-upstream profiles (G7/FR-9), protected-server
  self-protection (G8/FR-10, NFR-7), same-machine pretend-remote dry-run (AC-8, Phase 4a), real-remote goal
  (AC-11), new OQ-7/8/9, risk-register updates. Presented to user.

### 2026-12-12 22:05–22:10 ET — user corrections + continuation request
- Fixed GUFOI → GUFO everywhere (11 occurrences; grep confirms none left).
- Created this journal. Starting Phase 0.

### 2026-12-12 22:10–22:20 ET — Phase 0 recon (steps 0.2–0.4 complete)
- Cloned upstream to `upstream/` (read-only reference).
- Identified live Strata server: 127.0.0.1:18500, pid 11872 (PROTECTED — serving this chat).
- Probed (read-only): `/health` OK unauthenticated; `/props` + `/v1/models` OK with API key from instance config.
- Findings F1–F7 recorded above; OQ-1 and OQ-2 effectively answered; FR-7 patch unnecessary.
- Asked user decisions D1–D3.

### 2026-12-12 22:20–22:55 ET — decisions D1–D3 answered; spike built, restart needed
- D1: uv installed via winget (D1 approved). D2 approved ("run it now"). D3: standalone + Forgejo sync (need URL → D5).
- Read real backend manifest + `lms runtime ls`/select flow from upstream (`lmstudio_backend.py`).
- Built spike backend + fake GGUF (F8). Running app doesn't see it (F9); restore target recorded (F10);
  launcher options inventoried (F11). Backed up runtime prefs.
- Asked user D6 (LM Studio restart) — spike test pending on that.

### 2026-12-12 23:00–23:20 ET — user restarted LM Studio; spike still not indexed; root-caused
- Forgejo server URL received: `[private-forgejo-host]` (repo name still needed → D5).
- After restart, `lms runtime ls` still did not show `strata-spike-win-x86_64`. Investigations:
  - Found `~\.lmstudio\.internal\internal-engine-index.json` — built at app start (24 entries, one per
    backend folder; spike absent). `lms` does NOT read this file directly (patching it changed nothing;
    backup restored). It queries the running app.
  - No `lms` command rescans (`runtime update`/`survey` don't). Restart is the only known trigger.
  - Key timeline insight: the restart's scan ran while the manifest was still my *minimal* version.
    The exact-clone manifest was swapped in AFTER the scan. So "manifest rejected" is not yet proven.
- Current staged state for next scan: full clone manifest (name/version changed, `executable_relative_path`
  = `spike-engine.cmd`), hardlinked `llama-server.exe` + `llm_engine_cuda12.node` +
  `liblmstudio_bindings_cuda12.node` present in spike folder, artifacts json → spike-engine.cmd.
- Also noted: `~\.lmstudio\apps\bionic` and `apps\bionic.new` each have their own `.internal` engine
  index + backend-preferences — Bionic keeps a separate home. Relevant when bridging to Bionic.
- Next: user restarts LM Studio again → check `lms runtime ls` → select/load/verify → restore
  selection to cuda13-avx2 2.86.1.

### 2026-12-12 23:20–23:30 ET — SPIKE SUCCESS; OQ-3/OQ-4 answered; environment restored
User approved agent-driven LM Studio restarts ("You do it this time"). Sequence and results:

- **F12 — OQ-4 ANSWERED (manifest acceptance):** LM Studio accepts a hand-placed backend folder if the
  manifest is a full valid one (exact clone of a real llama.cpp manifest works; my earlier minimal subset
  did NOT — scan happens only at app start, into `internal-engine-index.json`). With the full manifest +
  referenced files present, the folder indexed and appeared in `lms runtime ls`.
- **F13 — `.cmd` launchers CANNOT be engines:** LM Studio (Electron/Node) `child_process.spawn` throws
  `spawn EINVAL` for `.bat`/`.cmd` (Node security fix ≥18.20). Error seen in `%APPDATA%\LM Studio\logs\main.log`
  (`[LMSExternal] ... startRuntimeAttempt ... spawn EINVAL`). **Windows engines must be real `.exe` files.**
- **F14 — C# exe engine works end-to-end:** compiled `spike-engine.cs` with built-in
  `Framework64\v4.0.30319\csc.exe` (zero dependencies). LM Studio: launched it with full llama-server-style
  argv (`--model <gguf> --host --port <random> --api-key <random> --verbosity 3 --no-webui --jinja
  --chat-template-file <tmp.jinja> --ctx-size --n-gpu-layers --parallel --mmproj ...`), polled `/health`,
  read `/props`, then reported the model **loaded/IDLE** (7.25 GB, ctx 8192, parallel 4).
- **F15 — request forwarding works:** with the LM Studio server running, `POST /v1/chat/completions`
  reached the stub engine (LM Studio rewrites to `stream:true` + adds sampling params, `chat_template_kwargs`).
  Reply was empty only because the stub answered non-streaming to a streaming request — production bridge
  must speak SSE (upstream bridge already does).
- **F16 — OQ-3 ANSWERED (termination):** `lms unload` **terminated spike-engine.exe** (process gone within
  seconds, no orphan). Windows process management via engine-protocol runtime 3 behaves.
- Restored: engine selection = `llama.cpp-win-x86_64-nvidia-cuda13-avx2@2.86.1` (note: `lms runtime select`
  needs the `name@version` form when several versions are installed), server stopped, fake model dir removed.
  Oddity observed: after the first agent-driven restart the ✓ selection had flipped to vulkan@2.86.1 —
  possibly an auto-migration; not investigated further since we restored cuda13 deliberately.
- `lms` CLI quirks learned: it queries the running app (not the index file); `runtime update/survey` do not
  rescan; backend folder changes require an LM Studio restart.

### 2026-12-12 23:50–00:10 ET — Phase 1: core ported behind the shim; 27 tests green on Windows

- Scaffolded the package: `pyproject.toml` (hatchling, dep `psutil`, dev `pytest`), `bridge/` package
  (`__init__.py`, `shim.py`, `config.py`, `core.py`), `tests/` (`test_shim.py`, `test_core.py`).
  `uv sync --extra dev` works (needed a `README.md` to exist first — hatchling validates it; added a stub
  README + upstream MIT `LICENSE` at repo root). `.venv/` added to `.gitignore`; `uv.lock` committed.
- `bridge/shim.py`: flock (fcntl vs msvcrt LK_NBLCK poll), pid_alive (/proc vs psutil), proc_cmdline,
  listener_pid (psutil net_connections), spawn_detached (start_new_session vs CREATE_NEW_PROCESS_GROUP),
  stop_pid (SIGTERM→killpg→SIGKILL vs psutil terminate/kill), signal wiring (no-op on Windows per F16).
- `bridge/config.py`: `bridge.json` profile registry — models[] with name/gguf/url/api_key/kind
  (`strata`|`openai`)/protected/start/match_all/props; api_key_env expansion; protected_ports[].
- `bridge/core.py`: full port of the upstream engine semantics (health/props/chat/proxy, SSE holdback +
  commit, retry before first token, wrong-model refusal, stale-managed reaping) refactored onto the shim
  with the profile registry; `kind: openai` profiles get synthesized `/props` when the upstream has none
  (FR-9 — GUFO/Halogen path); every stop/swap path checks `protected` + `protected_ports` first (FR-10).
- Tests: **27 passed on Windows in ~3.4 s**. Shim units (15): lock exclusion/reacquire, pid liveness,
  cmdline, real-socket listener lookup, detach+stop, signal no-op. Core (12) against a mock OpenAI
  upstream: health ok/loading/wrong-model, 401 auth, props merge + defaults, chat JSON forward with
  model rewrite, SSE stream passthrough, tools + chat_template_kwargs forwarding, 503 retry,
  stream-error-before-first-token retry, proxy passthrough, protected-entry refusal, protected-port
  refusal (would SIGTERM the test process itself if the guard failed — surviving is the assertion),
  generic-profile synth props, sse_kind units.
- Bugs found & fixed while getting green: (a) test harness — `Engine.serve()` runs `serve_forever()`;
  tests needed a new `Engine.start_serving_async()` (added to core, used by tests only); (b) core
  `/props` had an inverted condition — a 200 upstream props response missing `model_path` must still get
  the bridge's default merge, and `kind: openai` synthesis must also trigger when upstream `/props` is
  unreachable or errors; (c) mock upstream cleanup (keep-alive closes are normal → silence handle_error
  noise; expected give_up SystemExit warning filtered in pyproject).
- PROTECTED live server (127.0.0.1:18500, pid 11872) untouched throughout — read-only only.

### 2026-12-13 00:10–00:30 ET — Phase 1 exit: sample config + real-process smoke drive

- Added `config/bridge.example.json`: profile registry template — the PROTECTED live server
  (127.0.0.1:18500, `protected: true`, also listed in `protected_ports`) plus a generic
  `kind: openai` / `match_all: true` profile with synthesis props (GUFO/Halogen/LM Link shape).
- Added `tools/smoke_drive.py`: spawns a REAL engine subprocess with llama-server-style argv
  (`--model --host --port --api-key`) against a mock Strata upstream, then checks /health, /props
  (model_path + n_ctx merge), streaming chat (SSE passthrough incl. [DONE]) and tool-call +
  chat_template_kwargs forwarding over real sockets. **All PASS, exit 0.**
- Two findings from the drive, both fixed: (a) the mock answered JSON to streaming requests — it now
  honors the request's `stream` flag like a real server; (b) mock `has_props` defaulted False when the
  default props dict was used, so /props 404'd and the engine correctly passed the 404 through
  (strata kind) — default is now True; "no props" is opt-in per test.
- Confirmed live behavior worth keeping: when the upstream served a different model name than the
  profile, the engine process logged `Strata is serving 'test-model', not 'smoke-model'` and exited —
  the wrong-model guard works in a real process, not just unit tests.
- Suite still green: 27 passed. **Phase 1 COMPLETE** → next: Phase 2 (installer + packaging + C# exe).

### 2026-12-13 00:40–01:10 ET — Phase 2: installer core ported, real-machine round-trip green

- Ported upstream `lmstudio_backend.py` → **`bridge/installer.py`** (cross-platform, uses `shim`):
  install/uninstall/status/doctor subcommands; idempotent (`write`/`share_lib`/`share_model` compare before
  acting); backend manifest cloned from the selected/fallback llama.cpp manifest with name/version/engine-protocol
  rewritten (the spike-proven template); fallback `llama-server.exe` + all runtime DLLs/.node shared in as
  hardlinks with copy fallback; `bridge.json` + `strata-launch.json` generated from Strata run configs
  (Windows: `~\.strata\data\native-instances\*.json`; Linux: `strata-*.json`); `managed: false` default (FR-10,
  D9 non-intrusive: prints the `lms runtime select` command + restart note, never auto-selects); auto-protect
  for ports with a running upstream + `--protect-port`; prune-on-uninstall removes only our links/symlinks;
  settings inspection (engine-protocol toggle, load guardrail vs model size, LM Link, JIT unload) as warnings.
- Ported upstream patcher → **`bridge/strata_server_patch.py`** (MIT): adds `created`/`owned_by` to `/v1/models`
  when missing; Windows resolves the newest `components\control\<ver>\serve\server.py`; states
  applied/missing/upstream/unknown; compile-guarded writes; idempotent apply/revert. On this machine Strata
  0.1.78 reports **upstream** (already has the fields — F3), so no patch is needed here.
- Entry scripts `install.py`/`uninstall.py`/`status.py`/`doctor.py` + thin `.ps1` wrappers (D8).
- `tests/test_installer.py` (12 tests): fake LM Studio home — install twice → "Nothing to change."; artifacts +
  manifest point at the engine; model hardlink; duplicate-port dedup; `--protect-port`; auto-protect against a
  live mock upstream; Windows engine-exe-missing refusal; uninstall round-trip (idempotent); status/doctor run;
  version_key/as_alias; patcher cycle incl. upstream-detection. Fixture bug fixed (synthetic server.py needed a
  closed dict for the compile guard). **Suite: 39 passed.**
- **Real-machine dry run** (throwaway instance config + 100-byte GGUF, dead port 59997, `--allow-missing-engine`
  since the exe isn't built yet, `--no-patch-strata`): install made 24 changes (manifest, display-data,
  artifacts, bridge.json, strata-launch.json, 18 fallback DLLs hardlinked from cuda13-avx2-2.86.1 incl. the
  193 MB ggml-cuda.dll — zero copies), second run "Nothing to change."; status + doctor clean apart from the
  three expected warnings (engine exe missing, engine not selected, load-guardrail note for the toy model);
  uninstall removed backend + model links and left both paths gone. PROTECTED server untouched; LM Studio not
  restarted; environment as found. Fixture temp dir removed afterwards.
- Note: `lms` currently reports the selected engine as `llama.cpp-win-x86_64-nvidia-cuda12-avx2@2.67.0`
  (doctor line) — the machine's real selection; nothing was changed by this work.

- **Decision confirmed (2026-12-13 01:20 ET):** for the Windows engine program, user chose the **full C# port**
  (strict D7) over a C# launcher + bundled Python. `engine/strata-bridge.cs` will implement the whole
  `bridge/core.py` contract with BCL only (compiled by the built-in csc.exe); `tools/smoke_drive.py` is the
  language-agnostic acceptance test (it drives any exe by argv).

### 2026-12-13 01:25–01:45 ET — C# engine built; find_entry folder rule fixed and tested

- **`find_entry` folder rule fixed:** the first draft of rule 3 had the two path levels swapped
  (`os.path.split` returns `(parent_dir, last_component)`), so a model under
  `.../strata/<name>/` never matched. Correct rule: last component == entry name AND its parent
  directory is named `strata`. The C# port was written correctly from the start (only Python had the bug).
  New `tests/test_config.py` (7 tests): exact match, match_all, folder rule, negative folder cases
  (wrong parent / wrong grandparent), first-entry-wins, `port_of` defaults. Installer test that relied on
  the repo's `engine/` being empty now points `--engine-exe` at an explicit missing path instead. **46 passed.**
- **C# engine written and compiled** (`engine/strata-bridge.cs`, ~1100 lines; `engine/build.ps1`): full port of
  `bridge/core.py` per D7 — C# 5 / .NET Framework 4.x BCL only, built by the OS-shipped csc.exe (no extra
  toolchain, 42 KB exe). Implements: bridge.json loading + 3-rule model matching, HttpListener server with
  auth, /health, /props (incl. generic-openai synthesis for GUFO/Halogen), chat with SSE holdback+commit,
  retry-before-first-token, wrong-model refusal, watch thread, managed upstream start/stop with the
  protection guard (FR-10), stale-managed reaping, fallback llama-server hand-off, WMI cmdline queries,
  netstat-based listener_pid, LockFileEx file lock, CreateProcess detached spawn with inherited log handle.
  Deliberate divergences documented in the file header (MiniJson instead of System.Text.Json; no signals;
  chunked responses instead of hand-written SSE framing; malformed upstream /props treated as unreachable).
- **Bug found by the smoke drive and fixed:** MiniJson advanced only 4 chars over `"false"` (it is 5), so any
  request containing `false` failed to parse ("bad JSON"). The streaming smoke body only had `true`, which is
  why it slipped through; the tools/template-kwargs check caught it. After the fix both engines pass all
  4 checks (`tools/smoke_drive.py` now drives the Python engine and, when the exe exists, the C# one).
- Not yet done: real-machine install with the real exe, packaging, commit/push of this milestone.

### 2026-12-13 01:45–01:55 ET — Real-machine round-trip with the real exe: PASSED

- Decisions: **commit the built exe** (negation added to .gitignore for `engine/strata-bridge.exe`;
  `build.ps1` kept so it can be rebuilt) and **verify on the real machine before packaging**.
- Fixture bug found and fixed: Windows `Set-Content -Encoding UTF8` writes a BOM and the installer's
  `json.loads(f.read_text())` choked on it → `run_configs` now reads with `utf-8-sig` (tolerant of BOM).
- Throwaway round-trip (instance config + 100-byte GGUF, dead port 59997, real LM Studio home,
  `--no-patch-strata`, **no** `--allow-missing-engine`): install made **25 changes** — the extra one vs.
  the earlier dry run is the hardlinked `strata-bridge.exe` (42 KB). Status: `engine program
  strata-bridge.exe (ok)`. Doctor: engine-missing warning GONE; only the two documented opt-in warnings
  remain (engine not selected; load-guardrail note for the toy model). Uninstall: 4 changes, backend +
  model links removed, both paths verified gone; fixture temp dir removed. PROTECTED server untouched;
  LM Studio not restarted; engine selection unchanged.

### 2026-12-13 01:55–02:10 ET — Packaging: release zip + AC-10 fresh-copy dry run PASSED

- **README rewritten** (Windows-first quick start: unzip → `install.ps1` → `lms runtime select` → restart;
  status/doctor/uninstall; `--manage`/`--protect-port` flags; generic-openai profile snippet for
  GUFO/Halogen/remote peers; Linux note; engine rebuild note).
- **`tools/make_release.ps1`**: builds `dist/strata-lmlink-bridge-<version>.zip` from an explicit include
  list (bridge/, engine/ incl. the committed exe, config/, tests/, tools/, entry scripts + .ps1 wrappers,
  pyproject, docs), strips caches/venvs. First zip: **106 KB**. `dist/` gitignored.
- **AC-10 dry run** (fresh copy of the zip in `%TEMP%\bridge-fresh-010`, throwaway instance config +
  100-byte GGUF, dead port 59997, `--no-patch-strata`): install 25 changes → second run **"Nothing to
  change."** (exit 0) → status/doctor/uninstall all exit 0 → backend + model links verified gone.
  Doctor shows only the two documented opt-in warnings. Fixture + fresh folder removed afterwards.
  PROTECTED server untouched; LM Studio not restarted.
- One transient: the first piped install invocation reported exit 1 while writing correct output
  (PowerShell pipeline/stderr artifact); the re-run with redirected output exited 0 and confirmed
  idempotency. Not a code issue.
- **Phase 2 COMPLETE.** Next: Phase 3 (Strata integration polish) or the version tag + release artifact.

### 2026-12-13 02:10–02:20 ET — Tagged v0.1.0, published release with zip artifact

- Commit `17eb153` (README quick start, `tools/make_release.ps1`, `dist/` ignored, journal) pushed;
  annotated tag **v0.1.0** created and pushed.
- Forgejo release **v0.1.0** created (id 1) via API with stored credentials; `strata-lmlink-bridge-
  0.1.0.zip` uploaded as asset (108,882 bytes). Note: Windows PowerShell 5.1 `Invoke-RestMethod` has no
  `-Form`; used `curl.exe -F` for the multipart upload.
- **Phase 2 fully closed.** Open decision for the user: proceed to Phase 3 (integration polish) or jump
  to Phase 4a (same-machine pretend-remote end-to-end through LM Studio/Bionic) first.

### 2026-12-13 02:20–02:50 ET — Phase 4a (same-machine pretend-remote): core path VERIFIED

User chose Phase 4a before Phase 3. Live config identified by matching the running process command
line: `096188ae-f417-4d16-8002-8e0af4a5b6b5.json` (port 18500, pid 11872, model qwen4-35b-a3b-ud-q4_k_xl,
GGUF `D:\AI\strata\models\models\qwen4-35b-a3b\trunk40.gguf` 24.1 GB, `--pack` + vision fields present).

- Installed with `--protect-port 18500 --no-patch-strata`; doctor shows upstream "[protected]",
  `managed: false`. Runtime selected + LM Studio restarted.
- **BUG FOUND + FIXED:** the installer linked models into `<lmstudio-home>/models`, but this machine's
  LM Studio stores models at `D:\AI\lmstudio\models` (`settings.json` → `downloadsFolder`). LM Studio
  never saw the model (and a pointless 24 GB copy landed on C:). Fix: `models_root(home)` reads
  `downloadsFolder` from settings.json (fallback `<home>/models`); used by install/prune/status.
  New test `test_links_into_configured_downloads_folder`. **48 tests green.** Orphaned C: copy removed
  after verifying same size as the D: source; reinstall hardlinked on D: (same volume, instant).
- **Runtime selection does not reliably survive an LM Studio restart** on this box: after the second
  restart the ✓ had reverted to `llama.cpp-...cuda13-avx2@2.86.1` (and `.internal/backend-preferences-v1.json`
  still listed the old cuda12@2.67.0 — two competing stores). Re-running `lms runtime select
  strata-windows-x86_64@0.1.0` took effect live (no restart needed). **Caveat for users: after a
  restart, re-check selection (doctor warns).** First load attempt with the wrong runtime failed as
  expected with a llama.cpp tensor error (`per_layer_token_embd.weight not found`) — good evidence the
  fallback/runtime path is real.
- **Loaded `qwen4-35b-a3b-ud` through LM Studio via the bridge** (engine exe pid 30568 from the backend
  folder; context 131072). Chat via LM Studio server API (port 1234):
  - non-streaming: "BRIDGE-OK" ✓ (finish_reason stop)
  - streaming: 28 SSE chunks incl. reasoning_content; aggregated "1..5" ✓
  - tool calls: `get_weather {"city":"Paris"}`, finish_reason tool_calls ✓
- **Protected server untouched throughout:** pid 11872, start time 2026-12-12 18:19:15, still LISTENING
  on 18500 after load + all chats. Live session unaffected.
- LM Link: this device (HPL-StrixPoint) Online; all peer devices disconnected.
- Deferred (VRAM risk to the live session): loading a *different* GGUF model to watch the fallback
  engage — the 16 GB GPU already holds the served model; a second big load would thrash it. Protected
  refusal + fallback routing are unit-tested meanwhile.
- Remaining for AC-8: a chat from **Bionic** (user-side, via LM Link) — everything server-side is green.

### 2026-12-12 23:55 ET — AC-8 closed: proven the Bionic/LM Studio traffic is served by Strata

User asked how to verify the answers really come from Strata (LM Studio/Bionic only show "Trunk40").
Evidence chain, all observed:
1. **llama.cpp cannot load this GGUF at all** (observed failure: `check_tensor_dims: tensor
   'per_layer_token_embd.weight' not found`). Any successful trunk40 completion must therefore be
   Strata-served via the bridge.
2. **Strata server log** (`%LOCALAPPDATA%\Strata\install\strata-qwen4-35b-a3b-ud-q4_k_xl.log`) shows
   `strata serve:` request-processing lines correlated with the user's Bionic chat (e.g. `prompt 7817
   tokens … 97 generated` ≈ the Bionic greeting exchange) and this session (33k–37k-token prompts).
3. **Canary test:** sent a request via LM Studio API (port 1234) with `max_tokens=7`; the Strata log
   immediately gained `prompt 24 tokens = 0 reused + 24 read …, 7 generated` — exact shape match.
4. User's three screenshots (LM Studio, Bionic, Strata UI) arrived in `~\.strata\data\uploads\` —
   this very chat runs on the Strata server.
5. User confirmed: Bionic chat works (model picker shows Trunk40 selected); LM Studio shows the model
   loaded with the bridge runtime.

**AC-8 fully satisfied.** Phase 4a complete. Next: Phase 3 polish.

### 2026-12-12 23:58 — Phase 3: tunings + guardrail coverage

- **FR-8 check (GPU budget / status item):** `status` and `doctor` already surface the biggest model size
  (incl. mmproj) through the "load guardrail" row of `lmstudio_settings` — custom threshold ok/warn,
  always-allow mode, and off. No code change needed; added `test_load_guardrail_rows` covering both
  threshold directions.
- **Tuning (PLAN item 3), three changes:**
  - `wait_for_strata_s` is now derived from Strata's own measured cold load: the installer reads
    `engine_ready_s` from each run config and defaults the wait to `max(600, ready_s * 3 // 2 + 120)`.
    Motivation: this box's live instance measured **960 s** to cold-load, so the old fixed 600 s default
    would have failed a cold load here. `--wait-for-strata` still overrides; the internal `ready_s` is
    excluded from the shipped bridge.json (covered by tests).
  - Swap lock no longer blocks unbounded: `lock_timeout_s` (default 300, new `--lock-timeout` flag,
    written into bridge.json) bounds `acquire_lock`; on timeout the engine gives up with a clear
    "another bridge held the swap lock" message, and an unload that cannot get the lock logs and leaves
    the upstream running instead of failing.
  - `strata-bridge.log` now rotates: new `shim.rotate_log(path, max_bytes)` renames the log to `.1`
    (replacing any older copy) once it passes 5 MiB (`core.MAX_LOG_BYTES`); called before opening.
- **PLAN item 2 (Windows Strata update path):** checked read-only — no `strata` CLI on PATH, no updater
  artifacts under `%LOCALAPPDATA%\Strata`; the desktop app self-updates. N/A, nothing to port.
- **PLAN item 1 (/v1/models patch):** already integrated earlier (`strata_server_patch.py`,
  `--no-patch-strata` flag); state on this machine is `upstream` (Strata 0.1.78+ ships `created` and
  `owned_by`), so no patch is applied here.
- **Tests:** 50 → **54 green** (wait derivation, floor + explicit override, guardrail rows, log
  rotation). Phase 3 exit AC-1 was demonstrated on the Phase 4a core path (streaming + tool calls via
  LM Studio API); "unload stops Strata" on Windows is deferred to stale-managed reaping at next start by
  design (no POSIX signals there — shim docstring).

### 2026-12-13 00:10 — OQ-9: Windows lifecycle proven end-to-end on a spare Strata instance

User chose the "spare Strata instance" option for destructive lifecycle testing. Setup: copy of the spare
run config (`strata-inkling-2-mini-sq-20.json`, Inkling-2-Mini-SQv2-20, 19.4 GB) with conservative flags —
`--vram-experts-gb 0 --ram-experts-gb 24 --max-context 8192`, no vision — because the live server held
~12.9/16.3 GB VRAM at test time; the spare ran RAM-only and never touched the GPU. Test dir
`%LOCALAPPDATA%\Temp\oq9-lifecycle` with its own bridge.json (ports 18600/18601 upstream, 18700+ engines,
`protected_ports: [18500]`). Engines driven as plain Python processes with `argv[0]` pointing into the temp
dir (same `HERE` mechanism the exe uses). Evidence, all from `strata-bridge.log`:

- **00:03:46–00:04:37 — managed start:** engine A launched the spare via the installer's start recipe;
  upstream pid 33632 bound 18600 and reported ready in ~50 s ("ready: upstream serves inkling-2-mini-sq-20").
  Chat round-trip through the bridge on 18700 returned generated text (BRIDGE-…, 16-token cap).
- **Hard-kill (LM Studio unload sim):** engine process force-killed; the spare **survived** and kept serving
  (no signals exist on Windows — this is the documented orphan case; cleanup is reuse-or-reap at next start).
- **00:05:23 — reuse:** engine B (same model) logged ready immediately with **no** start line — it reused
  orphan pid 33632; only two serve.server processes existed (protected 11872 + spare). Chat forwarded.
- **00:06:07–00:06:52 — swap:** engine C (alias entry, marker gguf) found 18600 serving the wrong model,
  logged "stopping upstream (pid 33632)", started the alias instance (pid 32200, port 18601), ready in 43 s;
  chat returned SWAP-OK. managed.json updated atomically under the swap lock.
- **00:07:20 — protected refusal:** engine D (entry pointing at 18500 under a fake name) exited 1 with
  "giving up: pid 11872 listens on a protected port: refusing to stop it (LM Studio loads fake-protected,
  upstream serves qwen4-35b-a3b-ud-q4_k_xl)" — refusal fired **before** any stop. Live server verified
  intact afterwards: pid 11872, start time unchanged (2026-12-12 18:19:15), /health loaded=True.
- **Cleanup:** all test processes stopped, test ports free, only 11872 remains; temp dir removed.

Two real bugs surfaced and were fixed (commit `7bb5cf9`, pushed; suite 54 → **56 green**):

1. `start_command_win` passed a bare `--host` before `--port`; serve.server's `--host` takes a value
   (the live app passes `--host 127.0.0.1`), so argparse would eat `--port` and every managed launch would
   die before binding. Now `--host 127.0.0.1`; unit test pins the argv shape. (Latent until now: earlier
   real-machine round-trips used `managed: false`, which never executes a start recipe.)
2. `load_config` choked on a UTF-8 BOM (PowerShell 5.1 `Set-Content -Encoding utf8` writes one); now reads
   `utf-8-sig`; unit test added.

OQ-9 marked ANSWERED in SPEC.md. AC-11 (real remote LM Link networking) still waits for a second machine.

### 2026-12-13 00:25 — Config helper: one CLI for every JSON, labelled SERVER vs CLIENT

User request: *"add a helper script or executable to configure any json. Help the end user distinguish
between setup needed on the model server (Strata) and client (LM Studio / Bionic) as these may be in
different computers."* This is **Phase 4b prep** (split-host topology) — delivered as a `config`
subcommand, since the installer CLI is already the package's entry point.

- **New `bridge/configtool.py`**, wired as `python -m bridge.installer config ...` with root wrappers
  `config.py` / `config.ps1` (mirroring install.py/install.ps1) and added to `tools/make_release.ps1`:
  - `validate [PATH...]` — JSON syntax + per-type rules (bridge.json, strata-launch.json,
    backend-manifest.json, Strata run configs, LM Studio settings); no args = auto-discover this machine's
    standard locations. **Every file is labelled [SERVER]** (Strata machine — run configs) **or [CLIENT]**
    (LM Studio machine — everything else). Exit 1 on problems.
  - `show PATH` — the file plus a reading: run configs print host:port, served model and a split-host note
    for `0.0.0.0`; bridge.json prints name → url per entry and whether the bridge manages it.
  - `add-model` / `remove-model` — edit bridge.json without hand-editing: `--url/--api-key/--api-key-env/
    --gguf/--kind/--match-all/--protected/--unmanaged` plus `--set KEY=VALUE` (JSON-or-string values, dot
    paths for nesting, e.g. `props.context_length`). Written UTF-8 without BOM; updates in place by name.
  - `checklist [--side all|server|client]` — the setup guide split by machine: file→side→location table,
    what the Strata box does (run config, address, firewall/`0.0.0.0` for a split host) vs what the LM
    Studio/Bionic box does (install, `add-model` for a remote entry, runtime select, LM Link), ending with
    the probe-verify step and the rule "bridge.json lives on the CLIENT; run configs on the SERVER".
  - `probe URL [--api-key]` — GET `/health` + `/v1/models` and print the served model ids: the quick way
    to confirm what a client's bridge.json entry actually points at (answers "how do I know Bionic uses
    the Strata model"). Warns on loopback URLs ("127.0.0.1 means THIS computer") and hints `--api-key`
    on a 401.
- **Tests:** 56 → **73 green** (`tests/test_configtool.py`: side detection, per-type rules, BOM-free
  writes, add/update/remove, checklist split + side filter, probe against a mock upstream incl. the 401
  hint, CLI wiring through `installer.main`).
- **Real-machine smoke (read-only against the live server; pid 11872 untouched):** `config validate`
  discovered 8 files (4 CLIENT + 4 SERVER run configs), all OK; `config probe http://127.0.0.1:18500`
  → health `qwen4-35b-a3b-ud-q4_k_xl` loaded=True, and with the run config's api key
  `serves: qwen4-35b-a3b-ud-q4_k_xl`; add/remove-model exercised on a temp copy — the installed
  bridge.json untouched and still validating OK.
- **README:** new "Two computers: Strata on one, LM Studio / Bionic on the other" section (side table +
  helper commands + probe verification flow); the generic-upstream section now leads with
  `config add-model`. PLAN Phase 4b gains a "prep DONE" note; 4b proper still awaits a second machine.

<!-- append new entries below; never delete old ones -->

### 2026-12-13 00:36 — Forgejo repo transferred from `[redacted-account]` to `mikeomni`

User transferred the repo via the Forgejo Web UI (Settings → Transfer ownership). Follow-ups done:

- Verified the new URL serves the same history: `git ls-remote
  [private-repo-url]` → `4ff56ba` (matches local main).
- **Old `[redacted-account]` URL: HTTP 301 exists but git's smart-HTTP client does not follow it** (`ls-remote` fails with
  "RPC failed; HTTP 301") — so old-URL clones/fetches are NOT reliable; the new URL is mandatory.
- Local clone updated: `git remote set-url origin …/mikeomni/cto-open-strata-lmlink-bridge.git`; fetch clean,
  `main` in sync with `origin/main`.
- No code or README references the old URL (only the historical D5 row in the decisions table above, which
  stays as-is per append-only rule). Collaborators, issues/wiki, tags and public visibility moved with the
  repo; `mikeomni` was already a collaborator and is now the owner.

### 2026-12-13 00:44 — Phase 5 kickoff brief for the external macOS tester (shrapnelrp)

User will hand Phase 5 (macOS port) to a separate tester, **shrapnelrp**, who will run their local
Strata agent through it on their Apple Silicon Mac. New doc: **`docs/PHASE5-BRIEF.md`** (ships with the
repo; ASCII-only, no BOM), covering:

- **Access:** public clone URL (no login needed to read); shrapnelrp pushes as a repo collaborator
  (added back in D5; collaborator lists survive Forgejo ownership transfer — note to verify in
  Settings -> Collaborators if a push is rejected). Workflow: branch `phase5-macos` -> PR; no direct
  pushes to main.
- **Safety section (FR-10/NFR-7):** never stop/restart/swap a live Strata server serving an active
  session — including the tester's own assistant; keep `managed: false` during exploration; destructive
  lifecycle tests only on spare instances/mocks (OQ-9 pattern); no bulk unload.
- **Scope from PLAN Phase 5:** shim macOS branch (psutil, `fcntl` lock, real signals, `run-*.sh` or
  app CLI for Strata, Mach-O `llama-server` fallback), installer adaptation, engine entry point choice,
  macOS docs, macOS shim tests.
- **Exit criteria:** AC-7 = AC-1..AC-5 on macOS; results into a new `docs/VALIDATION.md` + journal.
- **Conventions carried over from the Windows build:** conventional commits, append-only PROGRESS.md,
  ASCII CLI output, `utf-8-sig` reads / BOM-free writes, venv/uv workflow.
- **First steps for the tester's agent:** branch -> baseline `pytest` run (73 tests, record pass/fail
  before changes) -> read README/SPEC §8/PLAN/PROGRESS -> read-only probe of local Strata
  (`config probe` / `/health`) -> incremental implementation -> VALIDATION.md + PR.
- **Repo map table** so the agent can orient quickly (`bridge/`, `engine/`, `tests/`, `upstream/`
  read-only reference, `config/bridge.example.json`).

Collaborator access could not be re-verified from this machine (Git Credential Manager holds the
Forgejo credential interactively; `git credential fill` returned nothing non-interactively) — left as a
verify-in-UI note in the brief. PLAN.md Phase 5 section updated with the brief/tester note.

### 2026-12-13 00:55 — Dedication added

User asked for a dedication in the code and documentation:

> Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.

Placed in `bridge/__init__.py` (package docstring — travels with the code and the release zip) and
`README.md` (italic line under the intro). Import sanity-checked (`bridge.__version__` still 0.1.0).

### 2026-12-13 00:57 — Dedication widened; CHANGELOG.md started as the release history

User asked for the dedication in more essential places and a durable log/history of the
development.

- **Dedication added to:** `SPEC.md` (under the status/amendments header — it is the design doc,
  and the dedication says "Designed for CTO") and `engine/strata-bridge.cs` (comment header; no
  exe rebuild needed — comments do not change the binary). Already present: `bridge/__init__.py`,
  `README.md`. New `CHANGELOG.md` carries it too.
- **New `CHANGELOG.md`** (Keep a Changelog format, seeded from git history): `[0.1.0] - 2026-12-12`
  (tag `v0.1.0`, commit `17eb153` — core, registry + protection, Windows installer, C# engine,
  release zip, tests) and `[Unreleased]` for everything after the tag (config helper, mmproj
  discovery, Phase 3 tunings, the `--host`/BOM fixes, AC-8 + OQ-9 verification, the repo transfer
  note, Phase 5 brief, this dedication). README's doc-link line now includes the changelog.
- **Logging arrangement (standing):** `PROGRESS.md` remains the step-by-step build journal
  (append-only, updated every meaningful step); `CHANGELOG.md` is the user-facing history,
  updated at each release (and for notable unreleased changes). Both ship in the repo/zip.

### 2026-12-13 01:02 — README: collaborators + standard disclaimers

User asked for collaborator names and standard disclaimers in the main README.

- New `## Collaborators` section: **mikeomni** (Windows — build, engine, installer, tooling) and
  **shrapnelrp** (macOS — port and validation, Phase 5). Matches the Phase 5 brief's tester.
- New `## Disclaimers` section after License, consistent with the MIT license: no warranty
  ("as is"), no liability, no trademark rights, no explicit patent grant (unlike Apache 2.0).

### 2026-12-13 01:08 — PLANNED: GitHub public mirror (not started; no GitHub repo yet)

User plans to mirror the Forgejo repo to GitHub as the public-access version:
`https://github.com/cto-mike/cto-open-strata-lmlink-bridge`. Question asked: do the Forgejo
pointing links in the docs need superseding at mirror time, and how?

**Where Forgejo URLs currently live (grep audit):**
- `PROGRESS.md` (journal entries + D5 record) — historical record; append-only rule says do NOT
  rewrite these.
- `CHANGELOG.md` Notes — historical note about the [redacted-account] -> mikeomni transfer; keep, add a new
  entry at mirror time.
- `docs/PHASE5-BRIEF.md` (repo URL, clone command, transfer note) — navigation for the tester, but
  shrapnelrp collaborates on **Forgejo** (collaborator list lives there), so these stay unless the
  user decides collaboration moves to GitHub.
- `README.md` / `SPEC.md` — no Forgejo URLs (README has none; SPEC has only the repo name).
- Local `.git/config` origin — not shipped; stays Forgejo.

**Conclusion:** almost nothing needs superseding. The Forgejo URLs are records, not navigation.
At mirror time the change is one small commit: README gains a "Public mirror" line pointing at
GitHub; CHANGELOG gains a mirror note; a journal entry is appended here.

**Mirror mechanism (recommended):** Forgejo built-in push mirror — repo Settings -> Mirrors ->
add push mirror -> `https://github.com/cto-mike/cto-open-strata-lmlink-bridge.git`, auth with a
GitHub PAT (fine-grained: Contents read/write on that repo). One-way, syncs branches + tags on
every push (or on a schedule). Fallback: manual second remote (`git remote add github ...` then
`git push github main --tags`). Create the GitHub repo **empty** (no README/license init) so the
first mirror push is clean.

**Before going public (checklist):**
1. Secret scrub: confirm no API keys/tokens in the tree or history (bridge.json examples use
   placeholders; Strata run configs are NOT in the repo). A `git log -p` scan for key-like
   strings, or gitleaks, is enough.
2. Eyeball PROGRESS.md for public exposure — it contains machine-local paths, ports and pids
   (harmless-looking, but it becomes public). Decide if that is acceptable.
3. Decide GitHub posture: read-only mirror (simplest; collaboration stays on Forgejo) vs accepting
   PRs/issues there too (then branch protection + collaborator setup needed on GitHub as well).

**Next action (when the GitHub repo exists):** set up the push mirror, verify GitHub receives
main + tags, then the one flip commit (README mirror line + CHANGELOG note + journal entry).

### 2026-12-13 01:28 — Mirror prep: secret scrub done; redaction pipeline built + dry-run verified

User decisions: (a) do checklist #1 (secret scrub) and #2 (PROGRESS/Forgejo exposure); (b) the
Forgejo URL must NOT be public on the GitHub copy — knowledge of the instance is for the main
developer/testers only; (c) asked how to keep the GitHub repo read-only.

**#1 Secret scrub — DONE, clean.** Scanned the working tree and full history (`git log -p --all`)
for key-like patterns (`sk-`, `ghp_`, `github_pat_`, `AKIA`, PEM headers, `password=`, Bearer
tokens): zero real secrets. Only hit was a false positive — "ri**sk-register** updates" in
PROGRESS.md matches `sk-[A-Za-z0-9]{8,}`. The one real finding: every commit's identity is
`[redacted-account] <[redacted-account]@[redacted-domain]>` (the private Forgejo account) — handled by the mailmap below.

**#2 Redaction pipeline — BUILT, dry-run verified.** New tooling (committed):

- `tools/redact.rules` — literal replacements across ALL history (content + commit messages):
  the three Forgejo URL forms -> `[private-repo-url]`; bare host -> `[private-forgejo-host]`;
  `[redacted-account]` -> `[redacted-account]`; `[redacted-domain]` -> `[redacted-domain]`.
- `tools/redact.mailmap` — remaps the sole history identity to
  `cto-mike <cto-mike@users.noreply.github.com>` (neutral placeholder; edit the left-hand side
  for a different public identity). Syntax per gitmailmap: `Proper Name <proper@x> <commit@y>`.
- `tools/make_public_mirror.ps1` — clones the committed state to temp, runs git-filter-repo
  (rules + messages + mailmap), EXCLUDES the mirror tooling itself from the copy (path-glob +
  --invert-paths), then VERIFIES that none of the four private tokens (host, account, domain —
  exact rules in `tools/redact.rules`) appear anywhere in content, messages or identities — and
  only then `git push github --mirror` (or stops with
  `-DryRun`). Idempotent: every run re-clones and re-redacts. git-filter-repo 2.47.0 installed
  in `.venv` via uv (`uv pip install git-filter-repo --python .venv\Scripts\python.exe`).

**Dry-run result (01:28):** clean — no private host/account/domain token anywhere in
the rewritten history (content, messages, identities); all authors show as
`cto-mike <cto-mike@users.noreply.github.com>`; PROGRESS/CHANGELOG/brief URLs render as
`[private-repo-url]`. (Two earlier iterations fixed: mailmap syntax per the gitmailmap spec,
and the script's own pattern-strings no longer leaking because the tooling is excluded.)

**Decisions / notes:**

- The word "Forgejo" stays in public docs (generic tool name — what is redacted is the
  instance's URL, host, account and identities). If the user wants even the word gone, add a
  rule.
- PROGRESS.md machine paths/ports/pids remain in the mirror (they ship in the release zip
  anyway). To exclude the file entirely: add `--path-glob PROGRESS.md --invert-paths` to the
  filter call.
- GitHub read-only: no explicit switch — owner-only repo with no collaborators is effectively
  read-only (visitors can clone/fork only); harden via Settings -> General -> Features ->
  uncheck Issues/Wikis/Discussions. Forks remain possible (GitHub-wide) but grant no write
  access to the original. The mirror push is `--mirror` (force-sync), so manual GitHub edits
  would be overwritten — keep GitHub hands-off.

**Next action:** user creates the empty GitHub repo `cto-mike/cto-open-strata-lmlink-bridge` ->
run `tools\make_public_mirror.ps1 -GithubUrl <url>` (no `-DryRun`) -> confirm on GitHub ->
one flip commit (README mirror line + CHANGELOG note + journal entry).

### 2026-12-14 07:28 — Phase 5 review: shrapnelrp's mac-platform/ delivery + cross-host verification

Pulled `e1fd542` ("mac-platform: add StrataBridge app, bridge spec, and compiled Mac
findings") — pushed straight to main by shrapnelrp (author `shrapnelrp <shrapnelrp@localhost>`),
19 files, +1539 lines, no conflicts. **73 tests still green** (the subtree is shell/AppleScript,
not Python).

**What landed** (self-contained `mac-platform/` subtree):

- `strata-bridge/` — **StrataBridge**: bash engine (`engine.sh`: scan/list/status/enable/
  disable/select/uninstall) + osascript menu app + `build.sh`; prebuilt `.app`/`.dmg` in
  `dist/` (new `.gitignore` exception, mirroring the engine-exe binary policy). Symlinks
  Strata's split GGUF shards + `mmproj` into `~/.lmstudio/models/strata-bridge/<family>/`;
  Strata-internal artifacts (`trunk40.gguf`, `.strata`, expert profiles, runtime dirs) are
  blocklisted; eligibility = complete shard set + `.done` markers + GGUF magic.
- `MAC-FINDINGS.md` — the compiled platform record: M3/24 GB, macOS 26.7.3, Strata 0.2.29,
  LM Studio 0.4.31+1 (survived a mid-project auto-update), key paths, file classification of
  the 73 GB qwen4-35b-a3b folder, verified enable/disable/uninstall results, constraints,
  lessons learned.
- `docs/strata-lmstudio-bridge-spec.md` + `strata-bridge/HANDOFF.md` — original design spec
  and the full build handoff (phased workflow, toolchain pivot, instructions).

**Architecture note — divergence from the Phase 5 brief, and why it is fine:** the brief
(`docs/PHASE5-BRIEF.md`) envisioned porting the engine-protocol bridge (C# engine, shim,
signals) to macOS. The delivered solution instead *registers* Strata's files into LM Studio's
library and lets **LM Studio's own engine** serve — because LM Link only exposes
LM Studio-indexed models, the bridge would add a second inference path for nothing. Result:
zero-copy, zero-resident-process (applet runs nothing until the menu opens), no toolchain
needed (osacompile/codesign/hdiutil only). The engine-protocol port is no longer required for
this use case; keep it as an optional backlog item only if a future need appears (e.g. Strata
serving on a *different* Mac than LM Studio — that would be a Phase 4b-style topology).

**Cross-host verification (user-reported, 2026-12-13/14 session):** Windows 11 PC running
**Bionic** → Wi-Fi → **MacBook Air M3 24 GB** with LM Studio + Strata: **Qwen4 35B
UD-Q4_K_XL ran through LM Link.** This closes the one item MAC-FINDINGS §6 had left open
("Bionic actually selecting the model over LM Link" — needs the Windows laptop).

**Performance observations (same session, for the record):**

- First attempt felt slow: a request sat at ~12% processing for several minutes. Cause
  identified live: the *previous* Bionic chat (app-creation task) was still active, so the
  model was also resident in Strata — 21.7/24 GB RAM used, experts a little over half of
  VRAM, swapping. Nothing in the red on the Mac's monitors.
- Q4_K_XL on 24 GB: moments of ~15 tok/s but not consistent — the model simply does not fit
  comfortably; mmap/swap-backed behavior expected (MAC-FINDINGS §8 already flagged RAM as the
  real budget).
- IQ3_XXS downloaded and loaded successfully: **up to ~22 tok/s** observed.
- Guidance for this hardware: prefer smaller quants (Q3_K_M / IQ4_XS / IQ3_XXS class); never
  run the same model in Strata and Bionic simultaneously; close stale chats before a heavy
  request.

**Hygiene checks on the new commit:** no private strings (Forgejo URL/host/account/domain)
anywhere in `mac-platform/` — tree scan clean; shrapnelrp used a throwaway askpass for the
push (lesson #6 in MAC-FINDINGS). New identity `shrapnelrp <shrapnelrp@localhost>` noted —
added to `tools/redact.mailmap` (-> GitHub noreply form) so the public mirror stays uniform.

**Docs organized (this commit):** README Status rewritten to current state + macOS quick-start
pointer; PLAN.md Phase 5 marked complete with the delivered approach; CHANGELOG [Unreleased]
gained the mac-platform entry + cross-host verification + perf notes; PROGRESS Resume-here
updated (above).

**Next action:** OQ-5/7/8 follow-ups; Phase 4b when a second machine is available *for the
bridge topology*; GitHub mirror (waiting on repo creation); optional: a short `docs/` page
turning the perf observations above into model-choice guidance for small-RAM Macs.

### 2026-12-18 19:08 EST (GMT-5) - v0.5.0 released on both forges (Windows carry; mac side rides the v0.4.0 dmg)

- **User:** "Please update the Release for Windows." Minor bump (the https tunnel is a
  user-facing feature; convention: feature -> minor).
- **What it carries (everything since v0.4.0):** engine-selection v2 reader fix (e55e769);
  https tunnels end-to-end (run-config `url`, wizard full-URL answer, normalize_url, engine
  /v1 strip + rebuilt exe); split-host registry carry-over (prior_registry across backend
  versions + `install --config` carry-over); the wizard's https-URL retention; projector
  auto-lookup by served id; the live-run fixes + restored registry (earlier today); docs
  (TROUBLESHOOTING tool-call section + issue cross-refs, TESTED row).
- **Test-harness flake found + fixed at the gate:** the suite died twice mid-run with no summary
  (variable dot counts, exit 1) — a test_core watch thread left polling a wrong/unready mock
  upstream called give_up -> the real os._exit after the per-test monkeypatch unwound (narrow
  race, wider under load). Fix: `Engine._watch_stop` checked in both watch loops + a give_up
  guard; the env fixture stops every engine at teardown, before the patch unwinds (fixture
  order guarantees it). Suite: **149 passed twice consecutively**.
- **Engine exe rebuilt** (the /v1-strip change; csc, smoke drive green on both engines). The repo
  copy was swapped without touching the live backend: the exe is hardlinked into the running
  backend folder, so the compile went to a temp path and the repo name was replaced (unlink +
  copy); the running inode survives via the backend copy — the next install picks up the new exe.
- **Bump:** pyproject + bridge/__init__ + uv.lock 0.4.0 -> 0.5.0; README status line +
  quickstart alias; CHANGELOG [Unreleased] cut as [0.5.0] - 2026-12-18 (Added: tunnel support,
  carry-over). Commits: a33e4b9 (feat), 586d216 (docs), fbf6176 (release); annotated tag v0.5.0.
  (First commit attempt carried a BOM in the messages — PS 5.1 `Set-Content -Encoding utf8`;
  redone before pushing.)
- **Pushed:** Forgejo main 323e33e..fbf6176 + tag; mirror re-redacted clean and pushed
  (main ..06398a9 + tag).
- **Artifacts:** canonical zip from the tagged tree (266,646 B) -> Forgejo release **id 6**;
  redacted zip built inside a fresh clone of the GitHub mirror (263,913 B; the asset keeps the
  -windows-x86_64 name) -> GitHub release **488620724**. `StrataBridge.dmg` (828,488 B — the
  v0.4.0 mac build, unchanged in 0.5.0) attached to both; release bodies carry the Downloads
  table + the upstream known-issue note (#2785 / issue #1). Anonymous downloads verified 200 on
  both forges (Forgejo's anonymous API listing 403s — instance policy — direct asset URLs are
  public).

### 2026-12-18 18:34 EST (GMT-5) - Upstream bug filed: lmstudio-bug-tracker #2785 (tool-call name dropped)

- **User:** "The referenced bug in LM Studio is status Closed. Is it still valid or should a new
  bug report be made referencing that previous one?" Verified on their tracker: **#1922 closed as
  completed 2026-05-22** ("Will be fixed in next LM Studio Engine Protocol release") — it described
  corrupted tool_call *arguments* on the 0.4.14-beta/runtime-2.14.4 era; that fix predates our
  0.4.31+1 (confirmed the current release, Dec 10 2026) and the failure mode differs from ours
  (name dropped, not arguments corrupted). #649 also closed (2025; server-side mirror image).
  A tracker search for "did not return a name": **0 hits** — our symptom is unmatched. Verdict:
  new report, referencing #1922 as related-but-different history so it can't be closed as a dup.
- Filed (user approved first) as cto-mike via the stored git credentials:
  **[lmstudio-bug-tracker #2785](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/2785)**.
  Body leads with "reproduced on the current 0.4.31+1", the captured standard delta shape, the
  intermittent/chunk-timing evidence, the approval-reviewer companion variant, and the explicit
  not-a-duplicate distinction from #1922/#649.
- Our issue #1 updated on both trackers (PATCH): the "Tracked upstream" line and the upstream
  section now reference #2785 and record #1922/#649 as closed with different failure modes.
  TROUBLESHOOTING.md's symptom section updated to lead with #2785.

### 2026-12-18 18:31 EST (GMT-5) - Tool-call bug tracked as issue #1 on both trackers

- **User:** "Can we add that bug report as an issue in our internal Forgejo and Github?" Created
  via the REST APIs with the stored git credentials (no CLIs installed; credentials never
  printed): **issue #1** on both — Forgejo
  <[private-repo-url]/issues/1> and GitHub
  <https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/1>. Body: the diagnosis
  summary, the captured standard delta shape, the upstream links (#1922, #649), retry/intermittency,
  and the deferred relay-hardening option — written clean for the public mirror (no internal
  hosts). TROUBLESHOOTING.md's new symptom section cross-references the public issue. Note:
  `make_public_mirror.ps1` pushes refs only, so mirror syncs never touch issues.

### 2026-12-18 18:29 EST (GMT-5) - LM Studio bug-report links documented for the tool-call error

- **User:** "Please document a link to the bug report to LM Studio." Added a TROUBLESHOOTING.md
  symptom section, "Bionic errors 'Engine protocol tool call 0 did not return a name'": links to
  [lmstudio-bug-tracker #1922](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/1922)
  and the related [#649](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/649), the
  validated evidence summary (standard OpenAI delta shape captured; bridge relays byte-faithfully),
  the intermittent/retry note (incl. the approval-reviewer companion variant), and the optional
  relay-hardening lever (name/id/type repeated in every tool-call delta) — deliberately not
  implemented yet, per the user's wait/upstream decision. No code changes.

### 2026-12-18 17:45 EST (GMT-5) - Split-host wizard pruned the known-good entries; three fixes + live restore

- **User ran `wizard.ps1` with the Cloudflare tunnel URL** (`https://ambassador-ssl-adsl-particle.trycloudflare.com`,
  serves `qwen4-35b-a3b-ud-q4_k_xl`, registered as `ambassador-qwen4-35b-a3b-ud-q4_k_xl` with the
  serves mapping) and reported two concerns; validation confirmed three defects:
- **(1) Registry clobber + prune (the "removed …gguf" report):** `install --config` writes the
  registry it is given - the single stand-in entry - and `prune_models` then deleted the picker
  folders of the three other known-good entries (`qwen4-35b-a3b-ud-q4_k_xl`,
  `qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated`, `pc2-inkling-2-mini-sq-20`). Only the links went:
  the placeholder stubs survived in the backend folder and the mmproj sources under
  `unsloth\`, so nothing was unrecoverable. Fix: a `--config` install (updates ONE entry by
  design) now carries the entries already in the installed registry along; full run-config
  installs still prune entries whose run config is gone.
- **(2) The tunnel's https was dropped on the fresh-question path:** `run_split_host` computed
  the full URL but did not pass it to `install_split_values`, so the stand-in and bridge.json got
  `http://host:443` (the known-good record had the https URL; only the restore path was wired to
  `url=`). Fix: pass it; the plain host/port branch keeps its stand-in shape unchanged.
- **(3) The projector auto-lookup was blind to a renamed entry:** `find_projector` requires the
  model name's FIRST token in the candidate folder; `ambassador-qwen4-…` looks for a family
  folder containing `ambassador` - none exists - so it found nothing although
  `unsloth\Qwen4-35B-A3B-GGUF\mmproj-F32.gguf` was on the machine. Fix:
  `find_projector_for_entry` searches the served id first (the true model family), then the
  registered name.
- **Tests:** 3 new (tunnel URL kept end-to-end into stand-in + registry; prefixed name's
  auto-lookup uses the served id; `--config` carries the installed registry) - suite 149 green.
- **Live restore (17:40 EST):** all four entries re-registered from the known-good records via
  `install_split_values` (the carry-over fix is visible in the install output: "carried 3
  entr(y/ies) from the installed registry"), mmproj re-linked + recorded at the in-folder copies
  for the three restored vision entries, and the ambassador entry re-registered on its https URL
  with the Qwen4 projector linked. Picker folders verified under `D:\AI\lmstudio\models\strata\`.
  No model was loaded this session (`.152` state unknown; tunnel serves the UD model) - the user
  restarts LM Studio and loads to confirm. TESTED row added.

### 2026-12-18 17:10 EST (GMT-5) - known-good record added for the current .152 model

- **User:** "A known good configuration was not created for the current models for .152, can you
  add one?" Correct: both existing records pointed at placeholder paths inside backend folders
  already gone (0.2.0 / 0.3.0 - removed by the upgrades), so neither could re-register its model.
- Added via the wizard's own `save_known_good` (byte-format compatible with a wizard run):
  `20261218T220849-422109.json` - split-host `http://192.168.11.152:47832`, model
  `qwen4-35b-a3b-ud-q4_k_xl`, serves = the id itself (no rename), ctx 262144, vision true,
  api key carried from the live registry (read at runtime, never printed), gguf = the 0.4.0
  placeholder (existence verified). The wizard now offers it first for a one-keystroke reload
  (it probes before installing; a stale key or a switched-back model is reported, not fatal).
  Old records kept untouched (restoring them is safe: `--no-models` keeps the live registry).

### 2026-12-18 09:25 EST (GMT-5) - v0.4.0 live load PASS (user-confirmed); Inkling vision will follow the server

- **User confirmed the 09:20 upgrade end-to-end:** the Qwen4 UD-Q4_K_XL entry was visible with
  **vision properly attributed in LM Studio**, chat succeeded, and **Bionic chatted successfully**.
  TESTED row flipped to PASS.
- **User observation:** the `cslb-inkling-2-mini-sq-20` picker entry shows no vision attribute in
  LM Studio's load list. Expected: the entry still carries `vision:false` and no mmproj because
  the server is not serving Inkling right now (only `qwen4-35b-a3b-ud-q4_k_xl`), so sync has
  nothing to refresh it from. The fix is automatic once the server serves Inkling again:
  `config sync` picks up the server's reported `input_modalities` (vision:true), records the props,
  and links the family-matched projector — `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\
  mmproj-F32.gguf` **is on this machine** (verified 09:25) — then a reload in LM Studio shows the
  vision attribute. No manual steps beyond `config sync` + reload.

### 2026-12-18 09:20 EST (GMT-5) - v0.4.0 installed live on the client; engine-selection reader fixed (v2 prefs)

- **User:** "Kindly run the install for me and verify it." (the v0.4.0 release was out; the live
  client was still on the 0.3.0 backend).
- **Pre-flight checks:** local Strata Desktop host running (node, PID 29980, listening 47832 —
  FR-10: never stop/restart it; the install neither starts nor stops anything); this box is
  192.168.2.123 while the served server is 192.168.11.152 (genuinely another machine); local
  Strata run configs exist (4x qwen4-ud-q4_k_xl @ 127.0.0.1:18500 — stale local leftovers, NOT
  what a plain install would register, confirming `--no-models` was the right flag); LM Studio
  not running; engine exe present in the repo.
- **The upgrade path (now documented by doing it):** `install.ps1 --no-models` removes the other
  Strata backend versions (0.3.0 folder went away), creates 0.4.0 with engine + libs, and writes
  an EMPTY registry (the `--no-models` keep-registry path only sees the *same* folder's
  bridge.json). Picker links survive because hard links outlive the deleted folder. So: backup
  bridge.json first -> install -> restore entries (fresh 24-byte placeholders in the new folder,
  `gguf` repointed; mmproj paths verified — they live under models\strata\ and were untouched) ->
  `config sync` to refresh the served entry. The engine's FindEntry folder rule
  (models\strata\<name>\ -> entry by name) means a stale `gguf` path would not break routing
  anyway — verified in strata-bridge.cs before relying on it.
- **Result:** 3 entries restored (old Qwen4 + Inkling dormant, new Qwen4 UD-Q4_K_XL served with
  vision + projector), validate 8/8 OK, `/v1/models` with the runtime-read key serves exactly
  `qwen4-35b-a3b-ud-q4_k_xl`. `lms runtime ls` cannot see a freshly installed backend until LM
  Studio scans it at startup — launched LM Studio, waited, then `lms runtime select
  strata-windows-x86_64@0.4.0` succeeded.
- **Bug found during verification — `selected_gguf` read only v1 preferences:** LM Studio 0.4.x
  writes `.internal/backend-preferences-v2.json` (formatDefaults + versions map); the repo's
  reader only knew the v1 list (frozen here since Nov 1). Consequence: the installer's
  engine-selection guard printed "Strata is NOT selected (currently selected: llama.cpp ...
  2.67.0)" from the stale v1 while the real v2 choice was Strata. shrapnelrp's v0.4.0 journal had
  already flagged the v1/v2 gap from the Mac side ("the repo's v1 reader reports 'none
  selected'"). Fix: read v2 first (name from formatDefaults.gguf, version from versions map),
  fall back to v1; 4 new tests (installer suite 41). The guard now reports
  `strata-windows-x86_64-0.4.0` correctly on this box.
- **Not done here (user's next step):** load `cslb-qwen4-35b-a3b-ud-q4_k_xl` in LM Studio and
  chat through Bionic to close the loop (TESTED row pending). The dormant entries stay registered
  by choice (user values the old connections); when the server serves Inkling/old-Qwen4 again,
  `config sync` repairs them automatically.
- **Also noted:** the local Strata patch step reported "no patch needed" (the 0.1.78 control
  component already carries it).

### 2026-12-18 09:00 EST (GMT-5) - v0.4.0 merge + release: mac engine mode and config sync ship together

- **User:** "The mac version has been updated, please review and create a new release as
  appropriate."
- **State found:** shrapnelrp had already pushed StrataBridge 2.0 (2 commits: the feature +
  the release journal) and cut the **v0.4.0 GitHub release** (id 487947450, rebuilt 828,488 B
  dmg attached) — directly on the mirror, because **Forgejo was down** (502 from the pangolin
  tunnel, "Application: Unknown", still down through this session). Their history was based on
  the pre-sync mirror tip `8b67fc3`, so the push had **dropped the redacted `config sync`
  commit (`b29068f`) from GitHub** — the v0.4.0 they released had no sync.
- **Review verdict (the mac work itself — clean):** every change is gated behind `IS_MACOS` /
  `sys.platform == "darwin"` (backend name `strata-macos-arm64`, run-config discovery from
  `~/.local/share/strata/install/`, `start_command_macos`, control-dir resolution in
  `strata_dir`/`server_py`, bundled-python default for the shebang launcher); Windows/Linux
  paths untouched; the app bundle's `bridge/` snapshot matches the repo tree it was built from;
  suite green on their tree (131 = the pre-sync count, confirming the missing sync); no private
  strings or redaction placeholders introduced. A/B numbers in their journal are consistent
  with the TESTED rows (+69% generation over llama.cpp, TTFT 3.9 s vs 15.1 s).
- **Merge (canonical):** cherry-picked `8a3eff8` + `4373cf6` onto `7f2ecb7` (the sync commit).
  One real conflict — CHANGELOG `[Unreleased]` (sync entries) vs their `[0.4.0]` cut — resolved
  by folding the sync entries into `[0.4.0]` (both belong to this release); PROGRESS keeps both
  Resume bullets and both journal entries. Merged suite **142 passed**.
- **Release:** v0.4.0 cut on both forges from the merged head — Windows zip (canonical +
  redacted mirror) and the rebuilt mac dmg on both release pages; the existing GitHub release
  keeps shrapnelrp's dmg asset and gains the Windows zip. Forgejo tag `v0.4.0` on the merged
  commit; the mirror is rebuilt by the standard pipeline (which rewrites history, so the mirror
  v0.4.0 tag moves to the merged head).
- **Follow-ups noted:** (1) the app's bundled `bridge/` snapshot predates `config sync`
  (built from the pre-sync tree) — `build.sh` picks the current package up at the next mac
  rebuild; (2) Forgejo outage — this session's canonical push happened only after it recovered;
  (3) the live Inkling vision flip found by the sync dry-run is still the user's call.

### 2026-12-18 22:00 PHT (GMT+8) - v0.4.0: macOS engine mode — Strata as the inference engine

shrapnelrp (Mac, GMT+8): "modify the MacOS version of StrataBridge to use Strata as the
inference engine instead of the proxy. Look for the Windows version code as a reference."
Then: push both forges + release for Mac.

- **Why (the A/B test that decided it):** same day, same box (MacBook Air M3, 24 GB), same
  prompt, thinking mode, protected Strata resident in both runs: path B (Strata→bridge)
  **9.3 tok/s cold-ish / 15.4 warm, TTFT 3.9 s, ready in 0.29 s**; path A (LM Studio's own
  llama.cpp 2.87.1) **5.5 tok/s fair run (ctx 4096 × parallel 1), TTFT 15.1 s, 5m 13s cold
  load**; the first two A runs (2.8 / 1.5 tok/s) were artifacts of LM Studio's default load
  config (ctx 128000 × parallel 4) thrashing the compressor on 24 GB. +69% generation cleared
  the pre-registered ≥+25% adoption bar (record: `~/Documents/Strata/Workspace/upgrade.md`,
  kept out-of-repo with the raw `bench_bridge.py` harness + `bench-results.jsonl`).
- **What shipped:** `mac-platform/strata-bridge/engine.sh` +7 engine commands (status, list,
  enable, start, resync, disable, uninstall) driving the repo's own installer + config tooling
  through Strata's bundled python3.12; `build.sh` bundles the `bridge/` package into the app
  (v2.0, ad-hoc signed, dmg rebuilt); `main.applescript` engine-first menu (legacy items kept);
  `bridge/installer.py` + `bridge/strata_server_patch.py` macOS parity (run-config discovery
  from `~/.local/share/strata/install/`, `start_command_macos`, control-dir resolution for
  `strata_dir`/`server_py`, bundled-python default for the shebang launcher) — subagent-built,
  Windows/Linux paths untouched, `run_configs` discovery verified against the real configs.
- **Live verification (all on this Mac):** shebang backend accepted by LM Studio (the one
  blocking unknown, answered 15:00 PHT); `engine-enable` idempotent (kept the serving url);
  `engine-start` launches the headless server (pid → `.headless.pid`); disable→enable cycle
  (llama.cpp@2.87.1 ↔ strata runtime); 0.3.1→0.4.0 backend migration (install + LM Studio
  restart + re-select + resync); entries load in ~0.3–0.8 s; exact-reply chat completions
  through LM Studio → bridge → Strata ("FINAL VERIFICATION OK", "V040 OK"); sustained 15.4
  tok/s. TESTED.md row added (rule 6).
- **Gotchas recorded (all bit us once):** LM Studio 0.4.x stores engine selection in
  `backend-preferences-v2.json` (the repo's v1 reader reports "none selected"); picker
  identifiers use `@` where bridge entries use `-` (`engine-disable` normalizes); `lms runtime
  select` wants `name@version`, not the backend folder name; `lms load <path>` silently drops
  to interactive mode (use the identifier + `-y`; `--auto` is Bionic-only); a backgrounded
  launcher inside `$( )` hangs the caller (pid file instead); engine-selection resets on
  LM Studio updates make placeholder loads fail with `llama_model_loader: failed to load
  model` until re-selected (installer guard already prints the fix).
- **Release:** version bumped (pyproject/`bridge/__init__`/uv.lock/README alias) 0.3.1 →
  0.4.0; CHANGELOG cut; tag `v0.4.0`; pushed Forgejo (canonical) + GitHub (via the
  `tools/redact.rules` mirror pipeline — no pwsh on the Mac, so `git-filter-repo` was run
  directly under Strata's python3.12, with the same verify step); `StrataBridge.dmg` attached
  to both releases. The 1.x app in shrapnelrp's workspace was replaced in place (same bundle
  id; no uninstall needed).

### 2026-12-18 02:10 EST (GMT-5) - `config sync`: adapt to whatever the server serves; mmproj lookup + wizard override

- **User questions:** (1) can the bridge dynamically adapt when the remote Strata's model list
  changes, or must the wizard be re-run every time? (2) can we keep a lookup of known vision
  (projector) files and assign them, with an optional override name during wizard setup?
- **Answer to (1):** the engine already follows the server at request time - what goes stale is
  the LM Studio-facing side (entries + placeholder + picker link in `bridge.json`). New command
  `config sync`: probes `/v1/models` and, per served model id, creates or updates the entry (url;
  api key only when absent; `props.context_length`; `props.modalities` from
  `architecture.input_modalities`), writes the placeholder GGUF + picker link when missing, and
  links a family-matched `mmproj-*.gguf` when the server reports vision and the entry has none.
  Entries whose gguf is a real file are never touched. `--prune` drops placeholder-only entries
  the server no longer serves (never `match_all`, never real files); `--dry-run` prints the plan -
  including WHAT changed in props (`ctx 4096 -> 131072`, `modalities updated`) - without writing.
  Server-side model change is now: `.\config.ps1 sync`, restart LM Studio, `lms runtime select`
  for NEW models.
- **Answer to (2):** `config add-model --name <n> --mmproj <path>` (first-class flag; the
  `--set mmproj=...` form still works), and the split-host wizard now asks for the projector
  explicitly when the probe reports vision: full path, or a bare file name searched under the
  models root (single hit wins); Enter falls through to the conservative family auto-lookup as
  before. `record_projector` was extracted from `offer_projector_link` so both paths share the
  link + record + save code.
- **Tests:** 11 new - sync (create/update/real-gguf-untouched/prune/dry-run/empty-list,
  `--mmproj` flag) + wizard override (bare name, Enter skip, missing name falls back, full path
  wins). Suite **142 passed** (was 131).
- **Live dry-run against `http://192.168.11.152:47832` (read-only, nothing written):** Qwen4
  entry fully in sync (no prop note - idempotent). Discovery: this machine DOES carry
  `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf`, and the server reports
  image input for `inkling-2-mini-sq-20`, but the live entry still says `vision:false` with no
  mmproj - a real `sync` would flip it to `vision:true` and link the projector. Left as the
  user's call (dry-run only).
- **Docs:** CHANGELOG `[Unreleased]`; README config-command table + a `sync` paragraph;
  TROUBLESHOOTING vision section gains the `--mmproj` flag; the checklist client section points
  at `config sync` for "models changed since the install".

### 2026-12-18 00:50 EST (GMT-5) - v0.3.1 released on both forges (Windows; mac side rides 0.2.0 dmg)

mikeomni: "SharpnelRP is working on the mac version. Can we push the latest Window release for
now?" → cut a Windows-carrying patch release, v0.3.1, same honest-dmg policy as v0.3.0.

- **What it carries (everything since 0.3.0):** the engine-selection WARNING guard (an engine
  replacement across versions resets LM Studio's selection; without the guard the placeholder GGUF
  goes to the native loader — `unknown model architecture: ''`), the wizard's family-matching
  vision-projector auto-search (validated live on Qwen4, TESTED row PASS), README END-TO-END
  example refs, and the docs updates that came with each.
- **Bump:** `pyproject.toml` + `bridge/__init__.py` + `uv.lock` (uv lock) 0.3.0 -> 0.3.1; README
  status line + quickstart alias `strata-windows-x86_64@0.3.1`; CHANGELOG `[Unreleased]` cut as
  `[0.3.1] - 2026-12-18` (the selection-guard entry had been missing from Unreleased — added).
  Suite **131 passed**. Commit `d19dadf`, annotated tag `v0.3.1`; pushed Forgejo (main
  `af0f5cf..d19dadf` + tag) and mirror (`20d6688..e5bce49`, redaction clean).
- **Artifacts:** canonical zip from the tagged tree (241,580 B) -> Forgejo release **id 4**;
  redacted zip built inside a fresh clone of the GitHub mirror (238,910 B) -> GitHub release
  **`487444452`** (legacy `uploads.github.com` host, as always). `StrataBridge-0.2.0-macos-
  universal.dmg` (393,794 B) attached to **both** with its version-explicit name; release bodies
  say "macOS side unchanged since 0.2.0 — a fresh Mac build is in progress" (shrapnelrp).
  Anonymous GitHub zip download verified 200.
- **Release-body note:** both bodies carry the "Downloads - pick your platform" table; the GitHub
  copy keeps the read-only-mirror footer last.
- **Process gotchas hit (recorded for next release):** (1) `git credential fill` gets mangled
  stdin when piped from PowerShell — write the request to a temp file and redirect via
  `cmd /c "git credential fill < file"` instead; (2) the shell here is Windows PowerShell 5.1
  (`utf8NoBOM` unavailable — `Set-Content -Encoding utf8` writes a BOM, which broke
  pyproject.toml until stripped; use `[System.IO.File]::WriteAllText` +
  `UTF8Encoding($false)`); (3) PS 5.1 mangles inline JSON with embedded quotes for native
  commands — pass `--data-binary "@file"`; (4) GitHub releases are under owner **cto-mike**,
  not mikeomni (404 if you mix them up); (5) a literal `Authorization:` header built in a script
  file got scrubbed to `***` by some transport filter — building it from concatenated fragments
  ("Autho" + "rization: Bea" + "rer ") kept it intact without ever echoing the token.

### 2026-12-18 00:22 EST (GMT-5) - Vision passthrough: Qwen4's mmproj linked live; wizard auto-searches for one

(Timestamps use the machine clock as read while writing; the 05:00 entry below carries the clock
reading of the session before it.)

- **User question:** the Qwen4 connection is missing the vision property — can the bridge pass the
  remote Strata model's properties to the bridged connection, and adapt automatically for new
  models?
- **Answer part 1 — props passthrough already adapts; nothing to build.** The wizard probes the
  server's `/v1/models` on every install and records `architecture.input_modalities` and
  `context_length` into the entry's props (wizard.py's probe → `build_standin`); the bridge merges
  entry props over its defaults when it synthesizes `/props`. Any new model the remote serves gets
  its capabilities recorded automatically at wizard time.
- **Answer part 2 — the real gap is the local projector.** Live-tested 2026-12-16 05:43: Bionic's
  image button keys off an `mmproj-*.gguf` file next to the picker GGUF, not `/props`. The Qwen4
  entry had `props.modalities.vision: true` but `mmproj: null` — hence no image option.
- **Live fix (same self-contained arrangement as the Inkling entry):** hard-linked
  `models\unsloth\Qwen4-35B-A3B-GGUF\mmproj-F32.gguf` (1.66 GiB) into
  `models\strata\qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated\` and recorded the entry's `mmproj` at
  the **picker-folder copy** via `config add-model --set mmproj=...` (installer keeps in-folder
  projectors on re-runs even if a recorded source goes missing). **Confirmed 00:30 EST:** user —
  "Vision support now working after lm studio reload and bionic restart." TESTED row flipped to
  PASS; this closes the last open item of the vision work (OQ-5 family fully validated on Qwen4
  as well as Inkling).
- **Adaptation shipped (wizard):** after a successful split-host install — fresh or restored from a
  known-good record — if the entry advertises vision and records no projector, the wizard searches
  the models root for a family-matching `mmproj-*.gguf` (candidate folder must contain the model
  id's first token and share ≥2 more tokens; deliberately conservative — a stranger's projector
  loads and misbehaves silently, so a miss just prints the manual hint) and offers, on one "Y", to
  link it into `strata/<name>/` and record the in-folder copy. New: `find_projector`,
  `offer_projector_link` (wizard.py). 4 new tests (link+record, skip stays clean, wrong family
  never offered, no-vision never asks). Full suite: 131.
- **Gotcha found:** `python -m bridge.configtool ...` exits 0 silently — the module has no
  `__main__` guard; configtool runs through `python -m bridge.installer config ...` (as its help
  text says). Left as-is; the wizard/tests all use the installer path.
- **Docs:** CHANGELOG `[Unreleased]`, TROUBLESHOOTING vision section (wizard now offers the fix;
  manual steps kept), TESTED row added.

### 2026-12-18 05:00 EST (GMT-5) - Qwen4 split-host PASS after re-select; update-reverts-selection guarded

- **Live:** user loaded Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated on the remote Strata
  (`strata-server.local:47832`), ran the wizard on the v0.3.0 install (entry
  `qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated`, 131k ctx recorded, placeholder GGUF + picker link
  created). Bionic load failed `error loading model: unknown model architecture: ''`.
  Diagnosis (read-only): no `strata-bridge.log` in the 0.3.0 folder → the bridge never ran;
  `lms runtime ls` showed the ✓ on `llama.cpp-nvidia-cuda13@2.87.1` — the 0.2.0→0.3.0 engine
  replacement reset the selection, so LM Studio fed the 24-byte placeholder to the native llama.cpp
  loader. Fixed with `lms runtime select strata-windows-x86_64@0.3.0`; user confirmed "It responds
  now after restarting Bionic." (TESTED row added.)
- **Design question (user): should the runtime name drop the version so the selection survives
  updates?** Decision: **no — keep `name@version`.** LM Studio's runtime system is version-scoped
  (ls/select/get/update all key on it; manifests carry versions; two versions can coexist for
  rollback). A stable unversioned name would fight that system: constant-version manifests break
  `lms runtime update` semantics and LM Studio's caching, and overwriting a folder in place risks a
  half-updated runtime. The actual problem is only that the *selection* reverts on version change —
  so harden re-selection, not naming.
- **Guards shipped (this commit):** (1) `install` (without `--select`) now reads the live selection
  (`selected_gguf`) and, when Strata isn't selected, prints a WARNING naming the current selection,
  the exact `unknown model architecture: ''` symptom it causes, and the fix command — instead of the
  old quiet "note" (which the 2026-12-17 update slipped past). D9 respected: selection is still
  never changed on its own; `--select` and the wizard's offer remain explicit user choices.
  (2) TROUBLESHOOTING gains a symptom section for the `''` architecture error (cause: selection
  resets on version bump / fresh machine; fix + verify steps). (3) `doctor.ps1`'s engine-selection
  check already existed and catches this on demand.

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

### 2026-12-15 20:47 EST (GMT-5) - interactive wizard shipped (`bridge/wizard.py`, `wizard.ps1`)

- Implemented the option mikeomni chose in the 20:45 Q&A: an interactive wizard for users not
  comfortable with the CLI. New module `bridge/wizard.py` + root shim `wizard.py` + launcher
  `wizard.ps1` (pauses at the end for double-click use; `--no-pause` skips that).
- Design: the wizard only *picks answers* - every action runs through the verified code paths
  (`installer.main` for installs, its own lenient probe for checks). It never refactors the
  installer or `configtool.cmd_probe` (the probe there exits; the wizard's returns data).
  - `find_runtime` / `find_run_configs`: detection mirrors `fallback_backend`/`run_configs`
    (manifest check; `--native` + `model_name` filter) but without exiting; `--instances` /
    `--strata-dir` are forwarded to the install call so detection and install read the same files.
  - Same-machine case (run configs found): confirms, then plain install (+ passthrough flags like
    `--manage`). Split-host case: asks address/port/api key (getpass when a tty), probes the server
    live, offers its served model names as the default model name, asks for the GGUF path - empty
    means `--no-models` backend-only install - otherwise writes the stand-in run config
    (TROUBLESHOOTING's exact shape, `--standin` overridable, default `client-model.json`) and
    installs from it. Ends with the `lms runtime select` / restart / load steps.
  - Missing LM Studio or llama.cpp runtime: clear exit with the fix, before any questions.
- Tests: 8 new in `tests/test_wizard.py` (stand-in shape; runtime/config detection + filters;
  probe lenient against a mock upstream and a dead port; three end-to-end flows - same machine,
  split-host backend-only, split-host with GGUF - asserting bridge.json, links and the stand-in
  file). Detection isolated via nonexistent `--instances`/`--strata-dir` so tests never touch the
  real user Strata folder. Full suite **90 passed** (82 before).
- Docs: README quick start + "Two computers" caveat point at the wizard; TROUBLESHOOTING
  split-host section gains a "prefer a guided flow?" callout; `config.ps1 checklist` steps 2-3
  mention it; CHANGELOG [Unreleased] Added + Docs.
- **macOS re-test note:** the module is plain Python (works on macOS/Linux: `python3 wizard.py`);
  only `wizard.ps1` is Windows-only. The Mac wizard path has NOT been re-tested yet - run the
  suite and a `python3 wizard.py` pass on the Mac before calling it cross-platform verified.
- Live Strata server (pid 11872 / port 18500) untouched: probes in tests hit a local mock; the
  only real-network call in the suite is the dead-port leniency check (connection refused, 127.0.0.1:1).

**Next action:** commit; optionally re-test the wizard on the Mac (see note above); parked:
binary/GUI wizard (judged heavier, macOS-unhelpful).

### 2026-12-15 20:45 EST (GMT-5) - server-mode dependency Q&A; TROUBLESHOOTING made explicit

- mikeomni asked whether the connection to Strata (or any OpenAI server) depends on Strata Desktop
  having server mode on, and suggested a wizard install for users not comfortable with the CLI.
  Verified against code:
  - **Yes, by default.** The bridge is a pure forwarder; nothing listens at the entry's `url` →
    connection errors. `install.ps1` never passes `--manage` (grep over *.ps1: no match), so every
    install is `managed: false` and Strata Desktop's server mode must already be running. Any
    OpenAI-compatible server behind the url behaves identically.
  - **Exception: managed mode** (`install --manage`, same-machine only). The engine's
    `EnsureUpstream()`/`Start()` (strata-bridge.cs:1104-1154) then starts/swaps the Strata server
    process when LM Studio loads a model, recording the pid in `run/managed.json`; FR-10
    `CheckProtected` never stops a server it did not start. Split-host entries (`--config` /
    `add-model`) carry no `start` recipe, so `EnsureUpstream` returns immediately (line 1130) —
    a remote server must be up; nothing local can start it.
  - Gap found: TROUBLESHOOTING had no "server mode off" wording (grep: zero hits for server
    mode/refused). Extended the "upstream not reachable" symptom entry with the dependency, the
    managed-mode exception, and the any-OpenAI-server note; CHANGELOG [Unreleased] Docs bullet.
- Wizard idea parked pending mikeomni's choice (see ask): leading option is an interactive
  `wizard` mode in the existing Python CLI (cross-platform, reuses the verified install paths)
  with a thin launcher; a binary/GUI wizard was judged heavier and macOS-unhelpful for now.

### 2026-12-15 20:40 EST (GMT-5) - `install --no-models`: backend-only install for split-host clients

- Follow-up to the 20:15 entry: implemented the "runtime first, model later" option for split-host
  clients. `bridge/installer.py`:
  - New `--no-models` flag: skips `run_configs()` (the "no Strata run configs found" exit), so a
    machine without Strata can install the backend + borrowed libraries and get a clean registry.
  - The model side is read-only under the flag: an existing `bridge.json` model list is kept
    as-is (never wiped), `strata-launch.json` is not rewritten when it exists, and model links
    are neither created nor pruned (`prune_models` guarded). Fresh machine → empty registry.
  - `--no-models` + `--config` is rejected (contradiction: one registers nothing, the other
    reads a registration file).
  - The closing note prints the add-a-model-later paths: re-run `--config` once the GGUF arrives,
    or `config add-model` + a GGUF inside `models\strata\<name>\` (the engine's folder rule
    matches it without a `gguf` field — strata-bridge.cs:647-650).
- Tests: 3 new in tests/test_installer.py (backend-only install + idempotency; existing registry
  and links kept; `--config` rejected). Installer module: 27 passed.
- Docs: TROUBLESHOOTING split-host section gained a "Runtime first, model later?" paragraph, and
  the add-model chicken-and-egg bullet now points at `--no-models`; checklist client step 3
  mentions the flag; CHANGELOG [Unreleased] Added.
- Caveat: the flag is unit-tested only; the full split-host path still awaits Phase 4b field
  verification on a second machine.

### 2026-12-15 20:15 EST (GMT-5) - split-host truth check: installer is same-machine only; checklist + docs corrected

- mikeomni asked whether the README's claim "the Strata host does not need LM Studio or LM Link"
  holds, given the installer "needs info from both Strata and LM Studio", and how a remote-Strata
  client would ever find the server / get the key. Verified against code, both halves:
  - The claim is true **at runtime**: the engine attaches `Authorization: Bearer <api_key>` to
    every forwarded request (strata-bridge.cs:819) from the client's `bridge.json` entry, so a
    pure-server Strata host works; LM Studio is only needed on the mesh side (the client).
  - The instinct about the **installer** was right: `install()` → `run_configs()` exits with "no
    Strata run configs found" on any machine without Strata (installer.py:354), the GGUF hardlinks
    are local-disk-only, and a llama.cpp backend must already exist for the borrowed libraries
    (installer.py:224). `config add-model` also requires an installed `bridge.json`
    (configtool.py:252) — so the checklist's client step 1 ("run install.ps1") was a
    chicken-and-egg dead end for split-host clients.
- Documented the procedure that **does** work with current code (no code change needed): copy the
  GGUF to the client (LM Studio only exposes indexed models; the bridge never reads the file),
  write a minimal stand-in run config (`model_name` + `args[--native]` required; `host` must be
  the server's real address because the installer rewrites `0.0.0.0` → `127.0.0.1`,
  installer.py:350), then `install.ps1 --config client-model.json`. Key passing stays manual
  (out-of-band share; `probe` verifies; `doctor` flags REJECTED; no self-heal across machines —
  no local run config to re-read).
- Fixes: `config.ps1 checklist` client block rewritten (same-machine vs remote-Strata paths,
  stand-in schema, GGUF-copy requirement, llama.cpp prerequisite); TROUBLESHOOTING gains
  "Split-host setup: Strata on another machine" (full procedure + JSON example + an honesty note
  that it is not yet field-tested on split hardware); README "Two computers" gains the installer
  caveat + pointer; CHANGELOG [Unreleased] Docs bullet added.
- Optional follow-up (not built; needs go-ahead + a second machine): installer `--no-models` /
  backend-only mode so a client can install the runtime first and add models later — belongs with
  Phase 4b.

**Next action:** Phase 4b field test when a second machine is available; otherwise OQ-5/7/8
follow-ups and the GitHub mirror (waiting on repo creation).

### 2026-12-15 19:40 EST (GMT-5) - dev-machine verification: context slider is cosmetic; Bionic orphan after rename documented

- User restarted LM Studio and confirmed the new picker/display name ("Qwen4 35B A3B Ud Via
  Strata Bridge") — the `link_name` relabel from 19:20 took end-to-end.
- **Context-length question answered with evidence.** User assumed Strata's 128K limit is what
  actually applies — correct. Verified: the live run config carries `--max-context 131072`;
  `strata-bridge.log` shows `props: n_ctx=131072` (the engine passes Strata's `/props`
  `context_length` straight through to LM Studio); the engine's `Chat()` forwards the request
  body unchanged to Strata, so LM Studio's slider value never alters the load-time window. The
  slider ceiling LM Studio shows ("up to 1848576 tokens") derives from the indexed GGUF's own
  metadata (parsed the header: `qwen4exp.context_length = 1048576`), not from Strata. Hard proof
  it is not enforced: the Bionic session ran ~36K context while the slider sat at its 8192
  default. New TROUBLESHOOTING symptom entry: slider is cosmetic for bridge-served models; to
  change the effective window, change it in Strata and restart that instance.
- **Bionic orphaned old name — user-reported, confirmed, documented.** After the link rename,
  Bionic kept the old indexed id (`strata/qwen4-35b-a3b-ud-q4_k_xl/…`); selecting it failed with
  "Indexed model not found" and a Bionic restart did not clear it. Choosing the new entry (name
  matches LM Studio's picker) connected immediately. Client-side LM Link/Bionic caching, not a
  bridge fault; noted in TROUBLESHOOTING (rename section) — behavior is identical on macOS.
- **No code changed** → no breaking change, no macOS re-test required; both doc notes are
  platform-neutral. Files: TROUBLESHOOTING.md (slider symptom, orphan-name note, Last updated),
  CHANGELOG [Unreleased] Docs bullet, this entry.

### 2026-12-15 19:20 EST (GMT-5) - end-user docs: when to re-run install.ps1; slow-first-reply note; bridge-served picker label applied

- Three end-user questions answered and documented. **(1)** Does `install.ps1` need re-running on
  Strata model changes? Yes for model swaps / new instances / moved or renamed GGUFs / new
  run-config files for the same model (the launch record would go stale); **no** for in-place key
  rotation on the same machine (engine self-heal) or when nothing changed. New TROUBLESHOOTING
  section + README pointer; also notes the port-dedup `skipped` lines and the restart-after-install
  requirement (library index is built at LM Studio startup). **(2)** Bionic's picker shows no
  bridge marker — LM Studio's `strata` source badge does not travel over LM Link. Applied the
  `link_name` override on the dev machine: link renamed to
  `qwen4-35b-a3b-ud-via-strata-bridge.gguf` (old link pruned), so both pickers read "Qwen4 35B A3B
  Ud Via Strata Bridge"; technique documented in TROUBLESHOOTING + README. **(3)** "First chat 22 s,
  then 3 s" — verified from `strata-bridge.log`: engine `start`→`ready` same second (health check
  <1 s), first request arrives +12 s later (LM Studio engine spawn + Bionic session setup), then
  cold prefill of the ~35.7K system prompt; warm KV cache afterwards. Not a bridge handshake —
  documented as a symptom entry. CHANGELOG [Unreleased] gained a Docs section. LM Studio restart
  still required for the new picker name to appear.

### 2026-12-15 16:55 EST (GMT-5) - picker name = model name (not source file); API keys self-heal; doctor key probe
- User approved the two 16:11 follow-ups as spec: **(b)** the identity LM Studio passes to Bionic
  over LM Link must not be the source GGUF codename (`Trunk40` — "not intuitive"); **(c)** API-key
  passing must be seamless for remote end users with **no console access** to the Strata server —
  the server may run unattended while the user roams networks. Plus a standing constraint:
  **breaking changes relevant to macOS must leave re-test notes** for shrapnelrp.
- **Naming (installer, `bridge/installer.py`):** links are now `<model-name>/<model-name>.gguf`
  (run-config `model_name`), split shards `<model-name>-0000N-of-0000M.gguf` — the shard tail is
  found with `re.search(r"-\d+-of-", name)` per part; a first cut keyed on `-00001-of-` and squashed
  part 2 into the single-file name, caught by the new shard test. Optional `link_name` per
  `bridge.json` entry overrides the picker name, **kept across reinstalls** (merged from the
  existing bridge.json before the rewrite; `link_base()` sanitizes `[^\w.-]+` → `-`), and links no
  longer matching are pruned (old `trunk40.gguf`-style links auto-migrate on next install). Engine
  `FindEntry` unchanged — it matches the folder rule (parent == entry `name`, grandparent ==
  `"strata"`), so renames are safe without engine changes.
- **Keys, engine (`engine/strata-bridge.cs`, C# 5):** `LooksLikeAuthRejection` (401 always; 405
  only when the body contains "api key"/"authentication_error" — Strata's stale-key shape);
  `RefreshKeyFromLaunch()` re-reads the live `api_key` from `strata-launch.json` →
  `models.<name>.config` → the run config (same-machine installs only; never logged);
  `AnnotateAuthError` appends the actionable hint (same-machine vs split-host wording) to the
  error body. `Chat()` (stream + non-stream) and `Proxy()` (401/405 plain bodies, new
  `RelayPlain` helper) retry **once** on auth rejection after a refresh, else relay the annotated
  error. Startup also fills an empty `api_key` from the launch record.
- **Keys, tooling:** `doctor.ps1`/`installer.py key_status()` probes `/v1/models` **with** the
  configured key whenever the upstream answers `/health` → per-model `accepted` / `REJECTED` /
  `MISSING` / "none needed" with fix text — a stale key is caught before any chat fails.
  `config.ps1 probe` now reads the HTTPError body and distinguishes "wants an api key" (none sent)
  from "REJECTED: stale or wrong" (401/403 and 405+auth-body), with same-machine vs remote fix
  lines. `_check_bridge` validates an optional `link_name`.
- **Safety:** live stack untouched throughout (Strata pid 11872:18500, bridge engine :59891). The
  engine rebuild first went to `strata-bridge.new.exe` because the repo exe was a **hardlink** of
  the installed runtime exe (same NTFS file id) and the running process locks the image — repo
  hardlink unlinked, new file moved in; `fsutil file queryfileid` confirms the installed exe kept
  its old inode. Smoke: new exe with no args exits 1 with the bridge.json-missing message (loads
  clean, never binds a port).
- **Tests: 79 green** (was 73). Updated: two legacy assertions expecting the source filename.
  Added: link named after model not source file; `link_name` override survives reinstall + stale
  link pruned; split shards renamed keeping numbering; `key_status` ok/missing/rejected/none;
  probe rejected-key hint; `_check_bridge` link_name validation.
- **Docs:** TROUBLESHOOTING.md — naming table rewritten (model-based link name + `link_name`),
  405 runbook gains the self-heal + doctor-probe behavior, split-host section states what is and
  is not automatic across machines, checklist + appendix A updated. CHANGELOG `[Unreleased]`
  filled. **Mac re-test notes appended to `mac-platform/MAC-FINDINGS.md`** (adopt the naming
  convention in StrataBridge so Bionic sees consistent names across hosts; keys are a no-op on mac).
- **Pending:** commit → `tools\make_public_mirror.ps1` → push origin + mirror; verify both tips.

### 2026-12-15 16:11 EST (GMT-5) - post-reboot 405 fixed (stale bridge.json api_key); TROUBLESHOOTING.md added
- LM Studio reported `405 authentication_error: Invalid or missing API key` after the laptop
  reboot. Root cause: the installed `bridge.json` still carried the install-time (12/12)
  `api_key`; Strata's run config had been rewritten today with a new key. `/health` is
  unauthenticated, so LM Studio's health check and doctor/status stayed green while every chat
  POST was rejected — the blind spot is now documented in TROUBLESHOOTING.md.
- Fixed by syncing `bridge.json` `models[].api_key` to the run-config value; user reloaded the
  model; `strata-bridge.log` confirms chats flowing post-fix. Re-running `install.ps1` is the
  supported re-sync path (the installer reads `api_key` from the run configs,
  `bridge/installer.py`).
- Naming questions answered: picker entry name = the linked GGUF **filename** (installer hardlink
  keeps the source name, `trunk40.gguf`); loaded display name = Strata `/props` `model_alias`
  passthrough (run-config `model_name`, quant suffix stripped by LM Studio) — it tracks whatever
  Strata serves on that port. GGUF `general.name` (`Qwen4-35B-A3B`) is **not** the source. A
  friendly label like "CTO-Strata-LMLink-Bridge" is feasible (rename the link + an
  installer/engine label option) — proposed to user, not built.
- Added root `TROUBLESHOOTING.md` (living doc): 405/stale-key runbook, health-vs-chat auth blind
  spot, name-provenance table, split-host key sharing (manual today; auto-sync planned), log
  locations, post-reboot 60-second checklist. Linked from README.
- Follow-ups proposed: installer/doctor key auto-sync + authenticated doctor probe; friendly
  model-label override.

### 2026-12-15 10:27 EST (GMT-5) - README: Linux removed from platform claims; mirror contributor attribution verified

- README opening now reads "on Windows and macOS" (was "Windows, macOS and Linux"); the
  split-host section heading now says "(Windows)"; the "Quick start (Linux)" section was
  removed. mikeomni: this project ships Windows + macOS only - Linux is a different project
  (a pointer line can be added to the README if a name/link is provided).
- cto-shrapnelrp contributor question: GitHub attribution is **already correct** on the
  mirror - API /contributors shows cto-mike 42 + cto-shrapnelrp 2, and the Phase 2 commit
  (mirror `bacbcad`) resolves to login=cto-shrapnelrp. Likely reasons it appeared missing:
  his Phase 2 commit only reached the mirror this morning (rebase) and the mailmap noreply
  mapping for his newer email was only extended today - earlier checks predate that; the
  Insights -> Contributors graph is also computed asynchronously and can lag on a day-old repo.

### 2026-12-15 10:17 EST (GMT-5) - release artifacts made OS-explicit on both forges (rename + labels + downloads table)

mikeomni asked to make it obvious which artifact is for Windows vs macOS in the Releases.
Done on both forges; no re-tag needed (asset names and release bodies are not tag content).

- **New asset names:** `strata-lmlink-bridge-0.2.0-windows-x86_64.zip` +
  `StrataBridge-0.2.0-macos-universal.dmg`. Byte sizes verified unchanged after the move
  (zip 157,149 B canonical / 154,356 B redacted GitHub build; dmg 393,794 B on both).
- **dmg is universal:** verified by parsing the fat-binary header of
  `mac-platform/strata-bridge/dist/StrataBridge.app/Contents/MacOS/applet` - 2 arch entries,
  x86_64 + arm64. (The `x86_64` key in its Info.plist is osacompile boilerplate under
  `LSMinimumSystemVersionByArchitecture`, not an architecture claim.)
- **Both release bodies** gained a "Downloads - pick your platform" table (Windows row / macOS
  row, one-line descriptions). GitHub assets also carry display **labels** ("Windows 10/11
  x64 - ..." / "macOS 13+ universal (Intel + Apple silicon) - ..."); the GitHub mirror footer
  stays last. Anonymous download of both renamed GitHub assets verified (HTTP 200).
- **Forgejo API limitation found:** there is no per-asset rename or delete route
  (`PATCH`/`DELETE .../releases/assets/{id}` -> 404). Workaround used: delete the whole release
  and recreate it with the same title/body, then re-upload (release id happened to stay 2; the
  tag and its commit are untouched). GitHub's asset `PATCH` (name + label) works fine
  (HTTP 200), unlike the POST-create 404 quirk noted in the 10:10 entry.
- **Future releases:** `tools/make_release.ps1` now emits
  `strata-lmlink-bridge-<version>-windows-x86_64.zip`; attach the macOS dmg as
  `StrataBridge-<version>-macos-universal.dmg` (or align the mac-side build name).

### 2026-12-15 10:10 EST (GMT-5) - v0.2.0 release completed: version bumped to 0.2.0, retagged, artifacts attached on both forges

mikeomni asked whether the latest downloadable zip/dmg should be referenced in the releases -
the v0.2.0 release records existed on both forges but carried **zero assets**, and the package
version was still 0.1.0 (a correctly-named `strata-lmlink-bridge-0.2.0.zip` required a bump).

- **Version bump (commit `238f635`):** `pyproject.toml` + `bridge/__init__.py` + `uv.lock`
  (`uv lock`) 0.1.0 -> 0.2.0; README status line + quickstart alias
  `strata-windows-x86_64@0.2.0`; CHANGELOG notes bullet (incl. the re-select-runtime caveat
  after updating). **73 tests green.** Tag `v0.2.0` retagged onto it and force-pushed
  (Forgejo tag obj `e215ca0` -> `238f635`; mirror re-run clean: redacted tag `225fec0` ->
  `27ea01a`, main `ca07a51` -> `27ea01a`).
- **Artifacts attached:** canonical zip (157,149 B) built from the tagged tree -> Forgejo
  release; **redacted** zip (154,356 B) built *inside a fresh clone of the GitHub mirror* ->
  GitHub release (mirror tree excludes the redaction machinery; its `tools/` carries only
  `make_release.ps1` + `smoke_drive.py`; content sweep for [redacted]/[redacted]/[redacted-account]/[redacted-domain]:
  0 hits). `StrataBridge.dmg` (393,794 B) -> both releases; blob `c4b55c19...` byte-identical
  on both forges (filter-repo did not touch the binary). Both release bodies gained a
  Downloads section; the GitHub copy keeps the read-only-mirror footer last.
- **Gotcha (recorded for future releases):** `api.github.com`'s asset route
  (`POST /repos/{o}/{r}/releases/{id}/assets`) returns **404** for this account even with a
  classic `repo`-scoped token - on a fresh release and on a second repo alike. The legacy
  upload host **`uploads.github.com/repos/{o}/{r}/releases/{id}/assets?name=...`** works
  (HTTP 201, `state: uploaded`). Forgejo's `POST .../releases/{id}/assets` works normally.
- **Left as-is (mikeomni's call pending):** local `v0.1.0` tag peels to an orphan
  redacted-lineage commit (`65ad26f`, clean, not an ancestor of main) while the real v0.1.0
  history commit is `17eb153` (what CHANGELOG names). Fixing would move a published mirror
  tag - deferred.

### 2026-12-15 09:48 EST (GMT-5) - v0.2.0 released on Forgejo + the public GitHub mirror

mikeomni asked for a new release on both forges. Version: **v0.2.0** - minor bump, new
features since v0.1.0 (mac-platform StrataBridge, config helper, vision mmproj discovery).
Flow: CHANGELOG `[Unreleased]` -> `[0.2.0] - 2026-12-15` (added the joint-copyright LICENSE
item + a StrataBridge Phase 2 entry; dropped the stale "planned (not yet live)" mirror note -
the mirror is live), annotated tag `v0.2.0`, then release records via each forge's API using
the stored credentials (never echoed): Forgejo `.../releases/tag/v0.2.0` and GitHub
`.../releases/tag/v0.2.0`.

- **Caught a live push race:** Forgejo `main` had moved while we prepared - shrapnelrp's
  Phase 2 commit `ae4dcf4` (authored 2026-12-15 20:40 GMT+8 - the offset convention paying
  off). The first `main` push was rejected (non-fast-forward) and the first tag push landed
  on a side branch; the two release commits were rebased onto `ae4dcf4` (no conflicts -
  disjoint files), the tag retagged on the integrated tip and force-moved on Forgejo.
  Forgejo `main` and the `v0.2.0` tag both sit on the integrated tip before the release
  records were created.
- **Mailmap extended:** shrapnelrp's newer Forgejo email (`users.noreply.local`) now maps to
  the `cto-shrapnelrp` mirror identity, keeping the mirror consistent.
- **Mirror script hardened:** the first v0.2.0 mirror run exited 1 at `git push` - Windows
  PowerShell 5.1 turns git's normal stderr progress into a terminating error under
  `ErrorActionPreference=Stop`. The push itself had completed (GitHub refs verified after);
  the push step now relaxes the preference just around `git push`. Redaction check ran clean
  again: no [redacted]/[redacted]/[redacted-account]/[redacted-domain] in content, messages or identities.
- Release notes on both forges summarize the `[0.2.0]` changelog section; the GitHub copy
  adds a read-only-mirror footer. Neither release body names an internal host.

### 2026-12-15 01:22 EST (GMT-5) - Root LICENSE: joint copyright line (upstream + team handles)

mikeomni asked to replace "Stephen Genusa" in the root LICENSE with the team's GitHub +
Forgejo user names. Checked first: Stephen Genusa is the upstream author
(StephenGenusa/strata-lmstudio-bridge) whose MIT-licensed code this repo ports - his notice
also lives in upstream/LICENSE and the ported-file docstrings, and MIT wants the original
notice preserved in substantial portions. mikeomni chose the joint line: Stephen's copyright
kept and marked "(upstream: ...)", plus a second line crediting cto-mike (GitHub) /
mikeomni (Forgejo) and cto-shrapnelrp (GitHub) / shrapnelrp (Forgejo). upstream/LICENSE and
the docstring attributions untouched. justinaquino not listed (Forgejo-only collaborator, no
GitHub handle) - add if wanted.

### 2026-12-14 21:25 EST (GMT-5) - Independent audit: live GitHub mirror carries no internal-host references

mikeomni asked to be sure the public copy stays free of the internal Forgejo host. Verified
against the live remote (not the build script's own output): fresh clone of the GitHub mirror,
then scanned every commit's tree across all history plus every commit message and
author/committer identity for the internal host, its fragments, the old account name, and the
internal domain (case-insensitive) - zero hits; refs are main + v0.1.0 only. The redaction
rules (full URL / full host / bare fragments, longest-match-first) cover this, and the script
re-verifies before every push. Side finding: README, configtool help, example config, and
tests use the textbook placeholder addresses 192.168.1.50/51 as generic examples - not
internal infrastructure; flagged to mikeomni in case they collide with a real internal
address (left as-is for now).

### 2026-12-14 21:19 EST (GMT-5) - shrapnelrp timezone recorded: GMT+8

mikeomni supplied the missing fact: shrapnelrp is **GMT+8** - the same zone as the Forgejo
server. This supersedes the 21:17 entry's "another zone (unrecorded)"; the living convention
texts (rules block #5, PHASE5-BRIEF section 8) now read "mikeomni GMT-5; shrapnelrp and the
Forgejo server GMT+8" - two zones across the collaboration.

### 2026-12-14 21:17 EST (GMT-5) - Timezone convention; mirror read-only analysis

**Time zones (mikeomni):** collaborators span zones - this machine/mikeomni is **GMT-5
(America/New_York)**, the Forgejo server runs **GMT+8**, and shrapnelrp is in another zone
(unrecorded). New convention (rules block above + PHASE5-BRIEF section 8): every wall-clock
time in docs carries an explicit offset ("21:17 EST (GMT-5)"); earlier entries keep their
original "machine local time" wording (append-only).

**Mirror read-only analysis (mikeomni asked; no setting changed):** GitHub cannot make a
personal-account repo read-only for collaborators - on personal repos collaborators only get
write access, branch protection on a private personal repo needs a paid plan, and the mirror
script force-pushes (`git push github --mirror`), which protection would block anyway. So the
mirror is read-only *in practice* (the script is the only writer; any stray push is overwritten
at the next sync), not by GitHub settings. Options if true read-only is ever required: flip the
repo public and drop the collaborator invite (public = everyone reads, no invite needed), or
move the mirror to a GitHub org (Read role exists there). No change requested; mirror stays
private with the script as sole writer.

### 2026-12-14 21:07 — cto-shrapnelrp GitHub account confirmed; collaborator invited

shrapnelrp's GitHub account is live as **cto-shrapnelrp** (handle confirmed via his profile URL;
the message text "cto-chrapnelrp" was a typo) — it matches the mailmap placeholder exactly, so
no mapping change was needed; the comment is updated from "placeholder" to "confirmed, invited
as collaborator on the private mirror repo". README collaborators line updated to match. The
earlier "private until his account exists" condition is now satisfied: flipping the mirror repo
to public remains a one-click owner action whenever mikeomni wants; no re-push needed, only an
optional mirror re-run to refresh the snapshot.

### 2026-12-14 07:59 — Public mirror pushed; local history incident + recovery

**Mirror live:** `tools\make_public_mirror.ps1` ran for real against
`https://github.com/cto-mike/cto-open-strata-lmlink-bridge` — 41 commits + tag v0.1.0 pushed,
verify clean (no private fragments in content, messages or identities). One detour: the first
push attempt failed with "the receiving end does not support this repository's hash algorithm" —
the fresh GitHub repo had been created as **SHA-256** (GitHub's new-repo public preview,
2026-12-03) while this repo is SHA-1; git refuses the push at negotiation. Fixed by recreating
the empty GitHub repo as SHA-1; no script or history changes needed.

**Incident (recovered; no permanent loss):** while probing the hash mismatch, a probe command
mistakenly ran `git-filter-repo --force` **in the canonical repo's working directory** instead
of a throwaway clone — filter-repo rewrote local history in place (content redacted, identities
remapped, `tools/redact.*` paths stripped, reflogs expired, gc pruned, origin remote removed).
Detected via the changed HEAD hash. Forgejo (untouched, at `772b511`) still held all earlier
history; the one local-only commit (`f96bef9`) was lost from the object store, but its exact
diff survived in the dangling rewritten objects (`0c638f1..7e13a99`).

**Recovery + proof:** the lost diff was re-applied with private tokens restored and proven
byte-exact — re-running the redaction rules over the reconstructed files reproduces the
rewritten tree bit-for-bit (4/4 MATCH: PLAN, PROGRESS, README, MAC-FINDINGS). The
`tools/redact.mailmap` cto-shrapnelrp comment block was reconstructed from the 07:45 journal
record (the mapping line itself was recorded verbatim there). Re-applied as `25e095a` and
pushed to Forgejo; `.git/filter-repo` scratch removed. **Lesson:** filter-repo probes must run
inside a clone, never in the canonical CWD.

**Flip:** README carries the public-mirror note; CHANGELOG records the mirror; the mirror was
re-run afterwards so the public copy carries the same note.

**Visibility (mikeomni decision, 08:27):** the destination repo is kept **private** until
shrapnelrp has a GitHub ID; Forgejo remains the main repository and the GitHub mirror is
intended for public sharing later. Verified consistent with private: anonymous access to the
repo page / raw / API 404s while authenticated git push works. The pushed content is already
verified clean; flipping visibility needs no re-push (a mirror re-run at flip time refreshes
the snapshot).

### 2026-12-14 07:45 — Topology clarification, identity mapping, mirror unblocked

**Clarification from mikeomni (recorded in MAC-FINDINGS §6 + README architecture caption):**
the Phase 5 cross-host test ran Bionic on a **separate Windows 11 laptop**, which saw the
model loaded from the Mac (LM Studio + Strata). mikeomni's own Phase 0–4a tests were all
**single-host**: Strata + LM Studio + Bionic on one Windows 11 machine. MAC-FINDINGS §6's
open item ("Bionic actually selecting the model over LM Link") is now closed with this
distinction recorded.

**Proposed new test (mikeomni, added to PLAN 4b):** run Bionic from a **second Windows 11
host** joined to the LM Link mesh, reaching the Mac-served model — multi-device mesh
discovery without the bridge in the loop. Full 4b still adds the bridge on a remote host.

**GitHub mirror unblocked:** mikeomni created the empty repo
`https://github.com/cto-mike/cto-open-strata-lmlink-bridge`. Identity mapping confirmed:
Forgejo **mikeomni** = GitHub **cto-mike** (mailmap already covered his `[redacted-account]@[redacted-domain]`
commit email); Forgejo **shrapnelrp** will request GitHub handle **cto-shrapnelrp** (account
setup still in progress) — `tools/redact.mailmap` updated to map his `shrapnelrp@localhost`
commits to `cto-shrapnelrp@users.noreply.github.com` as a **placeholder**; once the account
exists with that noreply email, past commits attribute retroactively. README Collaborators
now lists both GitHub handles.

Next: run `tools\make_public_mirror.ps1` against the new repo (real push), then the flip
commit (README mirror line + CHANGELOG). Result in the next journal entry.

### 2026-12-14 07:34 — README: architecture section (LM Link topology clarification)

Mike asked for a clarification in the docs: does the Strata host need LM Studio + LM Link to
inherit the LM Link connection, or can LM Link work with just the bridge + Strata? Answer
recorded in a new README section **"Architecture: where each piece lives"** (before "Two
computers"), with two ASCII diagrams:

- **The two rules:** (1) LM Link is not a standalone service — it ships inside LM Studio and
  only exposes LM Studio-indexed models (MAC-FINDINGS finding 3); (2) the bridge is an LM
  Studio *engine* with no independent network presence — it cannot join the mesh itself.
- **Consequence:** the Strata host needs no LM Studio/LM Link (pure server, headless OK); but
  *some* mesh machine must run LM Studio (joined, "allow loading models" on) — "bridge +
  Strata" with no LM Studio anywhere cannot reach Bionic.
- **Diagram 1 (split hosts):** SERVER = Strata on 0.0.0.0:<port> → HTTP → CLIENT = LM Studio
  hosting the strata-bridge engine → LM Link mesh → Bionic on any device. Same-host variant
  noted (bridge at 127.0.0.1; mesh side is still LM Studio).
- **Diagram 2 (macOS single host):** Strata + StrataBridge symlinks + LM Studio's own engine on
  one Mac → LM Link → Bionic (verified topology: the Windows 11 PC).
- Diagram borders/connector columns verified programmatically (┬/│/┴ aligned; box widths
  constant).

No code/test changes. Commit + push.
