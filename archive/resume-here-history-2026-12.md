# "Resume here" history (2026-12) — archived

> The full historical "Resume here" section moved verbatim out of PROGRESS.md on 2026-12-18 to keep the working journal small. Append-only history: do not edit.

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

