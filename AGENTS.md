# AGENTS.md — working agreement for AI agents and sub-agents

Read [`PROGRESS.md`](PROGRESS.md) top-to-bottom before doing anything; its "Resume here"
section is authoritative. Its numbered rules block (time zones, TESTED.md rows, append-only
journal, side-topics) binds every agent working in this repo.

## SOP rules (added 2026-12-28, by user direction)

1. **Commit changes and produce relevant binaries when complete.** Never leave completed work
   uncommitted. If the change affects a shipped artifact, rebuild it as part of finishing
   (engine exe via `csc`, release zip via `tools/make_release.ps1`, mac dmg on the Mac side,
   etc.), then commit.
2. **Supervise sub-agents.** When submitting work to a sub-agent, explicitly ask it to report
   progress. If there is no response for about an hour, review whether the job completed or
   has stalled (check its output/job status) instead of waiting blindly.

## Pointers

- Forge: Forgejo (`origin`, `mikeomni/cto-open-strata-lmlink-bridge`) is canonical;
  GitHub (`github`, `cto-mike/cto-open-strata-lmlink-bridge`) is the redacted public mirror —
  re-run `tools/make_public_mirror.ps1` after changes.
- Live verification results go in [`TESTED.md`](TESTED.md) (newest first, explicit UTC offsets).
- Journal entries append to the Log in `PROGRESS.md`; full history in `archive/journal/`.
- Safety: never stop/restart the live Strata Desktop server serving active agent sessions
  (PROGRESS rule 4).