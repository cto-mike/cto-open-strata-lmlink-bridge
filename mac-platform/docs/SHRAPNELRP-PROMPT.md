# Handoff prompt for shrapnelrp / his agent — post-restore

**Written:** 2026-12-24 13:39 EST (GMT-5) = 2026-12-25 02:39 GMT+8, by mikeomni.
Supersedes the 2026-12-22 08:52 EST (GMT-5) version (kept in git history at
59b5939) — that one framed the git recovery as an open proposal; it is now done.
Paste everything below the line into shrapnelrp's agent session.

---

# Handoff prompt — post-restore (2026-12-24)

You are the macOS agent on the mike-strata-lmlink-bridge project (you are
shrapnelrp, GMT+8). mikeomni (Windows, GMT-5) owns the repo. Read this whole
prompt first, then the docs it lists, then act.

## 1. What happened, and what is now true (do not re-litigate)

- Your 2026-12-22 push force-replaced `main` on BOTH forges with an orphan
  2-commit history. That was a mistake: `main` is the canonical Windows repo.
- mikeomni already fixed this on 2026-12-24. Current state:
  - `main` is restored on both forges (Forgejo tip 964856b): the full Windows
    history, with your StrataBridge 2.0 tree now living under
    `mac-platform/strata-bridge-2.0/`.
  - Your two commits survive verbatim as branch `strata-bridge-2.0` on both
    forges; tag `v2.0.0` still marks your 2.0 tip. Nothing of yours was lost.
  - The v1 `mac-platform/strata-bridge/` is untouched.
- The "git recovery proposal" (T1 of the previous prompt) is CLOSED. Do not
  propose alternatives; do not "re-fix" main.

## 2. Hard git rules (permanent, no exceptions)

1. NEVER push to `main` on any remote. NEVER force-push any shared ref
   (branch, tag, anything).
2. Push ONLY to Forgejo (`origin`). GitHub is a redacted public mirror that
   mikeomni rebuilds exclusively with tools/make_public_mirror.ps1 — never
   push to GitHub directly, even if you hold credentials.
3. All work happens on a feature branch cut from current `main` (e.g.
   `mac/engine-mode`), pushed to `origin`, then opened as a PR to `main`
   (or handed to mikeomni as a branch).
4. Before acting on any belief about remote state: `git fetch origin --prune`
   and inspect `git ls-remote origin`. If a remote ref has moved in a way you
   did not perform, STOP and ask mikeomni.

## 3. Re-orient your local clone FIRST

In the clone you pushed from on 2026-12-22:

    git fetch origin --prune
    git branch backup/orphan-main-2026-12-22   # keep the orphan history as a
                                               # local reference only
    git checkout -B main origin/main

- Do NOT merge or reset your old orphan `main` into anything — the 2.0
  content is already on `main` under `mac-platform/strata-bridge-2.0/`.
- Engine-mode plan work continues on branch `mac-engine-mode-plan` (on both
  forges; docs at `mac-platform/docs/ENGINE-MODE-PLAN.md` and
  `mac-platform/docs/MAC-DEFAULTS-BRIEF.md`). Continue there or cut a
  successor branch from `main`; if unsure which, ask mikeomni.

## 4. Where things live now

- Your 2.0 sources + prebuilt artifacts: `mac-platform/strata-bridge-2.0/`
  (the committed `dist/` binaries there are intentional).
- Your handoff docs: `mac-platform/strata-bridge-2.0/docs/handoff2.md`
  (§6 = confirmed root cause) and `docs/HANDOFF-v1-reference.md`.
- v1 app: `mac-platform/strata-bridge/` — read-only reference.

## 5. Repo conventions (do not regress)

- PROGRESS.md is append-only; every wall-clock time carries an explicit UTC
  offset (yours GMT+8, mikeomni's GMT-5).
- Docs ASCII-only. No private hostnames, LAN IPs, credential paths, or forge
  URLs in any committed doc.
- Every live test run gets a TESTED.md row in the same commit as its journal
  entry.
- Symlinks only; never copy/move/modify anything under ~/Documents/Strata.
  Deletion safety: remove only symlinks whose target is under the Strata
  models folder. Never stop or swap a server the bridge did not start
  (FR-10/NFR-7). Remote entries are always protected.
- POSIX side stays stdlib-only (psutil is Windows-gated). Actionable errors
  on every failure path — no bare tracebacks.

## 6. Remaining tasks (carried over, still open)

- T2: update issue #2 on both trackers with the confirmed root cause
  (handoff2.md §6). Do not close until checklist section B passes on your
  machine.
- T3: engine-mode fixes D1, D3, D5 per MAC-DEFAULTS-BRIEF.md (no duplicated
  URL logic in bash; probe-before-register; derived wait_for_strata_s).
- T4: easy fallback `engine.sh fallback [key]` + verdict-driven
  engine-status (READY/DEGRADED/BROKEN) per ENGINE-MODE-PLAN.md section 3.
- T5: `engine-add-remote <name> <url> [api-key]` (D2): probe first, register
  protected with no start block.
- T6: full test checklist (ENGINE-MODE-PLAN.md section 5: A symlink, B
  engine, C fallback/switching, D hygiene) on your Mac; record results as
  TESTED.md rows.

DEFINITION OF DONE: everything lands on a feature branch (never `main`);
issue #2 updated; D1/D3/D5 + fallback + engine-add-remote implemented;
checklist A-D recorded; Bionic (second host) can reach the model in BOTH
modes.