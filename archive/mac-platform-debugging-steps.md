# Archive — mac-platform debugging-steps (resolved incident)
> Moved verbatim out of mac-platform/strata-bridge/ on 2026-12-18 to keep working docs small. Append-only history.

# Debugging Steps — LM Studio / StrataBridge showing stale model (Q4_K_XL instead of IQ3_XXS)

**Date:** 2026-12-15 · **Status:** Diagnosis complete — file-level question fully
resolved (IQ3_XXS part 2 proven byte-identical to the local Q4_K_XL part 2; hybrid
set staged & indexed ✅). **Hybrid load test PASSED** (13:17–13:20, see Phase 1
addendum). **Phase 2 engine fix DONE** (variant keys, clear-before-link, compat
sets, status honesty, resync; rebuilt + re-tested). **UI quoting bug fixed**
(18:30 — "Choose active model…" returned *Unknown command*; see addendum).
Phase 3 GUI/Bionic checks remain.
**Symptom:** After switching the active model in Strata from
`Qwen4-35B-A3B-UD-Q4_K_XL` to `Qwen4-35B-A3B-UD-IQ3_XXS`:

1. LM Studio still lists the Q4_K_XL model (37.14 GB).
2. StrataBridge's model list ("Re-scan now" / "Choose active model…") never showed
   IQ3_XXS at all.

---

## 1. How StrataBridge works (recap from project docs)

Sources studied: `README.md`, `HANDOFF.md`, `strata-lmstudio-bridge-spec.md`,
`engine.sh`, `main.applescript`, `build.sh`.

- Strata stores models as split GGUF sets in `~/Documents/Strata/Models/<family>/`.
- LM Studio only indexes `~/.lmstudio/models/**`, so the app creates **symlinks**
  from `~/.lmstudio/models/strata-bridge/<family>/` into Strata's files.
- **Eligibility rule** (`scan()` in `engine.sh`): a model is listed only when its
  split set is *complete* — every `-000NN-of-000MM.gguf` shard present, each with a
  `.done` marker and valid `GGUF` magic. `trunk*` / `expert-profile*` GGUFs are
  blocklisted as Strata-internal.
- **Manual by design:** the bridge has no watcher/daemon. It only changes when the
  user clicks a menu item or runs `engine.sh`. State lives in
  `~/Library/Application Support/StrataBridge/state` (`enabled=`, `selected=`).
- Known limitation already documented in HANDOFF §6: *"No auto-refresh hook"* —
  after Enable, an open LM Studio needs a manual list refresh.

## 2. Investigation steps (all read-only)

| # | Step | Command / action | Result |
|---|------|------------------|--------|
| 1 | Read project docs | `README.md`, `HANDOFF.md`, spec, `engine.sh`, `main.applescript` | Mechanism + eligibility rules understood (see §1) |
| 2 | Inspect Strata model folder | `ls -la ~/Documents/Strata/Models/qwen4-35b-a3b/` | **Q4_K_XL set complete** (shards 1+2, `.done` both). **IQ3_XXS set incomplete: only shard `00001-of-00002` exists** (+ `.done`); shard `00002-of-00002` absent. Also present: `trunk40-UD-IQ3_XXS.gguf` (16.7 GB) + `.prepared.json`, `trunk40.gguf` (Q4_K_XL-era trunk), shared `mmproj-BF16.gguf` |
| 3 | Check bridge state | `cat ~/Library/Application Support/StrataBridge/state` | `enabled=1`, `selected=qwen4-35b-a3b` (family-level only, no variant recorded) |
| 4 | Inspect live symlinks | `ls -la ~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/` | 3 symlinks, all → **Q4_K_XL** shards + mmproj |
| 5 | Run engine scan/list/status | `bash engine.sh scan && bash engine.sh list` | Exactly one eligible model: `ELIGIBLE\|qwen4-35b-a3b\|Qwen4-35B-A3B-UD-Q4_K_XL\|2\|36239364384\|1`. **IQ3_XXS not eligible** → correctly invisible to the UI |
| 6 | Check LM Studio's view | `~/.lmstudio/bin/lms ls --llm` | `qwen4-35b-a3b … 37.14 GB Local` — matches Q4_K_XL (24.7 GB + 11.5 GB shards) |
| 7 | Check packs folder | `ls ~/Documents/Strata/packs/` | Both variants prepared: `qwen4-35b-a3b-ud-q4_k_xl` (Dec 13) and `qwen4-35b-a3b-ud-iq3_xxs` (Dec 14 17:45), each with `dense.bin`, tokenizer, `index.txt`, `.strata-prepared.json` |
| 8 | Search for missing shard / partial downloads | `find` for `*IQ3*` and `*00002*` across `~/Documents/Strata`, `~/.lmstudio`, temp folders | **No shard 2, no partial file, nothing pending anywhere.** Disk has 270 GiB free — not a space issue |
| 9 | Check what Strata is actually running | `pgrep -lf -i strata` | Strata is live and its `strata-vision` engine runs with `--model …/trunk40-UD-IQ3_XXS.gguf` → **Strata considers IQ3_XXS installed and loads it from the internal `trunk*` artifact**, not from the public split set |
| 10 | Try to read split count from GGUF metadata | `strings` on first 1 MB of each shard-1 | No `general.file_count` key → cannot confirm from the file whether a 2nd shard was ever expected |

