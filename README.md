# cto-open-strata-lmlink-bridge

> **Still fragile — read before relying on this.** The bridge is early-stage software. The tested
> scenarios are **Qwen4-35B-A3B variants** (UD Q4_K_XL on the dev machine, Strata on Windows);
> other models and architectures are unverified. Windows Strata itself only mixes CPU with GPU, or
> AMD with NVIDIA — one engine at a time. And **the bridge assumes nothing changes on the Strata
> end**: model switches rewrite the live run config and rotate its api key, engine changes do the
> same. After any Strata-side change, re-run `wizard.ps1` / `install.ps1` and restart LM Studio
> before trusting it — see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md).

Bridge **Strata**-served models into **LM Studio / LM Link / Bionic** as engine-protocol runtimes —
on Windows and macOS.

A hand-built engine program answers LM Studio's engine protocol (`/health`, `/props`,
`/v1/chat/completions`) and forwards to a Strata server (or any OpenAI-compatible upstream —
GUFO, Halogen, remote LM Link peers — declared as a profile in `bridge.json`). Non-listed GGUF
models fall through to the real llama-server, so ordinary models keep working.

Full design: [`SPEC.md`](SPEC.md) · build plan: [`PLAN.md`](PLAN.md) · build journal:
[`PROGRESS.md`](PROGRESS.md) · release history: [`CHANGELOG.md`](CHANGELOG.md) · worked example:
[`docs/END-TO-END-EXAMPLE.md`](docs/END-TO-END-EXAMPLE.md) · macOS platform:
[`mac-platform/README.md`](mac-platform/README.md).

*Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.*

> **Public read-only mirror:** <https://github.com/cto-mike/cto-open-strata-lmlink-bridge> —
> development happens in a private Forgejo; the mirror is a redacted snapshot (private hosts
> and identities replaced) refreshed periodically.

## Status

Windows engine path: **all phases complete (0–5)** — cross-platform core, installer, compiled
engine (`engine/strata-bridge.exe`, C#), Strata integration polish, same-machine protected
dry-run, and the split-host remote-host topology (Phase 4b, closed 2026-12-16: Bionic + bridge on
one machine talking to a remote Strata on another — chat, tool calls, 131k context and vision all
verified live; record in [`docs/VALIDATION.md`](docs/VALIDATION.md)); released as v0.1.0, v0.2.0,
v0.3.0 (2026-12-16: split-host wizard, model-facing naming, key self-healing, context + vision
capture), then **v0.3.1** (2026-12-18: wizard auto-finds vision projectors, engine-selection
guard after updates), then **v0.4.0** (2026-12-18: macOS engine mode), then **v0.5.0**
(2026-12-18: HTTPS tunnels end-to-end, split-host registry carry-over), then **v0.5.1**
(2026-12-18: release zips ship the wizard the quick start references), then **v0.5.2**
(2026-12-19: the `.ps1` wrappers self-bootstrap the Python venv + dependencies — CHANGELOG.md
for the full list).

macOS path: **engine mode shipped (v0.4.0)** — [`mac-platform/`](mac-platform/README.md) ships
*StrataBridge* 2.0, which registers the same Windows-style bridge backend in LM Studio: Strata
**is** the inference engine, and the app's `engine.sh` installs the backend, registers models
from Strata's run configs, starts the headless server and selects the runtime (measured on a
MacBook Air M3 24 GB: 9.3–15.4 tok/s vs 5.5 for LM Studio's own llama.cpp engine, TTFT 3.9 s vs
15.1 s — A/B record in the repo journal). The original symlink-registration mode (zero copying,
zero resident processes) is kept as a fallback toggle. Verified end-to-end both ways: Windows 11
(Bionic) → Wi-Fi → MacBook Air M3 24 GB ran Qwen4 35B UD-Q4_K_XL through LM Link.

Tested models & platforms: [`TESTED.md`](TESTED.md) — every test run records the model loaded and
the platform there (PROGRESS rule 6).

## Quick start (Windows)

