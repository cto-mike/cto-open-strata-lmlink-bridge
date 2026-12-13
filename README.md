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

Phase 1 in progress: cross-platform core (shim + profile registry + protected-server guard).
Installer, C# Windows engine exe and validation come in Phases 2–4.

## Quick start (Linux, upstream-compatible layout)

```sh
uv sync
# install writes the engine into an LM Studio backends folder (Phase 2)
```

## License

MIT — see LICENSE. Upstream reference: StephenGenusa/strata-lmstudio-bridge.