## 3. Root cause

**Primary — why LM Studio still shows Q4_K_XL:**
The bridge is a manual, stateful symlink mechanism with **no awareness of Strata's
internal model switching**. Switching models inside Strata does not touch
`~/.lmstudio/models/strata-bridge/`, which still contains the Q4_K_XL symlinks.
LM Studio simply indexes what is on disk. This is by design (HANDOFF §4.7
"Manual by design"), not a malfunction — but it means the bridge is stale until
the user toggles it again.

**Primary — why StrataBridge never lists IQ3_XXS:**
`scan()` requires the **complete** split set. IQ3_XXS has only shard
`00001-of-00002` on disk (shard 2 was never written and no download is in
progress), so the set fails eligibility and the model is invisible to every UI
path (`list`, `status`, "Choose active model…"). Meanwhile Strata itself loads
the model fine — from the internal `trunk40-UD-IQ3_XXS.gguf` artifact, which the
engine deliberately blocklists (`trunk*` rule, per spec: no support for
Strata-proprietary internals).

**Net effect:** the model Strata actually loads (IQ3_XXS via trunk artifact) is
exactly the one the bridge can't see, while the bridge keeps serving the old
variant's files.

**Secondary defects found along the way (must fix for a real solution):**

1. **Variant blindness.** Both variants live in the same family folder
   `qwen4-35b-a3b`. State stores only `selected=<family>`; `do_link()` takes
   `head -n 1` of that family's eligible lines; the "Choose active model…" UI
   discards everything after the first `" - "` and keeps only the family. Even
   with two eligible variants, the user cannot choose between them — the engine
   silently picks the alphabetically-first prefix.
2. **Stale-symlink mixing.** `do_link()` never clears the family folder before
   linking. Enabling variant B after variant A leaves A's symlinks in place
   alongside B's → LM Studio sees a mixed/ambiguous set in one directory.