Requirements: Windows 10/11, LM Studio installed, Strata set up with at least one run config
(`%USERPROFILE%\.strata\data\native-instances\*.json`), Python 3.10+ **or** [uv](https://docs.astral.sh/uv/).
No manual `pip install` needed: the `.ps1` wrappers self-bootstrap — on first run they create a
`.venv` next to the scripts and install the dependencies from `requirements.txt` (network needed
once; offline/prepared-venv instructions print if that fails). Running the Python scripts directly
instead (`python wizard.py`) means that one line yourself: `pip install -r requirements.txt`.

Getting the release: release zips are attached to the tagged releases on both forges. The
development Forgejo instance requires sign-in (browsing and downloads), so **anonymous
downloaders should use the public mirror's releases page** —
<https://github.com/cto-mike/cto-open-strata-lmlink-bridge/releases> — same tags, same assets.

```powershell
# 1. unzip the release somewhere permanent, cd into it
# 2. install the backend into LM Studio (reads your Strata run configs)
.\install.ps1
# 3. select the runtime and restart LM Studio (backends are scanned at startup)
lms runtime select strata-windows-x86_64@0.5.2
```

Prefer questions to commands? `.\wizard.ps1` — a guided flow that detects your setup, asks for
what it cannot know (server address, api key, model location — including the split-host case below)
and runs the same install for you. At the end it offers to run `lms runtime select` for you (the
step that makes LM Studio load strata GGUFs through the bridge) and saves a known-good record of
the configuration, so a later run can reload it from a list instead of re-typing address and key.

Then in LM Studio: load any of your Strata models from the `strata` folder — LM Studio starts the
bridge, which talks to your running Strata server. Any other GGUF model keeps using llama.cpp.

Want the whole flow walked end to end? [`docs/END-TO-END-EXAMPLE.md`](docs/END-TO-END-EXAMPLE.md)
takes one model from install to first Bionic chat (same-machine and split-host), with diagrams.

Check / troubleshoot:

```powershell
.\status.ps1     # what is installed, what is missing
.\doctor.ps1     # settings + environment checks with warnings
.\config.ps1 validate   # check every JSON config (each file labelled SERVER or CLIENT)
.\clean.ps1      # list saved connections + dummy models; --connections/--dummies/--all removes them
.\uninstall.ps1  # remove everything the install added (idempotent)
```

When something misbehaves, [TROUBLESHOOTING.md](TROUBLESHOOTING.md) walks symptom → cause → fix:
the stale-API-key 405, upstream unreachable, where every displayed name comes from, when to re-run
the installer (and when not to), why the first reply after a load is slow, two-host key sharing,
and a post-reboot checklist.

Useful install flags: `--manage` lets the bridge start/stop Strata for you (off by default —
FR-10); `--protect-port <port>` refuses to touch a server on that port (the port serving your
live agent sessions should always be protected); `--no-patch-strata` skips the optional
`/v1/models` patch. Run `python install.py --help` for all of them.

### Generic OpenAI upstreams (GUFO, Halogen, remote peers)

Add an entry to `bridge.json` in the installed backend folder — easiest with the config helper
(or by hand):

```powershell
.\config.ps1 add-model --name my-remote-model --url http://192.168.1.50:8000 --api-key "..." --gguf "C:\path\to\model.gguf"
```

which writes:

```json
{ "name": "my-remote-model", "url": "http://192.168.1.50:8000", "api_key": "...",
  "match_all": false, "gguf": "C:\\path\\to\\model.gguf" }
```

`match_all: true` catches every model that is not otherwise listed — handy for pointing LM Studio
at any OpenAI-compatible server (the engine synthesizes `/props` for upstreams that lack one).

To control the name LM Studio's picker shows (and Bionic sees over LM Link), add
`--set link_name=<name>`: the installer links the GGUF under that name and keeps the choice across
reinstalls. By default the link is named after the model — prefixed `cslb-` so bridge-served models
never look like local GGUFs (set `"name_prefix"` at the top of `bridge.json` to change or disable
the prefix; an explicit `link_name` is kept as-is, no prefix). LM Studio badges Strata-served models
with a `strata` source tag, but Bionic shows only the indexed name — the prefix is what makes
bridge-served entries self-identifying on the Bionic side too.

## Architecture: where each piece lives

Two rules decide every topology:

1. **LM Link is not a standalone service.** It ships inside LM Studio (Bionic joins the same
   encrypted mesh) and it only exposes models that *LM Studio indexes*. There is no LM Link
   endpoint that the bridge or Strata can attach to directly.
2. **The bridge is an LM Studio engine (runtime).** It lives inside LM Studio, answers LM
   Studio's engine protocol, and forwards to an upstream — it has no independent network
   presence and cannot join the mesh on its own.

Consequence: **the Strata host does not need LM Studio or LM Link** — it can be a pure server.
But **some machine in the mesh must run LM Studio** (joined, with "Allow loading models on this
machine" enabled) for Bionic to see anything. "Bridge + Strata" with no LM Studio anywhere cannot
reach Bionic — there would be no mesh endpoint.

### Split hosts — bridge inside LM Studio on the client side (Windows)

```
        SERVER machine (Strata host)                CLIENT machine (joins the LM Link mesh)
    ┌──────────────────────────────────┐         ┌────────────────────────────────────────────┐
    │ Strata server                    │  HTTP   │ LM Studio  (LM Link enabled,               │
    │  └─ model loaded & served        │◄────────│    "allow loading models" on)              │
    │     listens on 0.0.0.0:<port>    │forwarded│  └─ strata-bridge engine (a runtime):      │
    │ (no LM Studio needed here)       │         │      answers LM Studio's engine protocol,  │
    └──────────────────────────────────┘         │      forwards to the Strata address        │
                                                 └────────────────────┬───────────────────────┘
                                                              LM Link │ mesh (E2E-encrypted)
                                               ┌──────────────────────┴─────────────────────┐
                                               │ Bionic — on any mesh device (the model     │
                                               │ looks like any other local remote model)   │
                                               └────────────────────────────────────────────┘
```

Same-host variant: put both boxes on one machine and point the bridge at `127.0.0.1` — the
requirement is unchanged, the *mesh side* is always LM Studio.

### Single host — macOS registration path (StrataBridge: register, don't re-serve)

```
        one Mac (all three pieces on the same host)
    ┌────────────────────────────────────────────────────────────────┐
    │ Strata installs the split GGUFs                                │
    │   → StrataBridge symlinks them into LM Studio's library        │
    │   → LM Studio's own engine serves the model (no forwarding,    │
    │     no extra process — LM Studio IS the mesh endpoint)         │
    └───────────────────────────────────┬────────────────────────────┘
                                 LM Link mesh
    ┌───────────────────────────────────┴────────────────────────────┐
    │ Bionic on any mesh device (verified: the Windows 11 PC)        │
    └────────────────────────────────────────────────────────────────┘
```

Here the Strata host and the mesh endpoint are deliberately the same machine, because what must
be registered is *LM Studio's library* — see [`mac-platform/MAC-FINDINGS.md`](mac-platform/MAC-FINDINGS.md)
finding 3 ("LM Link exposes LM Studio-indexed models only"). In the verification run Bionic ran on
a **separate** Windows 11 laptop (mikeomni's own earlier tests were single-host: Strata + LM
Studio + Bionic on one Windows machine).

## Two computers: Strata on one, LM Studio / Bionic on the other

The model **server** (Strata) and the **client** (LM Studio / LM Link / Bionic) are often separate
machines. Every JSON file belongs to one side, and the config helper labels them:

| Side | What lives there | Files |
|---|---|---|
| **SERVER** (Strata machine) | the served model + its address | Strata run configs (`%USERPROFILE%\.strata\data\native-instances\*.json`) — written by Strata |
| **CLIENT** (LM Studio / Bionic machine) | the bridge that forwards to the server | `bridge.json`, `strata-launch.json`, `backend-manifest.json` (backend folder), LM Studio `settings.json` |

```powershell
.\config.ps1 checklist          # the full setup guide, split by machine
.\config.ps1 validate           # every config on this machine, each labelled [SERVER]/[CLIENT]
.\config.ps1 show <file>        # one file, with a reading of it (address, model, managed or not)
.\config.ps1 add-model ...      # point the registry at a remote server (no hand-editing JSON)
.\config.ps1 probe http://<server>:<port> [--api-key KEY]
                                # which model does that address actually serve? (/health + /v1/models)
.\config.ps1 sync [--prune] [--dry-run]
                                # register everything the upstream serves RIGHT NOW: entries,
                                # placeholder + picker links, vision projectors - no wizard needed
```

The `probe` command is the quickest way to confirm what a client really uses: run it with the
`url` from `bridge.json` (or from the server's run config) and compare the served model id with
what LM Studio / Bionic shows. Note `127.0.0.1` always means "the machine you are on" — a split
host needs the server's real address (and its run config must listen on `0.0.0.0`, with a firewall
rule for the port).

`sync` is the answer to "the server's model list changed — do I have to run the wizard again?":
it probes `/v1/models`, creates or updates one `bridge.json` entry per served model (context
length and modalities included, from what the server reports), makes sure LM Studio can index it
(placeholder + picker link), links a family-matched `mmproj-*.gguf` when vision is advertised,
and with `--prune` drops placeholder-only entries the server no longer serves. Real model files
are never touched. Afterwards: restart LM Studio, and `lms runtime select` the bridge for any NEW
model.

> **Installer caveat:** `install.ps1`'s auto-sync assumes Strata is on the **same** machine — it
> reads the run configs and links the GGUFs from local disk, so on a machine with no Strata it
> exits with *"no Strata run configs found"*. A split-host client installs from a minimal
> stand-in config (`install.ps1 --config client-model.json`) and needs a local file for LM Studio
> to index — a real GGUF copy, or the placeholder the wizard generates (its contents are never
> read) — the full procedure is in
> [TROUBLESHOOTING.md](TROUBLESHOOTING.md) → *"Split-host setup: Strata on another machine"*.
> `wizard.ps1` walks this case interactively (address, port, api key, probe, stand-in, install).
> The server machine itself stays a pure server at runtime: no LM Studio, no LM Link.

## Quick start (macOS)

On a Mac, Strata models are registered into LM Studio with *StrataBridge* (symlinks — no copying,
no extra process), and Bionic on another machine reaches them over LM Link:

```bash
open mac-platform/strata-bridge/dist/StrataBridge.dmg   # drag to Applications, launch, Enable
```

Findings, constraints and performance notes for Apple Silicon (RAM is the real budget on 24 GB
machines — prefer smaller quants): [`mac-platform/MAC-FINDINGS.md`](mac-platform/MAC-FINDINGS.md).

## Rebuilding the Windows engine

The release ships a prebuilt `engine/strata-bridge.exe`. To rebuild from source (no extra
toolchain — uses the C# compiler that ships with Windows):

```powershell
powershell -ExecutionPolicy Bypass -File engine\build.ps1
```

## Collaborators

- **mikeomni** — Windows: build, Windows engine (`engine/`), installer and tooling.
  (GitHub: `cto-mike`.)
- **shrapnelrp** — macOS: Phase 5 delivered — StrataBridge app, platform findings and
  cross-host validation (`mac-platform/`). (GitHub: `cto-shrapnelrp` — confirmed; collaborator invited.)

## License

MIT — see LICENSE. Upstream reference: StephenGenusa/strata-lmstudio-bridge.

## Disclaimers

Consistent with the MIT license above:

- **No warranty:** the original author isn't responsible if the software breaks or causes damage.
  The software is provided "as is", without warranty of any kind, express or implied.
- **No liability:** the author generally disclaims liability arising from use of the software —
  any claim, damages or other liability, whether in an action of contract, tort or otherwise.
- **No trademark rights:** you don't automatically get permission to use the project's name,
  logo, or trademarks.
- **No explicit patent grant:** unlike Apache 2.0, MIT doesn't contain an explicit patent
  license — an important distinction for some commercial projects.