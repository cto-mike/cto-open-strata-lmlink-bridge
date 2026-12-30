# StrataBridge 3.0 — verification plan (macOS)

Staged test plan for shrapnelrp's MacBook Air M3 (24 GB, no Xcode/CLT). Maps to
`ENGINE-MODE-PLAN.md` §5 (A/B/C/D) and `PROPOSAL.md` rules R1–R10. Run tiers in
order; each tier gates the next. Record every live result as a `TESTED.md` row
(model + platform, explicit UTC offset — repo rule 6) and a PROGRESS journal entry.

## Safety rules (non-negotiable, from the whole history of this project)

- **FR-10/NFR-7:** never stop, restart, or swap a Strata server this tool did not
  start. Remote/managed=false entries are probe-only. The protected live server is
  never touched.
- **24 GB memory rules** (debugging-steps Phase 1 addendum): any live-load test uses
  a short `--ttl`, small context, runs as a background job with a log, has a memory
  watchdog, and documents results immediately. Never run the same model in Strata
  and Bionic at once. A 37 GB model on a 24 GB machine is load-test *impossible*
  while anything else is resident — plan tests around Q4_K_XL with Strata closed,
  or use the remote-server path instead.
- Symlink-mode deletion rule (R9) applies in every tier: only symlinks resolving
  under `~/Documents/Strata/Models` are ever removed.
- All work lands on a feature branch; no force-push to shared branches (L11).

## Tier 0 — static checks (no LM Studio, no Strata)

```sh
cd mac-platform/strata-bridge-3.0
bash -n engine3.sh                                  # wrapper syntax
"$PY" -m py_compile engine3.py test_engine3.py     # PY = Strata-bundled python3.12
"$PY" test_engine3.py                               # full headless suite
```

Expect: 23 tests, **0 skipped on macOS** (the 3 Windows skips are symlink-privilege
tests and run natively here). This is also the D8 check that the interpreter
`engine3.sh` picks is >= 3.10; if Strata's bundled python is the intended runtime,
verify `engine3.sh` resolves it (`STRATA_BRIDGE3_PYTHON` override otherwise).

## Tier 1 — headless against the mock (already covered by the suite)

`test_engine3.py` spins a mock Strata upstream; no real services needed. Covers R1–R10
at the unit level (see PROPOSAL §5). Re-run after any code change.

## Tier 2 — real Strata, probe-only (read-only; safe with servers resident)

```sh
./engine3.sh list                 # eligible sets; incomplete sets annotated SHARDS_INCOMPLETE (R8)
./engine3.sh doctor               # interpreter, registry probes, stale pids, selection check
./engine3.sh enable --url http://127.0.0.1:<port-from-run-config> --api-key <key> --serves <id>
./engine3.sh status               # verdict + legs
```

Checks:
- [x] `list` matches the real tree: only complete split sets eligible; the known
      drift (shard-1-only / shard-2-only sets) shows as `SHARDS_INCOMPLETE` with
      missing shard numbers (A1, R8). `trunk*`/`expert-profile*` invisible.
      (2026-12-30 GMT+8: PASS - IQ3_S annotated `missing shards [2] of 2`; TESTED.md row.)
- [x] `enable` against a **dead** port refuses and writes nothing (B2, R1):
      `bridge3.json` contains no url that was not probed; no 8080 anywhere.
      (2026-12-30 GMT+8: PASS - `[UPSTREAM_UNREACHABLE]`, exit 3, no state dir or
      namespace created; drill D-b.)
- [ ] `enable` happy path registers the probed url + `serves` id (B3).
      (Blocked: needs a live Strata server; FR-10 - never start one we did not start.)
- [ ] `status` reports `DEGRADED:upstream` when the model isn't loaded yet, naming
      the leg (R2/R7).

## Tier 3 — LM Studio integration (user-present; restarts LM Studio)

Prereq: 2.0 disabled (its links and 3.0's must never be active for the same model
at once — duplicate picker entries reach Bionic).

1. Install the 3.0 backend (production installer; prototype: point LM Studio at
   `serve` manually): `./engine3.sh serve --entry <name> --port <n>` in a terminal.
2. Restart LM Studio (backends are scanned only at startup), then
   `lms runtime select strata3-macos-arm64@<installed-version>`.
3. [ ] `lms ls` shows the placeholder entry; `lms load <entry>` succeeds in ~seconds
       when the upstream serves (B4). Chat through LM Studio: non-streaming +
       streaming + one tool call, all byte-faithful (B4).
4. [ ] **Hijack regression (R3):** with 3.0's backend selected, load a *native*
       llama.cpp model and a 2.0-namespace model — both must load through their own
       engines; `serve` never claims work it wasn't told about.
5. [ ] Selection-reset detection (B7, R7): re-select llama.cpp, run `status` →
       `DEGRADED:engine-selection` with the exact repair line using the *installed*
       version (never a hardcoded one).
6. [ ] Key self-heal in the wild (B6, R6): switch Strata to another model and back;
       the bridge re-reads the rotated key from the newest run config and recovers
       without manual edits.
7. [ ] Remote path (B8): `enable --url <remote-strata-url>`; load proxies to the
       remote; teardown never attempts to stop the remote (entry stays protected).

## Tier 4 — UI click-through + Bionic (v1 lesson #4: headless ≠ UI-tested)

- [ ] Every menu item clicked once (production ships the AppleScript menu; quoting
      rule: command and each argument quoted separately; osascript harness passes).
- [ ] Bionic on the Windows laptop over LM Link: model visible, chat works,
      tool calls work. (Optional, user-present; follows the memory prevention rules.)

## Failure-injection drills (each replays a historical incident on purpose)

| Drill | Setup | Expected | Incident replayed |
|---|---|---|---|
| D-a | Kill the upstream server mid-session | `UPSTREAM_UNREACHABLE` naming the url + `fallback` hint; `status` says `DEGRADED:upstream` | Issue #2's 503, but diagnosable |
| D-b | `enable --url` to a dead port | Refusal; registry empty; no 8080 written | Issue #2's silent default |
| D-c | Switch Strata to a different model | `WRONG_MODEL` naming both models | Issue #2 clue 6 |
| D-d | Revoke/rotate the api key | Self-heal from newest run config, or `KEY_REJECTED` with repair | Key-rotation incident |
| D-e | Point an entry at an incomplete shard set's model | `SHARDS_INCOMPLETE` with missing shard numbers before any load | IQ3_XXS shard-2 |
| D-f | `kill` the headless server, leave the pid file | Next `start-server` cleans the stale pid automatically | Stale `.headless.pid` |
| D-g | Install 3.0 backend, then delete its bundled package dir | `doctor` FAILs with the missing path named; `serve` refuses with an actionable message (never a bare traceback, L7) | 2026-12-22 stale-extension landmine |
| D-h | From broken engine mode (D-a), run `fallback <key>` alone | Symlink mode live, `lms ls` shows the model, LM Studio loads it; run twice — second run is a no-op verdict | Rollback friction (C1/C2) |

## Exit criteria

- ENGINE-MODE-PLAN checklist B1–B9 and C1–C4 pass on this machine (A1–A8 belong to
  the 2.0 line and are mostly verified there already).
- D1–D3 hygiene: suite green under the mac interpreter; no private hostnames/LAN IPs
  in anything pushed (redaction verify); journal + TESTED rows committed with the work.
- Then update issue #2 with the results and close it (ENGINE-MODE-PLAN §6).