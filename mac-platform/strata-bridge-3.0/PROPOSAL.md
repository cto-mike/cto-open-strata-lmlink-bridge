# StrataBridge 3.0 — proposal: engine mode, rebuilt on the lessons

**Status:** proposal + working prototype. **Not deployed.** Nothing here replaces
StrataBridge 2.0, which stays the default-safe path.
**Written:** 2026-12-28 (mikeomni side, Windows). For: shrapnelrp and/or his agent.
**Companions:** `engine3.py` + `engine3.sh` (prototype), `test_engine3.py` (headless suite),
`VERIFICATION.md` (staged test plan on the Mac). Builds on `mac-platform/docs/ENGINE-MODE-PLAN.md`
(branch `mac-engine-mode-plan`) and `strata-bridge-2.0/docs/handoff2.md`.

**Naming note:** the user mentioned a "StrataLink" project on shrapnelrp's side; it is
nowhere in the repo, either forge's refs/history, or either issue tracker (checked
2026-12-28). If it exists, please share it — the design below is name-agnostic and
3.0 could ship under any name.

---

## 1. Why 3.0, and why now

Engine mode (Strata *is* the inference engine; a bridge backend forwards LM Studio's
requests to a live Strata server) was measured 2–3x faster than the symlink/native-llama.cpp
path on the same Mac (9.3–15.4 vs 5.5 tok/s; 3.9 s vs 15.1 s TTFT; 0.3 s vs 5m13s
time-to-ready — A/B recorded 2026-12-18) and is the only shape that supports the
Windows-parity topology (serving on another host). It is worth rebuilding.

But it failed twice on the Mac, and both failures were **environmental/operational,
not conceptual** — which is why 3.0 is a design-rules rebuild, not a code fork:

1. **Issue #2 (2026-12-18/19):** IQ3_XXS load stuck at 98% then
   `503 "upstream not reachable at http://127.0.0.1:8080"` — a *silently defaulted*
   url, an incomplete shard set, and a generic error that named none of the three.
2. **The 2026-12-22 hijack:** a stale v1 backend extension
   (`strata-macos-arm64-0.5.2`) whose manifest pointed at a deleted build path, and
   whose registry matched model names case-insensitively, intercepted StrataBridge
   2.0's loads and killed them (`exitCode=1`). Engine mode's blast radius reached
   models that never asked for it.

2.0's symlink mode is the sanctioned rollback and stays untouched. 3.0 re-enters
engine mode only with rules that make each of those failure classes impossible or
immediately diagnosable.

## 2. Architecture: one tool, two serving modes, one-step fallback

From ENGINE-MODE-PLAN §1, hardened:

```
engine3.sh / engine3.py
  ├── engine mode   -> LM Studio backend (strata3-*) forwards to a live Strata server
  │                    (local headless or remote). Fast; needs a live upstream.
  ├── symlink mode  -> stratabridge3/ namespace; LM Studio's native llama.cpp serves.
  │                    Zero idle RAM; no upstream needed. THE ROLLBACK.
  └── fallback [key]-> ONE command: engine mode off + symlink mode on. Idempotent.
```

- The two modes never share state that can corrupt the other: engine mode uses
  `bridge3.json` + placeholder picker entries; symlink mode uses `stratabridge3/`.
  Namespaces are version-pinned and never collide with v1 (`strata-bridge/`,
  `strata-macos-arm64`) or 2.0 (`stratabridge2/`).
- `status` is verdict-driven: `READY` / `DEGRADED:<what>` / `BROKEN`, each with the
  exact repair command, plus a standing reminder that fallback is one command away.