3. **No re-sync after Strata changes.** No FSEvents/watcher (the spec's
   requirement #3 mentioned FSEvents; the shipped app is fully manual), so even a
   correctly-configured bridge drifts out of date silently.

## 4. Action plan

### Phase 0 — IQ3_XXS file situation — RESOLVED (2026-12-15)
- Strata shows IQ3_XXS as installed and serves it (case b): its engine runs from
  `trunk40-UD-IQ3_XXS.gguf` + pack, borrowing `…Q4_K_XL-00002-of-00002.gguf` as
  `--ple-gguf`.
- Upstream check (`unsloth/Qwen4-35B-A3B-GGUF` on Hugging Face): IQ3_XXS **does**
  have a part 2 (`…-00002-of-00002.gguf`, 11,520,258,240 B) — but its LFS object
  id is **identical to Q4_K_XL's part 2** (`419b9385…dc4b4`): both variants share
  one byte-identical file for the per-layer-embedding (PLE) table. Strata's
  downloader never fetched it because its native runtime reuses the Q4_K_XL copy.
  **Not a bug — nothing to report.** Consequence: Strata will never materialize a
  separate IQ3_XXS part 2; the bridge must handle the shared-file case.

### Phase 1 — Prove whether IQ3_XXS can be served from the files present (reversible test)
- [x] `bash engine.sh disable` → "Removed 3 bridge symlink(s). Strata files were
      not touched." (ran 09:27 local)
- [x] Manually staged the test links: `Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf`
      + `mmproj-BF16.gguf` symlinked into `~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/`
      (targets verified resolvable via `ls -lL`: 17.2 GB + 0.9 GB).
- [x] **Indexing result: SUCCESS.** `lms ls --json` shows `qwen4-35b-a3b` at path
      `strata-bridge/qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf`,
      quantization `IQ3_XXS (3 bits)`, `vision: true`, `maxContextLength: 1048576`,
      size 18,117,785,952 B (= shard 1 + mmproj). Table view
      (`lms ls --llm`) followed ~4 min later: `qwen4-35b-a3b … 18.12 GB` (was
      37.14 GB Q4_K_XL). The running LM Studio app **re-indexed automatically**
      within minutes — no GUI refresh needed (answers open question #3).
- [x] **Load test (single-shard staging): FAILED — as expected in hindsight.**
      `lms load qwen4-35b-a3b --ttl 120` reached ~7% then:
      `llama_model_loader: failed to load GGUF split from
      …IQ3_XXS-00002-of-00002.gguf` — the loader derives part 2's filename from
      part 1, and the file does not exist. `lms ps` afterwards: nothing loaded.
      No memory was committed.
- [x] Cleanup/re-link: `engine.sh disable` → `enable` restored the working
      Q4_K_XL state (3 symlinks; `enabled=1 selected=qwen4-35b-a3b`;
      `lms ls --llm` → 37.14 GB). Bionic's path intact.
- [x] Hybrid set staged & indexed: see Phase 1 results below.
- [x] **Hybrid load test: PASSED (2026-12-15 13:17:31 → 13:18:15, 44 s)** —
      `lms load qwen4-35b-a3b@iq3_xxs` with a 2-min TTL. Both splits resolved
      (part 2 via the byte-identical Q4_K_XL symlink), mmproj loaded,
      "model loaded" + listening on 127.0.0.1:60399. TTL expired 13:20:16 and
      LM Studio unloaded cleanly. No inference was run. Evidence:
      `~/.lmstudio/server-logs/2026-12/2026-12-15.1.log`.

**Phase 1 results (2026-12-15) — definitive:**
- Indexing with part 1 alone works (LM Studio reads part 1's metadata and lists
  the model), but **loading fails**: the split loader requires the sibling part 2.
- The *single-shard theory is refuted*. GGUF-level parse of every file:
  - Part 1 files (both variants): 911 tensors; metadata `split.count=2`,
    `split.no=0`, `split.tensors.count=912`.
  - Part 2 files (both variants): exactly **1 tensor** —
    `per_layer_token_embd.weight` `[128, 160003584]`, type Q3_K — plus
    `split.count=2`, `split.no=1`. This is the "PLE" table Strata logs
    ("PLE on, table 160003584 rows").
  - Q4_K_XL: 911 + 1 = 912 tensors ✓ complete. IQ3_XXS: 911 + **missing** ✗.
- Upstream hash proof — the missing piece is already on disk:

  | file | sha256 / LFS oid |
  |---|---|
  | local `…Q4_K_XL-00002-of-00002.gguf` (from `.done`, re-verified) | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |
  | upstream `UD-IQ3_XXS/…-00002-of-00002.gguf` (LFS oid) | same |
  | upstream `UD-Q4_K_XL/…-00002-of-00002.gguf` (LFS oid) | same |

  Git-LFS oids *are* content sha256 → the local Q4_K_XL part 2 **is** the real
  IQ3_XXS part 2, byte-identical. Strata's `--ple-gguf` borrowing is legitimate
  content deduplication, not a workaround. The strict complete-set eligibility
  rule was right all along; what was missing is a way to serve the shared file.
- **Hybrid set staged** at `~/.lmstudio/models/strata-bridge-hybrid-test/qwen4-35b-a3b/`:
  `…IQ3_XXS-00001-of-00002.gguf` → real part 1;
  `…IQ3_XXS-00002-of-00002.gguf` → Q4_K_XL part 2 (byte-identical substitute);
  `mmproj-BF16.gguf`. All targets verified resolvable (17.2 + 11.5 + 0.9 GB).
  Working bridge folder untouched (Q4_K_XL still linked for Bionic).
- **Indexing result: SUCCESS.** `lms ls --llm` now shows
  `qwen4-35b-a3b@iq3_xxs … 29.64 GB` alongside `@q4_k_xl … 37.14 GB` — LM Studio
  accepts the hybrid as a complete 2-part model (and distinguishes variants with
  `@` keys — useful for Phase 2).
- Memory snapshot before the (pending) hybrid load test: Strata engine RSS
  ≈ 10.6 GB; wired ≈ 16.7 GB of 24 GB; free ≈ 0.1 GB; inactive ≈ 2.7 GB. A full
  IQ3_XXS load maps 29.6 GB — heavier than anything loaded here so far.

### Phase 1 addendum (2026-12-15 ~14:00) — the stall, dissected

**What actually happened (from `server-logs/2026-12/2026-12-15.1.log` + `main.log`):**
- 13:17:31 `lms load qwen4-35b-a3b@iq3_xxs` starts (hybrid set, 128K context,
  4 slots, 18 offload layers; LM Studio's own estimate: 14.9 GB).
- 13:18:15 **"model loaded"** — 44 s. Both splits + mmproj resolved. The compat
  (hybrid) set is loadable; Phase 1's last unknown is answered.
- 13:18:17 last CLI activity (`listLoaded`, `getLoadConfig`, `getInstanceProcessingState`).
- 13:20:16 TTL expires → clean auto-unload. `lms ps` now: nothing loaded.
- **No inference/generation was ever requested**, and this file was never updated
  with the result. The agent session went silent after ~13:18 — the stall was on
  the agent/host side, *not* in LM Studio or the loader.

**Most likely stall mechanism — memory contention with the agent's own runtime:**
The agent runs on this same 24 GB machine via the local Strata engine
(`shapes/q4_lite`, RSS grew 10.6 → 12.7 GB across the test window; wired ≈ 17.7 GB;
swap 3.6 GB used). Adding a ~15 GB load (29.6 GB mapped, most of it CPU-resident
at 18 offload layers) pushed the machine into heavy pressure/swap-thrash, which
starved the agent's own inference and froze the in-flight turn. The short TTL was
the one safeguard that worked — it released the model at 13:20:16 with no
intervention, and the machine recovered on its own.

**Prevention rules for any future live-load / live-inference test here:**
1. **Pre-check before loading:** `lms ps` empty; `memory_pressure` free ≥ 25%;
   record Strata engine RSS. Unload/pause whatever can be paused first.
2. **Shrink the footprint:** load with a small context (`--context-length 8192`)
   and 1 slot — never LM Studio's 128K × 4-slot default (~1.5 GB KV extra).
3. **Never block a turn on the test:** run `lms load` as a background job writing
   to a log file with a hard timeout; poll `lms ps` between polls instead of
   waiting inline. A stalled command must never be able to freeze the session.
4. **Watchdog:** sample `vm_stat` / `sysctl vm.swapusage` every ~10 s during the
   test; abort (`lms unload <model>`) if free memory < 2% or swap grows sharply.
5. **Keep the short `--ttl`** (e.g. 120 s) on every test load — it is the
   automatic safety valve that makes an overrun self-healing.
6. **Document each result immediately** after the test completes, before any
   follow-up step (especially before any inference smoke test). A result that is
   not written down is lost when a session stalls.
7. **Optionally defer the generation smoke test** to Phase 3 with Strata idle or
   with the user present; the loadability question it would answer is already
   settled by the successful load.

### Phase 2 — Fix the engine (the real resolution) — DONE 2026-12-15 ~15:17
- [x] **Variant-aware model keys:** models are now `family/prefix` keys; state
      stores `selected=qwen4-35b-a3b/<prefix>` (full key). `list` emits
      `<key> - <details>` (key first, no spaces → UI recovers it by splitting on
      the first `" - "`); the AppleScript flow passes the full key to `select`.
      Bare family/prefix args accepted only when unambiguous (family-only now
      errors with the variant list instead of silently picking one); legacy
      family-only state still resolves when a family has one variant.
- [x] **Clear-before-link:** `do_link()` calls `clear_links()` first — removes
      only `-L` symlinks whose targets are under `~/Documents/Strata/Models`
      (same rule as `disable`). Verified: switching variants leaves ONLY the
      new variant's 3 symlinks.
- [x] **Eligibility + compat sets:** strict complete-set rule kept, extended with
      a `COMPAT_TABLE` in `engine.sh`: a missing part may be served from another
      set's file only when the supplier's `.done` sha256 equals the recorded,
      upstream-verified hash (entry: IQ3_XXS part 2 ← Q4_K_XL part 2,
      `419b9385…dc4b4`; supplier hash re-checked at every scan). Compat links
      are flagged (`COMPAT: part 2 from …`) in `list`/`status` and counted in
      the compat message on enable.
- [x] **Status honesty:** `status` flags `[MISSING TARGET]` (dangling) and
      `[NOT FROM SELECTED MODEL]` (foreign-variant links; compat suppliers
      excepted). Both paths tested live with temporary test links.
- [x] **"Re-scan & re-link now"** added: `engine.sh resync` + menu item.
- [x] **Rebuild + headless end-to-end re-test** (all passed):
      `select <family>` (ambiguous) → clean error listing both variants;
      `select …/IQ3_XXS` → only IQ3_XXS symlinks (part 2 → Q4_K_XL supplier);
      `select Qwen4-35B-A3B-UD-Q4_K_XL` (bare prefix) → only Q4_K_XL symlinks;
      `resync` re-links; `disable → enable` cycle → 3 Q4_K_XL symlinks,
      `lms ls` → `qwen4-35b-a3b … 37.14 GB`. `build.sh` OK; bundled engine
      verified identical to source.
- [x] **README.md + HANDOFF.md updated** (variant keys, compat table, status
      honesty, resync; "No auto-refresh hook" downgraded — re-index observed
      automatic within ~4 min; shared-shard dedup documented).
- Cleanup: Phase 1's `strata-bridge-hybrid-test/` symlink folder removed
  (superseded by the sanctioned compat mechanism); `lms ls` now shows a single
  `qwen4-35b-a3b` entry again.
- **State at Phase 2 close:** bridge ON, Q4_K_XL selected (Bionic's working
  state restored). *Later updated (see addendum):* user selected IQ3_XXS via
  the app once the UI bug was fixed; current state is
  `selected=qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS` with the compat link
  active.

### Phase 3 — Verify end-to-end and document
- [x] Indexing verified headlessly (`lms ls`): hybrid/IQ3_XXS set indexes at
      29.64 GB and load succeeded in Phase 1; Q4_K_XL state re-verified after
      the switch-back. Remaining: confirm in the LM Studio **GUI** model card.
- [ ] Bionic on the Windows laptop sees the chosen model over LM Link (needs
      the Windows laptop; switch to IQ3_XXS first if that's the goal).
- [ ] Optional inference smoke test on the loaded IQ3_XXS model — follow the
      Phase 1 addendum prevention rules (small context, background job, TTL,
      watchdog) or do it with Strata idle / the user present.
- [x] Outcomes appended to this file (trail complete).

### Addendum (2026-12-15 ~18:30) — "Choose active model…" → *Error (code 1): Unknown command*

**Report:** selecting the IQ3_XXS variant in the app's "Choose active model…"
dialog showed `ERROR (code 1): Unknown command`.

**Root cause (pre-existing, not a Phase 2 regression):** `main.applescript`'s
`runEngine` built its shell line as
`"/bin/bash " & quoted form of enginePath & " " & quoted form of arg` with
`arg = "select " & modelKey`. `quoted form` wraps the **whole combined string**
in single quotes, so bash received it as ONE argument:
`$1 = "select qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS"`. The engine's dispatcher
then matched no known command and answered `Unknown command: select …` (exit
1), which AppleScript surfaced as *Error (code 1)*. Reproduced headlessly:

```
$ /bin/bash engine.sh 'select qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS'
Unknown command: select qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS   # exit 1
$ /bin/bash engine.sh select 'qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS'
Linked 3 file(s) …                                                # works
```

The same pattern existed in the original build, so the UI `select` path was
broken from day one — it was simply never exercised (state had always been set
via CLI; HANDOFF's own lesson "test the UI path end-to-end" applies). No state
or symlinks were corrupted by the failed clicks: the engine rejected the
command before touching anything.

**Fix (applied + rebuilt):** `runEngine(enginePath, cmd, argStr)` now quotes the
command and its argument **separately** (`quoted form of cmd` + `quoted form of
argStr`); all call sites updated (`select` passes the key as the second
argument; no-arg commands pass `""`). `./build.sh` rebuilt app + dmg; bundled
engine verified identical to source.

**Verification:** a test harness replicating the fixed handler (list → parse
key → select, against the *bundled* engine) ran the full chooseModel flow
successfully: `Linked 3 file(s) for "…/IQ3_XXS" … compat substitution active`,
state = `selected=qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS`, 3 symlinks in place.
The running app instance was restarted onto the fixed build.

**Recommendations:**
1. **Restart discipline:** the app loads its script at launch — after any
   `build.sh`, quit and relaunch StrataBridge (the old instance keeps the old
   code in memory). Done for this fix; noted for future rebuilds.
2. **Test the GUI path, not just the CLI:** headless `engine.sh` tests passed
   while the UI path was broken. Any future engine command change should be
   followed by one real click-through of the affected menu item (or an
   osascript harness mirroring the handler, as done here).
3. Current state is **IQ3_XXS active with the compat link** (the user's
   intended selection). Bionic will see IQ3_XXS after LM Studio's next auto
   re-index (~4 min); Phase 3's Bionic-over-LM-Link check can now proceed.
4. If a future engine command ever needs multi-word arguments, keep the
   "quote each word separately" rule in `runEngine` — never quote a combined
   command string.

## 5. Open questions

1. ~~Will Strata ever write `…IQ3_XXS-00002-of-00002.gguf`?~~ **Answered:** the
   part exists upstream but is the *same LFS object* as Q4_K_XL's part 2; Strata's
   downloader will never fetch a duplicate — it reuses the Q4_K_XL copy at
   runtime. See Phase 1 results (hash table).
2. Is `trunk40-UD-IQ3_XXS.gguf` loadable by LM Studio at all? It has valid GGUF
   magic but is a Strata-internal artifact (spec explicitly excludes it; it may
   need pack-side companions like `dense.bin`/MTP). **Do not link it** without
   an explicit compatibility test — current rule stays: blocklist `trunk*`.
3. ~~Does LM Studio auto-refresh its model list?~~ **Answered:** observed
   automatically — after staging test links, the running app re-indexed within
   ~4 minutes with no manual refresh (and again minutes later for the hybrid
   set). The "next steps" text can say a brief wait usually suffices.

## 6. Safety rules that must not regress (from HANDOFF §4)

- Symlinks only — never copy/move/modify files under `~/Documents/Strata`.
- Only remove entries that are symlinks pointing inside `~/Documents/Strata/Models`.
- Never link half-finished Strata downloads (that's why strict eligibility exists).
- Keep everything under the namespaced `~/.lmstudio/models/strata-bridge/` folder.

---
*Investigated by: assistant session, 2026-12-15. All findings above were
reproduced live on this machine; commands in §2 are re-runnable as-is.*