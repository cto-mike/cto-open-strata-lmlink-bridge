# PLAN — Strata ⇄ Bionic bridge over LM Link

Companion to `SPEC.md` (v0.2). Phases are sequential except where noted; each phase ends with a checkable exit
criterion. Estimates assume one focused working session per phase.

> **⚠ Live-session safety rule (SPEC FR-10 / NFR-7):** this chat runs on a Strata-hosted model (Qwen4-35B-A3B,
> Strata Desktop) on this machine. **Never** stop, restart, swap, or port-conflict that Strata server in any phase
> below — no `lms unload --all`, no killing listeners on its port, no test that binds or replaces it. The running
> server is installed as **protected**; lifecycle-management features are tested only against mocks or a spare
> instance (OQ-9), never against it.

## Phase 0 — Recon & feasibility spikes (½–1 day)

Goal: answer SPEC open questions OQ-1…OQ-4 on this machine before writing port code.

Tasks:
1. **Install uv** (`winget install astral-sh.uv` or the official PowerShell installer) so the project can pin Python 3.12.
2. **Clone upstream** `StephenGenusa/strata-lmstudio-bridge` as `upstream/` (reference only) and read
   `lmstudio_backend.py` end-to-end to inventory every OS touchpoint (confirm/extend SPEC §6 table).
3. **Spike: Strata on Windows (OQ-1/OQ-2) — read-only against the live server.**
   - `curl` the **already-running** Strata Desktop server's `/health`, `/props`, `/v1/models`, and a streamed
     `/v1/chat/completions`; note every field the Linux bridge depends on (`model`, `loaded`, props keys) and
     what's missing. Do not restart it.
   - Separately, discover (from docs/CLI help only) how a *second* headless server could be started on a spare
     port for later lifecycle testing (OQ-9); do not start one yet.
