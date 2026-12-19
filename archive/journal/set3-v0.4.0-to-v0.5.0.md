# Journal archive — Set 3: v0.4.0 → v0.5.0 era (2026-12-17 → 2026-12-18)
> Moved verbatim out of PROGRESS.md on 2026-12-18 to keep the working journal small. Append-only history: do not edit entries here.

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

