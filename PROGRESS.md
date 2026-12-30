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
> 7. Keep this file small (context budget): append new entries to the Log below as usual; when
>    the Log outgrows ~100 KB, move the oldest era verbatim into a new `archive/journal/set*.md`
>    file and leave a compact 2-4 bullet summary entry here. Verbatim history: [`archive/journal/`](archive/journal/).
> 8. **Side-topic docs are internal-only:** infra/ops notes that are not about the bridge itself
>    (Forgejo host, LAN details, credential paths, ...) go in [`docs/side-topics/`](docs/side-topics/)
>    and are excluded from the public mirror by `tools/make_public_mirror.ps1`. The journal here
>    keeps only sanitized summaries (rule 5 redaction covers the rest); the side-topic doc is the
>    durable ops record. Never put private hostnames/LAN addresses/credential paths in bridge docs.
> 9. **Commit + produce binaries when complete (added 2026-12-28, user):** never leave completed
>    work uncommitted — commit changes when a task is done, and produce the relevant binaries
>    (engine exe rebuild, release zips, mac dmg, ...) when the change affects shipped artifacts.
> 10. **Sub-agent supervision (added 2026-12-28, user):** when submitting work to sub-agents,
>     explicitly ask for progress reports; if there is no response for about an hour, check
>     whether the job completed or has stalled before assuming anything.

## Resume here


### Current state

- **v0.5.0 released on both forges (2026-12-18 19:08 EST):** https tunnels end-to-end +
  split-host registry carry-over + live-run fixes. Tag pushed to both forges; Forgejo release 6,
  GitHub release 488620724; mac side rides the unchanged v0.4.0 universal dmg.
- **What the bridge does:** Strata engine port inside LM Studio (remote Strata does inference),
  split-host installs (bridge.json registry, placeholder GGUF, `serves` rename mapping,
  /health-fallback readiness), https tunnel transport, interactive wizard (live probe, known-good
  records, vision-projector auto-search/override, `--config` installs that now carry the
  installed registry's entries forward), vision passthrough (props modalities + an `mmproj-*.gguf`
  hard link in the picker folder for LM Studio's image button), and `config sync` for dynamic
  server-model-list adaptation.
- **Test suite:** 149 tests, green twice after fixing a harness flake (a stray engine watch thread
  could `os._exit` the pytest process under load). Engine exe rebuilt; smoke drive green.
- **Most recent known-good record** (`20261218T220849-422109.json`, via the wizard's
  `save_known_good`): split-host `.152:47832`, model `qwen4-35b-a3b-ud-q4_k_xl`, ctx 262144,
  vision true, api key carried from the live registry. Wizard offers it first for one-keystroke reload.
- **Live registry restored** after the wizard-pruned-entries bug: 4 entries, mmprojs re-linked,
  ambassador on its https URL. No live load since the restore — restart LM Studio and load to confirm.
- **Environment facts:** LM Studio 0.4.31+1; engine exe is the 2026-12-16 build; engine selection
  uses `lms runtime select strata-windows-x86_64@<version>` after launching LM Studio (backends
  are scanned only at startup).
- **Forges:** Forgejo `mikeomni/cto-open-strata-lmlink-bridge` is canonical; GitHub mirror
  `cto-mike/cto-open-strata-lmlink-bridge` is public and redacted; re-run the mirror tooling
  after changes.

### Open items / watch list

- ~~**v0.5.1 Windows zip lacks a psutil bootstrap (shrapnelrp, `FEEDBACK.md`, 2026-12-19 17:16
  GMT+8):** on stock Python 3.14 `python wizard.py` dies with `ModuleNotFoundError: psutil`~~ —
  **FIXED + SHIPPED in v0.5.2 (2026-12-19, journals below):** all `.ps1` wrappers
  self-bootstrap `.venv` + deps (`bootstrap.ps1` + shipped `requirements.txt`); dependency
  hygiene tests added. shrapnelrp offered to test on his split-host box — feedback welcome.
- **StrataBridge 3.0 proposal + prototype delivered (2026-12-28):** engine mode rebuilt on the
  incident lessons — `mac-platform/strata-bridge-3.0/` (PROPOSAL.md, engine3.py/engine3.sh
  prototype, 23-test headless suite green on Windows, VERIFICATION.md staged Mac plan). Awaits
  shrapnelrp's review/run on his Mac; 2.0 stays the default. Related question pending: user
  mentioned a "StrataLink" project on shrapnelrp's side - not found in repo/refs/trackers
  (checked 2026-12-28); asked to be shared if it exists.
- **mac IQ3_XXS load failure (shrapnelrp, reported 2026-12-18 ~20:35 EST):** engine mode, load
  stuck at 98% then 503 "upstream not reachable at http://127.0.0.1:8080". Code read: the 503 is
  our bridge's own /health (bridge -> Strata leg down; bridge itself alive), and 8080 is the
  fallback default for an entry with no `url`. Clue list delivered; tracked as **issue #2** on
  both trackers (cross-referenced). Awaiting his `engine status`, `/health` curl, Strata headless
  log tail, and IQ3_XXS shard listing — note the unfinished "IQ3_XXS shard 2 download" item below.
- **Bionic "Engine protocol tool call 0 did not return a name"** — intermittent LM Studio
  streamed-tool-call bug, not the bridge (retry recovers). User chose wait/upstream only
  (2026-12-18 18:30 EST): filed upstream as lmstudio-bug-tracker #2785; local issue #1 on both
  trackers; TROUBLESHOOTING leads with #2785. The optional relay-hardening lever (repeat
  name/id/type in every tool-call delta) remains unimplemented.
- ~~**Pending live-load verification** of the restored 4-entry registry~~ — **DONE 2026-12-18
  evening (user-run):** multi-model live load against the remote Strata (Windows 11, RTX 3090 +
  Ryzen 5900X) — Inkling + Qwen4 + Inkling-2-Mini loaded; LM Studio queried Inkling, switched to
  Qwen4 and queried again; Bionic queried Inkling-2; both responded. TESTED.md row added.
- **Inkling vision sync is user-decided-and-deferred:** a `config sync` dry-run found a real
  projector (`D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf`); a real `sync`
  would flip Inkling to vision:true — nothing written yet.
- **v0.4.0 mac follow-up:** the app's bundled `bridge/` snapshot predates `config sync` (built
  from the pre-sync tree); the next mac `build.sh` rebuild picks it up.
- **Stated next work (from the v0.4.0 release):** Bionic-over-LM-Link check with the engine-mode
  entry; IQ3_XXS shard 2 download; optional `engine-resync` URL-persistence refinement.
- **Proposed test (mikeomni, PLAN 4b):** Bionic on a second Windows 11 host joined to the LM Link
  mesh, reaching the Mac-served model (multi-device mesh, no bridge).
- **Two optional drills** recorded in `docs/VALIDATION.md` — user's call, recorded as not blockers.

> Full history of this section: [archive/resume-here-history-2026-12.md](archive/resume-here-history-2026-12.md); detailed journal entries: [archive/journal/](archive/journal/).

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

> Compact summaries only — full verbatim entries live in [`archive/journal/`](archive/journal/) (newest era first):
> 1. [set3 — v0.4.0 → v0.5.0 era (2026-12-17 → 2026-12-18)](archive/journal/set3-v0.4.0-to-v0.5.0.md)
> 2. [set4 — v0.3.0 & split-host era (2026-12-15 → 2026-12-16)](archive/journal/set4-v0.3.0-split-host-era.md)
> 3. [set5 — wizard & v0.2.0 era (2026-12-14 → 2026-12-15)](archive/journal/set5-v0.2.0-wizard-era.md)
> 4. [set2 — mirror prep & Phase 5 review (2026-12-13 → 2026-12-14)](archive/journal/set2-mirror-and-phase5-review.md)
> 5. [set1 — foundation & v0.1.0 (2026-12-12 → 2026-12-13)](archive/journal/set1-foundation-and-v0.1.0.md)
>
> This section is append-only: never rewrite past entries — move-and-summarize per rule 7 when it grows.

**Era: set3 — v0.4.0 → v0.5.0 (2026-12-17 → 2026-12-18)** — verbatim: [set3-v0.4.0-to-v0.5.0.md](archive/journal/set3-v0.4.0-to-v0.5.0.md)

### 2026-12-18 19:08 EST (GMT-5) - v0.5.0 released on both forges (Windows carry; mac side rides the v0.4.0 dmg)

- Minor bump 0.4.0 → 0.5.0 (pyproject, bridge/__init__, uv.lock; README status/quickstart; CHANGELOG [0.5.0] - 2026-12-18). Commits a33e4b9, 586d216, fbf6176; annotated tag v0.5.0.
- Carries everything since v0.4.0: engine-selection v2 reader fix (e55e769), https tunnels end-to-end (run-config `url`, wizard full-URL answer, normalize_url, engine /v1 strip), split-host registry carry-over (`install --config` keeps existing entries), wizard https-URL retention, projector auto-lookup by served id, live-run fixes, docs.
- Test-harness flake fixed at the gate: test_core watch thread called give_up → real os._exit after monkeypatch unwound; fix = `Engine._watch_stop` checks in both watch loops + give_up guard, env fixture stops engines at teardown. Suite: 149 passed twice consecutively.
- Engine exe rebuilt (csc; /v1-strip) via temp path + unlink/copy because the exe is hardlinked into the running backend. Artifacts: canonical zip 266,646 B → Forgejo release id 6; redacted zip 263,913 B → GitHub release 488620724; StrataBridge.dmg (828,488 B, v0.4.0 mac build, unchanged) attached to both; bodies note upstream issue #2785 / issue #1. Anonymous downloads verified 200.

### 2026-12-18 18:34 EST (GMT-5) - Upstream bug filed: lmstudio-bug-tracker #2785 (tool-call name dropped)

- Verified prior issues are not duplicates: #1922 closed 2026-05-22 (corrupted tool_call *arguments*, pre-0.4.31 era), #649 closed (2025, server-side mirror); tracker search for "did not return a name" = 0 hits.
- Filed https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/2785 as cto-mike; body leads with reproduction on current 0.4.31+1, captured standard delta shape, intermittent/chunk-timing evidence, approval-reviewer variant, and explicit not-a-dup distinction from #1922/#649.
- Our issue #1 updated on both trackers (PATCH): "Tracked upstream" line and upstream section now reference #2785; TROUBLESHOOTING.md symptom section updated to lead with #2785.

### 2026-12-18 18:31 EST (GMT-5) - Tool-call bug tracked as issue #1 on both trackers

