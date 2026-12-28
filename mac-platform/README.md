# Mac Platform — StrataBridge & Local-AI Findings

Local-AI fleet tooling for the Strata ⇄ LM Studio ⇄ Bionic (LM Link) setup on macOS.

## Contents

| Path | What it is |
|---|---|
| `MAC-FINDINGS.md` | **Start here.** All Mac platform findings: hardware/OS facts, app versions, key paths, model-file classification, verified results, constraints |
| `docs/strata-lmstudio-bridge-spec.md` | Original design spec & phased plan for the bridge |
| `strata-bridge/` | The StrataBridge app (v1): engine, UI, build script, user README, builder handoff, and prebuilt `dist/` (.app + .dmg) |
| `strata-bridge-2.0/` | StrataBridge 2.0: rebuilt AppleScript menu controller + POSIX engine (dedicated `stratabridge2` symlink namespace), build script, handoff docs, and prebuilt `dist/` (StrataBridge2.0.app + .dmg) |
| `strata-bridge-3.0/` | **Proposal + prototype** (not deployed): engine mode done right — probe-first registry, named failure classes, strict model identity, one-step symlink fallback; headless test suite included. See `PROPOSAL.md` + `VERIFICATION.md` |

## What StrataBridge does

Strata installs local models as split GGUF files under
`~/Documents/Strata/Models/<family>/`. LM Studio only indexes
`~/.lmstudio/models/`, so Strata models were invisible to LM Studio — and to Bionic
on the Windows laptop, which reaches models only through LM Link.

StrataBridge symlinks Strata's GGUFs (shards + vision projector) into LM Studio's
library under `strata-bridge/`. Zero copying, zero extra RAM at idle, manual
on/off toggle, one-click uninstall. Verified: `lms ls` shows the 37 GB model while
enabled and drops it when disabled, with Strata's files untouched.

## Quick start

```bash
open strata-bridge/dist/StrataBridge.dmg   # drag to Applications, launch, Enable
```

Or headlessly:

```bash
bash strata-bridge/engine.sh status
bash strata-bridge/engine.sh enable
```

Rebuild after source changes: `cd strata-bridge && ./build.sh`