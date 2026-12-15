# Mac Platform Findings — Strata ⇄ LM Studio ⇄ Bionic Bridge

**Compiled:** 2026-12-14 · **Machine:** the build/test host for the StrataBridge project
**Scope:** everything observed, measured, or verified on this Mac during the project.
Companion docs: `docs/strata-lmstudio-bridge-spec.md` (design), `strata-bridge/HANDOFF.md` (build log).

---

## 1. Host hardware & OS

| Item | Value |
|---|---|
| Model | MacBook, `Mac15,12`, Apple **M3** (arm64) |
| Memory | **24 GB** unified |
| OS | **macOS 26.7.3** (build 25G342) |
| Disk | 460 GB total, ~269 GB free at time of writing |
| Disk layout | Strata models on the same APFS volume as LM Studio's library → symlinks and hardlinks both viable |

## 2. Software inventory (versions observed)

| App | Bundle ID / CLI | Version | Role |
|---|---|---|---|
| Strata | `ai.strata.desktop` | 0.2.29 (engine bundle `0.1.73-macos-arm64-metal`) | Local model installer/runner (proprietary `.strata` + GGUF outputs) |
| LM Studio | — | **0.4.31+1** (was 0.4.30+2 at project start; auto-updated mid-project — symlink indexing survived the update) | Model library + local server; the hub LM Link exposes |
| LM Studio CLI | `~/.lmstudio/bin/lms` | ships with the app | Headless control: `ls`, `load`, `unload`, `server`, `link` |
| Bionic | `ai.elementlabs.bionic` | — (on the Windows laptop) | Client; reaches Mac models only via LM Link |

## 3. Key paths (verified)

| Path | Contents |
|---|---|
| `~/Documents/Strata/Models/<family>/` | Strata-installed models (one level per family — **not** two; see lessons) |
| `~/.lmstudio/models/<publisher>/<repo>/` | LM Studio's indexed library — the only place models are discovered |
| `~/.lmstudio/models/strata-bridge/` | Bridge-created symlinks (namespaced; safe to delete) |
| `~/.lmstudio/bin/lms` | Headless CLI (`lms ls --llm` = models on disk) |
| `~/Library/Application Support/StrataBridge/state` | Bridge state: `enabled=`, `selected=` |
| `~/Documents/Strata/packs/` | Strata pack/conversion metadata (tokenizer, compat profiles) |

## 4. Strata model file classification (qwen4-35b-a3b, 73 GB folder)