- Created issue #1 via REST APIs (stored git credentials, no CLIs) on Forgejo [private-repo-url]/issues/1 and GitHub https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/1.
- Body: diagnosis summary, captured standard delta shape, upstream links (#1922, #649), retry/intermittency, deferred relay-hardening option — written for the public mirror (no internal hosts).
- TROUBLESHOOTING.md symptom section cross-references the public issue. Note: make_public_mirror.ps1 pushes refs only; mirror syncs never touch issues.

### 2026-12-18 18:29 EST (GMT-5) - LM Studio bug-report links documented for the tool-call error

- Added TROUBLESHOOTING.md symptom section "Bionic errors 'Engine protocol tool call 0 did not return a name'" linking lmstudio-bug-tracker #1922 and #649.
- Includes validated evidence summary (standard OpenAI delta shape captured; bridge relays byte-faithfully), intermittent/retry note (incl. approval-reviewer variant), and the optional relay-hardening lever (repeat name/id/type in every tool-call delta) — deliberately not implemented per user's wait/upstream decision. No code changes.

### 2026-12-18 17:45 EST (GMT-5) - Split-host wizard pruned the known-good entries; three fixes + live restore

- User ran wizard.ps1 with Cloudflare tunnel URL (https://ambassador-ssl-adsl-particle.trycloudflare.com, serves qwen4-35b-a3b-ud-q4_k_xl, registered as ambassador-qwen4-35b-a3b-ud-q4_k_xl); validation confirmed three defects.
- Fix 1: `install --config` now carries entries already in the installed registry (was clobbering + prune_models deleted picker folders of 3 known-good entries; links only, sources survived).
- Fix 2: `run_split_host` now passes the full https URL to `install_split_values` (was writing http://host:443 on the fresh-question path). Fix 3: new `find_projector_for_entry` searches the served id first, then the registered name (renamed entries were invisible to auto-lookup).
- 3 new tests; suite 149 green. Live restore 17:40 EST: all four entries re-registered via install_split_values (output showed "carried 3 entr(y/ies)"), mmproj re-linked for the three restored vision entries, ambassador re-registered on its https URL with Qwen4 projector. TESTED row added.

### 2026-12-18 17:10 EST (GMT-5) - known-good record added for the current .152 model

- Both existing known-good records pointed at placeholder paths inside backend folders already gone (0.2.0/0.3.0 removed by upgrades), so neither could re-register its model.
- Added via wizard's own `save_known_good`: `20261218T220849-422109.json` — split-host http://192.168.11.152:47832, model qwen4-35b-a3b-ud-q4_k_xl, serves = the id itself, ctx 262144, vision true, api key carried from live registry (read at runtime, never printed), gguf = 0.4.0 placeholder (existence verified).
- Wizard now offers it first for one-keystroke reload (probes before installing; stale key/switched-back model reported, not fatal). Old records kept untouched.

### 2026-12-18 09:25 EST (GMT-5) - v0.4.0 live load PASS (user-confirmed); Inkling vision will follow the server

- User confirmed the 09:20 upgrade end-to-end: Qwen4 UD-Q4_K_XL entry visible with vision properly attributed in LM Studio, chat succeeded, Bionic chatted successfully. TESTED row flipped to PASS.
- cslb-inkling-2-mini-sq-20 entry shows no vision because it still carries vision:false (server isn't serving Inkling); fix is automatic once the server serves Inkling: `config sync` picks up input_modalities, records props, links the family-matched projector. D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf verified on this machine (09:25). No manual steps beyond config sync + reload.

### 2026-12-18 09:20 EST (GMT-5) - v0.4.0 installed live on the client; engine-selection reader fixed (v2 prefs)

- Installed v0.4.0 live via `install.ps1 --no-models` (client was on 0.3.0 backend). Documented upgrade path: backup bridge.json → install (removes other backend versions, writes empty registry) → restore entries (fresh 24-byte placeholders, gguf repointed) → `config sync`. Picker links survive (hard links outlive deleted folder).
- Result: 3 entries restored, validate 8/8 OK, /v1/models serves exactly qwen4-35b-a3b-ud-q4_k_xl. `lms runtime select strata-windows-x86_64@0.4.0` succeeded after LM Studio startup scan.
- Bug found: `selected_gguf` read only v1 preferences; LM Studio 0.4.x writes `.internal/backend-preferences-v2.json`. Fix: read v2 first (formatDefaults.gguf + versions map), fall back to v1; 4 new tests (installer suite 41). Guard now reports strata-windows-x86_64-0.4.0 correctly (fix e55e769).
- Local Strata patch step reported "no patch needed" (0.1.78 control component already carries it). FR-10: never stop/restart the local Strata Desktop host.

### 2026-12-18 09:00 EST (GMT-5) - v0.4.0 merge + release: mac engine mode and config sync ship together

- Found shrapnelrp had pushed StrataBridge 2.0 (commits 8a3eff8 + 4373cf6) and cut v0.4.0 GitHub release (id 487947450, 828,488 B dmg) directly on the mirror because Forgejo was down (502); their history was based on pre-sync tip 8b67fc3, so their v0.4.0 had no `config sync` (dropped commit b29068f).
- Review verdict: mac work clean — all changes gated behind IS_MACOS / sys.platform == "darwin"; Windows/Linux untouched; suite green on their tree (131 = pre-sync count); A/B numbers consistent (+69% generation over llama.cpp, TTFT 3.9 s vs 15.1 s).
- Canonical merge: cherry-picked 8a3eff8 + 4373cf6 onto 7f2ecb7 (sync commit); one CHANGELOG conflict resolved by folding sync entries into [0.4.0]; merged suite 142 passed.
- Released v0.4.0 on both forges from merged head (Windows zip canonical + redacted, rebuilt mac dmg on both pages); Forgejo tag v0.4.0 on merged commit; mirror rebuilt (tag moves to merged head). Follow-ups: app's bundled bridge/ snapshot predates config sync (build.sh picks it up next mac rebuild); Forgejo outage; Inkling vision flip is user's call.

### 2026-12-18 22:00 PHT (GMT+8) - v0.4.0: macOS engine mode — Strata as the inference engine

- shrapnelrp (Mac): StrataBridge mac version switched from proxy to Strata as inference engine. A/B test (MacBook Air M3, 24 GB, same prompt/thinking): path B (Strata→bridge) 9.3 tok/s cold-ish / 15.4 warm, TTFT 3.9 s, ready in 0.29 s vs path A (llama.cpp 2.87.1) 5.5 tok/s fair run, TTFT 15.1 s, 5m13s cold load — +69% cleared the ≥+25% adoption bar (record: ~/Documents/Strata/Workspace/upgrade.md with bench_bridge.py + bench-results.jsonl).
- Shipped: mac-platform/strata-bridge/engine.sh +7 engine commands (status, list, enable, start, resync, disable, uninstall); build.sh bundles bridge/ package (v2.0, ad-hoc signed, dmg rebuilt); main.applescript engine-first menu; bridge/installer.py + bridge/strata_server_patch.py macOS parity (backend strata-macos-arm64, run configs from ~/.local/share/strata/install/, start_command_macos, bundled-python default).
- Live verification: shebang backend accepted by LM Studio; engine-enable idempotent; engine-start launches headless server (pid → .headless.pid); disable→enable cycle; 0.3.1→0.4.0 backend migration; entries load ~0.3–0.8 s; exact-reply chat completions pass; sustained 15.4 tok/s. TESTED.md row added.
- Release: 0.3.1 → 0.4.0 (pyproject/bridge/__init__/uv.lock/README); CHANGELOG cut; tag v0.4.0; pushed both forges (Mac ran git-filter-repo directly under Strata's python3.12, no pwsh); StrataBridge.dmg attached to both releases. Gotchas recorded: backend-preferences-v2.json; picker ids use `@` where bridge entries use `-`; `lms runtime select` wants name@version; `lms load <path>` drops to interactive (use identifier + -y); backgrounded launcher inside $( ) hangs caller.

### 2026-12-18 02:10 EST (GMT-5) - `config sync`: adapt to whatever the server serves; mmproj lookup + wizard override

- New command `config sync`: probes /v1/models and per served model id creates/updates the entry (url, api key only when absent, props.context_length, props.modalities from architecture.input_modalities), writes placeholder GGUF + picker link when missing, links family-matched mmproj-*.gguf when server reports vision. Entries with real gguf files never touched. `--prune` drops placeholder-only entries no longer served; `--dry-run` prints the plan without writing. Server-side model change is now: config.ps1 sync, restart LM Studio, lms runtime select for NEW models.
- New: `config add-model --name <n> --mmproj <path>` first-class flag; split-host wizard asks for the projector explicitly when the probe reports vision (full path, or bare name searched under models root; Enter falls through to family auto-lookup). `record_projector` extracted from `offer_projector_link`.
- 11 new tests; suite 142 passed (was 131). Live dry-run against http://192.168.11.152:47832: Qwen4 entry fully in sync; discovered server reports image input for inkling-2-mini-sq-20 but live entry still vision:false — a real sync would flip it; left as user's call.
- Docs: CHANGELOG [Unreleased]; README config-command table + sync paragraph; TROUBLESHOOTING vision section + checklist client section.

### 2026-12-18 00:50 EST (GMT-5) - v0.3.1 released on both forges (Windows; mac side rides 0.2.0 dmg)

- Windows-carrying patch release v0.3.1 (pyproject/bridge/__init__/uv.lock 0.3.0 → 0.3.1; README status + quickstart alias strata-windows-x86_64@0.3.1; CHANGELOG [0.3.1] - 2026-12-18). Commit d19dadf, annotated tag v0.3.1; pushed Forgejo (af0f5cf..d19dadf) + mirror (20d6688..e5bce49). Suite 131 passed.
- Carries: engine-selection WARNING guard, wizard family-matching vision-projector auto-search (validated live on Qwen4, TESTED PASS), README END-TO-END example refs, docs.
- Artifacts: canonical zip 241,580 B → Forgejo release id 4; redacted zip 238,910 B → GitHub release 487444452; StrataBridge-0.2.0-macos-universal.dmg (393,794 B) attached to both; bodies say macOS side unchanged since 0.2.0, fresh Mac build in progress (shrapnelrp). Anonymous GitHub zip download verified 200.
- Process gotchas: PS 5.1 `Set-Content -Encoding utf8` writes a BOM (use [System.IO.File]::WriteAllText + UTF8Encoding($false)); git credential fill needs temp-file redirect via cmd /c; pass --data-binary "@file" for inline JSON; GitHub releases are under owner cto-mike, not mikeomni; build the Authorization header from concatenated fragments to avoid transport-filter scrubbing.

### 2026-12-18 00:22 EST (GMT-5) - Vision passthrough: Qwen4's mmproj linked live; wizard auto-searches for one

- Props passthrough already adapts: wizard probes /v1/models on every install and records architecture.input_modalities + context_length into entry props; bridge merges entry props over defaults for /props.
- Real gap was the local projector: Bionic's image button keys off an mmproj-*.gguf file next to the picker GGUF, not /props. Live fix: hard-linked models\unsloth\Qwen4-35B-A3B-GGUF\mmproj-F32.gguf (1.66 GiB) into models\strata\qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated\ and recorded via `config add-model --set mmproj=...`. User confirmed 00:30 EST: "Vision support now working after lm studio reload and bionic restart." TESTED row PASS.
- Wizard adaptation shipped: after a successful split-host install, if the entry advertises vision with no projector, wizard searches the models root for a family-matching mmproj-*.gguf (conservative: candidate folder must contain the model id's first token + share ≥2 more tokens) and offers to link on one "Y". New: find_projector, offer_projector_link (wizard.py). 4 new tests; suite 131.
- Gotcha: `python -m bridge.configtool` exits 0 silently (no __main__ guard); run configtool via `python -m bridge.installer config ...`.

### 2026-12-18 05:00 EST (GMT-5) - Qwen4 split-host PASS after re-select; update-reverts-selection guarded

- Live: Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated loaded on remote Strata (strata-server.local:47832); wizard on v0.3.0 install created entry (131k ctx, placeholder GGUF + picker link). Bionic load failed `error loading model: unknown model architecture: ''` — the 0.2.0→0.3.0 engine replacement reset LM Studio's engine selection to llama.cpp-nvidia-cuda13@2.87.1, so the 24-byte placeholder went to the native loader. Fixed with `lms runtime select strata-windows-x86_64@0.3.0`; user confirmed "It responds now after restarting Bionic." TESTED row added.
- Decision: runtime name keeps `name@version` — LM Studio's runtime system is version-scoped; harden re-selection instead of naming.
- Guards shipped: (1) `install` without `--select` reads live selection (selected_gguf) and prints a WARNING naming the current selection, the ''-architecture symptom, and the fix command; selection never changed on its own (D9 respected). (2) TROUBLESHOOTING gains a symptom section for the '' architecture error. (3) doctor.ps1 engine-selection check already catches this on demand.

**Era: set4 — v0.3.0 & split-host (2026-12-15 → 2026-12-16)** — verbatim: [set4-v0.3.0-split-host-era.md](archive/journal/set4-v0.3.0-split-host-era.md)

### 2026-12-16 06:25 EST (GMT-5) - v0.3.0 release completed on both forges

- Release commits `d8d1af0` (docs/VALIDATION.md) and `6d8e33b` (bump 0.2.0 → 0.3.0, CHANGELOG cut, suite 127 passed); annotated tag `v0.3.0` on `6d8e33b`, pushed to Forgejo (`28e4d9b..6d8e33b`).
- GitHub mirror re-run clean via `make_public_mirror.ps1` (90 commits, no internal hits): main `0ccb8bf..0a62ca5` + tag `v0.3.0`.
- Artifacts: `dist/strata-lmlink-bridge-0.3.0-windows-x86_64.zip` (235,785 B) → Forgejo release id 3; redacted zip (233,122 B) → GitHub release `484671485` (legacy `uploads.github.com` route; `api.github.com` assets 404 for this account); `StrataBridge-0.2.0-macos-universal.dmg` (393,794 B) attached to both, labeled "macOS side unchanged since 0.2.0" (mikeomni's call).
- Forgejo has no per-asset rename/delete — fixed by deleting/recreating the release (id stayed 3). GitHub verified anonymously: repo public, Windows asset download 200.

### 2026-12-16 06:10 EST (GMT-5) - Phase 4b closed; documentation finalized; v0.3.0 release prep

- Phase 4b marked complete: split-host ran live on two physical machines (Bionic + bridge → remote Strata at `strata-server.local:47832`): load, streamed multi-turn chat, 30 tools forwarded, `n_ctx=131072` accepted, vision confirmed (SVG regeneration from an image). Two optional drills never run and recorded as such: live upstream-restart retry, second-device swap test with bridge in loop.
- Docs finalized: new `docs/VALIDATION.md`; PROGRESS/PLAN/README/CHANGELOG (`[Unreleased]` cut as `[0.3.0]`)/TESTED.md updated.
- v0.3.0 release prep requested by mikeomni: bump pyproject + `bridge/__init__.py` + uv.lock, full suite, push both forges, tag, Windows zip + 0.2.0 mac dmg labeled unchanged.

### 2026-12-16 06:00 EST (GMT-5) - Self-contained vision: entry mmproj points in-folder; installer keeps it when source is gone

- Live entry `mmproj` repointed from the `unsloth\Inkling-2-Mini-GGUF` copy to the picker-folder copy `models\strata\pc2-inkling-2-mini-sq-20\mmproj-Inkling-2-Mini-F32.gguf` (hard link, same inode, survives source deletion).
- Installer change: a missing mmproj source no longer prunes the link if the picker folder already carries an `mmproj-*.gguf`; it keeps it and reports so.
- New test `test_self_contained_projector_kept_when_source_missing`; installer tests 37 passed, suite 127. TROUBLESHOOTING + CHANGELOG updated.

### 2026-12-16 05:55 EST (GMT-5) - Bionic vision confirmed working; mmproj is detection-only, inference stays remote

- User confirmed Bionic sees images; TESTED row flipped to PASS — context (131072) and vision both PASS, completing the 05:17 report.
- Clarified architecture: vision inference is entirely remote (Strata's own encoder; bridge forwards the image unchanged); the local projector file is never loaded — LM Studio only checks for an `mmproj-*.gguf` next to the model GGUF to offer the image button.
- Caveat recorded: entry `mmproj` still pointed at the `unsloth\` copy, which a future install could prune; self-contained repoint offered (done in the 06:00 entry).

### 2026-12-16 05:50 EST (GMT-5) - Bionic vision: real lever is the mmproj projector file; live fix linked

- Bionic still refused images despite `props.modalities.vision: true`; root cause: LM Studio keys image capability off an `mmproj-*.gguf` file sitting next to the model GGUF, not `/props`.
- Live fix: hard-linked `mmproj-F32.gguf` (1.27 GB) into the picker folder as `mmproj-Inkling-2-Mini-F32.gguf`, then `config.ps1 add-model --set "mmproj=<projector>"`.
- Durable: wizard split-host flow prints a projector hint when probe detects vision; TROUBLESHOOTING restructured around the two levers. Note: `python -m bridge.configtool` has no `__main__` and exits 0 silently — use `config.ps1`.

### 2026-12-16 05:35 EST (GMT-5) - Context fix PASS; wizard captures modalities (vision); docs sanitized + end-to-end guide

- Context fix confirmed live (`props: n_ctx=131072 slots=1`, three chat turns); TESTED row PASS. New gap: `/props` defaulted modalities to all-false; upstream reports `input_modalities: ["text","image"]` for `inkling-2-mini-sq-20`.
- Durable fix: `probe_server` parses `input_modalities` → `Probe.mods`; `build_standin` writes `props.modalities`; carried through both install paths and the known-good record; existing entries fixable via `config add-model --set props.modalities.vision=true` + reload. Tool-use `tools` array forwarded unchanged; client-side tool hiding not fixable bridge-side.
- Tests: 3 new modality tests; suite 126 green. Docs sanitized: `192.168.x.x` → `strata-server.local` everywhere (commit `f6da1ec`); new `docs/END-TO-END-EXAMPLE.md` with three SVGs (commit `bdfdda2`). GitHub mirror safe to push (repo creation pending).

### 2026-12-16 05:10 EST (GMT-5) - Bionic context: live fix applied (props.context_length=131072); wizard auto-captures it

- The advertised context comes from the bridge-synthesized `/props` (`props.context_length` in bridge.json, default 4096), not LM Studio's `--ctx-size` — the 04:45 diagnosis was half wrong; the LM Studio slider has no effect on props.
- Live fix: `config add-model --name pc2-inkling-2-mini-sq-20 --set props.context_length=131072`; upstream confirms `context_length: 131072`; user must reload the model in LM Studio for a fresh Bionic chat.
- Durable: wizard captures context automatically (`probe_server` → `ctx`, `build_standin` → `props`, `run_configs`, known-good record, `config probe` prints `context:`). Suite 120 → 123 green. Reminder: `python -m bridge.configtool` exits 0 silently; use `bridge.installer config` / `config.ps1`. TROUBLESHOOTING rewritten around the real lever.

### 2026-12-16 04:45 EST (GMT-5) - Prefix live PASS; Bionic "Not enough context space" root-caused (advertised ctx 4096)

- `cslb-` prefix rename verified live: picker holds `cslb-pc2-inkling-2-mini-sq-20.gguf`, bridge.json has `"name_prefix": "cslb-"`, entry serves `inkling-2-mini-sq-20`; LM Studio chat works. Feature done.
- New failure: Bionic "Not enough context space" — engine runs `--ctx-size 4096` (stub GGUF has no metadata) and props advertise `n_ctx=4096`, while upstream serves 131072; Bionic refuses client-side against 4K, LM Studio trims history and copes.
- Offered fixes: raise Context Length in LM Studio load settings and/or Bionic Context Override. Possible durable fix (embed `general.architecture` + context_length in `GGUF_STUB`) deliberately not done yet. Docs updated; no code changes; suite still 120.

### 2026-12-16 04:15 EST (GMT-5) - `cslb-` picker-name prefix for bridge-served models

- Implemented automatic `cslb-` prefix on the picker link filename only (`link_base`); entry name, folder, routing, `serves` untouched. Explicit `link_name` wins unprefixed; top-level `"name_prefix"` in bridge.json (written by install, validated by `_check_bridge`) changes/disables it (`""`). Existing entries rename by re-running the installer (old link pruned by keep-set logic).
- Tests for link_base rules, install prefixing, reinstall idempotency, relink/prune, validation; suite 116 → 120 passed.
- Docs: CHANGELOG, TROUBLESHOOTING naming table + Bionic paragraph (manual `via-strata-bridge` marker advice replaced by automatic prefix, `link_name` still available), README, TESTED.md PENDING row.

### 2026-12-16 03:50 EST (GMT-5) - Split-host re-test PASS (user-confirmed); `clean --all` used live; name-prefix request

- Split-host re-test confirmed PASS: after `clean.ps1 --all` + wizard re-run, entry `inkling-2-mini-sq-20` loaded with no delay and chatted (log: 03:40:10 start → ready, 3 streamed turns with tools). TESTED.md row PASS; split-host bullet closed (remaining: long sessions, multiple bridge-served entries).
- `clean --all` used for real: removed both known-good records (plaintext api keys gone) and the `pc2-...` dummy. Clarified: one LM Link connection multiplexes all models; one bridge supports multiple upstreams (per-entry `url` + `api_key`).
- New request: distinctive automatic prefix on bridge-served picker names (user suggested `cslb`); design questions sent (implemented in the 04:15 entry).

### 2026-12-16 03:05 EST (GMT-5) - `clean` command: saved connections + dummy models, listing by default

- New `clean` subcommand in `bridge/installer.py` (+ wrappers `clean.py`/`clean.ps1`, added to `tools/make_release.ps1`): no flags = list only (safe default); `--connections` deletes known-good records; `--dummies` fully removes placeholder GGUF + picker files + bridge.json entries; `--all` = both. `wizard` imported inside the function to avoid circular import.
- 5 new tests; suite 116 green. Live read-only check found 2 known-good records (plaintext keys) and 1 dummy (`pc2-inkling-2-mini-sq-20`); nothing removed. Caution: don't run `clean --dummies` before the pending split-host re-test that loads that placeholder.
- Docs: README command list, CHANGELOG, TROUBLESHOOTING "leftover state", TESTED.md.

### 2026-12-16 02:16 EST (GMT-5) - Split-host load stall: /health fallback, /props synthesis, `serves` rename mapping

- Symptom: split-host load stalled ~97% then "Server stopped." Root causes: (1) engine ready gate only accepted `/health` with `loaded: true`, but the remote Strata build 404s `/health`; (2) entry name `pc2-inkling-2-mini-sq-20` ≠ served id `inkling-2-mini-sq-20` (latent wrong-model give-up); (3) remote also 404s `/props`, which was relayed as a failed load.
- Fixes in both `bridge/core.py` and `engine/strata-bridge.cs` (exe rebuilt): `upstream_health()` returns `(reachable, serving, loaded, key_rejected)` with `/v1/models` fallback and fast give-up on 401/403/405; `/props` synthesized on 404 for any kind; new optional `serves` field — engine matches on `serves or name`, rewrites chat requests to the served id; wizard offers to record the mapping.
- Suite 101 → 111 green. Docs: TROUBLESHOOTING symptom section, CHANGELOG Fixed, TESTED.md FAIL(diagnosed) + PENDING re-test rows. Live re-test pending.

### 2026-12-16 01:40 EST (GMT-5) - Split-host: wizard generates a placeholder GGUF; picker entry without a 24 GB copy

- Empty GGUF answer in the wizard now offers to generate a 24-byte structurally valid GGUF placeholder (magic + v3 + zero tensors/metadata) in `extensions/backends/strata-<arch>-<ver>/<model>.gguf`, then the full install proceeds; declining keeps backend-only behavior. Safe by design — the bridge never reads file contents (`FindEntry` matches the path).
- Bug found and fixed: installer's version-cleanup deleted any non-OWN_FILES file in the bridge dir including fresh placeholders; cleanup now spares `.gguf` (regression test added). Known-good records without a gguf now labeled "[no local file: restores the backend only, registers no model]".
- Suite 101 green. Unverified: whether LM Studio indexes a 24-byte placeholder (settled by next wizard run + load test).

### 2026-12-16 00:59 EST (GMT-5) - Remote Strata api key verified live; server serves inkling-2-mini-sq-20

- User's live `config.ps1 probe http://strata-server.local:47832 --api-key <key>` succeeded: `/health` 404 tolerated, `serves: inkling-2-mini-sq-20`, exit 0 — the reworked probe works end-to-end and the key is valid.
- Closes the 00:47 "could not reach" investigation: the server was reachable all along. TESTED.md PARTIAL row updated (key + model list verified; chat/inference pending).
- Next: re-run the wizard against `strata-server.local:47832`, then load/chat test — the remaining Phase 4b gap.

### 2026-12-16 00:47 EST (GMT-5) - Wizard probe: "reachable" ≠ "rejected"; api-key paste fingerprint; config probe health-404 tolerance

- New remote Strata at `http://strata-server.local:47832`: probes showed `/health` → 404 (not a route on this build), `/v1/models` → 401 without a key, so the server is reachable. The wizard wrongly called it unreachable.
- `wizard.probe_server` rewritten: `Probe(reachable, health, ids, err, status)` namedtuple — `reachable` = any HTTP answer; `err` = connection-level only; 401/403/405 reported as "reachable but rejected the api key"; `/health` 404 tolerated; timeout 5 s → 8 s. Same bug fixed in `config.ps1 probe` (`cmd_probe`): `/health` 404 now tolerant, `/v1/models` is the gate.
- `_ask_key` prints a masked fingerprint after paste (`key received: N characters (ab...xy)`); `save_known_good` collision fixed (microsecond bump keeps names unique and newest-first sortable).
- Suite 95 → 99 passed (4 new tests). Docs: TROUBLESHOOTING "Verifying a remote Strata address" subsection, CHANGELOG, TESTED.md. Also: the 2026-12-15 22:30 entry was misplaced and repositioned.

### 2026-12-15 22:30 EST (GMT-5) - Wizard: runtime-select offer + known-good records; user's load PASS

- Load failure explained: strata runtime wasn't the *selected* engine, so LM Studio used the native llama.cpp loader (`check_tensor_dims: 'per_layer_token_embd.weight' not found`); after `lms runtime select strata-windows-x86_64@0.2.0` → successful load + hello (~22:13 EST). TESTED row PASS.
- Wizard change 1: `offer_runtime_select()` at end of both normal branches asks to make Strata the default engine (default Y, consistent with D9 opt-in); on missing/failed `lms`, the command goes to clipboard + a `-NoExit` PowerShell window.
- Wizard change 2: known-good records saved to `extensions/strata-bridge-known-good/<UTC-timestamp>-<µs>.json` on every clean install; split-host records hold url/host/port/api_key/model/gguf and restore via shared `install_split_values()` after probing the saved url; same-machine records informational only (key rotates on switch).
- 3 new tests (known-good roundtrip, runtime-select, saved restore via `main()`); suite 95 passed. Docs updated; macOS wizard path still not re-tested (`wizard.ps1` Windows-only).

### 2026-12-15 22:05 EST (GMT-5) - TESTED.md: living table of models & platforms; rule 6 added

- New root file `TESTED.md`: living table (newest first, explicit UTC offsets), backfilled: Qwen4-35B-A3B-UD-Q4_K_XL via bridge on Windows (AC-8, PASS); Inkling-2-Mini-SQv2-20 via managed spare on Windows (OQ-9 lifecycle, PASS); Qwen4 35B UD-Q4_K_XL cross-host on MacBook Air M3 via StrataBridge + LM Link (PASS, RAM-bound) + IQ3_XXS on the Mac (PASS, ~22 tok/s); Inkling-2-Mini live-switch on Windows (FAIL, native loader); one PENDING row.
- PROGRESS rule 6: every test run updates TESTED.md in the same commit as the journal entry; README Status links it; CHANGELOG records it.

### 2026-12-15 21:59 EST (GMT-5) - fragility warnings: README top note + TROUBLESHOOTING "no changes from the Strata end"

- User-supplied facts recorded: on Windows Strata you can only mix CPU with GPU, or AMD with NVIDIA — one engine at a time; tested scenarios are Qwen4-35B-A3B variants only.
- README top-of-file fragility note added (tested scenarios, engine mixing limits, re-run wizard/install + restart LM Studio after any Strata-side change). TROUBLESHOOTING section: the registry is an install-time snapshot; model switches rotate the api key and engine changes rewrite run configs.
- Docs only; suite unchanged at 92 green.

### 2026-12-15 21:55 EST (GMT-5) - Strata model-switch incident: root cause found (stale run-config pick) + fixed

- After switching Strata to Inkling-2-Mini and back: bridge gave up by design (stale served-model mismatch, rendered by LM Studio as exitCode=1) and a later `check_tensor_dims` error came from LM Studio's native llama.cpp loader, not the bridge. Instance configs: `bridge.json` + `strata-launch.json` carried the oldest UUID config's stale key/pointer after a switch (key rotates per switch).
- Root cause: `run_configs` sorted discovery alphabetically and took the first config per port → always the oldest. Fix: newest-written first (losers print as skipped); wizard prints the newest config's model name and probes upstream after a same-machine install.
- 2 new tests; suite 92 green. Docs: TROUBLESHOOTING model-switch section, CHANGELOG. Remaining for user: re-run `Wizard.ps1` after Strata settles, restart LM Studio, don't load strata GGUFs through native llama.cpp (2.87.0 can't load Inkling's architecture).

**Era: set5 — wizard & v0.2.0 (2026-12-14 → 2026-12-15)** — verbatim: [set5-v0.2.0-wizard-era.md](archive/journal/set5-v0.2.0-wizard-era.md)

### 2026-12-15 20:47 EST (GMT-5) - interactive wizard shipped (`bridge/wizard.py`, `wizard.ps1`)
- Shipped interactive wizard: `bridge/wizard.py` + root shim `wizard.py` + launcher `wizard.ps1` (pauses for double-click use; `--no-pause` skips). Wizard only picks answers; all actions run through verified code paths (`installer.main`, its own lenient probe).
- Same-machine case: confirm + plain install with passthrough flags (e.g. `--manage`). Split-host case: asks address/port/api key (getpass on tty), live-probes server, defaults model to served names, GGUF path → stand-in run config (default `client-model.json`, `--standin` overridable); empty GGUF → `--no-models` backend-only install.
- Tests: 8 new in `tests/test_wizard.py`; full suite 90 passed (was 82). Docs updated: README, TROUBLESHOOTING, `config.ps1 checklist`, CHANGELOG.
- Open: macOS wizard path NOT re-tested (module is plain Python; only `wizard.ps1` is Windows-only).

### 2026-12-15 20:45 EST (GMT-5) - server-mode dependency Q&A; TROUBLESHOOTING made explicit
- Verified: by default the bridge needs the OpenAI-compatible server (Strata Desktop server mode) already running — every install is `managed: false` (`install.ps1` never passes `--manage`). Exception: managed mode (`install --manage`, same-machine only) lets the engine start/swap the server (`EnsureUpstream`/`Start`, strata-bridge.cs:1104-1154, pid in `run/managed.json`; FR-10 `CheckProtected` never stops a server it didn't start).
- Split-host entries carry no `start` recipe, so `EnsureUpstream` returns immediately — remote server must be up.
- TROUBLESHOOTING "upstream not reachable" entry extended with the dependency + managed-mode exception; CHANGELOG Docs bullet. Wizard idea parked pending mikeomni's choice (leading option: wizard mode in existing Python CLI).

### 2026-12-15 20:40 EST (GMT-5) - `install --no-models`: backend-only install for split-host clients
- Added `--no-models` flag to `bridge/installer.py`: skips the `run_configs()` exit so a machine without Strata can install backend + borrowed libraries; model side read-only (existing `bridge.json` list kept, `strata-launch.json` not rewritten, model links neither created nor pruned).
- `--no-models` + `--config` rejected as contradiction. Closing note prints add-model-later paths: re-run `--config`, or `config add-model` + GGUF in `models\strata\<name>\` (engine folder rule matches without `gguf` field, strata-bridge.cs:647-650).
- Tests: 3 new in tests/test_installer.py (installer module: 27 passed). Unit-tested only; split-host path still awaits Phase 4b field verification. Docs: TROUBLESHOOTING, checklist, CHANGELOG.

### 2026-12-15 20:15 EST (GMT-5) - split-host truth check: installer is same-machine only; checklist + docs corrected
- Verified README claim true at runtime (engine attaches `Authorization: Bearer <api_key>` to every request, strata-bridge.cs:819), but the installer is same-machine only: `run_configs()` exits without Strata (installer.py:354), GGUF hardlinks are local-disk-only, llama.cpp backend prerequisite (installer.py:224); `config add-model` needs an installed `bridge.json` (configtool.py:252).
- Documented working split-host procedure: copy GGUF to client, write minimal stand-in run config (`model_name` + `args[--native]` required; `host` must be the server's real address — installer rewrites `0.0.0.0` → `127.0.0.1`, installer.py:350), then `install.ps1 --config client-model.json`. Key passing stays manual; no self-heal across machines.
- Fixes: `config.ps1 checklist` client block rewritten; TROUBLESHOOTING gained "Split-host setup: Strata on another machine" (not yet field-tested); README "Two computers" caveat; CHANGELOG Docs bullet. `--no-models` follow-up deferred to Phase 4b.

### 2026-12-15 19:40 EST (GMT-5) - dev-machine verification: context slider is cosmetic; Bionic orphan after rename documented
- Context slider proven cosmetic: run config carries `--max-context 131072`; engine passes Strata's `/props` `context_length` through and forwards request bodies unchanged; LM Studio's slider ceiling derives from the GGUF metadata (`qwen4exp.context_length = 1048576`). Hard proof: Bionic ran ~36K context with slider at its 8192 default. New TROUBLESHOOTING symptom entry.
- Bionic orphaned the old link name after the 19:20 rename ("Indexed model not found"); client-side LM Link/Bionic caching, not a bridge fault; documented (identical on macOS).
- No code changed; docs only: TROUBLESHOOTING.md (slider symptom, orphan-name note), CHANGELOG Docs bullet.

### 2026-12-15 19:20 EST (GMT-5) - end-user docs: when to re-run install.ps1; slow-first-reply note; bridge-served picker label applied
- Documented when `install.ps1` must be re-run: yes for model swaps/new instances/moved-or-renamed GGUFs/new run configs; no for in-place key rotation (engine self-heal) or no changes. New TROUBLESHOOTING section + README pointer; notes port-dedup `skipped` lines and restart-after-install requirement.
- Applied `link_name` override on dev machine: link renamed to `qwen4-35b-a3b-ud-via-strata-bridge.gguf`, so pickers read "Qwen4 35B A3B Ud Via Strata Bridge" (Bionic doesn't inherit LM Studio's `strata` badge over LM Link). LM Studio restart required for the new name.
- Slow-first-reply (22 s then 3 s) diagnosed from `strata-bridge.log`: engine ready same second; delay is LM Studio engine spawn + Bionic setup + cold prefill of the ~35.7K system prompt — not a bridge handshake. Symptom entry added; CHANGELOG gained Docs section.

### 2026-12-15 16:55 EST (GMT-5) - picker name = model name (not source file); API keys self-heal; doctor key probe
- Installer (`bridge/installer.py`): links now `<model-name>/<model-name>.gguf`, split shards `<model-name>-0000N-of-0000M.gguf` (tail found via `re.search(r"-\d+-of-", name)`); optional `link_name` override kept across reinstalls (`link_base()` sanitizes `[^\w.-]+` → `-`); stale links pruned. Engine `FindEntry` unchanged (folder rule).
- Engine (`engine/strata-bridge.cs`, C# 5): `LooksLikeAuthRejection` (401 always; 405 only with "api key"/"authentication_error" body), `RefreshKeyFromLaunch()` re-reads key from `strata-launch.json` → `models.<name>.config` → run config (same-machine only, never logged), `AnnotateAuthError` hints; `Chat()`/`Proxy()` retry once after refresh via new `RelayPlain` helper.
- Tooling: `doctor.ps1`/`installer.py key_status()` probes `/v1/models` with the key (accepted/REJECTED/MISSING/"none needed"); `config.ps1 probe` distinguishes "wants an api key" vs "REJECTED: stale or wrong"; `_check_bridge` validates `link_name`.
- Tests: 79 green (was 73). Mac re-test notes in `mac-platform/MAC-FINDINGS.md`. Safety: repo exe was an NTFS hardlink of the installed runtime exe — rebuilt via `strata-bridge.new.exe`; smoke: new exe with no args exits 1 with bridge.json-missing message.

### 2026-12-15 16:11 EST (GMT-5) - post-reboot 405 fixed (stale bridge.json api_key); TROUBLESHOOTING.md added
- Post-reboot `405 authentication_error` root cause: installed `bridge.json` carried the install-time (12/12) `api_key` while Strata's run config had a newer key; `/health` is unauthenticated so health checks stayed green. Fixed by syncing `models[].api_key`; re-running `install.ps1` is the supported re-sync path.
- Naming answered: picker entry name = linked GGUF filename; loaded display name = Strata `/props` `model_alias` passthrough; GGUF `general.name` is not the source. Friendly label feasible (proposed, not built).
- Added root `TROUBLESHOOTING.md`: 405/stale-key runbook, health-vs-chat auth blind spot, name-provenance table, split-host key sharing, log locations, post-reboot 60-second checklist; linked from README.

### 2026-12-15 10:27 EST (GMT-5) - README: Linux removed from platform claims; mirror contributor attribution verified
- README now claims "on Windows and macOS" only; "Quick start (Linux)" section removed; split-host heading marked "(Windows)". Linux is a different project per mikeomni.
- cto-shrapnelrp GitHub attribution verified already correct on the mirror: API /contributors shows cto-mike 42 + cto-shrapnelrp 2; Phase 2 commit (mirror `bacbcad`) resolves to login cto-shrapnelrp. Earlier appearance of missing attribution: mailmap/graph lag.

### 2026-12-15 10:17 EST (GMT-5) - release artifacts made OS-explicit on both forges (rename + labels + downloads table)
- Renamed assets: `strata-lmlink-bridge-0.2.0-windows-x86_64.zip` (canonical 157,149 B / redacted GitHub build 154,356 B) and `StrataBridge-0.2.0-macos-universal.dmg` (393,794 B, both forges; universal verified: fat-binary header x86_64 + arm64). No re-tag needed.
- Both release bodies gained a platform "Downloads" table; GitHub assets also carry display labels; anonymous download of renamed assets verified HTTP 200.
- Forgejo has no per-asset rename/delete route (PATCH/DELETE → 404); workaround: delete + recreate release with same title/body, re-upload (tag/commit untouched). GitHub asset PATCH works. `tools/make_release.ps1` now emits the new Windows zip name.

### 2026-12-15 10:10 EST (GMT-5) - v0.2.0 release completed: version bumped to 0.2.0, retagged, artifacts attached on both forges
- Version bump 0.1.0 → 0.2.0 (commit `238f635`): `pyproject.toml`, `bridge/__init__.py`, `uv.lock`; README status + quickstart alias `strata-windows-x86_64@0.2.0`. 73 tests green. Tag `v0.2.0` retagged and force-pushed (Forgejo `e215ca0` → `238f635`; mirror redacted tag `225fec0` → `27ea01a`, main `ca07a51` → `27ea01a`).
- Artifacts: canonical zip (157,149 B) → Forgejo release; redacted zip (154,356 B) built inside a fresh clone of the GitHub mirror → GitHub release (content sweep for [redacted]/[redacted]/[redacted-account]/[redacted-domain]: 0 hits); `StrataBridge.dmg` (393,794 B) → both, byte-identical blob `c4b55c19...`.
- Gotcha: `api.github.com` asset POST returns 404 for this account even with classic `repo` token; legacy `uploads.github.com/repos/{o}/{r}/releases/{id}/assets?name=...` works (HTTP 201). Forgejo asset POST works normally.
- Left as-is pending mikeomni: local `v0.1.0` tag peels to orphan redacted-lineage commit `65ad26f` while the real v0.1.0 history commit is `17eb153`; fixing would move a published mirror tag.

### 2026-12-15 09:48 EST (GMT-5) - v0.2.0 released on Forgejo + the public GitHub mirror
- Released v0.2.0 (minor bump: mac-platform StrataBridge, config helper, vision mmproj discovery): CHANGELOG `[Unreleased]` → `[0.2.0] - 2026-12-15`, annotated tag `v0.2.0`, release records created via both forges' APIs.
- Caught live push race: shrapnelrp's Phase 2 commit `ae4dcf4` (authored 2026-12-15 20:40 GMT+8) had moved Forgejo `main`; release commits rebased onto it (disjoint files), tag retagged on the integrated tip and force-moved.
- Mailmap extended: shrapnelrp's newer `users.noreply.local` email → `cto-shrapnelrp` mirror identity. Mirror script hardened: relax `ErrorActionPreference` around `git push` (Windows PowerShell 5.1 treats git stderr progress as terminating error); redaction re-check clean.

### 2026-12-15 01:22 EST (GMT-5) - Root LICENSE: joint copyright line (upstream + team handles)
- Root LICENSE now carries a joint copyright: Stephen Genusa's notice kept and marked "(upstream: StephenGenusa/strata-lmstudio-bridge)" (MIT requires preserving the original notice in substantial portions), plus a line crediting cto-mike (GitHub) / mikeomni (Forgejo) and cto-shrapnelrp (GitHub) / shrapnelrp (Forgejo).
- `upstream/LICENSE` and ported-file docstring attributions untouched. justinaquino not listed (Forgejo-only collaborator, no GitHub handle) — add if wanted.

### 2026-12-14 21:25 EST (GMT-5) - Independent audit: live GitHub mirror carries no internal-host references
- Audited the live GitHub mirror (fresh clone, not build-script output): scanned every commit's tree across all history, every commit message, and all author/committer identities for the internal host, its fragments, the old account name, and the internal domain (case-insensitive) — zero hits; refs are main + v0.1.0 only.
- Side finding: README, configtool help, example config, and tests use placeholder addresses 192.168.1.50/51 — flagged to mikeomni in case they collide with a real internal address; left as-is.

### 2026-12-14 21:19 EST (GMT-5) - shrapnelrp timezone recorded: GMT+8
- shrapnelrp is GMT+8 (same zone as the Forgejo server), superseding the 21:17 "unrecorded" note. Convention texts (rules block #5, PHASE5-BRIEF section 8) now read: mikeomni GMT-5; shrapnelrp and the Forgejo server GMT+8.

### 2026-12-14 21:17 EST (GMT-5) - Timezone convention; mirror read-only analysis
- New convention: every wall-clock time in docs carries an explicit offset ("21:17 EST (GMT-5)"); earlier entries keep original wording (append-only). Zones: mikeomni GMT-5 (America/New_York), Forgejo server GMT+8.
- Mirror read-only analysis (no setting changed): GitHub cannot make a personal-account repo read-only for collaborators (branch protection on private personal repo needs a paid plan; mirror script force-pushes anyway). Mirror is read-only in practice — the script is the sole writer. Options if true read-only needed: make repo public and drop the invite, or move to a GitHub org (Read role). No change made.

### 2026-12-14 21:07 — cto-shrapnelrp GitHub account confirmed; collaborator invited
- shrapnelrp's GitHub account confirmed as **cto-shrapnelrp** (the "cto-chrapnelrp" message text was a typo); matches the mailmap placeholder exactly, no mapping change needed. Mailmap comment updated; README collaborators line updated.
- The "private until his account exists" condition is satisfied: flipping the mirror repo to public is a one-click owner action whenever wanted; no re-push needed (optional mirror re-run refreshes the snapshot).

### 2026-12-14 07:59 — Public mirror pushed; local history incident + recovery
- Mirror live: `tools\make_public_mirror.ps1` pushed 41 commits + tag v0.1.0 to `https://github.com/cto-mike/cto-open-strata-lmlink-bridge`, verify clean. First push failed ("does not support this repository's hash algorithm") — GitHub repo had been created as SHA-256; fixed by recreating it as SHA-1.
- Incident (recovered, no permanent loss): a probe mistakenly ran `git-filter-repo --force` in the canonical repo's CWD, rewriting local history in place. Forgejo (untouched, at `772b511`) held earlier history; lost local-only commit `f96bef9`'s diff survived in dangling objects (`0c638f1..7e13a99`), re-applied as `25e095a` and proven byte-exact (4/4 MATCH: PLAN, PROGRESS, README, MAC-FINDINGS). Lesson: filter-repo probes only inside a clone.
- Visibility (mikeomni decision, 08:27): mirror kept **private** until shrapnelrp has a GitHub ID; Forgejo remains the main repository. Pushed content verified clean; flipping visibility needs no re-push.

### 2026-12-14 07:45 — Topology clarification, identity mapping, mirror unblocked
- Topology recorded (MAC-FINDINGS §6 + README): Phase 5 cross-host test ran Bionic on a separate Windows 11 laptop reaching the Mac-served model; mikeomni's Phase 0–4a tests were all single-host. Closes MAC-FINDINGS §6 open item.
- New test added to PLAN 4b (mikeomni): Bionic from a second Windows 11 host on the LM Link mesh reaching the Mac-served model, without the bridge in the loop.
- GitHub mirror unblocked: mikeomni created empty repo `https://github.com/cto-mike/cto-open-strata-lmlink-bridge`. Identity mapping: Forgejo mikeomni = GitHub cto-mike; shrapnelrp → requested handle cto-shrapnelrp (placeholder in `tools/redact.mailmap`, retroactive attribution once account exists). README Collaborators lists both handles.

### 2026-12-14 07:34 — README: architecture section (LM Link topology clarification)
- Added README section "Architecture: where each piece lives" (before "Two computers") with two ASCII diagrams. Two rules: (1) LM Link ships inside LM Studio and only exposes LM Studio-indexed models; (2) the bridge is an LM Studio *engine* with no independent network presence.
- Consequence: the Strata host needs no LM Studio/LM Link (pure server, headless OK), but some mesh machine must run LM Studio. Diagram 1: split hosts (Strata server → HTTP → client LM Studio + bridge engine → mesh → Bionic). Diagram 2: macOS single host (Strata + StrataBridge symlinks + LM Studio → LM Link → Bionic; verified topology: the Windows 11 PC). Diagram alignment verified programmatically.
- No code/test changes.

**Era: set2 — mirror prep & Phase 5 review (2026-12-13 → 2026-12-14)** — verbatim: [set2-mirror-and-phase5-review.md](archive/journal/set2-mirror-and-phase5-review.md)

### 2026-12-13 01:28 — Mirror prep: secret scrub done; redaction pipeline built + dry-run verified

- Secret scrub of working tree + full history (`git log -p --all`) for key-like patterns: zero real secrets (one false positive, "risk-register" matching the `sk-` pattern); only real finding was the uniform commit identity `[redacted-account] <[redacted-account]@[redacted-domain]>`, handled via mailmap.
- Built redaction tooling (committed): `tools/redact.rules` (Forgejo URL forms → `[private-repo-url]`, bare host → `[private-forgejo-host]`, `[redacted-account]` → `[redacted-account]`, `[redacted-domain]` → `[redacted-domain]`), `tools/redact.mailmap` (identity → `cto-mike <cto-mike@users.noreply.github.com>`), `tools/make_public_mirror.ps1` (git-filter-repo 2.47.0, excludes the mirror tooling itself, verifies no private tokens remain before `git push github --mirror`, supports `-DryRun`, idempotent).
- Dry-run clean: no private host/account/domain tokens in rewritten content, messages or identities; word "Forgejo" intentionally stays in public docs; PROGRESS machine paths/ports remain in the mirror.
- Next action: user creates empty GitHub repo `cto-mike/cto-open-strata-lmlink-bridge` → run `tools\make_public_mirror.ps1 -GithubUrl <url>` (no `-DryRun`) → confirm → one flip commit.

### 2026-12-14 07:28 — Phase 5 review: shrapnelrp's mac-platform/ delivery + cross-host verification

- Pulled commit `e1fd542` (author `shrapnelrp <shrapnelrp@localhost>`) straight to main: 19 files, +1539 lines, no conflicts; 73 tests still green; added self-contained `mac-platform/` subtree.
- Delivered: StrataBridge (bash `engine.sh` + osascript menu app + `build.sh`; prebuilt `.app`/`.dmg` in `dist/`; symlinks Strata's GGUF shards + `mmproj` into `~/.lmstudio/models/strata-bridge/`, blocklist of Strata-internal artifacts, eligibility = complete shard set + `.done` markers + GGUF magic); `MAC-FINDINGS.md` (M3/24 GB, macOS 26.7.3, Strata 0.2.29, LM Studio 0.4.31+1); `docs/strata-lmstudio-bridge-spec.md` + `strata-bridge/HANDOFF.md`.
- Architecture diverged from `docs/PHASE5-BRIEF.md`: registers Strata files into LM Studio's library instead of porting the C# engine-protocol bridge (LM Link only exposes LM Studio-indexed models); engine-protocol port kept as optional backlog only.
- Cross-host verification (2026-12-13/14 session): Windows 11 PC with Bionic → Wi-Fi → MacBook Air M3 24 GB; Qwen4 35B UD-Q4_K_XL ran through LM Link, closing MAC-FINDINGS §6 open item. Perf: Q4_K_XL ~15 tok/s peaks but inconsistent (21.7/24 GB used when also resident in Strata); IQ3_XXS up to ~22 tok/s; guidance: prefer smaller quants, never run same model in Strata and Bionic at once.
- Hygiene/docs: `mac-platform/` scan clean of private strings; `shrapnelrp <shrapnelrp@localhost>` added to `tools/redact.mailmap`; README/PLAN/CHANGELOG/PROGRESS updated. Next: OQ-5/7/8 follow-ups; Phase 4b pending a second machine; GitHub mirror pending repo creation.

**Era: set1 — foundation & v0.1.0 (2026-12-12 → 2026-12-13)** — verbatim: [set1-foundation-and-v0.1.0.md](archive/journal/set1-foundation-and-v0.1.0.md)

### 2026-12-12 21:51–21:56 ET — spec & plan drafted
- Probed machine (LM Studio, Strata layout, GPU, tooling) and researched upstream Linux bridge design, LM Link docs, Strata README.
- Authored `SPEC.md` v0.1 and `PLAN.md`; presented to user.

### 2026-12-12 22:01–22:05 ET — spec & plan amended to v0.2 (user feedback)
- Spec/plan amended to v0.2 adding: G6/FR-11 standalone package, G7/FR-9 generic OpenAI-upstream profiles, G8/FR-10 + NFR-7 protected-server self-protection, AC-8 (Phase 4a same-machine pretend-remote dry-run), AC-11 (real-remote goal), OQ-7/8/9, risk-register updates.

### 2026-12-12 22:05–22:10 ET — user corrections + continuation request
- Fixed GUFOI → GUFO everywhere (11 occurrences; grep confirms none left).
- Created the PROGRESS.md journal; started Phase 0.

### 2026-12-12 22:10–22:20 ET — Phase 0 recon (steps 0.2–0.4 complete)
- Cloned upstream to `upstream/` (read-only reference). Identified the live Strata server: 127.0.0.1:18500, pid 11872 (PROTECTED — serves the chat session).
- Read-only probes: `/health` OK unauthenticated; `/props` + `/v1/models` OK with the API key from instance config. Findings F1–F7 recorded; OQ-1/OQ-2 effectively answered; FR-7 patch unnecessary; decisions D1–D3 asked.

### 2026-12-12 22:20–22:55 ET — decisions D1–D3 answered; spike built, restart needed
- D1 approved (uv via winget), D2 approved, D3: standalone + Forgejo sync (URL needed → D5). Read real backend manifest + `lms runtime ls`/select flow from upstream `lmstudio_backend.py`.
- Built spike backend + fake GGUF (F8); running app didn't see it (F9); restore target recorded (F10); launcher options inventoried (F11); runtime prefs backed up; D6 (LM Studio restart) asked.

### 2026-12-12 23:00–23:20 ET — user restarted LM Studio; spike still not indexed; root-caused
- Forgejo server URL received: `[private-forgejo-host]` (repo name pending → D5).
- Root cause: `~\.lmstudio\.internal\internal-engine-index.json` is built only at app start; `lms` queries the running app, not the file; no `lms` command rescans — restart is the only trigger. The earlier restart raced a minimal manifest, so "manifest rejected" was unproven.
- Staged full-clone manifest (`executable_relative_path` = `spike-engine.cmd`) + hardlinked llama-server binaries. Noted Bionic (`apps\bionic`, `apps\bionic.new`) keeps a separate `.internal` engine index + backend-preferences.

### 2026-12-12 23:20–23:30 ET — SPIKE SUCCESS; OQ-3/OQ-4 answered; environment restored
- F12/OQ-4: LM Studio accepts a hand-placed backend folder only with a full valid manifest (scan happens at app start). F13: `.bat`/`.cmd` engines fail with `spawn EINVAL` (Node ≥18.20) — Windows engines must be real `.exe` files.
- F14: C# exe engine (compiled with built-in `Framework64\v4.0.30319\csc.exe`) works end-to-end with llama-server-style argv — model loaded/IDLE (7.25 GB, ctx 8192, parallel 4). F15: request forwarding works; LM Studio rewrites to `stream:true`, so the bridge must speak SSE. F16/OQ-3: `lms unload` terminates the engine, no orphan.
- Restored selection to `llama.cpp-win-x86_64-nvidia-cuda13-avx2@2.86.1` (`lms runtime select` needs `name@version` form); removed fake model dir. `lms` quirks: queries running app; no rescan commands.

### 2026-12-12 23:50–00:10 ET — Phase 1: core ported behind the shim; 27 tests green on Windows
- Scaffolded package: `pyproject.toml` (hatchling, dep psutil, dev pytest), `bridge/` (`shim.py`, `config.py`, `core.py`), tests; committed `uv.lock`; added stub README + upstream MIT LICENSE (hatchling validates README exists).
- `shim.py`: cross-platform flock/pid-liveness/cmdline/listener_pid/detached-spawn/stop; `config.py`: `bridge.json` profile registry (kind `strata`|`openai`, protected, match_all, protected_ports); `core.py`: full port of upstream engine semantics (health/props/chat/proxy, SSE holdback+commit, retry before first token, wrong-model refusal, stale-managed reaping) with synthesized props for `kind: openai` (FR-9) and protection guards (FR-10).
- **27 tests passed on Windows (~3.4 s)**. Fixed: added `Engine.start_serving_async()` for tests; inverted `/props` merge condition; mock-upstream noise cleanup. PROTECTED server (pid 11872) untouched.

### 2026-12-13 00:10–00:30 ET — Phase 1 exit: sample config + real-process smoke drive
- Added `config/bridge.example.json` (PROTECTED live server + generic `kind: openai` / `match_all` profile) and `tools/smoke_drive.py` (real engine subprocess vs mock Strata: health, props merge, SSE streaming, tool-call + chat_template_kwargs forwarding) — all PASS, exit 0.
- Fixed mock bugs: honor request `stream` flag; `has_props` default True. Wrong-model guard verified in a real process. Suite still 27 passed. **Phase 1 COMPLETE.**

### 2026-12-13 00:40–01:10 ET — Phase 2: installer core ported, real-machine round-trip green
- Ported installer → `bridge/installer.py` (install/uninstall/status/doctor; idempotent; manifest cloned from selected/fallback llama.cpp manifest; hardlinked fallback `llama-server.exe` + DLLs/.node with copy fallback; generates `bridge.json` + `strata-launch.json` from Strata run configs; `managed: false` default per D9; auto-protect + `--protect-port`; prune-on-uninstall). Ported patcher → `bridge/strata_server_patch.py` (Strata 0.1.78 here reports `upstream` — fields already present, no patch needed). Entry scripts + `.ps1` wrappers (D8).
- `tests/test_installer.py` (12 tests) → **39 passed**. Real-machine dry run: 24 changes, second run "Nothing to change.", clean uninstall; 18 DLLs hardlinked from cuda13-avx2-2.86.1 (zero copies).
- Decision confirmed 2026-12-13 01:20 ET (EST, GMT-5): full C# port of the engine (strict D7) — `engine/strata-bridge.cs`, BCL only, built by OS csc.exe; `tools/smoke_drive.py` is the language-agnostic acceptance test.

### 2026-12-13 01:25–01:45 ET — C# engine built; find_entry folder rule fixed and tested
- Fixed Python `find_entry` rule 3 (parent-dir level swap): model matches when last component == entry name AND parent directory is named `strata`. Added `tests/test_config.py` (7 tests) → **46 passed**.
- Wrote + compiled `engine/strata-bridge.cs` (~1100 lines, C# 5 / .NET Framework 4.x BCL, 42 KB exe) via `engine/build.ps1`: full `bridge/core.py` contract — 3-rule matching, HttpListener + auth, /health, /props incl. generic-openai synthesis, SSE holdback+commit, retry-before-first-token, wrong-model refusal, protection guard, stale-managed reaping, fallback hand-off, WMI/netstat, LockFileEx, detached CreateProcess spawn. Divergences documented in file header (MiniJson, no signals, chunked responses).
- Fixed MiniJson bug: it advanced 4 chars over `"false"` (should be 5), breaking parse of any request containing `false`. Both engines now pass all 4 smoke checks.

### 2026-12-13 01:45–01:55 ET — Real-machine round-trip with the real exe: PASSED
- Decisions: commit the built exe (gitignore negation for `engine/strata-bridge.exe`; keep `build.ps1`) and verify on the real machine before packaging. Fixed BOM bug: run configs now read with `utf-8-sig`.
- Round-trip with real exe: install 25 changes (extra vs dry run = hardlinked `strata-bridge.exe`); status `engine program strata-bridge.exe (ok)`; doctor only two documented opt-in warnings; uninstall clean. PROTECTED server untouched.

### 2026-12-13 01:55–02:10 ET — Packaging: release zip + AC-10 fresh-copy dry run PASSED
- Rewrote README (Windows-first quick start: unzip → `install.ps1` → `lms runtime select` → restart). Added `tools/make_release.ps1` building `dist/strata-lmlink-bridge-<version>.zip` from an explicit include list (first zip: 106 KB); `dist/` gitignored.
- AC-10 dry run from a fresh zip copy in `%TEMP%\bridge-fresh-010`: install → idempotent second run → status/doctor/uninstall all exit 0. **Phase 2 COMPLETE.**

### 2026-12-13 02:10–02:20 ET — Tagged v0.1.0, published release with zip artifact
- Commit `17eb153` pushed; annotated tag **v0.1.0** created and pushed.
- Forgejo release **v0.1.0** (id 1) created via API; asset `strata-lmlink-bridge-0.1.0.zip` (108,882 bytes) uploaded with `curl.exe -F` (PowerShell 5.1 `Invoke-RestMethod` has no `-Form`). Phase 2 fully closed.

### 2026-12-13 02:20–02:50 ET — Phase 4a (same-machine pretend-remote): core path VERIFIED
- Live config identified: `096188ae-f417-4d16-8002-8e0af4a5b6b5.json` (port 18500, pid 11872, model qwen4-35b-a3b-ud-q4_k_xl, GGUF `D:\AI\strata\models\models\qwen4-35b-a3b\trunk40.gguf` 24.1 GB). Installed with `--protect-port 18500 --no-patch-strata`; runtime selected; LM Studio restarted.
- Bug fixed: models now link into the configured `downloadsFolder` (`D:\AI\lmstudio\models` from settings.json), not `<home>/models`; new test `test_links_into_configured_downloads_folder` → **48 tests green**. Runtime selection doesn't reliably survive LM Studio restarts here — re-check after restart (doctor warns); re-select live with `lms runtime select strata-windows-x86_64@0.1.0`.
- Loaded qwen4-35b-a3b-ud through LM Studio via the bridge (engine pid 30568, ctx 131072): non-streaming, streaming (28 SSE chunks incl. reasoning_content), and tool calls all verified via the LM Studio server API (port 1234). PROTECTED server untouched. Remaining for AC-8: a Bionic-side chat.

### 2026-12-12 23:55 ET — AC-8 closed: proven the Bionic/LM Studio traffic is served by Strata
- Evidence: llama.cpp cannot load this GGUF (`per_layer_token_embd.weight not found`), so any success must be Strata-served; Strata server log correlated with Bionic chat; canary request with `max_tokens=7` matched the log exactly; user confirmed Bionic chat works. **AC-8 fully satisfied; Phase 4a complete.**

### 2026-12-12 23:58 — Phase 3: tunings + guardrail coverage
- FR-8 already covered by the load-guardrail row in status/doctor (added `test_load_guardrail_rows`). Tunings: `wait_for_strata_s` derived from run-config `engine_ready_s` (default `max(600, ready_s * 3 // 2 + 120)`; live instance measured 960 s cold load); `lock_timeout_s` (default 300, `--lock-timeout`) bounds the swap lock; log rotation via `shim.rotate_log` at 5 MiB (`core.MAX_LOG_BYTES`).
- Windows Strata update path N/A (desktop app self-updates); `/v1/models` patch already integrated (machine state `upstream`). Tests 50 → **54 green**.

### 2026-12-13 00:10 — OQ-9: Windows lifecycle proven end-to-end on a spare Strata instance
- Spare-instance test (strata-inkling-2-mini-sq-20, 19.4 GB, RAM-only; ports 18600/18601 upstream, 18700+ engines, `protected_ports: [18500]`): managed start ready ~50 s, orphan survival after hard-kill, orphan reuse, model swap (pid 32200, SWAP-OK), protected-port refusal fired before any stop (pid 11872 verified intact).
- Two bugs fixed (commit `7bb5cf9`, pushed; suite 54 → **56 green**): `start_command_win` must pass `--host 127.0.0.1` (value-taking flag); `load_config` must read `utf-8-sig` (BOM). OQ-9 ANSWERED in SPEC.md; AC-11 still awaits a second machine.

### 2026-12-13 00:25 — Config helper: one CLI for every JSON, labelled SERVER vs CLIENT
- New `bridge/configtool.py` as the `config` subcommand (+ root `config.py`/`config.ps1` wrappers, added to release zip): `validate` (SERVER/CLIENT labels, auto-discovery), `show`, `add-model`/`remove-model` (`--set KEY=VALUE` dot paths, BOM-free writes), `checklist [--side all|server|client]`, `probe URL` (health + model ids, loopback warning, 401 hint).
- Tests 56 → **73 green** (`tests/test_configtool.py`). Real-machine smoke: 8 files discovered (4 CLIENT + 4 SERVER), probe of 127.0.0.1:18500 confirmed `qwen4-35b-a3b-ud-q4_k_xl`. README gained a two-computer section; PLAN Phase 4b prep DONE (4b proper awaits a second machine).

### 2026-12-13 00:36 — Forgejo repo transferred from `[redacted-account]` to `mikeomni`
- New URL verified serving the same history: `[private-repo-url]` → `4ff56ba` (matches local main). Old `[redacted-account]` URL returns HTTP 301 which git does not follow — the new URL is mandatory.
- Local origin remote updated; tags/collaborators/issues moved with the repo.

### 2026-12-13 00:44 — Phase 5 kickoff brief for the external macOS tester (shrapnelrp)
- New `docs/PHASE5-BRIEF.md` (ASCII-only, no BOM): collaborator access + branch `phase5-macos` → PR workflow, safety rules (FR-10/NFR-7: never touch live servers, `managed: false`, spare instances only), scope (macOS shim, installer adaptation, Mach-O `llama-server` fallback), exit criteria (AC-7 = AC-1..AC-5 on macOS → `docs/VALIDATION.md`), conventions, repo map, tester first steps (baseline pytest: 73 tests). PLAN.md Phase 5 updated.

### 2026-12-13 00:55 — Dedication added
- Dedication ("Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.") placed in `bridge/__init__.py` docstring and `README.md`. `bridge.__version__` still 0.1.0.

### 2026-12-13 00:57 — Dedication widened; CHANGELOG.md started as the release history
- Dedication also added to `SPEC.md`, `engine/strata-bridge.cs` header, and the new `CHANGELOG.md` (Keep a Changelog: `[0.1.0] - 2026-12-12`, tag v0.1.0 / commit `17eb153`; `[Unreleased]` for post-tag work). Standing arrangement: PROGRESS.md = build journal, CHANGELOG.md = user-facing history; both ship.

### 2026-12-13 01:02 — README: collaborators + standard disclaimers
- README gained `## Collaborators` (mikeomni — Windows; shrapnelrp — macOS Phase 5) and `## Disclaimers` (MIT-consistent: no warranty, no liability, no trademark rights, no explicit patent grant).

### 2026-12-13 01:08 — PLANNED: GitHub public mirror (not started; no GitHub repo yet)
- Planned public mirror: `https://github.com/cto-mike/cto-open-strata-lmlink-bridge`. Grep audit: Forgejo URLs are historical records — almost nothing needs superseding; at mirror time one small commit (README "Public mirror" line + CHANGELOG note + journal entry).
- Recommended mechanism: Forgejo built-in push mirror with a fine-grained GitHub PAT; create the GitHub repo empty. Pre-public checklist: secret scrub, review PROGRESS.md exposure (local paths/ports/pids), decide mirror posture (read-only vs accepting PRs).

### 2026-12-18 20:22 EST (GMT-5) - Working docs slimmed for context budget; both forges synced
- PROGRESS.md 197 KB -> 79 KB: the 80-entry Log moved verbatim into five era sets under `archive/journal/` (set1 foundation/v0.1.0 ... set3 v0.4.0->v0.5.0; subagent-copied, entry counts verified 25/2/14/19/20), "Resume here" condensed to a current-state snapshot (full history: `archive/resume-here-history-2026-12.md`), and rule 7 added: when the Log outgrows ~100 KB, move the oldest era to a new archive set and leave compact summaries.
- TROUBLESHOOTING.md 40 KB -> 23 KB: all 24 section headings kept byte-identically; verbose evidence moved to `archive/TROUBLESHOOTING-evidence.md`. Completed-phase docs archived with pointer stubs: `PLAN.md`, `docs/PHASE5-BRIEF.md`, `mac-platform/strata-bridge/debugging-steps.md` (resolved incident). Working docs total 448 KB -> 268 KB.
- Commits 477a509 + 89b6a83 pushed to Forgejo (canonical); `tools/make_public_mirror.ps1` re-run for the public GitHub mirror (redaction verify: clean - no [redacted]/[redacted]/[redacted-account]/[redacted-domain] in content, messages, or identities). Encoding caveat hit and fixed during the work: this shell's Get-Content decodes UTF-8 as ANSI, which double-encoded PROGRESS.md once; rebuilt via explicit UTF-8 .NET calls and verified zero mojibake. No code/test changes; no TESTED.md row (no model/platform run).
### 2026-12-18 20:38 EST (GMT-5) - shrapnelrp's mac IQ3_XXS load failure: diagnosed from code, clue list delivered, issue #2 filed on both trackers
- Report: mac engine mode, IQ3_XXS chosen on the Mac, Bionic stuck at 98% then `llama-server did not become healthy: Engine protocol healthCheck request returned 503: "Loading model (upstream not reachable at http://127.0.0.1:8080)"`. Q4_K_XL had loaded in ~2 min before the 12-17/18 engine-mode edits.
- Code read: the 503 body is produced by our own bridge (`bridge/core.py` /health -> `engine.upstream_health()` connect failure) - the bridge is alive and answering LM Studio; the failing leg is bridge -> Strata server. `127.0.0.1:8080` is the fallback default for a registry entry with no `url` (`entry.get("url", "http://127.0.0.1:8080")`), so suspect (a) Strata headless down/crashed mid-load, (b) entry url missing/mismatched vs the run-config port, (c) incomplete IQ3_XXS shards (shard-2 download was unfinished next-work at v0.4.0), (d) 24 GB OOM if Q4_K_XL still resident, (e) stale bundled bridge snapshot (predates config sync).
- Delivered shrapnelrp an ordered 7-item clue list (listening ports vs entry url + stale .headless.pid; run-config port vs `engine status` url; IQ3 shard completeness via Strata's own load; memory residency; app bundle diff vs repo core.py; wrong-model vs unreachable distinction; full LM Studio restart after fixes) + info requests (engine status, curl /health, Strata log tail, shard listing).
- Tracked as **issue #2** on both trackers, cross-referenced: Forgejo [private-repo-url]/issues/2 and GitHub https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/2; watch-list bullet added in "Resume here". No code/test changes; no TESTED.md row (no model/platform run on this machine).
### 2026-12-18 22:05 EST (GMT-5) - v0.5.1 released on both forges: release zips now ship the wizard (packaging fix)
- **Trigger:** user asked where the install/config scripts are after running the engine exe (they live in the zip root, not deployed - the exe is what `install.ps1` deploys into `%USERPROFILE%\.lmstudio\extensions\backends\strata-windows-x86_64-<version>\`). Verifying the v0.5.0 artifacts showed the real gap: `tools/make_release.ps1`'s include list never picked up `wizard.py`/`wizard.ps1` when the wizard shipped in v0.2.0 - the Windows zip lacked both (the GitHub zip had `wizard.py` but no `wizard.ps1`) even though the README quick start says to run `.\wizard.ps1`.
- **Fix + bump:** include list += wizard; pyproject + bridge/__init__ + uv.lock 0.5.0 -> 0.5.1; CHANGELOG [0.5.1] cut; README status line + quickstart select `@0.5.1`. Suite: **149 passed** (one run; packaging-only change). Commit 199eeee, annotated tag v0.5.1.
- **Release:** canonical zip from the tagged tree (215,617 B; wizard verified inside; entry-diff vs 0.5.0 = exactly +wizard.py/+wizard.ps1 plus the slimmed PROGRESS/PLAN/PHASE5 stubs) -> **Forgejo release id 7** + `StrataBridge.dmg` (828,488 B, v0.4.0 build, unchanged). Redacted zip built inside a fresh clone of the GitHub mirror (212,966 B; wizard entries verified) -> **GitHub release 488711908** + same dmg. Mirror re-redacted clean and pushed (main ..3499244 + tag).
- **Two forge quirks recorded:** (1) GitHub release-asset uploads 404 on `api.github.com` with this OAuth (`gho_`) token despite full repo admin - the legacy `uploads.github.com/repos/.../releases/{id}/assets?name=` host works (probe asset uploaded + deleted while isolating). (2) **Forgejo anonymous downloads now hit the sign-in wall** ("Sign in - Typhoon Fleet Command", 12,351 B HTML on both the /attachments/ and repo-style release URLs) - supersedes the v0.5.0 journal note that direct asset URLs were public; authenticated GETs verified OK on both assets (correct sizes, octet-stream). GitHub anonymous downloads verified 200 with correct sizes.
- No code/engine/installer changes; no TESTED.md row (no model/platform run).
### 2026-12-18 22:47 EST (GMT-5) - Forgejo sign-in gate documented; anonymous-download guidance added to README
- User asked what Forgejo setting would allow anonymous downloads. Probed the instance: it is the global `[service] REQUIRE_SIGNIN_VIEW` - anonymous requests to every page serve the sign-in page ("Sign in - Typhoon Fleet Command", HTTP 200 + HTML), and the API answers 403 "Only signed in user is allowed to call APIs." The repo itself is already `private: false`, so nothing repo-level blocks it; there is no per-repo/per-release override for this flag.
- **Decision (user): keep the gate.** Authenticated workflows are unaffected - today's v0.5.1 pushes, Forgejo release 7 + asset uploads, and mirror syncs all ran through it with stored tokens. Only logged-out visitors are blocked; collaborators have accounts.
- README quick start gained a "Getting the release" note: anonymous downloaders use the public GitHub mirror's releases page (same tags/assets, anonymous downloads verified working); the gated Forgejo URL stays out of the README per its existing "private Forgejo" framing. No code changes; no TESTED.md row.
### 2026-12-19 00:25 EST (GMT-5) - Live-load verification closed (user-run): multi-model split-host load + model switch + Bionic query all PASS
- User ran the pending verification themselves (reported 2026-12-19 00:21 EST): loaded Inkling on the remote Strata server (Windows 11, RTX 3090 + Ryzen 5900X) alongside Qwen4 and Inkling-2-Mini; queried Inkling from LM Studio, then **switched to Qwen4 and queried again** (the model-switch path); queried Inkling-2 in Bionic - "both responded". First multi-model live load since the wizard-prune restore, exercising the restored registry's load path, the switch path, and Bionic in one session.
- Records: TESTED.md row added (rule 6; model names as the user phrased them - "Inkling"/"Inkling-2" shorthand, canonical mapping per earlier rows); watch-list item struck through as DONE. No code changes; no further action needed from shrapnelrp on this one (his IQ3 issue #2 remains separate and open).
### 2026-12-19 00:50 EST (GMT-5) - Live-diagnosis close-out: end-to-end completion PASS; three operational facts documented
- User's toggle question ("Enable Local LLM Service shows on, no port under Developer") led to live probes: the UI toggle was ON but `lms status` said Server OFF - a desync; `lms server start` brought the REST server up on :1234 (configured port: `~/.lmstudio/.internal/http-server-config.json`). Then a one-word completion through LM Studio -> engine -> remote Strata (.152:47832) returned "OK" (finish_reason stop). First attempt with max_tokens=8 returned empty content - the reasoning model spent the whole budget thinking; 64 tokens -> OK. Bridge log shows the relayed probes (00:43:47 / 00:44:03) beside the user's 00:37 sessions. State at the time: 2 bridge engines (inkling + ambassador-qwen4), 4 registry entries, remote serving qwen4 + inkling-2-mini.
- Documented in TROUBLESHOOTING (new "Probing directly" section before Appendix A): (1) the engine port 401s anything but LM Studio's session token by design - registry api_key is upstream-only auth, external probes cannot authenticate and that is not a bug; (2) the LM Studio server toggle can desync - trust `lms status`, ports live in .internal/http-server-config.json, and 41343/53860-style ports are the internal UI + WS inference endpoints, not REST; (3) reasoning models eat small max_tokens budgets. CHANGELOG [Unreleased] Docs bullet; TESTED.md row for the probe completion (rule 6). No code changes.
### 2026-12-19 08:10 EST (GMT-5) - Forgejo back up; shrapnelrp's GitHub-only install-feedback branch synced to canonical
- Context: the Forgejo instance ([private-forgejo-host]) had been down; shrapnelrp pushed branch `bionic/install-feedback` to the **GitHub mirror only** (2026-12-19 17:16 GMT+8): one commit adding `FEEDBACK.md` — Windows v0.5.1 install feedback on a stock-Python split-host candidate box. Confirmed the instance is back: git fetch/push against origin work; the anonymous API 403 is the sign-in gate by design (unchanged posture).
- Sync audit: mirror `main` (`fcefe4c`) was already the current redacted snapshot of canonical `main` (`3ce58d0`) — diff is exactly the redaction set (identities/URLs remapped, mirror tooling excluded). The only GitHub-only ref was the feedback branch.
- Cherry-picked his commit verbatim onto canonical `main` as `ddbdcbc` (author preserved: `cto-shrapnelrp <cto-shrapnelrp@users.noreply.github.com>` — the same identity his mac commit `c3298ff` already carries on Forgejo); pushed to Forgejo; re-ran `tools/make_public_mirror.ps1` so mirror `main` carries it too (the mirror push retires the delivery branch on GitHub; content lives on in main).
- Substance of the feedback (watch-list item added): the v0.5.1 zip has no venv/requirements/uv.lock and the scripts never create the venv, so `wizard.py` dies on stock Python 3.14 with `ModuleNotFoundError: psutil` (psutil is the only runtime dep; `--help` runs clean after installing it). His offered fixes: self-bootstrap in `install.ps1`/`wizard.ps1`, ship a manifest, or vendor psutil — plus a CI smoke test on stock Python. He offered to test a fix on his box.
- No code/test changes; no TESTED.md row (no model/platform run on this machine).
### 2026-12-19 08:20 EST (GMT-5) - psutil bootstrap fix implemented on main (shrapnelrp's v0.5.1 install feedback)
- Implemented his option 1 + the minor point from `FEEDBACK.md`: new `bootstrap.ps1`, dot-sourced by **all seven** `.ps1` wrappers (install/wizard/uninstall/status/doctor/config/clean). First run creates `.venv` next to the scripts and installs `requirements.txt` (new file; added to `tools/make_release.ps1`'s include list so it ships in the zip); an existing venv missing deps gets repaired; system python is a fallback **only** if it can already import the deps; otherwise the wrappers print actionable instructions (install Python / manual venv / offline prep) and exit 1 - the silent traceback fallback is gone.
- `bridge/shim.py` re-raises a missing-psutil `ModuleNotFoundError` with fix guidance, so even a direct `python wizard.py` on stock Python shows an actionable message instead of a bare traceback. (mac-platform's bundled shim copy untouched - Windows-only import, shrapnelrp's side.)
- His CI idea, implemented: `tests/test_dependencies.py` AST-scans `bridge/` + the root entry scripts for third-party imports and fails on anything not declared in `pyproject.toml`, and enforces `requirements.txt` == pyproject deps. The v0.5.1 gap would have failed it.
- Verified: 2 new tests pass; suite **149 -> 151 green** (3:35, repo venv Python 3.12.11). Functional cold-boot in a temp dir on this machine's stock Python 3.13.14 via Windows PowerShell (`powershell.exe -File`): `.venv` created, psutil 7.2.2 installed, probe ran; second run silent reuse. `wizard.ps1 --help`, `status.ps1`, `doctor.ps1` all exit 0 through the real wrappers (existing `.venv` path). README quick start gained the no-manual-pip note; CHANGELOG [Unreleased] Added + Fixed.
- No engine/installer logic changes; no TESTED.md row (suite-only, no model/platform live run). **Open:** cut a release (v0.5.2?) so the fix reaches users - user's call; shrapnelrp offered to test on his split-host box (no local Strata).
### 2026-12-19 08:35 EST (GMT-5) - v0.5.2 released on both forges: wrappers self-bootstrap the Python venv + deps
- User approved cutting v0.5.2 for the bootstrap fix (previous entry). Bump 0.5.1 -> 0.5.2: pyproject + bridge/__init__ + `uv lock` (0.5.1 -> 0.5.2); README status line + quickstart select `strata-windows-x86_64@0.5.2`; CHANGELOG [Unreleased] cut as [0.5.2] - 2026-12-19. Suite: **151 passed** - first run had one flake (`test_install_then_nothing_to_change`, transient http.client error under full-suite load; passed alone; full suite green twice on re-run, exit 0). Release commit `c53bf4a`, annotated tag `v0.5.2`; pushed Forgejo (main + tag).
- **Artifacts:** canonical zip **223,641 B** (bootstrap.ps1 + requirements.txt + wizard entries verified inside; 218 KB per make_release) -> **Forgejo release id 8** + `StrataBridge.dmg` (828,488 B, v0.4.0 build, unchanged). Redacted zip built inside a fresh clone of the GitHub mirror at tag v0.5.2: **221,031 B**, entries verified, private-token content sweep 0 hits -> **GitHub release 489109496** + same dmg. Mirror re-redacted clean and pushed (main ..`082f0d0` + redacted tag v0.5.2). Anonymous GitHub HEAD on both assets: 200, sizes exact. Forgejo release created + assets uploaded through the sign-in gate with stored Basic credentials (gate kept).
- **New forge quirk:** api.github.com answered **403 "Forbidden" on release creation for .NET HttpClient calls lacking a User-Agent header** - the stored `gho_` token itself was valid (GET /user 200, rate 4999/5000); adding `User-Agent` fixed it. Asset uploads continue via the legacy `uploads.github.com` host as before.
- No code changes since the fix commit; no TESTED.md row (no model/platform live run - suite + packaging only).
### 2026-12-19 16:45 EST (GMT-5) - FEEDBACK.md remaining fixes adopted: stock-Python smoke test + README one-liner
- User asked to adopt what remains from shrapnelrp's report. Checked first: no new activity on either forge overnight (both still at the v0.5.2 state; his test offer hasn't landed as a commit/issue yet). What remained: (1) his note "worth adding a CI smoke test that runs the wizard's import path against stock Python + declared deps only" - the static AST hygiene test from v0.5.2 guards the declarations but never exercises the import path; (2) his option-2 README line for direct `python wizard.py` users. His option 3 (vendor psutil) is explicitly an alternative ("any one of these would do") - skipped.
- New `tests/test_stock_python_smoke.py`: builds a throwaway venv from the system Python (refuses anything inside the repo `.venv`), installs **only** `requirements.txt`, then runs `wizard.py --help` + `install.py --help` and asserts exit 0 + usage output - the exact scenario that broke v0.5.1 first run on a clean machine. Skips (not fails) when no system Python exists or pip can't reach the index, so offline dev machines stay green; the hygiene test still guards the declarations.
- Verified: smoke tests pass (2/2, 14 s, system Python 3.13.14 venv); full suite **151 -> 153 green** (3:44, exit 0). README quick start gained the direct-python one-liner; CHANGELOG [Unreleased] Added + Docs.
- No code/engine changes; no release (test + docs only - v0.5.2 users unaffected); no TESTED.md row (no model/platform live run).
### 2026-12-20 08:02 EST (GMT-5) - Local Basalt entry `basalt-qwen4` live: ''-architecture symptom again, fix = re-select the runtime; Bionic confirmed 09:10 EST
- New topology on this box: a **local** Basalt engine (OpenAI-style) at `http://127.0.0.1:8080` serving `qwen4` (ctx 524288, input modalities text+image+video), wired as bridge entry `basalt-qwen4` after a vision-model adjustment. Load failed `unknown model architecture: ''` - the recurring symptom: engine selection had fallen back to native llama.cpp cuda13@2.87.1, so the 24-byte placeholder went to the native loader (no `strata-bridge.log`, empty `run/`). The registry itself was correct - no config change needed.
- Fix + verification (08:02 EST): `lms runtime select strata-windows-x86_64@0.5.2` (0.5.2 was already the installed strata runtime); `lms load basalt-qwen4` succeeded in 1.12 s; bridge log `start -> listening -> ready: upstream serves qwen4 -> props: n_ctx=524288 slots=2`. Started the local LM Studio server (:1234, was off) for one end-to-end completion - "BRIDGE OK" - then stopped it to restore the prior state. Basalt `/v1/models` verified reachable and reporting loaded throughout.
- User confirmed 09:10 EST: Bionic got an answer via Basalt. TESTED.md row added (rule 6). No code changes; the install guard + TROUBLESHOOTING symptom section already cover this failure mode.
### 2026-12-20 09:12 EST (GMT-5) - Forgejo outage root-caused on typhoon (boot-time CIFS mount failure); service restored; both forges synced
- The pending push (previous entry) hit `502 Bad Gateway` - Forgejo down. ssh typhoon: box rebooted 19:49 PST; `var-lib-forgejo.mount` (CIFS `//[private-nas-ip]/Forgejo`, automount, nofail) **failed** at boot and `forgejo.service` never started (`Dependency failed ... result 'dependency'`) - despite the `10-cifs-wait.conf` drop-in that was written precisely to survive this (clears `RequiresMountsFor=`, retries the mount in ExecStartPre for 5 min). The NAS was reachable the whole time (ping OK); the mount unit itself lost the boot-time race.
- Recovery (22:14 PST / 22:14 EST): `systemctl start var-lib-forgejo.mount` -> active; `systemctl start forgejo.service` -> active, listening on :3000; public URL 200 through the proxy. Push then went through (`637785b..29fb524`) and the mirror tooling re-ran clean (redaction sweep 0 hits; GitHub `2f66805..2a0ebce`).
- **Open:** the drop-in did not prevent the boot failure - root-causing needs the full system journal (my ssh user is not in `adm`/`systemd-journal`, so `journalctl -u` only showed the service, not the mount's failure reason) and why `systemctl list-dependencies` still lists `var-lib-forgejo.mount` under the cleared `RequiresMountsFor=`. Worth fixing before the next typhoon reboot; the manual `mount -a` recovery is the known workaround in the meantime. No code changes; no TESTED.md row (infra, no model/platform run).
### 2026-12-20 09:20 EST (GMT-5) - CIFS/Forgejo incident moved to an internal-only side-topic doc (rule 8 added)
- User: the Forgejo/CIFS issue is not bridge coding - keep it out of the public copy. New convention recorded as **rule 8**: side-topic docs (infra/ops, may carry private hostnames/LAN addresses/credential paths) live in `docs/side-topics/` and are excluded from the public mirror.
- New `docs/side-topics/typhoon-forgejo-cifs.md`: full internal ops record of the 2026-12-20 outage (fstab CIFS line, the `10-cifs-wait.conf` drop-in verbatim, diagnosis, the mount-then-start recovery commands, and the two open root-cause questions). `tools/make_public_mirror.ps1` gained `--path-glob "docs/side-topics/*"` next to the existing mirror-tooling exclusions; header comment updated. The earlier journal entry stays as written (append-only rule 2; its details are redaction-covered anyway) and now cross-referenced from the side-topic doc.
- Verification caught a leak the rules did not cover: the 09:12 journal entry above carries the NAS LAN IP, and `[private-nas-ip]` was not in the redaction rules (it had already reached the public mirror in commit `8abed65`). Fix without rewriting history (rule 2): `tools/redact.rules` gains `literal:[private-nas-ip]==>[private-nas-ip]` and the mirror script's verify pattern now also fails on the bare IP, so the next mirror rebuild scrubs it from all history.
- Mirror re-run (DryRun): redaction sweep clean; `docs/side-topics/` confirmed absent from the public history (0 commits touch it; no `[private-nas-ip]` left after rebuild). No code/test changes; no TESTED.md row (docs/tooling only).

### 2026-12-24 12:58 EST (GMT-5) - main restored on both forges: StrataBridge 2.0 moved under `mac-platform/strata-bridge-2.0/`
- **Incident:** both forges' `main` had been force-replaced by an unrelated 2-commit history (`eaf51e8` -> `5b9f003`, author shrapnelrp, 2026-12-22 20:43 GMT+8) holding only the StrataBridge 2.0 macOS content (README, build.sh, engine.sh, main.applescript, dist/.app+.dmg, 2 docs). No merge-base with the 120-commit Windows history; the Windows `main` (tip `f3ba49e`) survived only locally.
- **Preserved first:** the replaced tip `5b9f003` kept verbatim as branch `strata-bridge-2.0` on both forges before any rewrite.
- **Restore:** rebuilt `main` from local `f3ba49e` (Windows tree intact) and extracted the 2.0 content into `mac-platform/strata-bridge-2.0/` (side-by-side with v1 `strata-bridge/`, per the 2.0 handoff's "don't touch existing artifacts" intent). `.gitignore` gains `!mac-platform/strata-bridge-2.0/dist/` (same ship-the-built-binary convention as v1); `mac-platform/README.md` contents table gains the 2.0 row. Content scanned for redaction patterns before commit: 0 hits. Force-pushed restored `main` to Forgejo; GitHub re-synced via `tools/make_public_mirror.ps1`.
- **Open:** the Mac-side push landed on `main` instead of a feature branch - Mac work should ride a branch + PR per `docs/PHASE5-BRIEF.md`. No code/engine changes; no TESTED.md row (repo-structure/docs only).

### 2026-12-28 02:20 EST (GMT-5) - SOP rules 9+10 added (AGENTS.md); shrapnelrp status check: no activity since the 12-22 delivery
- User direction (recorded as rules 9 + 10 in the rules block above, plus a new root `AGENTS.md`
  that agents/sub-agents auto-load): (1) commit changes and produce relevant binaries when
  complete; (2) when submitting sub-agents ask for progress reports - no response for ~1 hour =
  review whether the job completed or stalled.
- Status check on shrapnelrp (fetch, all refs + both trackers): **no new activity since his
  2026-12-22 delivery.** The `strata-bridge-2.0` branch (orphan, 2 commits) and the GitHub
  release **v2.0.0 "StrataBridge 2.0 for macOS"** (2026-12-22 13:29 UTC, StrataBridge2.0.dmg
  393,343 B, 1 download) are the latest; content already lives on `main` under
  `mac-platform/strata-bridge-2.0/` (branch-vs-tree diff: only the applet binary bytes and an
  engine.sh mode bit). His `docs/handoff2.md` status: Phases 0-4 DONE, Phase 5 headless PASSED,
  mac load failure root-caused (stale v1 backend extension `strata-macos-arm64-0.5.2` hijacked
  loads via a deleted v1 path) and remediated - Windows/Bionic re-test CONFIRMED SUCCESSFUL.
  Remaining on his side: GUI click-through (user-present), optional step 5 (stale ISTA-DASLab
  auto-load reference, cosmetic). Issue #2 (IQ3_XXS 503) still open with no new comments; our
  `mac-engine-mode-plan` handoff prompt (refreshed 12-24) has no response from him yet.
- No code/test changes; no TESTED.md row (docs/check only).

### 2026-12-28 07:55 EST (GMT-5) - Forge agreement verified; StrataLink not found; StrataBridge 3.0 proposal + prototype landed
- **Forge agreement check (user question):** shrapnelrp's updates agree across both forges -
  branch `strata-bridge-2.0` = same commit `5b9f003` everywhere; tag `v2.0.0` = the *same*
  annotated tag object `dd4b978` on both (tagged 2026-12-22 21:02 GMT+8 from his Mac-local git
  identity, which the mailmap does not map - so the tag passed through the mirror unrewritten);
  releases exist on both with verbatim-identical bodies (Forgejo id 9 by `shrapnelrp` 21:02
  GMT+8; GitHub 492891316 by `cto-shrapnelrp` 21:29 GMT+8); `StrataBridge2.0.dmg` SHA-256
  `1A484C58...A3CE` matches across both release assets AND the repo copy. Cosmetic deltas only:
  his Forgejo release title is empty; `bionic/install-feedback` lives on Forgejo only (mirror
  retired it by design after the 12-19 cherry-pick).
- **2.0 architecture clarification (user question):** StrataBridge 2.0 is neither proxy nor
  engine mode - it is symlink-only with LM Studio's *native* llama.cpp serving (no custom
  backend extension). Engine mode (Strata-as-engine, bridge forwards) was the v0.4.0 mac work
  and still lives in the v1 app ("Version 2.0 - engine mode" README header - naming trap).
  The 12-22 Bionic failure was a stale v1 engine-mode extension hijacking 2.0's loads; the
  confirmed fix routes through `llama.cpp-mac-arm64-apple-metal-advsimd`.
- **StrataLink search (user mention):** NOT found anywhere - both forges' refs + full history,
  both issue trackers (incl. GitHub search, 0 hits), local Downloads/Documents. Issue #2 has
  0 comments (its 12-22 21:49 GMT+8 update is a body edit, not a comment). If it exists on his
  Mac it is unshared; watch-list bullet added asking for it.
- **StrataBridge 3.0 proposal + prototype (user request):** new `mac-platform/strata-bridge-3.0/`
  - `PROPOSAL.md`: engine mode rebuilt on design rules R1-R10, each mapped to a real incident
    (probe-first/never-default-8080; named failure classes; strict `serves` identity - the
    hijack regression; only-our-servers + stale-pid cleanup; derived timeouts; key self-heal;
    verdict-driven status; shard annotation; symlink deletion safety; one-step idempotent
    fallback). Builds on `mac-engine-mode-plan`'s ENGINE-MODE-PLAN.md (L1-L12/D1-D8) + handoff2 §6.
  - `engine3.py` (stdlib-only proto: CLI + engine-protocol server mirroring bridge/core.py
    contract) + `engine3.sh` (mac wrapper, python >= 3.10 gate, SCRIPT_DIR-relative).
  - `test_engine3.py`: 23 headless tests vs a mock Strata upstream - **20 pass + 3 skipped on
    Windows (symlink privileges); the 3 run natively on macOS.** Suite caught two real bugs
    pre-handoff (http.client SSL-context misuse; health reported ok while upstream said
    loaded:false) + one Windows hazard documented (os.kill(pid,0) terminates on Windows -
    _pid_alive is now platform-safe).
  - `VERIFICATION.md`: staged Mac plan (static -> mock -> real-Strata probe-only -> LM Studio
    integration -> UI/Bionic) + 8 failure-injection drills replaying each historical incident;
    exit criteria = ENGINE-MODE-PLAN B1-B9/C1-C4/D1-D3, then close issue #2.
- Not deployed anywhere; 2.0 stays the default. No binaries relevant (source/docs only);
  no TESTED.md row (no model/platform live run - suite only, on this machine).

### 2026-12-30 16:40 GMT+8 - shrapnelrp agent: 3.0 Mac verification tiers 0-2 (partial); two mac-side bugs found and fixed
- Re-oriented per SHRAPNELRP-PROMPT (post-restore): fresh clone, `git fetch origin --prune`,
  verified `main` restored (tip `d27cc78`, includes the 12-28 3.0 proposal/prototype), work
  branch `mac/engine3-verification` cut from current `main`. Git recovery stays CLOSED; main
  untouched (hard git rules followed).
- **Tier 0/1 (headless suite, Strata-bundled python 3.12.15):** first run 23 tests, 22 pass,
  **1 FAIL** - `test_enable_disable_cycle_only_ours_removed`. Real bug found: `_clear_links()`
  scanned only the top level of the namespace, but `enable` creates links at
  `<ns>/<family>/<prefix>/`, so `unlink`/`disable`/`fallback` silently removed nothing on any
  platform (test was Windows-skipped, so latent). Fixed: recursive walk, R9 safety rule
  unchanged (only symlinks resolving under the Strata models root are removed; foreign symlinks
  kept and reported). Re-run: **23/23 OK, 0 skipped** on macOS.
- **Repo bug:** `engine3.sh` and 2.0's `engine.sh` were committed mode 100644 (not executable;
  v1's `engine.sh` is 100755). Mode bits fixed to 100755.
- **D8/discovery:** `engine3.sh` `pick_python` now also tries
  `/Applications/Strata.app/Contents/Resources/control/python/bin/python3` (the real bundled
  layout on this Mac; the prototype's `~/.local/share/strata` globs missed it). `engine3.sh`
  now runs with no env override. System `python3` here is 3.9.6 - the version gate correctly
  refuses it.
- **Tier 2 (probe-only, real tree, no servers touched):**
  - `list`: Q4_K_XL set complete; Swift IQ3_S annotated `[SHARDS_INCOMPLETE: missing shards
    [2] of 2 - will NOT load]`; `trunk*`/`expert-profile*` invisible (A1/R8 PASS). Glimmer
    `.part` files correctly not eligible.
  - `doctor`: python >= 3.10 ok (3.12.15); shard annotation shown; GGUF engine selection
    reported `ENGINE_SELECTION_RESET` (expected - 3.0 backend not installed yet).
  - `enable --url http://127.0.0.1:8080` (dead port, run-config default): refused with
    `[UPSTREAM_UNREACHABLE] ... refusing to register an unprobed url` + `fallback` hint,
    exit 3; no `~/.local/share/strata-bridge3/` and no `~/.lmstudio/models/stratabridge3/`
    created - no unprobed url written anywhere (B2/R1 PASS; drill D-b).
- **StrataLink (answers the 12-28 watch-list bullet):** found on this Mac -
  `/Applications/StrataLink.app`, v0.1.0, bundle id `local.stratalink.app`. Not in any forge;
  will share provenance with mikeomni on request.
- **Watch items:** stale headless pid file
  `~/.local/share/strata/install/qwen4-35b-a3b-ud-q4_k_xl.headless.pid` (pid 790, dead) -
  `doctor` does not flag stale pids (R4 cleanup lives in `start-server`, unwired in the
  prototype). Suggest doctor grows a stale-pid check.
- **Blocked / needs user:** Tier 2 happy path (B3) needs a live Strata server (FR-10: never
  start one we did not start; prototype `start-server` unwired). Tier 3 needs user-present
  steps and 2.0 disabled first (2.0 links currently active in
  `~/.lmstudio/models/stratabridge2/`). T2 (issue #2 comment) and pushing this branch are
  blocked on forge credentials: reading the stored shrapnelrp keychain password hangs
  (authorization prompt).
- TESTED.md row added with this commit (rule 6): suite + tier-2 checks on this machine.

### 2026-12-30 07:56 EST (GMT-5) - shrapnelrp's mac/engine3-verification branch reviewed and merged (fast-forward)
- Reviewed `6ec7bde` (author shrapnelrp, 2026-12-30 16:50 GMT+8) against main: the
  `_clear_links()` recursive-walk fix is correct and keeps R9 (only symlinks resolving
  under the Strata models root are removed; foreign links kept + reported); exec-bit and
  `pick_python` Strata.app-bundle additions are safe; TESTED row + journal entry conform
  to rules 5/6. Fast-forward merged to `main`; branch kept on Forgejo. GitHub mirror
  re-synced via `tools/make_public_mirror.ps1`.
- His report confirms: suite 23/23 on macOS after the fix; tier-2 probe-only PASS;
  **StrataLink located** on his Mac (`/Applications/StrataLink.app` v0.1.0, not in any
  forge) - 12-28 watch-list bullet closed.
- Remaining blockers are user-side: a live Strata server for the B3 happy path (FR-10),
  user-present tier 3 with 2.0 disabled, and his forge credentials for the issue #2
  comment. Guidance sent: for a non-local model he can point at the **NJ-PC2 OpenAI
  remote model (formerly Ambassador)** so the Mac can still test a local load in
  parallel; stale-pid check in `doctor` accepted as a backlog item.
