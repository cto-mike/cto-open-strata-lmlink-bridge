# VALIDATION — real-host validation record

> The record PLAN Phase 4b step 4 asks for: what was validated, on what hardware, with which
> versions, and what remains. Times carry explicit UTC offsets (mikeomni GMT-5, shrapnelrp GMT+8).
> Per-run details live in [`TESTED.md`](../TESTED.md) and the PROGRESS.md journal; this file is
> the phase-level summary.

## Phase 4b — split-host, real remote machine (COMPLETE 2026-12-16)

**Topology:** two physical machines on the LAN.

- **Client machine (mikeomni, Windows 11 dev box):** LM Studio + Bionic + the bridge runtime
  (`strata-bridge.exe`), installed backend-only style via the wizard (`--no-models` path + a
  24-byte placeholder GGUF so LM Studio indexes the entry). Model served to the picker as
  `cslb-<model>` (bridge-served prefix).
- **Server machine:** Strata serving `inkling-2-mini-sq-20` at `strata-server.local:47832`
  (a build whose `/health` returns 404 — the bridge's `/v1/models` readiness fallback and
  synthesized `/props` handle this; see TROUBLESHOOTING).
- **Model:** Inkling-2-Mini-SQ-20 (vision-capable; `architecture.input_modalities:
  ["text","image"]`, `context_length: 131072` as reported by `/v1/models`).

**What was demonstrated (all PASS, Dec 15–16):**

| Capability | Evidence |
|---|---|
| Load through the bridge from a remote upstream | ~1 s ready (`ready: upstream serves …`), bridge log 03:40–03:41 EST 2026-12-16 |
| Streamed multi-turn chat from LM Studio and Bionic | multiple sessions, bridge log message counts recorded in TESTED rows |
| Tool calls (AC-2 core) | 30 tools forwarded unchanged; tool sessions live |
| Real context window (AC-2 UX) | `props: n_ctx=131072` accepted; Bionic chats past the 4K default |
| Vision (OQ-5) | `mmproj-*.gguf` next to the picker GGUF enables Bionic's image button; Bionic regenerated an SVG from an attached image (screenshot 06:00 EST 2026-12-16). Inference is remote; the local projector file is detection-only |
| Wrong-model guard | give-up message observed live 02:49 EST before the `serves` rename mapping fixed it |
| Self-contained vision setup | entry `mmproj` points at the picker-folder copy (hard link); installer keeps it on re-run when the recorded source is gone |

**Exit criteria (PLAN 4b):** "AC-2 and AC-3 demonstrated and logged on real hardware" — met in
substance for the bridge topology; logged here and in TESTED.md.

## Optional drills not run (recorded, not blockers)

1. **Upstream restart mid-session (AC-2's "one transparent retry"):** restart the remote Strata
   while a chat is waiting for its first token and confirm the engine retries once transparently.
   The retry path exists in the engine (`core.py`: "retry: upstream answered … before the reply" /
   "retry: upstream's reply failed before its first token") and is unit-tested, but was never
   exercised live. Test on a *spare* server only — never a machine serving active sessions.
2. **Second-device swap semantics with the bridge (AC-3 proper):** a second LM Link device loading
   a bridge-served model and confirming the first device's upstream is swapped only on a different
   model request. The no-bridge variant of this was proven in Phase 5 (2026-12-13/14, Windows 11
   laptop → MacBook Air M3). With the bridge the topology is a one-to-one HTTP proxy, so swap
   semantics reduce to the wrong-model guard (demonstrated) plus the protected-server refusal
   (demonstrated in 4a).

Also unexercised: long-session stability and several bridge-served entries at once (the LM Link
multiplexing question) — see TESTED.md "Not tested yet".

## Earlier phases (summary; details in PROGRESS.md / TESTED.md)

- **Phase 4a (2026-12-12):** same-machine pretend-remote dry-run, protected mode — AC-8 proven
  (protected server pid/port never touched; loading a different model failed cleanly).
- **Phase 5 (2026-12-13/14, shrapnelrp):** macOS delivered as `mac-platform/` StrataBridge;
  cross-host end-to-end: Windows 11 PC (Bionic) → Wi-Fi → MacBook Air M3 (LM Studio + Strata) ran
  Qwen4 35B UD-Q4_K_XL through LM Link.
- **AC-11 full form** (both machines on LM Link with the bridge in the loop) remains the eventual
  goal; SPEC §9 A6 treats it as non-blocking for shipping v1.