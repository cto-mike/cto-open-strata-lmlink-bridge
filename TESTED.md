# TESTED — models & platforms verified with this bridge

> Living table. **Rule (PROGRESS.md rule 6): every test run / live verification records the model
> loaded and the platform — add or update a row here in the same commit as the PROGRESS journal
> entry.** Newest first. Wall-clock times carry explicit UTC offsets (mikeomni GMT-5, shrapnelrp
> GMT+8). "Load path" says *how* the model reached inference: through the bridge runtime
> (`strata-bridge.exe`), through StrataBridge symlinks + LM Studio's own engine, or through the
> native llama.cpp fallback.

| Date (offset) | Platform / machine | Model | Load path | Result | Notes / evidence |
|---|---|---|---|---|---|
| 2026-12-16 ~03:00 EST (GMT-5) | Windows 11, dev machine (mikeomni) | — (tooling verification, no inference) | n/a — `clean` listing pass | **PASS** | New `clean` command's safe default exercised live against the real LM Studio home: found 2 known-good records (split-host `192.168.11.152:47832`, plaintext api key inside) + 1 dummy model (`pc2-inkling-2-mini-sq-20`, placeholder GGUF + picker link under `D:\AI\lmstudio\models\strata\`) and removed nothing ("Nothing to change."). Full suite 116 green (5 new clean tests). No deletion run on purpose — the PENDING split-host re-test loads that placeholder entry. |
| 2026-12-16 ~02:00 EST (GMT-5) | Windows 11 dev machine → remote Strata `192.168.11.152:47832` (serving inkling-2-mini-sq-20) | Inkling-2-Mini-SQ-20, picker entry `pc2-inkling-2-mini-sq-20` (placeholder GGUF) | strata-bridge runtime (split-host) | **FAIL — root-caused & fixed** | User's live split-host load: stalled at ~97%, then "Server stopped." and the model unloaded. Diagnosis (read-only probes): the engine's readiness gate waited on a `/health` `loaded:true` this remote Strata build lacks (404), so LM Studio aborted and killed the engine (`[19MS] Server stopped.`); additionally picker name ≠ served id would have tripped the wrong-model give-up. Nothing broken remotely. Fix shipped 02:16 EST: `/v1/models` readiness fallback, `/props` synthesis, rejected-key fast fail, `serves` rename field (+ wizard offer). 111 tests green. See TROUBLESHOOTING "load stalls near the end". |
| PENDING (as of 2026-12-16 02:16 EST) | Windows 11 dev machine → remote Strata `192.168.11.152:47832` | Inkling-2-Mini-SQ-20 (entry `pc2-...`, `serves` recorded) | strata-bridge runtime (split-host) | **PENDING** | Re-run the wizard (accept the placeholder + the serves offer), restart LM Studio, load + chat — expect ready at 100% and a reply. |
| 2026-12-16 00:26–00:59 EST (GMT-5) | Windows 11 dev machine → remote Strata `192.168.11.152:47832` (no model loaded) | — (connectivity only; server serves inkling-2-mini-sq-20) | n/a — wizard/probe verification, no inference | **PARTIAL** | Read-only probes: `/health` → 404 (not a route on this build), `/v1/models` → 401 without a key = server **reachable**, key required. The reworked wizard probe + `config.ps1 probe` now report this correctly (previously both misread a reachable-but-`/health`-404 server as unreachable). The user's earlier "timed out" was transient. **00:59 follow-up:** user ran `config.ps1 probe http://192.168.11.152:47832 --api-key <key>` → exit 0 with `serves: inkling-2-mini-sq-20` (key valid; the `/health` 404 was tolerated as designed). Chat/inference still pending — wizard install is next. |
| 2026-12-15 22:13 EST (GMT-5) | Windows 11, dev machine (mikeomni) | Qwen4-35B-A3B-UD-Q4_K_XL | strata-bridge runtime | **PASS** | User confirmed load + hello response after a wizard re-run + `lms runtime select strata-windows-x86_64@0.2.0` + LM Studio restart. The earlier post-restart failure carried the same `check_tensor_dims` signature as the FAIL row below — the GGUF went to the native llama.cpp loader because the strata runtime was not the *selected* engine; the registry was fine. The wizard now offers to run the select itself. |
| 2026-12-15 ~21:22 EST (GMT-5) | Windows 11, dev machine | Inkling-2-Mini (live-server switch attempt) | native llama.cpp 2.87.0 loader (load fell back off the bridge) | **FAIL** | `check_tensor_dims: per_layer_token_embd.weight not found` — this llama.cpp build cannot load the GGUF; the bridge itself never ran (by-design give-up with a stale registry). See TROUBLESHOOTING "switched the model in Strata". |
| 2026-12-13/14 session (shrapnelrp, GMT+8) | macOS 26.7.3, MacBook Air M3 24 GB (Strata 0.2.29, LM Studio 0.4.31+1) | Qwen4 35B UD-Q4_K_XL | StrataBridge symlinks + LM Studio's own engine, reached over LM Link from a Windows 11 PC (Bionic) | **PASS** | Cross-host end-to-end. ~15 tok/s peak, RAM-bound at 24 GB; never run the same model in Strata and Bionic at once (MAC-FINDINGS §8, journal 2026-12-14 07:28). |
| same session | macOS 26.7.3, MacBook Air M3 24 GB | IQ3_XXS quant of the Qwen4 family | local load on the Mac | **PASS** | Up to ~22 tok/s. Guidance: prefer Q3_K_M / IQ4_XS / IQ3_XXS class on 24 GB Macs. |
| 2026-12-13 00:10 EST (GMT-5) | Windows 11, dev machine | Inkling-2-Mini-SQv2-20 | strata-bridge, managed **spare** instance, RAM-only (OQ-9 lifecycle test) | **PASS** | Chat round-trip through the bridge; plus orphan reuse and alias swap proven. Destructive lifecycle only on spares, never the protected server. |
| 2026-12-12/13 EST (GMT-5) | Windows 11, dev machine | Qwen4-35B-A3B-UD-Q4_K_XL | strata-bridge runtime via LM Studio (AC-8 proof) | **PASS** | Model loads, streams, tool calls work; Bionic chats confirmed. Protected server (pid 11872/18500) never touched. |

## Not tested yet

- **Split-host bridge topology** (bridge on one machine, Strata on another — Phase 4b): a remote
  Strata server now exists (`192.168.11.152:47832`) and connectivity + api key are confirmed
  (see PARTIAL row above), but the full install/load/chat path over the split-host topology is
  still pending a complete run. Only the split-host *config* path (stand-in + probe) is exercised.
  The wizard can now generate a placeholder GGUF so a model appears in the picker without a local
  copy (2026-12-16 01:40 EST); the next live run also settles whether LM Studio indexes a
  placeholder file. The ~02:00 EST load attempt stalled and was root-caused (the readiness gate
  waited on a `/health` the remote build lacks, plus the picker-name rename); the fix shipped
  02:16 EST - the PENDING row above is that re-test.
- **macOS wizard path** (`python3 wizard.py`): the wizard module is plain Python and should run,
  but the Mac side has not been re-tested.
- **Models beyond the rows above:** the tested scenarios are Qwen4-35B-A3B variants (and the
  Inkling-2-Mini-SQv2-20 lifecycle spare). Everything else is unverified — see the README
  fragility note.