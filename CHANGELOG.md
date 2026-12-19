# Changelog

*Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.*

All notable changes to this project are documented in this file. This is the user-facing
history; the full step-by-step build record (findings, decisions, journal entries) lives in
[`PROGRESS.md`](PROGRESS.md), requirements in [`SPEC.md`](SPEC.md), and the phase plan in
[`PLAN.md`](PLAN.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Stock-Python smoke test: the suite now runs `wizard.py` / `install.py --help` on a throwaway
  venv built from the system Python with **only** the declared dependencies installed (skipped
  on offline machines) — the v0.5.1 first-run failure mode now fails the suite instead of
  reaching users.

### Docs

- README quick start: running the Python scripts directly (`python wizard.py`) needs
  `pip install -r requirements.txt` once.

## [0.5.2] - 2026-12-19

Patch release on top of v0.5.1: the `.ps1` wrappers now **self-bootstrap the Python
environment** — the v0.5.1 release zips shipped no venv or dependency manifest, so on a stock
Python the first user action died with `ModuleNotFoundError: psutil` (reported via
`FEEDBACK.md` by shrapnelrp on a clean split-host candidate machine).

### Added

- `requirements.txt` (shipped in the release zips) — the dependency manifest the `.ps1` wrappers
  install from when they bootstrap `.venv` on first run.
- Dependency hygiene tests: an undeclared third-party import, or `requirements.txt` drifting from
  `pyproject.toml`, now fails the suite.

### Fixed

- The `.ps1` wrappers self-bootstrap: on first run they create `.venv` next to the scripts and
  install the runtime dependencies instead of silently falling back to a system Python that lacks
  `psutil` (v0.5.1 install feedback — `ModuleNotFoundError: psutil` as a new user's first
  experience on stock Python). When no usable Python can be found the wrappers print actionable
  instructions and exit non-zero; `bridge/shim.py` re-raises a missing `psutil` with fix guidance
  instead of a bare traceback. Running `python wizard.py` directly on a system Python still needs
  `psutil` installed manually.

### Docs

- TROUBLESHOOTING: new "Probing directly" section — the engine port 401s external probes by design
  (session-token auth; the registry `api_key` is upstream-only), the LM Studio server toggle can
  desync (`lms status` is the source of truth), and reasoning models consume small `max_tokens`
  budgets (empty content with `stop` is not a failure).
- `FEEDBACK.md` added: external install feedback on the v0.5.1 Windows release (shrapnelrp) —
  the zip's scripts need `psutil` but the zip ships no venv bootstrap or dependency manifest;
  the fix is tracked as open work.

## [0.5.1] - 2026-12-18

Packaging fix: the release zips were missing the interactive wizard the README's quick start
tells users to run (`.\wizard.ps1`). `tools/make_release.ps1`'s include list never picked up
`wizard.py` / `wizard.ps1` when the wizard shipped in v0.2.0 — the Windows zip lacked both, the
GitHub-flavoured zip carried `wizard.py` but also lacked `wizard.ps1`. Both release zips now
contain the full script set. No code, engine or installer changes.

### Fixed

- Release zips ship `wizard.py` + `wizard.ps1` (previously absent from the Windows zip;
  `wizard.ps1` was also absent from the GitHub zip).

## [0.5.0] - 2026-12-18

Minor release on top of v0.4.0: **HTTPS tunnels end-to-end** — split-host clients can point
the bridge at a Cloudflare/Pangolin tunnel (`https://…`), in a run config's `url` field and in
the wizard's address question — plus **split-host registry carry-over**: known connections now
survive version upgrades and `install --config` runs instead of being pruned. The fixes below
were found in a live tunnel run on 2026-12-18: the wizard pruned three known-good
configurations, the tunnel's https came back as `http://host:443`, and the projector
auto-lookup missed a prefixed display name.

### Added

- **HTTPS tunnel support**: run configs accept a `url` field (scheme included; a trailing
  `/v1` that Strata's UI shows is dropped — the bridge appends the API paths itself), and a
  `host` carrying `://` works the same way; the wizard's split-host address question accepts a
  full URL and asks no port question for it. The engine strips a trailing `/v1` from a
  hand-edited `bridge.json` url as defense in depth.
- **Known connections survive**: entries from previous backend versions' registries are
  carried across an upgrade, and `install --config` — which updates ONE entry by design —
  carries the installed registry's remaining entries along instead of pruning them (split-host
  stand-ins and `add-model` runs are not run configs).

### Fixed

- `install --config` no longer deletes the entries already in `bridge.json`. It installs/updates
  ONE entry (the wizard's stand-in, a hand-written config), and the rest of the registry is not
  run configs — split-host entries from earlier wizard/`add-model` runs now ride along instead of
  being pruned. Found live 2026-12-18: a fresh Cloudflare-tunnel entry's install deleted the
  picker folders of the three known-good configurations (links only; sources survived). Full
  run-config installs still prune entries whose run config is gone.
- The wizard's fresh split-host flow keeps a tunnel's full URL: the address answered as
  `https://…` once reached the stand-in as `host`/`port` only, registering `http://host:443`
  instead of the tunnel's https (the known-good restore path already carried the URL; the
  question path did not).
- The wizard's projector auto-lookup searches the id the server actually serves before the
  registered name. A display name carrying a prefix the family folders do not know
  (`ambassador-qwen4-…`) once hid the model's family from the match, so a projector that was on
  the machine went unfound.
- The engine-selection reader (`installer.selected_gguf`) now prefers LM Studio 0.4.x's
  `backend-preferences-v2.json` and falls back to the legacy v1 list. Before this it read v1
  only, which current LM Studio no longer writes — on a 0.4.x install the guard could report a
  stale selection (e.g. "Strata is NOT selected" while Strata actually is). Found during the
  live 0.3.0 -> 0.4.0 upgrade on 2026-12-18; shrapnelrp's v0.4.0 journal had already flagged
  the v1/v2 gap from the Mac side. Four new tests (installer suite: 41).

## [0.4.0] - 2026-12-18

Minor release on top of v0.3.1: **macOS engine mode** — the Mac side finally gets the
Windows architecture, where Strata *is* the inference engine instead of a file proxy —
plus **`config sync`** on the Windows side: register everything a server currently
serves in one command, no wizard. Motivated by a same-day A/B benchmark on a MacBook Air
M3 24 GB (Q4_K_XL, thinking mode): Strata-via-bridge **9.3–15.4 tok/s, TTFT 3.9 s, ready
in ~0.3 s** vs LM Studio's own llama.cpp engine **5.5 tok/s, TTFT 15.1 s, 5m 13s cold
load** (+69% generation; full record in `PROGRESS.md` and the journal). The old symlink
mode is kept as a fallback toggle (zero resident processes when idle).

### Added

- **macOS engine mode (StrataBridge.app 2.0)** — `mac-platform/strata-bridge/engine.sh`
  grows seven commands: `engine-status`, `engine-list`, `engine-enable [model] [url]`,
  `engine-start [model]` (headless Strata server, pid tracked), `engine-resync`,
  `engine-disable`, `engine-uninstall`. They discover Strata's run configs
  (`~/.local/share/strata/install/strata-*.json`), install the `strata-macos-arm64`
  backend from the repo's `bridge/` package (**bundled into the app** by `build.sh`, run
  with Strata's bundled Python 3.12), register placeholder picker entries under
  `models/strata/<name>/`, select the runtime, and can start the headless server. The
  applet menu is engine-first; legacy symlink commands (`scan/list/status/enable/
  disable/select/resync/uninstall`) are unchanged.
- **macOS installer parity** (`bridge/installer.py`, `bridge/strata_server_patch.py`):
  `run_configs()` discovers macOS run configs (newest-first, `*.bak` skipped);
  `start_command_macos()` parses the sibling `run-<model>.sh` or builds the recipe from
  `/Applications/Strata.app/Contents/Resources/control`; `strata_dir()`/`server_py()`
  prefer the app's control dir; the shebang launcher's `--python` default prefers the
  bundled `python3.12` (system python3 may be < 3.10). Windows/Linux paths untouched.
- `config sync` (2026-12-18): register everything a server is **currently** serving in one
  command — no wizard, no hand-editing. It probes `/v1/models` and, per model id, creates or
  updates the `bridge.json` entry (url, api key, `props.context_length`, `props.modalities` from
  the server's reported architecture), writes the placeholder GGUF + picker link so LM Studio can
  index it, and links a family-matched `mmproj-*.gguf` when the server reports vision and the
  entry has none yet. Entries with a real model file are never touched. `--prune` removes
  placeholder-only entries the server no longer serves (never `match_all`, never real files);
  `--dry-run` shows the plan without writing. So a server-side model change is now:
  `.\config.ps1 sync`, restart LM Studio, `lms runtime select` for new models. Eight new tests
  (suite: 142).
- `config add-model --mmproj <path>`: the vision projector file as a first-class flag (previously
  only reachable via `--set mmproj=...`).
- The split-host wizard now asks for the vision projector explicitly when the probe reports
  vision: a full path, or a bare file name to search for under LM Studio's models folder
  (Enter = the conservative auto-lookup still runs as a fallback).

### Changed

- The prebuilt macOS dist (`mac-platform/strata-bridge/dist/`) is rebuilt as 2.0:
  engine-mode `engine.sh` + applet, bundled `bridge/` package, ad-hoc signed.
- **Upgrade path:** re-running `engine-enable` (or the app's *Enable — Strata engine*)
  migrates a 0.3.x backend install to 0.4.0 — it installs the new backend folder,
  prunes the old one and re-registers entries; restart LM Studio afterwards so it
  rescans backends, then re-select if prompted. Verified live on the M3 (0.3.1 → 0.4.0,
  entry reloaded, chat through LM Studio → bridge → Strata OK).

### Known issues

- If LM Studio resets its GGUF engine selection (updates/reinstalls), bridge entries fail
  with `llama_model_loader: failed to load model` until the Strata runtime is re-selected
  (`engine.sh engine-enable`, or the installer's printed fix command).
- LM Studio 0.4.x keeps engine selection in `backend-preferences-v2.json`; picker
  identifiers can differ from bridge entry names (subfolders appear as `family@variant`).
  Both are handled by 2.0's `engine.sh`.

## [0.3.1] - 2026-12-18

Patch release on top of v0.3.0: vision now adapts to any new remote model automatically, and
updates no longer silently break loads. macOS is unchanged since 0.2.0 (a fresh Mac build is in
progress).

### Added

- Vision capability adaptation (2026-12-18): the wizard now closes the loop for vision-capable
  remote models. Props (context length, modalities) were already probed from the server and
  recorded per entry; what Bionic additionally needs is an `mmproj-*.gguf` file next to the
  picker GGUF. After a successful split-host install (fresh or from a known-good record), if the
  entry advertises vision and records no projector, the wizard searches this machine's models
  root for a family-matching projector (folder shares the model's first token plus at least two
  more — deliberately conservative, a stranger's projector is never offered) and asks to link it
  into `strata/<name>/` and record the in-folder copy. Validated live on Qwen4-35B-A3B
  (split-host, image input confirmed by the user, 2026-12-18). Four new tests (suite: 131).

### Changed

- The installer now checks LM Studio's live engine selection after installing and prints a loud
  WARNING with the exact `lms runtime select` command when Strata is not the selected engine —
  an engine replacement across versions resets the selection, and without it LM Studio hands the
  bridge's placeholder GGUF to the native loader (`unknown model architecture: ''`). The
  installer still never changes the selection on its own (D9). TROUBLESHOOTING.md gains the
  symptom section.

## [0.3.0] - 2026-12-16

Phase 4b closed: the split-host topology (bridge on one machine, Strata on another) validated live
across two physical machines — load, streamed multi-turn chat, tool sessions, 131k context, and
vision (OQ-5). Full record: [`docs/VALIDATION.md`](docs/VALIDATION.md). This release also carries
everything after v0.2.0: model-facing naming + seamless API-key handling (mikeomni, 2026-12-15)
and the split-host/wizard work below (mikeomni, 2026-12-15/16). macOS is unchanged since 0.2.0.

### Added

- Self-contained vision setup (2026-12-16 05:58 EST): the installer no longer prunes a picker
  folder's `mmproj-*.gguf` when the entry's recorded projector source is missing — an in-folder
  projector (the self-contained arrangement) is kept and reported. TROUBLESHOOTING's projector fix
  now records the **picker-folder copy** in the entry, not the original, so the entry has no
  dependency on wherever the projector was downloaded. New installer test (suite: 127).
- Vision detection corrected after live testing (2026-12-16 05:43 EST): Bionic's image upload keys
  off an **`mmproj-*.gguf` file next to the picker GGUF**, not the advertised `/props` modalities -
  `props.modalities.vision=true` alone still left Bionic saying "The current model can't view
  images". TROUBLESHOOTING's vision section now documents both levers (projector link + props), and
  the wizard prints a projector hint during split-host setup when the probe detects vision. Live
  fix applied on the dev machine: hard-linked the Inkling-2-Mini projector into the entry's picker
  folder and recorded `mmproj` in the entry.
- The split-host wizard now records the model's **input modalities** too: Strata's `/v1/models`
  reports `architecture.input_modalities` per model (e.g. `["text", "image"]`), and the wizard
  stores that as the entry's `props.modalities` when the listed models agree and something beyond
  text is present. The bridge already merges entry modalities over its `vision: false` defaults, so
  a vision model registered through the wizard now shows the image capability in Bionic instead of
  looking text-only (gap observed live 2026-12-16 05:17 EST; TROUBLESHOOTING: "vision … not
  offered"). Existing entries: `config add-model --name <entry> --set
  props.modalities.vision=true` then reload. Tool calls were always forwarded unchanged; there is
  no `/props` field for tool support in this stack (client-side detection only). Three new tests
  (suite: 126).
- The split-host wizard now records the model's **real context window**: during setup it probes
  `/v1/models`, and when the upstream reports a `context_length` (Strata does) it stores it in the
  `bridge.json` entry as `props.context_length` - the number the bridge advertises through its
  synthesized `/props`. Without it the advertised window is the 4096 fallback and Bionic refuses
  longer chats client-side ("Not enough context space …", diagnosed live 2026-12-16 04:18–04:50
  EST); the known-good reload path prefers a fresh probe over a stale record, and `config probe`
  prints the upstream's `context:` line so existing entries can be fixed with
  `config add-model --name <entry> --set props.context_length=<number>`. Four new assertions
  across the wizard, installer and config-tool tests (suite: 123).
- The wizard now finishes the last-mile step users kept forgetting: at the end of setup it offers to
  run `lms runtime select <alias>` for you (without it LM Studio hands the strata GGUF to the native
  llama.cpp engine → `check_tensor_dims ... not found`; confirmed on the dev machine 2026-12-15
  22:13 EST). If `lms` is not available there it copies the command to the clipboard and opens a
  PowerShell window holding it. It also saves a **known-good record** of every cleanly installed
  configuration (split-host address + key included) and lists them on the next run for a one-pick
  reload — probing the saved server first, and falling back to the Q&A when the saved GGUF is gone.
  Covered by three new tests (thirteen for the wizard).
- Split-host without the 24 GB copy: leaving the wizard's GGUF prompt empty now offers to generate
  a 24-byte *placeholder* GGUF (valid header, zero tensors) in the bridge's working directory,
  named after the served model, and complete the install — LM Studio only needs *some* file to
  index, and the bridge never reads its contents (it forwards inference and matches the file's
  path). Declining keeps the backend-only install. The installer's leftover-file cleanup now spares
  `.gguf` files so placeholders survive re-installs, and known-good records that register no model
  say so. Two new tests (suite: 101).
- Picker links are named after the **model**, not the source file: the installer links each GGUF
  as `<model-name>/<model-name>.gguf` (split shards keep their `-0000N-of-0000M` numbering), so a
  source codename like `Trunk40` no longer surfaces in LM Studio's picker or reaches Bionic via
  LM Link. An optional `link_name` in a `bridge.json` entry overrides the picker name; it is kept
  across reinstalls, and links no longer matching are pruned automatically.
- `doctor.ps1` now probes each model's key with an authenticated `/v1/models` request whenever the
  upstream answers `/health`: **accepted** / **REJECTED** (stale or wrong) / **MISSING** (upstream
  wants a key, none configured), each with the actionable fix — a stale key is caught before any
  chat fails. `config.ps1 probe` likewise distinguishes "no key sent" from "key rejected"
  (incl. Strata's 405 + authentication_error shape).
- `install.ps1 --no-models`: backend-only install for split-host clients that do not have Strata's
  run configs on the machine — no exit about missing run configs, an empty registry on a fresh
  machine, and an existing registry + its links are kept untouched (never pruned, never rewritten
  from scratch). The closing note prints the add-a-model-later paths: `--config <stand-in>`, or
  `config add-model` + a GGUF inside `models\strata\<name>\` (the engine's folder rule matches it
  without a `gguf` field). Covered by three new tests.
- `wizard.ps1` / `python wizard.py` (`bridge/wizard.py`): guided setup for users who would rather
  answer questions than remember invocations. It detects what is on the machine (LM Studio, a
  llama.cpp runtime, Strata's run configs), then branches: the standard same-machine case runs the
  regular install; a split-host machine gets asked for the server's address/port/api key, is
  probed live (with the model names it serves offered as the default), gets the stand-in run
  config written for it, installs from it — or, with no GGUF yet, installs backend-only — and
  finishes with the LM Studio next steps. Everything runs through the verified install/probe code
  paths; the wizard only picks the answers. Covered by eight new tests.
- The wizard now prints the **newest-written** Strata run config's model name at detection (the one
  Strata is actually serving), and after a same-machine install it probes upstream with the
  registered key: if the server serves a different model or rejects the key, it says so in plain
  words with the fix — so a model switch in Strata no longer looks like a mysterious "exited before
  becoming healthy". Covered by two new tests (ten for the wizard).
- New `clean` command (`clean.ps1` / `python clean.py`): reset leftover state without uninstalling.
  With no flags it only **lists** what could be removed: the wizard's saved connection records
  (known-good snapshots — a split-host record stores the server address and api key in plaintext)
  and the dummy models (registry entries backed by a placeholder GGUF). `--connections` deletes the
  records (a key-hygiene win), `--dummies` removes each dummy fully — placeholder file, picker link
  and `bridge.json` entry — and `--all` does both. Real models, the installed engine and
  `strata-launch.json` are never touched. Five new tests (suite: 116); the listing verified live on
  the dev machine 2026-12-16 02:58 EST (2 records + 1 dummy found, nothing removed).
- Bridge-served models now show a distinctive **`cslb-` prefix in the LM Studio/Bionic picker**: the
  installer links each GGUF as `cslb-<model>.gguf` (the folder and the routing `name` stay
  unchanged, so nothing about matching or `serves` changes), meaning a bridge model is never
  mistaken for a real local GGUF in Bionic. `"name_prefix"` at the top of `bridge.json` changes
  or disables the prefix (`""`); an explicit `link_name` still wins as-is. Existing entries are
  renamed automatically by re-running the installer. Four new tests (suite: 120).

### Changed

- `install.ps1` takes the **newest-written** run config per port instead of the first alphabetically:
  Strata rewrites the live instance's config — and rotates its api key — whenever the served model
  changes, so the newest file is the truth. This was why, after a model switch in Strata, the
  registry and `strata-launch.json` kept the old key and old model pointer and the bridge kept
  failing (auth rejection, or by-design give-up) until a reinstall. Loser configs on the same port
  are printed as skipped, never silently dropped.
- The engine self-heals a stale API key **on the same machine**: on a 401 (or Strata's
  405 + authentication_error) rejection it re-reads the current key from Strata's run config —
  path recorded in `strata-launch.json` next to the exe — and retries the request once, for
  streaming and non-streaming chats alike; it also fills an empty `api_key` at startup the same
  way. Where that is impossible (split-host clients have no run config), the error shown in LM
  Studio now carries the fix hint instead of a bare auth failure.
- The wizard's server probe now tells **unreachable** from **answered-but-rejected**: any HTTP answer
  (a missing `/health`, a `401` wanting the key) counts as reachable — only connection-level failures
  (timeout / refused / DNS) print "could not reach", now sub-classified as "server may be starting or
  loading a model" vs "nothing listening on that port", each with guidance. A remote Strata whose
  `/health` 404s no longer reads as down (confirmed against a live remote server, 2026-12-16). Probe
  timeout raised 5 s → 8 s; no retries. `config.ps1 probe` had the same `/health`-404 bug and now
  treats a missing health endpoint as fine — the `/v1/models` check is the gate. Four new tests
  (full suite 99).
- The wizard's api-key prompt still hides input, but now prints a fingerprint after reading —
  `key received: N characters (ab...xy)` — so a pasted key can be confirmed without revealing it.
  And two known-good saves landing on the same coarse clock tick no longer overwrite each other (the
  microsecond part is bumped until the name is free, and the names still sort newest-first).

### Fixed

- **Split-host loads no longer stall near 100% and die with "Server stopped."** (live remote Strata
  test, 2026-12-16 ~02:00 EST): the engine's readiness gate waited on a `/health` `loaded: true`
  that some Strata builds do not have (404), so LM Studio polled the engine's health until it
  aborted and killed the engine. Readiness now falls back to `/v1/models` - the entry's expected id
  in the served list is the "up and serving" signal - a rejected key (401/403/405) fails the load
  immediately with a fix hint instead of hanging, and a missing upstream `/props` is synthesized
  instead of relayed (a relayed 404 also read as a failed load).
- **Renamed picker entries (`pc2-...` for Bionic):** a new optional `"serves"` field in
  `bridge.json` records the id the upstream actually serves when the entry `name` is a display
  rename. The engine matches the entry against `serves or name`, rewrites chat requests to the
  served id, and the wrong-model error names both ids and mentions `serves`. The wizard offers to
  record the mapping when the name differs from what the server serves (single id -> confirm;
  several -> numbered pick) and carries it through stand-in configs, known-good records and
  restores. Covered by ten new tests (full suite 111).

### Docs

- `TROUBLESHOOTING.md`: new "When to re-run `install.ps1` (and when you don't need to)" section
  (model swaps, new instances, moved GGUFs, new run-config files — vs. in-place key rotation on the
  same machine, which the engine self-heals), a "first reply after a load is slow" symptom entry
  (LM Studio/Bionic session setup + cold prefill of the system prompt; not a bridge handshake), and
  a naming note on labelling bridge-served entries for Bionic via `link_name` (LM Studio's `strata`
  source badge does not travel over LM Link).
- `README.md`: troubleshooting pointer extended; the `link_name` paragraph gains the via-bridge
  example and the Bionic-shows-only-the-name note.
- `TROUBLESHOOTING.md`: two more symptom entries from dev-machine verification (2026-12-15) —
  the LM Studio context-length slider is cosmetic for bridge-served models (the effective window
  is Strata's `--max-context`, 128K on the dev box, passed through as `n_ctx` in `/props`), and
  Bionic keeps an orphaned old model id after a link rename (`Indexed model not found` until the
  new entry is selected; a Bionic restart does not clear it).
- Split-host clarification after a code walkthrough (2026-12-15): `install.ps1` is a **same-machine**
  tool — it exits without local Strata run configs and needs a local GGUF + a llama.cpp backend —
  so a client whose Strata is remote installs with `install.ps1 --config <minimal stand-in>` and
  needs a local GGUF copy for LM Studio to index (the bridge is a pure proxy and never reads it).
  `config.ps1 checklist` rewritten to say so (it previously implied `install.ps1` just works on a
  client); new TROUBLESHOOTING section "Split-host setup: Strata on another machine" with the full
  procedure and stand-in schema; README "Two computers" gains the installer caveat. No code change —
  the engine's `url`/`api_key` forwarding to remote upstreams already works.
- TROUBLESHOOTING "upstream not reachable" entry now states the dependency explicitly (2026-12-15):
  the bridge is a pure forwarder and `install.ps1` installs with `managed: false`, so Strata
  Desktop's **server mode** must already be on (any OpenAI-compatible server works the same way);
  the opt-in managed mode (`install --manage`) is the only case where the engine starts the server
  itself, and split-host entries never carry a start recipe. No code change.
- The new wizard is pointed to from the docs (2026-12-15): README quick start + the "Two computers"
  caveat, TROUBLESHOOTING's split-host section ("prefer a guided flow?" callout), and
  `config.ps1 checklist` steps 2–3 (same-machine and split-host). Note for re-testing: the wizard
  module is plain Python and runs on macOS/Linux too (`python3 wizard.py`); only the `wizard.ps1`
  launcher is Windows-only, and the Mac side has not been re-tested yet.
- TROUBLESHOOTING: new symptom entry "switched the model in Strata — LM Studio errors afterwards"
  (2026-12-15, dev machine, from the live `strata-bridge.log`): the bridge's by-design give-up when
  upstream serves a different model ("exited before becoming healthy" + `giving up:` log line), why
  the new model needs a wizard re-run **and** an LM Studio restart to show up, that
  `check_tensor_dims … not found` comes from the native llama.cpp loader (never the bridge), and
  that Strata rotates the api key on every model switch.
- Fragility warnings (2026-12-15, user-supplied): README gains a top-of-file note — the bridge is
  still fragile, the tested scenarios are Qwen4-35B-A3B variants only, Windows Strata mixes CPU
  with GPU or AMD with NVIDIA (one engine at a time), and after any Strata-side change you must
  re-run wizard/install and restart LM Studio. TROUBLESHOOTING gains the matching section "the
  bridge assumes no changes from the Strata end". Docs only; no code change.
- New `TESTED.md` (2026-12-15): living table of models & platforms verified with the bridge,
  backfilled from the build journal (Windows Qwen4-35B-A3B via bridge, Inkling-2-Mini-SQv2-20
  lifecycle spare, macOS cross-host Qwen4 + IQ3_XXS, the failed Inkling native-loader attempt,
  one PENDING post-repair row). PROGRESS rule 6: every test run updates the table in the same
  commit as its journal entry; README Status links it. Docs only; no code change.

## [0.2.0] - 2026-12-15

Work after the v0.1.0 tag (2026-12-12).

### Added

- `mac-platform/` (Phase 5, shrapnelrp) — **StrataBridge** for macOS: a bash engine
  (`engine.sh`: scan/list/status/enable/disable/select/uninstall) plus an osascript menu app
  that symlink Strata's split GGUF shards + vision projector into LM Studio's library, so LM
  Studio's own engine serves them and LM Link exposes them to Bionic. Zero copying,
  zero-resident-process; Strata-internal artifacts blocklisted; prebuilt `.app`/`.dmg` in
  `dist/`. Plus `MAC-FINDINGS.md` (platform record) and the original design spec / build
  handoff under `docs/` and `strata-bridge/`.
- StrataBridge Phase 2 (shrapnelrp, 2026-12-15): variant-aware family/prefix keys,
  clear-before-link, sha256-verified compat sets, status honesty flags (MISSING TARGET /
  NOT FROM SELECTED MODEL) and a resync command; the picker shows the full variant key and
  `runEngine` quoting is fixed; rebuilt `dist/` app + dmg; `debugging-steps.md` records the
  full investigation trail.
- `config` helper (`bridge/configtool.py`; root wrappers `config.py` / `config.ps1`, shipped in
  the release zip): `validate`, `show`, `add-model`, `remove-model`, `checklist`, `probe` over
  every project JSON, each file labelled **[SERVER]** (Strata machine) or **[CLIENT]** (LM
  Studio / Bionic machine) — the split-host setup tooling (Phase 4b prep). `probe` confirms
  which model an address actually serves (`/health` + `/v1/models`).
- Vision mmproj discovery from a run config's `vision` block (`bridge/installer.py`).
- `docs/PHASE5-BRIEF.md` — kickoff brief for the external macOS tester (scope, FR-10 safety
  rules, conventions, exit criteria, first steps, paste-in prompt).
- This changelog; dedication in the package docstring, README, SPEC and engine source.
- README: `## Collaborators` (mikeomni — Windows; shrapnelrp — macOS) and `## Disclaimers`
  (MIT-consistent: no warranty, no liability, no trademark rights, no explicit patent grant).
- README: `## Architecture: where each piece lives` — ASCII diagrams of both topologies
  (split-host bridge path; macOS single-host registration path) and the topology answer: the
  Strata host needs no LM Studio/LM Link, but some mesh machine must run LM Studio — it is the
  only LM Link endpoint, and the bridge is an engine inside it, not a standalone service.
- Public GitHub mirror live (2026-12-14): redacted snapshot pushed to
  `https://github.com/cto-mike/cto-open-strata-lmlink-bridge` (41 commits + v0.1.0 tag; content,
  commit messages and author identities scrubbed by `tools/make_public_mirror.ps1`, verified
  clean). Canonical development stays on Forgejo; README carries the mirror note.

### Changed

- Cold-load tunings (Phase 3): `wait_for_strata_s` derived from Strata's own measured cold load
  (`engine_ready_s` x 1.5, floor 600 s); bounded swap-lock wait (`lock_timeout_s`, default
  300 s); `strata-bridge.log` rotates past 5 MiB.
- LICENSE: joint copyright line — upstream author Stephen Genusa (marked as upstream) plus the
  team's handles: cto-mike (GitHub) / mikeomni (Forgejo), cto-shrapnelrp (GitHub) /
  shrapnelrp (Forgejo).

### Fixed

- Windows start recipe passed a bare `--host` before `--port`, so argparse consumed `--port` and
  managed launches died before binding; now passes `--host 127.0.0.1`.
- `bridge.json` loading is BOM-tolerant (`utf-8-sig`); JSON writes are BOM-free.

### Verified

- Phase 4a / AC-8: same-machine protected dry-run closed with proof (Strata log + canary); the
  live protected server (pid 11872, port 18500) was never stopped, restarted or swapped.
- OQ-9: full Windows lifecycle proven live on a spare Strata instance — managed start, hard-kill
  orphan reuse, alias swap, protected-port refusal (refusal fires before any stop).
- Phase 5 cross-host: Windows 11 PC (Bionic) → Wi-Fi → MacBook Air M3 24 GB (LM Studio +
  Strata) — Qwen4 35B UD-Q4_K_XL ran through LM Link via StrataBridge. Mac-side enable/
  disable/uninstall cycles previously verified with Strata's originals untouched.

### Notes

- macOS performance on 24 GB unified memory: Q4_K_XL (37 GB) is marginal — intermittent
  ~15 tok/s and swap-sensitive (a second resident copy in Strata caused a multi-minute stall);
  IQ3_XXS reached ~22 tok/s. Prefer Q3_K_M / IQ4_XS / IQ3_XXS-class quants on such machines,
  and don't run the same model in Strata and Bionic at once.
- Forgejo repo transferred from `[redacted-account]` to `mikeomni`. Canonical URL:
  [private-repo-url]
  (the old `[redacted-account]` URL returns a 301 that git does not follow — use the new URL).
- Package version aligned with the release: `pyproject.toml` / `bridge.__version__` bumped
  0.1.0 → 0.2.0 at the tag. After installing, the runtime alias is
  `strata-windows-x86_64@0.2.0` (re-select it — `lms runtime list` shows what LM Studio sees).
- Release artifacts attached to the v0.2.0 release on both forges:
  `strata-lmlink-bridge-0.2.0.zip` (Windows standalone package — the GitHub mirror's copy is
  built from the redacted tree) and `StrataBridge.dmg` (macOS StrataBridge, Phase 2 build;
  also in `mac-platform/strata-bridge/dist/`).

## [0.1.0] - 2026-12-12

First standalone release (tag `v0.1.0`, commit `17eb153`).

### Added

- Cross-platform bridge core (`bridge/core.py`): answers LM Studio's engine protocol
  (`/health`, `/props`, `/v1/chat/completions`) and forwards to Strata-served or any
  OpenAI-compatible upstream declared as a profile in `bridge.json`; non-listed GGUF models fall
  through to the real llama-server, so ordinary models keep working.
- Profile registry with protected-port self-protection (FR-10 / NFR-7): the bridge never stops,
  restarts or swaps a server listening on a protected port.
- Windows installer (`install.ps1` / `bridge/installer.py`): registers the backend in LM Studio
  from the installed Strata run configs and writes `bridge.json`, `strata-launch.json` and
  `backend-manifest.json`; `status`, `doctor` and `uninstall` round-trip verified on a real
  machine.
- Compiled Windows engine (`engine/strata-bridge.exe`, C# on .NET Framework — no Python needed
  at runtime for the engine itself).
- Standalone release zip with a Windows quick-start README; fresh-copy-of-the-zip dry run green
  (the AC-10 path).
- Test suite: ported upstream tests plus Windows-specific coverage.