# Journal archive — Set 2: mirror prep & Phase 5 review (2026-12-13 → 2026-12-14)
> Moved verbatim out of PROGRESS.md on 2026-12-18 to keep the working journal small. Append-only history: do not edit entries here.

### 2026-12-13 01:28 — Mirror prep: secret scrub done; redaction pipeline built + dry-run verified

User decisions: (a) do checklist #1 (secret scrub) and #2 (PROGRESS/Forgejo exposure); (b) the
Forgejo URL must NOT be public on the GitHub copy — knowledge of the instance is for the main
developer/testers only; (c) asked how to keep the GitHub repo read-only.

**#1 Secret scrub — DONE, clean.** Scanned the working tree and full history (`git log -p --all`)
for key-like patterns (`sk-`, `ghp_`, `github_pat_`, `AKIA`, PEM headers, `password=`, Bearer
tokens): zero real secrets. Only hit was a false positive — "ri**sk-register** updates" in
PROGRESS.md matches `sk-[A-Za-z0-9]{8,}`. The one real finding: every commit's identity is
`[redacted-account] <[redacted-account]@[redacted-domain]>` (the private Forgejo account) — handled by the mailmap below.

**#2 Redaction pipeline — BUILT, dry-run verified.** New tooling (committed):

- `tools/redact.rules` — literal replacements across ALL history (content + commit messages):
  the three Forgejo URL forms -> `[private-repo-url]`; bare host -> `[private-forgejo-host]`;
  `[redacted-account]` -> `[redacted-account]`; `[redacted-domain]` -> `[redacted-domain]`.
- `tools/redact.mailmap` — remaps the sole history identity to
  `cto-mike <cto-mike@users.noreply.github.com>` (neutral placeholder; edit the left-hand side
  for a different public identity). Syntax per gitmailmap: `Proper Name <proper@x> <commit@y>`.
- `tools/make_public_mirror.ps1` — clones the committed state to temp, runs git-filter-repo
  (rules + messages + mailmap), EXCLUDES the mirror tooling itself from the copy (path-glob +
  --invert-paths), then VERIFIES that none of the four private tokens (host, account, domain —
  exact rules in `tools/redact.rules`) appear anywhere in content, messages or identities — and
  only then `git push github --mirror` (or stops with
  `-DryRun`). Idempotent: every run re-clones and re-redacts. git-filter-repo 2.47.0 installed
  in `.venv` via uv (`uv pip install git-filter-repo --python .venv\Scripts\python.exe`).