4. **Spike: engine protocol on Windows (OQ-3/OQ-4).**
   - Port `tools/capture_engine_protocol.py` (it wraps the llama-server binary — now `llama-server.exe`); record
     what LM Studio sends when loading a normal GGUF, and **how it terminates the engine** on unload (look for
     window messages / TerminateProcess via Process Monitor if needed).
   - Hand-build a minimal backend folder (`%USERPROFILE%\.lmstudio\extensions\backends\strata-win-...-spike\`)
     with a manifest + a 20-line Python stub engine that answers `/health` + `/props`; `lms runtime select` it and
     confirm LM Studio loads a placeholder GGUF through it. This de-risks the whole approach in an afternoon.
5. **Decide** standalone-vs-fork (OQ-6) and record answers in SPEC.

Exit: OQ-1…OQ-4 answered in writing; spike engine loads and answers one chat in LM Studio; known deltas from
upstream design documented.

## Phase 1 — Cross-platform core (1–2 days)

Goal: the bridge runs unchanged on Windows/macOS/Linux behind a platform shim, profile-driven per SPEC FR-9.
No installer yet.

Tasks:
1. Copy the upstream project structure; add `pyproject.toml` with `psutil` as the only dependency; `uv sync`.
2. Write `platformshim.py`: `acquire_lock`, `pid_alive`, `proc_cmdline`, `listener_pid(port)`, `spawn_detached`,
   `stop_pid(pid, grace_s)`, signal wiring (POSIX) / no-op graceful-unload (Windows, per Phase 0 findings).
3. Refactor `bridge/strata-bridge.py` to use the shim; keep the HTTP/SSE logic byte-identical in behavior.
4. **Generalize to the profile registry (FR-9):** upstream URL/keys/catalog/`managed`/`protected` move from
   hardcoded Strata assumptions into `bridge.json`; add the `protected` check in every stop/swap path; add the
   generic-profile code path (synthesized `/props`, config-declared model identity).
5. Port `tests/test_strata_bridge.py` to run on Windows (the 35 upstream tests use a simulated LM Studio folder —
   mostly path/shell fixes); add shim-specific unit tests (lock contention, listener lookup against a real socket,
   detach + stop); add mock-OpenAI-server tests for generic profiles and protected-server refusal (AC-9 basis).

Exit: full test suite green on Windows; bridge manually driven with fake LM Studio requests passes
health/props/chat/stream/tool-call/retry scenarios; protected-server refusal covered by tests.

## Phase 2 — Windows installer + standalone packaging (1–2 days)

Goal: one command installs the engine from a clean folder; doctor, status and uninstall work (SPEC FR-8/FR-11).

Tasks:
1. Port `lmstudio_backend.py` → cross-platform Python (`install.py`, `status.py`, `uninstall.py` + thin `.ps1`
   wrappers); handle `C:\Users\<user>\.lmstudio` paths, NTFS hard links (copy fallback across volumes).
2. Windows Strata lifecycle (per Phase 0 OQ-2): the start/stop commands from a small per-platform
   `strata-launch.json` the installer generates — **written but disabled (`managed: false`) by default** on this
   machine (FR-10); enabling is a documented, deliberate flag.
3. Model discovery + linking for the Windows Strata layout (`~/.strata/models` + desktop-app config); vision
   `mmproj` linking when supported.
4. Fallback engine: hard-link `llama-server.exe` + required DLLs from the selected CUDA runtime into the backend
   folder; verify non-Strata GGUFs still load.
5. `doctor` command + settings checks: `useLlamaCppEngineProtocolRuntime3`, `modelLoadingGuardrails`,
   `allowLoadingModelsOnThisMachine`, JIT/auto-unload TTL warnings, engine selection, protected-server state,
   the `lms unload --all` warning.
6. Package hygiene (FR-11): README quick start, version tag, release zip; verify install→uninstall round-trip
   from a fresh copy of the zip (AC-10 dry run on this machine).

Exit: `install.py` twice → "Nothing to change."; `uninstall.py` restores everything; non-Strata GGUF regression
test passes; `doctor` clean except the documented opt-ins.

## Phase 3 — Strata integration polish (1 day)

- Port `strata_server_patch.py` (`/v1/models` patch) if OQ-1 shows Windows Strata needs it (desktop app may bundle
  a compiled server — if the file isn't editable, make the patch optional/skip with a clear note).
- Port `update-strata.sh` equivalent if a Windows Strata update path exists.
- Tune `wait_for_strata_s`, lock timeout, and log rotation for cold Strata model loads on Windows (disk cache).

Exit: loading a Strata model from LM Studio on Windows passes AC-1 (chat streams, tool calls, unload stops Strata).

## Phase 4 — Validation: same-machine dry-run, then real remote host

### 4a — Same-machine "pretend remote" (½ day, this machine, protected mode)

1. Install with the live Strata Desktop server **protected** and `managed: false`; confirm `doctor` reports it.
2. Load the *currently served* model through LM Studio via the bridge; chat from LM Studio **and Bionic**;
   verify AC-8: streaming + tool calls work and the protected server is never stopped or swapped (check its pid
   and port before/after; the live chat session must not notice anything).
3. Attempt to load a *different* model; confirm the clean "protected server" failure.
4. Optional realism: create a second LM Studio instance/profile or use LM Link loopback so requests traverse a
   "remote-looking" path, still on one box.

Exit: AC-8 demonstrated; zero disruption to the live session.

### 4b — Real remote host (COMPLETE 2026-12-16; SPEC AC-11 core)

0. **Prep DONE (2026-12-13):** `config` helper (`bridge/configtool.py`; `config.ps1` / `python -m bridge.installer
   config`) — validates/labels every project JSON as **SERVER** (Strata machine: run configs) or **CLIENT** (LM
   Studio machine: bridge.json et al.), edits bridge.json without hand-editing (`add-model`/`remove-model`),
   prints the split-machine setup guide (`checklist`), and verifies what an address really serves (`probe`:
   /health + /v1/models). README "Two computers" section documents the topology. 4b proper still needs the
   second machine.
   **Proposed incremental test (2026-12-14, mikeomni):** a *second Windows 11 host* joined to the LM Link
   mesh running **only Bionic**, reaching the model served from the Mac (LM Studio + Strata). Context:
   mikeomni's own Phase 0–4a tests were all single-host (Strata + LM Studio + Bionic on one Windows box);
   the Phase 5 cross-host test ran Bionic on a separate Windows 11 laptop against the Mac. This test adds
   multi-device mesh discovery without the bridge in the loop — full 4b still adds the bridge on a remote
   host (steps 1–4 below).
1. On the engine machine: enable LM Link **"Allow loading models on this machine"**; join the second device.
2. From device 2: load the model via LM Studio/LM Link; chat; verify swap semantics (only when management is
   enabled on a non-protected machine).
3. **Bionic acceptance (AC-2):** multi-turn coding session with tool calls from the laptop against the GPU box;
   restart the *non-protected* upstream mid-wait and confirm one-retry behavior; verify images if vision-linked (OQ-5).
4. Record results + LM Studio/Bionic version notes in `docs/VALIDATION.md`.

Exit: AC-2 and AC-3 demonstrated and logged on real hardware.

**Outcome (2026-12-16):** done in substance — the split-host topology ran live between two
physical machines (Bionic + bridge on the dev machine → remote Strata `strata-server.local:47832`):
load, streamed multi-turn chat, tool-call sessions, 131k context accepted, and vision (OQ-5)
confirmed by a real task. Full record: [`docs/VALIDATION.md`](docs/VALIDATION.md). Two optional
drills remain unrun and are logged there: the upstream-restart-mid-session retry drill (engine
retry path exists, unit-tested) and second-device swap semantics with the bridge (no-bridge
variant proven in Phase 5).

## Phase 5 — macOS (COMPLETE 2026-12-14, delivered differently than briefed)

- Original plan: same shim, macOS branch (psutil, `fcntl` lock, real signals, Mach-O
  `llama-server` fallback). Kickoff brief: `docs/PHASE5-BRIEF.md`; tester **shrapnelrp**.
- **Delivered instead (commit `e1fd542`, `mac-platform/`):** *StrataBridge* — a symlink-
  registration app that links Strata's split GGUFs + mmproj into LM Studio's library so LM
  Studio's own engine serves them and LM Link exposes them to Bionic. Zero-copy,
  zero-resident-process, no Xcode toolchain needed (osacompile/codesign/hdiutil). The
  engine-protocol port became unnecessary: LM Link only exposes LM Studio-indexed models, so
  a second inference path would add cost without benefit. See `mac-platform/MAC-FINDINGS.md`
  and `mac-platform/strata-bridge/HANDOFF.md`.
- **Cross-host verified (2026-12-13/14):** Windows 11 PC (Bionic) → Wi-Fi → MacBook Air M3
  24 GB (LM Studio + Strata) — Qwen4 35B UD-Q4_K_XL ran through LM Link. Perf note: Q4_K_XL
  is marginal on 24 GB (intermittent ~15 tok/s, swap-sensitive); IQ3_XXS reached ~22 tok/s;
  prefer Q3_K_M / IQ4_XS / IQ3_XXS-class quants on this hardware.

Exit: met by the delivered approach — Strata models usable from Bionic over LM Link on macOS,
verified end-to-end on real hardware.

## Backlog / stretch

- **GUFO / Halogen profiles (OQ-7):** when installed, add profile entries; verify `/props` synthesis and tool
  passthrough with the mock-server tests plus one real smoke chat. Config-only work by design (FR-9).
- **Topology B over LM Link addressing (OQ-8):** point a profile at a peer machine's engine URL; document both
  direct-mesh and via-peer-LM-Studio options.
- Upstream PR of the cross-platform shim + profile registry (if OQ-6 says cooperate-with-upstream).
- Multi-upstream-server support (one port per model) to remove the swap-drops-chats limitation.
- Auto-start an engine at login on Windows (Task Scheduler / startup folder) as an alternative to bridge-managed starts.
- `lms`-driven smoke test script usable in CI (GitHub Actions windows-latest with simulated folders).

## Risk register

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| **Bridge action disrupts the live Strata server serving this session** | Med if unguarded | **Critical** (kills the assistant mid-task) | FR-10 protection by default (`managed: false`, protected list), pid/port checks in every stop path, no `lms unload --all`, destructive tests only on mocks/spare instance (OQ-9) |
| LM Studio manifest rejects non-`llama-server.exe` programs on Windows (OQ-4) | Med | High | Phase 0 stub-engine spike first; fallback: tiny C/Go launcher exe that execs Python |
| No graceful engine stop on Windows unload (OQ-3) | Med | Med | `--no-manage`-style mode (now the default); stale `managed.json` reaping; stop upstream via a documented manual path |
| Windows Strata server lacks `/props` or `/health` fields (OQ-1) | Med | Med | Bridge synthesizes props from profile config; OQ-1 spike confirms |
| Strata desktop app has no headless per-model launch (OQ-2) | Med | High | Generic OpenAI profile (topology B) sidesteps lifecycle entirely; worst case run the engine manually |
| LM Studio update changes engine protocol/manifest | Low | Med | Protocol recorder tool ported in Phase 0; topology B fallback keeps models usable meanwhile |
| 16 GB VRAM guardrail fights large packs | High | Low | Documented Load Anyway / raised guardrail; choose 11–23 GB packs; load order rules |
| Bionic quirks with remote/JIT-loaded models | Low | Med | Phase 4 validation before declaring done; JIT TTL warnings in doctor |
| Future engines (GUFO/Halogen) need non-OpenAI quirks (OQ-7) | Low | Low | Profile registry + `/props` synthesis covers expected gaps; escape hatch is a small adapter module |

## Definition of done

SPEC §8 AC-1…AC-6 and AC-8…AC-10 green on Windows (AC-11 tracked separately until a second host exists), docs
(README quick-start mirroring upstream's) written, packaged release zip produced, repo pushed, and
`docs/VALIDATION.md` signed off. macOS (AC-7): delivered 2026-12-14 via `mac-platform/`
StrataBridge and verified cross-host (see Phase 5 above).