| File | Size | LM Studio-usable? |
|---|---|---|
| `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` | 23 GB | ✅ shard 1/2, valid GGUF v3 |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` | 11 GB | ✅ shard 2/2, valid GGUF v3 |
| `mmproj-BF16.gguf` (+`.done`) | 861 MB | ✅ vision projector |
| `Qwen4-35B-A3B-{Compact,MTP,Vision}.strata` | — | ❌ Strata-proprietary container |
| `trunk40.gguf` | 22 GB | ⚠️ **valid GGUF magic but Strata-internal** — must be blocklisted |
| `expert-profile-40x256.bin`, `metal/`, `mtp/`, `tokenizer/` | — | ❌ Strata runtime artifacts |

Completeness signal: every finished Strata shard carries a sibling `.done` marker.

## 5. Core platform findings

1. **LM Studio indexes by folder, and follows symlinks.** A symlink into
   `~/.lmstudio/models/` makes a model appear in the library with zero copying.
   Verified bidirectionally: enable → `lms ls` shows `qwen4-35b-a3b (37.14 GB, Local)`;
   disable → model drops out of the index. Survived an LM Studio minor-version update.
2. **`lms ls` is the headless verification tool.** `lms ls --llm` lists on-disk
   models without the GUI. Quirk: bare `lms ls <arg>` treats the arg as a model key
   ("Model not found"); use `lms ls --llm` or `lms ls <exactModelKey>`.
3. **LM Link exposes LM Studio–indexed models only.** It is an E2E-encrypted mesh
   (Tailscale-based) between LM Studio/llmster/Bionic devices. Therefore the correct
   integration point for Strata models is LM Studio's library — not a second server,
   not a proxy. Bionic then treats the bridged model like any local remote model.
4. **Strata's GGUFs are standard.** Split-shard GGUF v3 files load in LM Studio's
   runtime as-is; no conversion needed. The only non-standard artifacts are the ones
   to exclude (section 4).
5. **Toolchain reality on this Mac:** no Xcode / Command Line Tools (`swiftc`,
   `clang`, `gcc` are non-functional shim stubs that trigger a GUI install prompt).
   Working base-OS tooling: `git` 2.50.1, `osacompile`, `PlistBuddy`, `codesign`,
   `hdiutil`, `xxd`, bash 3.2. The StrataBridge app was built entirely with these.
6. **Ad-hoc signing suffices locally.** `codesign --sign -` + `hdiutil create -format
   UDZO` yields a .dmg that opens without Gatekeeper friction on the build machine
   (no quarantine attribute). Distributing to other Macs would require a Developer
   ID cert + notarization.

## 6. StrataBridge — verified results

| Test | Result |
|---|---|
| Spike: manual symlink + `lms ls` | ✅ model indexed (37.14 GB) |
| `enable` cycle | ✅ 3 files linked (2 shards + mmproj); index 2 → 3 models |
| `disable` cycle | ✅ symlinks removed (target-path check); index 3 → 2 models |
| Strata originals after cycles | ✅ untouched (4 GGUFs intact) |
| Internal-artifact exclusion | ✅ `trunk40.gguf`, `.strata`, profiles never linked |
| Unknown-family select | ✅ clean error, exit 1 |
| Uninstall (engine part) | ✅ state dir removed; app moves itself to Trash via UI |
| App launch smoke test | ✅ process runs, menu renders |
| State at handoff | **Bridge ON**, `selected=qwen4-35b-a3b`, 3 symlinks live |

**Closed 2026-12-14 (mikeomni):** Bionic selecting the model over LM Link — verified on a
**separate** Windows 11 laptop: Bionic ran there and saw the model loaded from the Mac
(LM Studio + Strata); Qwen4 35B UD-Q4_K_XL ran through LM Link (perf: prefer smaller
quants on 24 GB — see §8 and PROGRESS.md). Everything on the Mac side was already proven.

## 7. Re-verification commands

```bash
~/.lmstudio/bin/lms ls --llm | grep qwen4        # present ⇔ bridge enabled
bash ~/Documents/Strata/Workspace/strata-bridge/engine.sh status
ls -l ~/.lmstudio/models/strata-bridge/qwen4-35b-a3b/
```

## 8. Constraints & watch items

- **RAM is the real budget:** 24 GB unified. The 37 GB Qwen model cannot fully reside
  in RAM; expect mmap/disk-backed behavior or partial offload. Running the same model
  in Strata *and* Bionic simultaneously doubles pressure — the app warns about this.
- **LM Studio auto-updates** can change library layout; the bridge's namespaced
  `strata-bridge/` folder minimizes collision risk, but re-run section 7 after any
  LM Studio major update.
- **Single-file GGUF installs** (if a future Strata version ships them) need a new
  eligibility branch in `engine.sh scan()`.
- **Vision pairing** (mmproj) is linked but not confirmed in LM Studio's UI for this
  runtime — check the model card after loading.

## 9. Lessons learned (summary — full list in `strata-bridge/HANDOFF.md`)

1. Recon the real filesystem before writing the spec — the "register, don't serve"
   design fell out of two observed facts, not theory.
2. Spike with a 10-minute manual test before building anything.
3. Missing toolchain → check base-OS alternatives first (osascript instead of Swift);
   the pivot improved the idle-footprint requirement.
4. Directory-depth assumptions are silent bugs: Strata files sit at
   `Models/<family>/`, one level, not the two levels the spec assumed.
5. Find the headless CLI equivalent (`lms ls`) of any GUI behavior before building
   visual tests.
6. Never persist credentials: the git push for this repo used a throwaway askpass
   script; the remote URL in `.git/config` contains no secrets.

## 10. Windows-side change needing a mac re-test (2026-12-15, mikeomni)

Two follow-ups shipped on the Windows bridge. Per the standing rule (breaking changes
relevant to macOS get re-test notes), here is what touches `mac-platform/`:

1. **Picker name = model name, not source filename.** The Windows installer now links
   GGUFs as `<model-name>/<model-name>.gguf` (split shards keep their
   `-0000N-of-0000M` numbering), with an optional `link_name` override kept across
   reinstalls. Reason: Strata's internal codename (`trunk40.gguf`) surfaced in LM
   Studio's picker and reached Bionic via LM Link as "Trunk40" — not intuitive.
   **Action for StrataBridge:** adopt the same convention in `engine.sh` — symlink
   *filenames* named after the model/variant key (the folder already is), shards
   numbered consistently — and re-test: enable → `lms ls --llm` shows the
   model-based name → Bionic lists the same name → a second enable/disable cycle
   leaves no stale links. Also check `engine.sh` status/eligibility for anything
   that assumes the *source* filename.
2. **API-key work does NOT touch mac — nothing to re-test.** The Windows-side
   self-heal (engine re-reads Strata's run config on auth rejection) and the
   doctor key probe assume a Strata server with Bearer auth in the request path.
   On mac, LM Studio's own engine serves the GGUFs locally; there is no Strata
   auth in the loop. No behavior change expected.