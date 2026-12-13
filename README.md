# cto-open-strata-lmlink-bridge

Bridge **Strata**-served models into **LM Studio / LM Link / Bionic** as engine-protocol runtimes —
on Windows, macOS and Linux.

A hand-built engine program answers LM Studio's engine protocol (`/health`, `/props`,
`/v1/chat/completions`) and forwards to a Strata server (or any OpenAI-compatible upstream —
GUFO, Halogen, remote LM Link peers — declared as a profile in `bridge.json`). Non-listed GGUF
models fall through to the real llama-server, so ordinary models keep working.

Full design: [`SPEC.md`](SPEC.md) · build plan: [`PLAN.md`](PLAN.md) · build journal:
[`PROGRESS.md`](PROGRESS.md).

## Status

Phase 2 complete: cross-platform core + installer + the compiled Windows engine
(`engine/strata-bridge.exe`, C# — no Python needed at runtime for the engine itself) are built and
verified on a real machine (install → status → doctor → uninstall round-trip, plus a fresh-copy-of-
the-release-zip dry run). Phase 3+ adds Strata integration polish and remote-host validation.

## Quick start (Windows)

Requirements: Windows 10/11, LM Studio installed, Strata set up with at least one run config
(`%USERPROFILE%\.strata\data\native-instances\*.json`), Python 3.10+ **or** [uv](https://docs.astral.sh/uv/).

```powershell
# 1. unzip the release somewhere permanent, cd into it
# 2. install the backend into LM Studio (reads your Strata run configs)
.\install.ps1
# 3. select the runtime and restart LM Studio (backends are scanned at startup)
lms runtime select strata-windows-x86_64@0.1.0
```

Then in LM Studio: load any of your Strata models from the `strata` folder — LM Studio starts the
bridge, which talks to your running Strata server. Any other GGUF model keeps using llama.cpp.

Check / troubleshoot:

```powershell
.\status.ps1     # what is installed, what is missing
.\doctor.ps1     # settings + environment checks with warnings
.\uninstall.ps1  # remove everything the install added (idempotent)
```

Useful install flags: `--manage` lets the bridge start/stop Strata for you (off by default —
FR-10); `--protect-port <port>` refuses to touch a server on that port (the port serving your
live agent sessions should always be protected); `--no-patch-strata` skips the optional
`/v1/models` patch. Run `python install.py --help` for all of them.

### Generic OpenAI upstreams (GUFO, Halogen, remote peers)

Add an entry to `bridge.json` in the installed backend folder (or pass your own config):

```json
{ "name": "my-remote-model", "url": "http://192.168.1.50:8000", "api_key": "...",
  "match_all": false, "gguf": "C:\\path\\to\\model.gguf" }
```

`match_all: true` catches every model that is not otherwise listed — handy for pointing LM Studio
at any OpenAI-compatible server (the engine synthesizes `/props` for upstreams that lack one).

## Quick start (Linux)

```sh
uv sync
python install.py        # same flags as Windows
```

## Rebuilding the Windows engine

The release ships a prebuilt `engine/strata-bridge.exe`. To rebuild from source (no extra
toolchain — uses the C# compiler that ships with Windows):

```powershell
powershell -ExecutionPolicy Bypass -File engine\build.ps1
```

## License

MIT — see LICENSE. Upstream reference: StephenGenusa/strata-lmstudio-bridge.