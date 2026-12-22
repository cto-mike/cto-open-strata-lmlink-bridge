# Plan — engine-mode recovery with a one-step symlink fallback (macOS)

**Written:** 2026-12-22 08:45 EST (GMT-5) = 2026-12-22 21:45 GMT+8, by mikeomni (Windows side).
**Audience:** shrapnelrp and/or his agent driving the macOS line (StrataBridge 2.0 / v1).
**Companion:** `MAC-DEFAULTS-BRIEF.md` (same folder) — the file:line root-cause review of the
v1 engine-mode defaults (items D1-D8). This plan turns that review plus the Windows-main
lessons into a work plan, a fallback design, and a test checklist.

---

## 0. Decisions and context

- **Symlink mode is the sanctioned rollback.** Engine mode failed to run properly on the Mac
  (issue #2: 503 "upstream not reachable at http://127.0.0.1:8080"; IQ3_XXS never loaded).
  shrapnelrp's StrataBridge 2.0 (symlink-only, namespace `stratabridge2/`) is the rollback
  baseline and stays the default-safe path.
- **Engine mode is still the target**, not abandoned: it is what makes the Windows-parity
  topology possible (serving on another host) and it is 2-3x faster on the same host
  (9.3-15.4 vs 5.5 tok/s; 0.3 s vs 5m13s time-to-ready, A/B measured 2026-12-18).
- **The deliverable is "engine mode with an easy fallback":** a user who hits any engine-mode
  failure gets to working symlink mode with ONE command, and the status output always says
  which mode is healthy and what the next command is. Fallback is a supported path, not an
  emergency hack.
- Repo hygiene note (unresolved, mikeomni side): the 2026-12-22 force-push replaced shared
  `main` on both forges with the 2.0 tree (orphan history). Old history survives via tags
  v0.1.0-v0.5.x. Until canonical `main` is restored/agreed, land all work on feature
  branches; **never force-push shared branches** (see lesson L11).

## 1. Target architecture (one engine, two serving modes)

Keep v1's coexistence model and harden it:

```
engine.sh
  ├── engine-* commands   -> engine mode: LM Studio backend forwards to a Strata
  │                          server (local or remote). Fast; needs a live upstream.
  └── scan/list/status/
      enable/disable/
      select/resync       -> symlink mode: LM Studio's native llama.cpp serves
                             the weights. Slower cold load; zero idle RAM; no
                             upstream needed. THE ROLLBACK.
  └── fallback [key]      -> NEW: one command, engine mode off + symlink on.
```

Rules:
1. The two modes never share state that can corrupt the other: engine mode uses
   `<downloads>/strata/<name>/` placeholders + `bridge.json`; symlink mode uses the
   namespaced link folder. A fallback must not require manual cleanup of the other mode.
2. Every failure message names the mode that failed, the failing leg, and the exact next
   command (including `engine.sh fallback`).
3. `engine-status` prints a one-line verdict: `READY`, `DEGRADED` (backend installed but
   GGUF engine selection reset, or entry registered but upstream not serving), or
   `BROKEN` — each with the repair command, never just raw state.

## 2. Engine-mode fix workstream (from MAC-DEFAULTS-BRIEF.md)

Ordered; D-numbers refer to that brief.

| # | Fix | Why (Windows evidence) |
|---|---|---|
| D1 | `cfg_json()` reuses the bundled `bridge/` package's run-config logic (`run_configs` semantics: `url` wins, `://`-host, `0.0.0.0`->`127.0.0.1`, trailing `/v1` dropped via `normalize_url`) | The 8080 failure came from bash re-deriving a worse subset of the installer's URL logic |
| D3 | Enable probes existing-url and config-port; when neither serves, refuse to pick silently — demand an explicit url | Silent default registration is what surfaced minutes later as the 98%-stall 503 |
| D5 | Derive `wait_for_strata_s = max(600, engine_ready_s*3//2 + 120)` from the run config and write it into bridge.json | Windows measured 960 s cold loads; the 600 s default gives up mid-load on a 24 GB Mac |
| D2 | `engine-add-remote <name> <url> [api-key]`: probe via `bridge.wizard.probe_server`, register unmanaged + protected entry (no `start` block), optional `serves`/`props` | The parity goal: serving need not share the bridge's host; core.py already supports it end to end |
| D4 | Status repair line computed from the installed backend folder (never a hardcoded `@0.4.0`); enable re-asserts selection | The "unknown model architecture: ''" family: LM Studio resets engine selection; placeholder then goes to native llama.cpp |
| D6 | `engine-list` annotates run configs whose GGUF set is incomplete (`scan()`-style check on the `--native` path) | IQ3_XXS: bridge reported only a generic 503 while the real cause was a missing shard |
| D7 | Legacy link root resolved under LM Studio's configured `downloadsFolder` (settings.json), fallback to default | Silent mis-linking when the model store was moved |
| D8 | Version-check the PATH python candidate (>= 3.10) before using it; env overrides for Strata install/control dirs | Old macOS `python3` is too old; single-shot discovery fails loudly only late |

Also carry into 2.0 if it keeps engine commands: the placeholder-stub pattern (24-byte GGUF
stub so LM Studio indexes a picker entry without serving bytes) and `find_entry`'s folder
rule (`.../strata/<entry name>/` matches even when links are hardlinks/copies).

## 3. Easy-fallback design (the new part)

### 3.1 One command: `engine.sh fallback [key]`

1. Run engine-mode teardown: unload bridge-backed models (`lms ps` + `lms unload`),
   hand the GGUF engine selection back to the recorded llama.cpp fallback backend
   (existing `cmd_engine_disable` logic; backend stays installed).
2. Run symlink-mode bring-up: `enable <key>` (default: the `selected` state, variant-aware).
3. Print the verdict block: which mode is now active, model visible per `lms ls --llm`,
   and the two repair/return commands for going back.
Idempotent: safe to run when engine mode was never installed or symlink mode is already on.

### 3.2 Verdict-driven status (`engine-status`)

- `READY` — backend installed, GGUF engine selected correctly, every registered entry
  serving its model.
- `DEGRADED: engine-selection` — backend installed, selection reset (repair: the exact
  `lms runtime select strata-macos-arm64@<installed-version>` line).
- `DEGRADED: upstream` — entry registered, upstream not serving (next: `engine-start <name>`,
  or `fallback` if the user wants the reliable path now).
- `BROKEN` — backend missing/python unresolvable (next: `engine-enable`, or `fallback`).
Always append the one-line reminder that symlink mode is available: `engine.sh fallback`.

### 3.3 Failure-class vocabulary (shared by bridge and engine.sh)

Mirror core.py's distinctions in every mac-side message; never flatten to "failed to load":
`upstream not reachable` vs `wrong model served` vs `api key rejected` vs `shard set
incomplete` vs `engine selection reset`. Each maps to a different next command.

## 4. Suggestions to his agent — lessons from the Windows main branch

- **L1. One source of truth for config.** Do not re-implement URL/port/run-config logic in
  bash. Call the bundled `bridge/` package (`run_configs`, `normalize_url`, `probe_server`).
  Every mac engine-mode bug so far lived in duplicated logic, not in the package.
- **L2. Probe, then choose; never default silently.** A url that was not probed must never
  be written into a registry entry. The 8080 default is the canonical incident.
- **L3. Derive timeouts from measurement.** Windows: `wait_for_strata_s` from
  `engine_ready_s` (floor 600 s; live cold load measured 960 s). Guessing 600 s flat turns a
  slow-but-healthy load into a false failure.
- **L4. Readiness with fallback probes.** Remote Strata builds 404 `/health`; treat a served
  `/v1/models` list as "up". A 401/403/405 on `/v1/models` means key rejected — fail the
  load immediately with an actionable message instead of hanging to the deadline.
- **L5. Self-heal rotated keys.** Strata rotates its api key on model switches; the Windows
  engine re-reads the run config on auth rejection and continues. Port the same behavior
  (core.py already has the leg; engine.sh's headless starter should refresh the entry's key
  before probing).
- **L6. Watch for the engine-selection reset.** After any LM Studio update/restart, the GGUF
  engine selection can fall back to native llama.cpp; symptom is `unknown model architecture:
  ''` (placeholder stub handed to the native loader; note: no bridge log, empty run/ dir).
  Status must detect it before the user tries to load.
- **L7. Actionable errors, no bare tracebacks.** The v0.5.1 Windows install feedback: a raw
  `ModuleNotFoundError` as a user's first experience. Every failure path prints what to run
  next. (Mac note: the POSIX `bridge/shim.py` is stdlib-only; psutil is Windows-gated, so
  the mac side must not grow a hard dependency without a bootstrap story.)
- **L8. Known-good records.** The Windows wizard saves the configuration that worked and
  offers one-keystroke reload after a probe. Mac equivalent: after a successful
  `engine-enable` + served probe, record url/name/port in the state file; offer it first on
  the next enable.
- **L9. Distinguish failure classes** (section 3.3). "Cannot load" is not a diagnosis.
- **L10. Test discipline.** Fixture-config unit tests for URL computation (runnable on any
  OS), a real-machine round trip before "done", one real UI click-through per engine change
  (his own v1 lesson #4), and a TESTED.md row per live verification (model + platform).
- **L11. Git hygiene.** Shared branches are append-only: feature branch + PR, no force-push
  to `main` on either forge. The 2026-12-22 orphan-history push destroyed the branch tip on
  both forges; tags saved the history. Land future work on branches (this is the workflow
  PHASE5-BRIEF already defined).
- **L12. Safety invariants are non-negotiable** (FR-10/NFR-7): never stop or swap a server
  the bridge did not start; remote entries are always `protected` with no `start` block;
  deletion safety keyed on symlink + target-path, in both modes.

## 5. Test checklist

Run on the Mac; headless where possible (`lms` CLI proves indexing without the GUI).
Record results in TESTED.md (model + platform) per repo rule 6.

### A. Symlink (rollback) mode
- [ ] A1 `scan`/`list`: only complete split sets are eligible — the known disk drift
  (shard-1-only and shard-2-only sets) stays invisible; `trunk*`/`expert-profile*` blocklisted.
- [ ] A2 `enable` cycle: `lms ls --llm` shows the model while enabled, drops it when disabled;
  link count = shards + mmproj (when present).
- [ ] A3 `disable`: only symlinks whose target is under `~/Documents/Strata/Models` are
  removed; a planted non-symlink file in the namespace survives; Strata originals untouched
  (byte-identical before/after).
- [ ] A4 Compat table: a set with a compat-covered missing shard links with the supplier's
  file under its own filename and is flagged `COMPAT` in list/status; unhash-matched
  suppliers are refused.
- [ ] A5 Variant handling: `select family/prefix` + `enable` never leaves stale/mixed links
  (clear-before-link); bare ambiguous names error cleanly.
- [ ] A6 `resync` re-links the selection when on; no-op message when off.
- [ ] A7 `uninstall`: namespace, state dir removed; app-level cleanup moves the app to Trash.
- [ ] A8 LM Studio actually loads the linked model (small-context smoke chat) and Bionic
  (second host) sees it over LM Link.

### B. Engine mode
- [ ] B1 Fixture unit test: run-config -> entry URL matches the `bridge/` package's
  computation for: explicit `url`, `://`-host, `0.0.0.0` host, trailing `/v1`, missing port.
- [ ] B2 `engine-enable` against a dead port fails fast with both probed candidates named —
  no silent 8080 registration (bridge.json contains no unprobed url).
- [ ] B3 `engine-enable` happy path: backend installed, placeholder stub indexed by
  `lms ls`, GGUF engine selected to the bridge backend, entry url = probed live url.
- [ ] B4 `lms load <entry>` succeeds in ~seconds when the upstream serves; chat completion
  streams through LM Studio -> bridge -> Strata (non-streaming + streaming + a tool call).
- [ ] B5 Cold load longer than 600 s does not trip the watch deadline (derived
  `wait_for_strata_s` present in bridge.json; simulate with a slow stub or raise the config).
- [ ] B6 Failure classes: wrong model served -> refusal names both models; key rotated ->
  self-heal re-reads config and recovers; upstream down -> message says `not reachable`
  AND prints `engine.sh fallback`.
- [ ] B7 Engine-selection reset simulated (re-select llama.cpp) -> `engine-status` says
  `DEGRADED: engine-selection` with the exact repair line using the installed version.
- [ ] B8 `engine-add-remote <name> <url>`: probe-first install, entry `protected` with no
  `start`; load proxies to the remote; teardown never attempts to stop the remote.
- [ ] B9 Incomplete-shard annotation: `engine-list` flags a run config whose GGUF set fails
  the completeness check.

### C. Fallback and switching
- [ ] C1 From a deliberately broken engine mode (upstream killed), `engine.sh fallback`
  alone reaches: engine selection back on llama.cpp + symlinks live + `lms ls` shows the
  model + LM Studio loads it. No manual cleanup at any step.
- [ ] C2 `fallback` is idempotent (run twice; second run is a no-op with verdict).
- [ ] C3 Return path: `engine-enable` after a fallback restores engine mode without stale
  entries or duplicate picker names (placeholder folder and link namespace never mix).
- [ ] C4 `engine-uninstall` + `uninstall`: both modes' artifacts removed; Strata originals
  untouched; re-install from scratch works.

### D. Hygiene
- [ ] D1 Repo test suite green under the mac interpreter used by the engine (stdlib-only;
  no psutil import on POSIX).
- [ ] D2 Docs ASCII-only; no private hostnames/LAN IPs/credential paths in anything pushed
  to the public mirror (redaction verify patterns).
- [ ] D3 Journal + TESTED.md rows committed with the work (append-only; explicit UTC offsets).

## 6. Coordination notes

- shrapnelrp is GMT+8; timestamp everything with explicit offsets (rule 5).
- Issue #2 should be updated with handoff2.md §6's confirmed root cause and closed only
  after checklist B passes on his machine.
- Where StrataBridge 2.0 lives in the canonical repo (branch vs `mac-platform/` subtree) is
  part of the open `main`-recovery decision; until then, work on branches.