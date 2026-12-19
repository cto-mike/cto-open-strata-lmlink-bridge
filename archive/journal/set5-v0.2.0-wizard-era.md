# Journal archive — Set 5: wizard & v0.2.0 era (2026-12-14 → 2026-12-15)
> Moved verbatim out of PROGRESS.md on 2026-12-18 to keep the working journal small. Append-only history: do not edit entries here.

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