**Dry-run result (01:28):** clean — no private host/account/domain token anywhere in
the rewritten history (content, messages, identities); all authors show as
`cto-mike <cto-mike@users.noreply.github.com>`; PROGRESS/CHANGELOG/brief URLs render as
`[private-repo-url]`. (Two earlier iterations fixed: mailmap syntax per the gitmailmap spec,
and the script's own pattern-strings no longer leaking because the tooling is excluded.)

**Decisions / notes:**

- The word "Forgejo" stays in public docs (generic tool name — what is redacted is the
  instance's URL, host, account and identities). If the user wants even the word gone, add a
  rule.
- PROGRESS.md machine paths/ports/pids remain in the mirror (they ship in the release zip
  anyway). To exclude the file entirely: add `--path-glob PROGRESS.md --invert-paths` to the
  filter call.
- GitHub read-only: no explicit switch — owner-only repo with no collaborators is effectively
  read-only (visitors can clone/fork only); harden via Settings -> General -> Features ->
  uncheck Issues/Wikis/Discussions. Forks remain possible (GitHub-wide) but grant no write
  access to the original. The mirror push is `--mirror` (force-sync), so manual GitHub edits
  would be overwritten — keep GitHub hands-off.

**Next action:** user creates the empty GitHub repo `cto-mike/cto-open-strata-lmlink-bridge` ->
run `tools\make_public_mirror.ps1 -GithubUrl <url>` (no `-DryRun`) -> confirm on GitHub ->
one flip commit (README mirror line + CHANGELOG note + journal entry).

### 2026-12-14 07:28 — Phase 5 review: shrapnelrp's mac-platform/ delivery + cross-host verification

Pulled `e1fd542` ("mac-platform: add StrataBridge app, bridge spec, and compiled Mac
findings") — pushed straight to main by shrapnelrp (author `shrapnelrp <shrapnelrp@localhost>`),
19 files, +1539 lines, no conflicts. **73 tests still green** (the subtree is shell/AppleScript,
not Python).

**What landed** (self-contained `mac-platform/` subtree):

- `strata-bridge/` — **StrataBridge**: bash engine (`engine.sh`: scan/list/status/enable/
  disable/select/uninstall) + osascript menu app + `build.sh`; prebuilt `.app`/`.dmg` in
  `dist/` (new `.gitignore` exception, mirroring the engine-exe binary policy). Symlinks
  Strata's split GGUF shards + `mmproj` into `~/.lmstudio/models/strata-bridge/<family>/`;
  Strata-internal artifacts (`trunk40.gguf`, `.strata`, expert profiles, runtime dirs) are
  blocklisted; eligibility = complete shard set + `.done` markers + GGUF magic.
- `MAC-FINDINGS.md` — the compiled platform record: M3/24 GB, macOS 26.7.3, Strata 0.2.29,
  LM Studio 0.4.31+1 (survived a mid-project auto-update), key paths, file classification of
  the 73 GB qwen4-35b-a3b folder, verified enable/disable/uninstall results, constraints,
  lessons learned.
- `docs/strata-lmstudio-bridge-spec.md` + `strata-bridge/HANDOFF.md` — original design spec
  and the full build handoff (phased workflow, toolchain pivot, instructions).

**Architecture note — divergence from the Phase 5 brief, and why it is fine:** the brief
(`docs/PHASE5-BRIEF.md`) envisioned porting the engine-protocol bridge (C# engine, shim,
signals) to macOS. The delivered solution instead *registers* Strata's files into LM Studio's
library and lets **LM Studio's own engine** serve — because LM Link only exposes
LM Studio-indexed models, the bridge would add a second inference path for nothing. Result:
zero-copy, zero-resident-process (applet runs nothing until the menu opens), no toolchain
needed (osacompile/codesign/hdiutil only). The engine-protocol port is no longer required for
this use case; keep it as an optional backlog item only if a future need appears (e.g. Strata
serving on a *different* Mac than LM Studio — that would be a Phase 4b-style topology).

**Cross-host verification (user-reported, 2026-12-13/14 session):** Windows 11 PC running
**Bionic** → Wi-Fi → **MacBook Air M3 24 GB** with LM Studio + Strata: **Qwen4 35B
UD-Q4_K_XL ran through LM Link.** This closes the one item MAC-FINDINGS §6 had left open
("Bionic actually selecting the model over LM Link" — needs the Windows laptop).

**Performance observations (same session, for the record):**

- First attempt felt slow: a request sat at ~12% processing for several minutes. Cause
  identified live: the *previous* Bionic chat (app-creation task) was still active, so the
  model was also resident in Strata — 21.7/24 GB RAM used, experts a little over half of
  VRAM, swapping. Nothing in the red on the Mac's monitors.
- Q4_K_XL on 24 GB: moments of ~15 tok/s but not consistent — the model simply does not fit
  comfortably; mmap/swap-backed behavior expected (MAC-FINDINGS §8 already flagged RAM as the
  real budget).
- IQ3_XXS downloaded and loaded successfully: **up to ~22 tok/s** observed.
- Guidance for this hardware: prefer smaller quants (Q3_K_M / IQ4_XS / IQ3_XXS class); never
  run the same model in Strata and Bionic simultaneously; close stale chats before a heavy
  request.

**Hygiene checks on the new commit:** no private strings (Forgejo URL/host/account/domain)
anywhere in `mac-platform/` — tree scan clean; shrapnelrp used a throwaway askpass for the
push (lesson #6 in MAC-FINDINGS). New identity `shrapnelrp <shrapnelrp@localhost>` noted —
added to `tools/redact.mailmap` (-> GitHub noreply form) so the public mirror stays uniform.

**Docs organized (this commit):** README Status rewritten to current state + macOS quick-start
pointer; PLAN.md Phase 5 marked complete with the delivered approach; CHANGELOG [Unreleased]
gained the mac-platform entry + cross-host verification + perf notes; PROGRESS Resume-here
updated (above).

**Next action:** OQ-5/7/8 follow-ups; Phase 4b when a second machine is available *for the
bridge topology*; GitHub mirror (waiting on repo creation); optional: a short `docs/` page
turning the perf observations above into model-choice guidance for small-RAM Macs.
