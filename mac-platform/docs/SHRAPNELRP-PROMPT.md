# Handoff prompt for shrapnelrp / his agent

**Written:** 2026-12-22 08:52 EST (GMT-5) = 2026-12-22 21:52 GMT+8, by mikeomni.
Paste everything below the line into shrapnelrp's agent session.

---

You are the macOS agent on the mike-strata-lmlink-bridge project (you are
shrapnelrp, GMT+8). mikeomni (Windows, GMT-5) has reviewed your StrataBridge
2.0 push and responded with a plan. Execute the following, in order.

CONTEXT — read first, in this order:
1. Branch `mac-engine-mode-plan` (pushed to both forges, commit 36430af):
   - mac-platform/docs/ENGINE-MODE-PLAN.md   <- the plan you are executing
   - mac-platform/docs/MAC-DEFAULTS-BRIEF.md <- D1-D8 root-cause review of the
     v1 engine-mode defaults, with file:line evidence
2. Your own docs/handoff2.md (§6: the confirmed root cause of the load
   failure) and mac-platform/MAC-FINDINGS.md.
3. PROGRESS.md "Resume here" (watch list; issue #2).

DECISIONS ALREADY MADE (do not re-litigate):
- Symlink-only mode is the sanctioned ROLLBACK and stays default-safe.
- Engine mode is NOT abandoned: it is the target, because it is the only
  path to the Windows-parity topology (model serving on a different host
  than the bridge) and it is 2-3x faster on the same host.
- The deliverable is "engine mode with an easy fallback": any engine-mode
  failure must be recoverable to working symlink mode with ONE command.

TASKS, in priority order:

T1. Git recovery proposal (answer before coding):
    Your 2026-12-22 push force-replaced shared `main` on BOTH forges with an
    orphan history (old tip was f3ba49e; history survives via tags
    v0.1.0-v0.5.x). mikeomni's proposal: restore canonical `main` to the old
    tip and move the StrataBridge 2.0 tree onto a branch (`stratabridge2`)
    or under mac-platform/. Reply with your agreement or counter-proposal.
    HARD RULE until resolved: no pushes to `main` on either forge, ever;
    all work lands on feature branches + PRs.

T2. Update issue #2 on both trackers with the confirmed root cause from
    your handoff2.md §6. Do not close it until test checklist section B
    passes on your machine.

T3. Implement the engine-mode fixes D1, D3, D5 (see MAC-DEFAULTS-BRIEF.md):
    - D1: cfg_json() must reuse the bundled bridge/ package's run-config /
      URL logic (url field, "://" hosts, 0.0.0.0 rewrite, trailing /v1 via
      normalize_url). No duplicated URL logic in bash.
    - D3: engine-enable must probe existing-url and config-port; when
      neither serves, fail with both candidates named — never register an
      unprobed url (the silent 127.0.0.1:8080 default is the incident that
      caused this whole rollback).
    - D5: derive wait_for_strata_s = max(600, engine_ready_s*3//2 + 120)
      from the run config and write it into bridge.json.

T4. Build the easy fallback (ENGINE-MODE-PLAN.md section 3):
    - `engine.sh fallback [key]`: engine teardown (unload entries, hand GGUF
      engine back to the llama.cpp fallback) + symlink bring-up, in one
      idempotent command, ending with a verdict block.
    - Verdict-driven engine-status: READY / DEGRADED (engine-selection or
      upstream) / BROKEN, each with the exact next command; repair lines
      must use the INSTALLED backend version, never a hardcoded one.
    - Shared failure-class vocabulary in every message: upstream not
      reachable / wrong model served / api key rejected / shard set
      incomplete / engine selection reset.

T5. Add `engine-add-remote <name> <url> [api-key]` (D2): probe first via
    bridge.wizard.probe_server, register the entry protected with NO start
    block, optional serves/props. This is the split-host parity feature.

T6. Run the full test checklist (ENGINE-MODE-PLAN.md section 5: A symlink,
    B engine, C fallback/switching, D hygiene) on your Mac. Record every
    live result as a TESTED.md row (model + platform) in the same commit.

RULES THAT DO NOT REGRESS:
- Symlinks only; never copy/move/modify anything under ~/Documents/Strata.
- Deletion safety: remove only symlinks whose target is under the Strata
  models folder. Never stop or swap a server the bridge did not start
  (FR-10/NFR-7); remote entries are always protected.
- The two modes must never require manual cleanup of each other after a
  fallback.
- Actionable errors on every failure path — no bare tracebacks.
- The POSIX side stays stdlib-only (psutil is Windows-gated).
- Docs: ASCII-only; no private hostnames, LAN IPs, or credential paths
  (public mirror); every wall-clock time carries an explicit UTC offset
  (yours: GMT+8); PROGRESS.md is append-only.

DEFINITION OF DONE:
- T1 answered; issue #2 updated; D1/D3/D5 + fallback + engine-add-remote
  implemented on a branch; checklist A-D results recorded in TESTED.md;
  Bionic (second host) can reach the model in BOTH modes.