- Every failure message carries a **named failure class** — never a flattened
  "failed to load": `UPSTREAM_UNREACHABLE`, `UPSTREAM_LOADING`, `WRONG_MODEL`,
  `KEY_REJECTED`, `SHARDS_INCOMPLETE`, `ENGINE_SELECTION_RESET`, `NOT_INSTALLED`.
  LM Studio surfaces the bridge's error *message* to the user, so the diagnostics
  ride in the message itself (that is how issue #2's 503 was read) plus a structured
  `diagnostics` block with per-leg state.

## 3. Design rules R1–R10 (each maps to a real incident)

| # | Rule | Incident it prevents | Where enforced (prototype) |
|---|------|----------------------|----------------------------|
| R1 | **Probe, then choose.** A url is never written into the registry without a live probe answer. No silent defaults — the `127.0.0.1:8080` fallback does not exist. | Issue #2's 503-at-8080 | `cmd_enable` refuses unprobed urls; `probe_server` |
| R2 | **Named failure classes** with failing leg + next command in every message. | "Cannot load" was not a diagnosis (issue #2) | `Fail.*`, `fail_message()`, `health_payload` diagnostics |
| R3 | **Strict model identity.** Entries match on the served id (`serves`); `serve` refuses to guess; a backend never scans folders for work; backend id is version-pinned (`strata3-macos-arm64`). | 2026-12-22 hijack (case-insensitive name match + stale manifest) | `EngineServer.expected`, `cmd_serve`, `BACKEND_ID` |
| R4 | **Only servers we started are stopped**; stale pid files detected by liveness and cleaned automatically; unmanaged entries refuse server control (FR-10). | Orphaned headless servers; `.headless.pid` staleness (issue #2 clue 1) | `cmd_start_server` / `cmd_stop_server`, `_pid_alive` |
| R5 | **Derived timeouts:** `wait_for_strata_s = max(600, engine_ready_s*3//2 + 120)`. Windows measured 960 s cold loads; a flat 600 s turns slow-but-healthy into false failure. | Watchdog false positives on 24 GB Macs | `wait_for_strata_s()` |
| R6 | **Key-rotation self-heal:** on 401/403 re-read the key from the *newest* run config and retry once. | Strata rotates keys on model switches (2026-12-15 incident) | `refresh_key()`, `EngineServer.relay()` |
| R7 | **Verdict-driven status** with repair commands; detects engine-selection reset *before* the user tries to load (symptom: `unknown model architecture: ''`). | Selection resets after LM Studio updates/restarts | `cmd_status`, `_selection_state` |
| R8 | **Shard eligibility + annotation:** incomplete split sets are listed as `SHARDS_INCOMPLETE` with missing shard numbers, never silently loaded. | IQ3_XXS shard-2 missing mid-load (issue #2 clue 3) | `complete_split_sets()` |
| R9 | **Symlink deletion safety:** only symlinks whose target resolves under the Strata models root are ever removed; foreign files/symlinks survive and are reported. | Accidental deletion of real weights (v1 invariant, kept) | `_clear_links()` |
| R10 | **Fallback is first-class and idempotent:** engine-mode teardown + symlink bring-up in one command, no manual cleanup; safe to run twice. | Rollback friction; the v1 lesson that a broken mode must not trap the user | `cmd_fallback` |

Plus the carried-over Windows lessons (ENGINE-MODE-PLAN L1–L12): one source of truth
for config logic (production imports the `bridge/` package — the prototype mirrors it);
readiness probes tolerate `/health` 404 on remote builds; actionable errors only, no
bare tracebacks (L7 — `cmd_enable_symlink` reports `SYMLINK_FAILED` with the reason
instead of crashing); known-good records offered first on re-enable (L8); branch + PR
workflow, never force-push shared branches (L11).

## 4. What the prototype is — and its limits

`engine3.py` (stdlib-only, Python >= 3.10) implements the full CLI surface and the
engine-protocol server contract that mirrors the proven Windows engine
(`bridge/core.py`: `GET /health` ready-gate, synthesized `GET /props`,
`POST /v1/chat/completions` relay with the model field rewritten to the served id,
everything else proxied). `engine3.sh` locates a suitable interpreter (env override,
Strata-bundled python candidates, then PATH `python3` with a >= 3.10 gate — D8).

**Prototype limits (production must close these):**
- SSE relay is single-shot; production streams chunk-by-chunk via `http.client`
  (byte-faithful passthrough; the tool-call-name loss is upstream bug
  lmstudio-bug-tracker #2785, not the bridge — do not "fix" it in the relay).
- Headless Strata launch is intentionally unwired: production uses the run config's
  `start_command_macos` (and records the pid we started, R4). The prototype refuses
  to guess a launch command on a machine it cannot inspect.
- No AppleScript UI yet: reuse 2.0's thin-menu pattern with its quoting rule fixed
  (quote command and each argument separately) and add the osascript harness
  (v1 lesson #4: headless tests hide broken UI paths).
- URL/run-config logic is *mirrored*, not imported: production 3.0 should import the
  repo's `bridge/` package (`run_configs`, `normalize_url`, `probe_server`) per L1 —
  every mac engine-mode bug so far lived in duplicated logic, not in the package.
- `build.sh` + backend installer: manifest `executable_relative_path` must resolve
  relative to the backend's own directory (SCRIPT_DIR-style), never an absolute
  build/source path — the exact defect that made the stale v1 extension a landmine.
  The installer must verify the bundled package imports before first serve, and
  `doctor` must re-check it.

## 5. Test results so far

`test_engine3.py` (23 tests) covers: url normalization variants (B1), probe-first
refusal of dead ports and the never-8080 invariant (B2), all six health failure
classes with leg diagnostics, chat relay model-rewrite, key-rotation self-heal,
derived timeouts (R5), shard eligibility incl. missing `.done`/blocklist (A1),
symlink enable/disable with foreign-file survival (A3/R9), fallback from a
crashed-upstream engine mode + idempotency (C1/C2/R10), stale-pid cleanup and
unmanaged-entry refusal (R4/FR-10), and the strict-identity hijack regressions (R3).

- 2026-12-28, Windows (mikeomni dev box, Python 3.13): **23 run, 20 pass, 3 skipped**
  (symlink creation needs Developer Mode on Windows; they run natively on macOS).
- Two real bugs were caught and fixed by this suite before handoff (an http.client
  SSL-context misuse; a health branch that reported `ok` while the upstream said
  `loaded:false`). Mac-side run is the first verification step in `VERIFICATION.md`.

## 6. Rollout and rollback

1. 2.0 stays the default. 3.0 is opt-in, on a feature branch + PR (L11), landing
   under `mac-platform/strata-bridge-3.0/` only when its `VERIFICATION.md` tiers pass.
2. Coexistence: 3.0's namespaces (`strata3-macos-arm64`, `stratabridge3/`,
   `bridge3.json`) never touch v1 or 2.0 paths; `doctor` lists any *other* strata
   backend extensions it finds so hijack candidates are visible before a load, not after.
3. Rollback at any point is `engine3.sh fallback` (symlink mode) — and 2.0 remains
   installed and untouched underneath.
4. Issue #2 closes only after checklist B passes on his machine (ENGINE-MODE-PLAN §6).