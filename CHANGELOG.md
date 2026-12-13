# Changelog

*Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.*

All notable changes to this project are documented in this file. This is the user-facing
history; the full step-by-step build record (findings, decisions, journal entries) lives in
[`PROGRESS.md`](PROGRESS.md), requirements in [`SPEC.md`](SPEC.md), and the phase plan in
[`PLAN.md`](PLAN.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Work after the v0.1.0 tag (2026-12-12).

### Added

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

### Changed

- Cold-load tunings (Phase 3): `wait_for_strata_s` derived from Strata's own measured cold load
  (`engine_ready_s` x 1.5, floor 600 s); bounded swap-lock wait (`lock_timeout_s`, default
  300 s); `strata-bridge.log` rotates past 5 MiB.

### Fixed

- Windows start recipe passed a bare `--host` before `--port`, so argparse consumed `--port` and
  managed launches died before binding; now passes `--host 127.0.0.1`.
- `bridge.json` loading is BOM-tolerant (`utf-8-sig`); JSON writes are BOM-free.

### Verified

- Phase 4a / AC-8: same-machine protected dry-run closed with proof (Strata log + canary); the
  live protected server (pid 11872, port 18500) was never stopped, restarted or swapped.
- OQ-9: full Windows lifecycle proven live on a spare Strata instance — managed start, hard-kill
  orphan reuse, alias swap, protected-port refusal (refusal fires before any stop).

### Notes

- Forgejo repo transferred from `[redacted-account]` to `mikeomni`. Canonical URL:
  [private-repo-url]
  (the old `[redacted-account]` URL returns a 301 that git does not follow — use the new URL).
- Planned (not yet live): a public GitHub mirror at
  https://github.com/cto-mike/cto-open-strata-lmlink-bridge. The mirror copy is fully redacted
  — private remote URLs, host, account name and commit identities are replaced across all
  history, and the mirror tooling itself is excluded — by `tools/make_public_mirror.ps1`; a
  secret scrub of tree + history came back clean. When it goes live the README will carry the
  mirror link; development stays on the Forgejo remote.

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