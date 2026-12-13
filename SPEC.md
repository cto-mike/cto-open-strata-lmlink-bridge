# SPEC — Strata ⇄ Bionic bridge over LM Link (Windows, macOS later)

Status: draft v0.2 · 2026-12-12 · Owner: mike · Target repo: `mike-strata-lmlink-bridge`
v0.2 amendments: standalone package goal, generic OpenAI-upstream profiles (Strata today; GUFO / Halogen /
remote hosts later), same-machine "pretend remote" dry-run, and harness self-protection (never disturb the Strata
server instance an active agent session is running on).

*Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.*

## 1. Purpose

Make models served by the **Strata** inference engine visible to **LM Studio's Bionic** agent as if they were
ordinary local LM Studio models — both on the machine that runs Strata and, through **LM Link**, on every other
device in the link.

### Goals

- **G1.** Strata models appear in LM Studio's model list and can be loaded/unloaded from the LM Studio UI.
- **G2.** Bionic can select and use a Strata model for chat and code work (streaming, tool calls).
- **G3.** Other LM Link devices can load and use the same Strata models remotely, exactly like a local model.
- **G4.** Works on **Windows** first (NVIDIA RTX 5080 Laptop, LM Studio + Strata desktop app already installed),
  with **macOS** as a later phase. Linux keeps working via the upstream project.
- **G5.** Install, status-check, and uninstall are scripted, idempotent, and fully reversible.
- **G6.** Shipped as a **complete standalone package**: one self-contained repo/folder with a one-command install,
  doctor, and uninstall on each OS; no reliance on a dev checkout, upstream clone, or manual steps beyond the
  documented LM Studio settings.
- **G7.** **Generic OpenAI-upstream fallback:** the bridge is profile-driven and can register *any* OpenAI-compatible
  endpoint as an LM Studio model — Strata is just the first profile. Future engines (GUFO, Halogen, or a Strata on
  another machine reached over LM Link's network) plug in by adding a profile, not new code paths.
- **G8.** **Harness self-protection:** the bridge must never stop, swap, or restart a Strata server instance that an
  active agent session (including this one) is running on. Destructive lifecycle behaviour is opt-in and only ever
  pointed at non-protected servers.

### Non-goals

- Not a Strata fork or modification of the Strata engine itself (only its optional `/v1/models` patch, as upstream).
- Not a general OpenAI-proxy *product*: the bridge targets LM Studio's engine protocol only. (Generic upstream
  support in G7 means "any OpenAI-compatible server can be the backend of a registered model", not a standalone proxy.)
- No work on GUFO/Halogen integration specifics beyond keeping the profile mechanism open (see OQ-7).
- No cloud, no account, no traffic leaving the LM Link / localhost boundary.
- Upstreaming to StephenGenusa/strata-lmstudio-bridge is desirable but not required for this project.

## 2. Background — why this is needed

| Fact | Consequence |
| --- | --- |
| Strata runs its own server (OpenAI/Anthropic-compatible, default `127.0.0.1:8080`, one model at a time). | LM Studio cannot see, list or run Strata models. |
| The existing workaround is an LM Studio **plugin** ("openai-compat-endpoint"-style) pointed at Strata's URL. | The plugin lets the **chat UI** reach Strata, but **Bionic does not use plugins** — it only sees models LM Studio's own engines run. Hence "Bionic cannot use the plugin and does not recognize the model". |
| LM Link shares *LM Studio's* models across devices; it has no API to register an arbitrary OpenAI URL. | The only way to get Strata into Bionic and LM Link is to make LM Studio itself run "a Strata model" through its engine protocol. |
| [StephenGenusa/strata-lmstudio-bridge](https://github.com/StephenGenusa/strata-lmstudio-bridge) already does exactly this on **Linux + NVIDIA** by registering a custom engine named "Strata" in LM Studio. | We port that design, not invent a new one. It does not run on Windows or macOS. |

## 3. How LM Studio's engine protocol works (the contract we must satisfy)

LM Studio runs every GGUF model by starting a separate engine program (a `llama-server`):

1. LM Studio starts the program with `--model <file.gguf> --host 127.0.0.1 --port <random> --api-key <random>`
   plus context/GPU/batch settings.
2. It polls `GET /health` every 0.25 s until `200 {"status":"ok"}`; `503` means "still loading" and it keeps waiting.
3. It requests `GET /props` once (context size, slots, chat template, modalities, model path).
4. Every chat is `POST /v1/chat/completions` with OpenAI-style messages (streaming SSE).
5. It stops the program on unload; if the program exits on its own, LM Studio drops the model.

The engine is registered as a backend under `~/.lmstudio/extensions/backends/<engine-id>/` with a manifest whose
`"engine"` must be `llama.cpp` and `"runtime_kind"` must be `llama-server`, and is selected as the GGUF engine via
`lms runtime select`. LM Studio only uses this path when the setting `useLlamaCppEngineProtocolRuntime3` is `true`
(confirmed present in this machine's `settings.json`).

## 4. Architecture

```
Bionic / LM Studio UI / LM Link peers
        │
        ▼
LM Studio (engine protocol, localhost random port)
        │  --model <linked gguf> --host --port --api-key
        ▼
bridge  (engine program, one process per loaded model; profile-driven)
   ├── model in an OpenAI-upstream profile → forwards to that profile's URL
   │      · Strata profile, local: 127.0.0.1:8080 (may manage its lifecycle — see FR-10 protection)
   │      · any profile, remote:   http://<lm-link-host>:<port>/v1  (GUFO, Halogen, remote Strata, …)
   └── any other GGUF                 → execs the real llama-server (hard-linked fallback copy)
```

### Topologies

- **A — co-located (primary):** bridge, LM Studio and the engine all on one machine. Other devices use the models
  through LM Link. This machine is also the development/test bed: Bionic and Strata sit on the same host and we
  "pretend remote" (LM Link loopback / preferred-device tricks) until a real second host is available.
- **B — remote upstream (fallback & future engines):** the bridge registers a model whose upstream is *any*
  reachable OpenAI-compatible URL — e.g. Strata (or GUFO/Halogen) on another machine, addressed over LM Link's
  network. No lifecycle management; the bridge is a pure protocol adapter. This is the safety valve if the
  engine-protocol integration breaks after an LM Studio update, and the plug-in path for engines with no bridge of
  their own.

Components:

| Component | Role |
| --- | --- |
| **Engine installer** (`install.py` + entry scripts) | Creates the backend folder + manifest, links Strata models into `~/.lmstudio/models/strata/<name>/` (links, never copies), writes bridge config, selects the engine, warns about required LM Studio settings. Idempotent; `status` and `uninstall` counterparts included. |
| **bridge** (engine program) | Speaks the engine protocol; forwards `/health`, `/props`, `/v1/chat/completions` to the model's profile URL; enforces model identity; one-retry-before-first-token on upstream restarts; proxies anything else. Lifecycle management only for *managed* profiles (FR-3), subject to protection rules (FR-10). |
| **Profile registry** (`bridge.json`) | Per-upstream config: `url`, `api_key`, model catalog (name → GGUF path, vision projector), `managed: true/false`, lifecycle start/stop commands, `protected` servers/ports. Strata is profile #1; GUFO/Halogen/remote hosts are more entries, not code. |
| **Lifecycle manager** (managed profiles only) | Platform-specific: how to launch "engine serving model X" (Linux: `run-<model>.sh`; Windows desktop app / `strata` CLI: TBD in Phase 0), how to detect it is ready, how to stop it. Never applies to protected servers. |
| **`/v1/models` patcher** | Adds `created`/`owned_by` to Strata's `/v1/models` so strict OpenAI clients don't discard the list. Optional, revertible, marker-tagged. |
| **status tool** | Reports engine state, runtime versions, required LM Studio settings, largest model size (for the memory guardrail). |

## 5. Functional requirements

### FR-1 Engine registration
- Register a backend engine (id like `strata-win-x86_64-nvidia-cuda12-0.1.0`; mac id later) under
  `~/.lmstudio/extensions/backends/`, with a manifest LM Studio accepts on the platform.
- Hard-link (or copy on failure, e.g. cross-volume) the selected llama.cpp runtime's `llama-server(.exe)` and its
  DLLs as `llama-server-fallback` so non-Strata GGUFs keep working and survive runtime updates/removal.
- `lms runtime select` the Strata engine as the GGUF engine; detect and repair when LM Studio reselects another.

### FR-2 Model catalog
- Enumerate Strata models (platform-specific discovery: Linux `strata-*.json` run configs; Windows TBD — see OQ-2).
- Link each model's GGUF into `~/.lmstudio/models/strata/<name>/`; link an `mmproj-*.gguf` projector when the run
  config enables vision (drives LM Studio's pre-load image support decision).
- Never copy or modify Strata's model files; refuse to touch non-link files found at link paths.

### FR-3 Load lifecycle (per LM Studio load of a Strata model)

Lifecycle actions apply **only** to profiles with `managed: true` and **never** to protected servers (FR-10).

- If Strata is not running: start it for that model; wait until ready (default 600 s, configurable) while answering
  `503` on `/health`; fail the load with a clear message on timeout or wrong model.
- If Strata already serves the requested model: use it, whoever started it.
- If Strata serves a different model: stop it and start the requested one (single swap serialized by a lock) —
  unless that server is protected, in which case fail the load with "protected server serves X" (FR-10).
- On unload: stop Strata only if the bridge started it (`managed.json`); a manually started server keeps running.
- `--no-manage` mode: never start/stop/swap; use the running server, fail fast if it serves another model.
  **This is the default for same-machine installs where an agent session may be running (FR-10).**

### FR-4 Protocol behavior
- Verify the LM Studio `--api-key` on every request (401 otherwise).
- `/health`: `200 {"status":"ok"}` only when Strata is up, loaded, and serving exactly this model; `503` with a
  human-readable reason otherwise.
- `/props`: from Strata, plus `model_path`/`model_alias` set to the linked GGUF path (LM Studio matches instances by
  file), plus default keys for anything Strata omits.
- `/v1/chat/completions`: force `model` to the Strata model name; stream SSE through unchanged once the first token
  is committed; hold back and classify pre-first-token events so a pre-token error/503 triggers **exactly one**
  retry after Strata is ready again; pass post-token errors through; cancel upstream when the client disconnects.
- Tool calls and (when linked) images must pass through.
- Model identity is enforced: a chat for a model Strata no longer serves is refused (`503` with explanation) and the
  engine exits so LM Studio drops the model.
- Unknown paths/methods are proxied to Strata.

### FR-5 Fallback for non-Strata GGUFs
- Any `--model` not in the Strata catalog: exec the fallback `llama-server(.exe)` with identical arguments.

### FR-6 LM Link enablement
- Document (and have `status` check) that **LM Link → "Allow loading models on this machine"** must be on for
  peers to use Strata models; never edit LM Studio settings files while LM Studio runs.
- Warn about JIT/auto-unload TTL interactions (a JIT-unloaded Strata model stops a bridge-started Strata).
- Warn about memory guardrails: LM Studio refuses large Strata models ("insufficient system resources") because it
  estimates from file size; require the user to raise the limit or use Load Anyway.

### FR-7 Strata `/v1/models` patch (optional, `--no-patch-strata` to skip)
- Add `created` and `owned_by` fields to Strata's model list response so strict OpenAI clients accept it.
- Marker-tagged, validates result before saving, preserves permissions, exactly revertible.

### FR-8 Operations
- `install` / `status` / `uninstall` commands; idempotent; `status` prints largest model size and every setting to check.
- Structured log per engine (`strata-bridge.log`) and per upstream start (`strata-<model>.log`); one line per chat.
- Cross-process lock serializing upstream swaps; `managed.json` records bridge-started servers (pid + model).
- `doctor` command: checks LM Studio settings, engine selection, upstream reachability, protected-server state,
  and prints a plain-language fix list.

### FR-9 Upstream profiles (generic OpenAI fallback — G7)
- All upstream knowledge lives in the profile registry (`bridge.json`), not in code: URL, optional API key, model
  catalog, health/props quirks, lifecycle commands (optional).
- **Strata profile:** local server with optional lifecycle management (FR-3), `/v1/models` patch (FR-7).
- **Generic profile (topology B):** any OpenAI-compatible `/v1/chat/completions` endpoint; no lifecycle management;
  bridge synthesizes `/props` from profile config when the upstream lacks it; model identity enforced by config
  (the profile declares which model name(s) the endpoint serves).
- Adding GUFO, Halogen, a cloud endpoint, or a remote Strata = adding a profile entry + re-running `install`;
  acceptance-tested against a mock OpenAI server in CI (NFR-6).

### FR-10 Protected servers / harness self-protection (G8)
- Rationale: this development session itself runs on a Strata-hosted model (Qwen4-35B-A3B via Strata Desktop).
  Stopping or swapping that server would kill the assistant mid-task.
- The profile registry may list `protected` servers (by port and/or pid recorded at install time). The bridge
  **refuses** to stop, kill, or swap any protected server under any circumstance; loads that would require a swap
  fail with a clear message instead.
- Default posture on a machine where an agent session may be live: install with `--no-manage` semantics
  (`managed: false`) for the detected running Strata server; management mode is an explicit per-profile opt-in
  (`managed: true`), documented as "only on a machine with no live agent sessions, or accept that they drop".
- `status`/`doctor` always report which servers are protected and why.
- Never use `lms unload --all` (it hits every LM Link peer); unload by name only — this rule goes in the README
  and in `doctor` output.

### FR-11 Standalone package (G6)
- One folder/repo, no dev tools required at runtime beyond uv-managed Python: `pyproject.toml` (pinned Python 3.12,
  `psutil` only dependency), `bridge/` engine, `install.py`/`status.py`/`uninstall.py`, thin `install.ps1` /
  `install.sh` entry points, `README.md` quick start, `docs/`.
- Install is a single command per OS (e.g. PowerShell: `irm …/install.ps1 | iex` style one-liner or
  `./install.ps1` from the folder); it is idempotent and safe to re-run.
- `uninstall` fully reverts; the package never leaves files outside `~/.lmstudio/extensions/backends/<engine>/`,
  `~/.lmstudio/models/<profile>/`, and its own folder.
- Versioned releases (tag + zip) so deployment to another machine = download + one command.

## 6. Platform abstraction — Linux-isms and their replacements

The upstream bridge is stdlib-Python but Linux-bound. Every Linux dependency and its planned replacement:

| # | Linux dependency (upstream) | Where | Windows replacement | macOS replacement |
| --- | --- | --- | --- | --- |
| P1 | `fcntl.flock` | swap lock | `msvcrt.locking` or atomic `O_EXCL` lockfile (stdlib) | `fcntl` (unchanged) |
| P2 | `/proc/<pid>/stat` zombie check | `alive()` | `psutil.Process(pid).is_running()` + status check | `psutil` |
| P3 | `/proc/<pid>/cmdline` | `is_strata()` | `psutil.Process(pid).cmdline()` | `psutil` |
| P4 | `/proc/net/tcp` + `/proc/<pid>/fd` socket scan | `listener(port)` | `psutil.net_connections(kind='inet')` filter on laddr/port | `psutil` |
| P5 | `signal.SIGTERM/SIGINT/SIGHUP` handlers for graceful unload | `unload()` | Windows: LM Studio likely hard-terminates engines (TerminateProcess) — **verify in Phase 0 (OQ-3)**; fallback: no graceful unload, cleanup via stale-`managed.json` reaping on next start + optional external stop | signals work; `lsof`/psutil as on Windows |
| P6 | `os.killpg` process-group semantics | `stop()` | `CREATE_NEW_PROCESS_GROUP` / job object; `TerminateProcess` after timeout | `killpg` (unchanged) |
| P7 | `start_new_session=True` | `start()` | `creationflags=CREATE_NEW_PROCESS_GROUP \| DETACHED_PROCESS` | unchanged |
| P8 | `run-<model>.sh` start commands | Strata lifecycle | Strata-on-Windows launch (desktop app CLI or `strata launch` headless; OQ-2) | `run-*.sh` / app CLI |
| P9 | `install.sh` / `uninstall.sh` / `status.sh` (bash) | entry points | `install.py`/`status.py`/`uninstall.py` invoked via thin `.ps1` wrappers (or `pwsh`-native) | thin `.sh` wrappers around the same Python |
| P10 | `llama-server` binary + shared libs | fallback | `llama-server.exe` + DLLs (hard links OK on NTFS same volume) | `llama-server` (Mach-O) |
| P11 | uv-provided Python 3.12 | runtime | uv is cross-platform (not yet installed here — Phase 0) | unchanged |
| P12 | `~/.lmstudio` POSIX paths | all | same path (`C:\Users\<user>\.lmstudio`) — confirmed present | unchanged |

Decision: **one Python codebase**, all OS behavior behind a small `platformshim` module; `psutil` is the only
third-party dependency (uv-managed). Upstream's "stdlib only" property is relaxed for portability.

## 7. Non-functional requirements

- **NFR-1 Safety:** bind only to `127.0.0.1` (LM Studio's choice via `--host`); never expose Strata beyond loopback;
  LM Link provides the encryption for peers.
- **NFR-2 Non-destructive:** model files are linked, never copied or edited; the only edit to Strata is the
  marker-tagged, revertible `/v1/models` patch; uninstall restores everything.
- **NFR-3 License care:** unofficial use of LM Studio's engine protocol/manifest format; may change with LM Studio
  updates — the protocol recorder tool must be kept working. Confirm LM Studio's license permits this locally.
- **NFR-4 Performance:** bridge adds one local HTTP hop; streaming must not buffer (chunked pass-through).
- **NFR-5 Robustness:** a dead bridge must never leave LM Studio waiting forever (fail loads with messages);
  a crashed Strata is reported, not hung on.
- **NFR-6 Testability:** full test suite runnable with no LM Studio, no GPU, no model (simulated LM Studio folder,
  stand-in `lms`, placeholder GGUFs, simulated Strata, mock generic OpenAI server).
- **NFR-7 Live-session safety:** no install, doctor, or test step may stop, restart, or swap a Strata server that
  an active agent session depends on (FR-10). All Phase 0–3 work on this machine is read-only or additive with
  respect to the running Strata Desktop instance; destructive lifecycle tests happen only on a spare machine or a
  dedicated second Strata instance on a separate port.

## 8. Acceptance criteria

- **AC-1 (Windows, local):** After `install`, a Strata model appears in LM Studio, loads, and streams a chat in the
  LM Studio UI; tool calls work; unload stops the bridge-started Strata.
- **AC-2 (Windows, Bionic):** Bionic lists the Strata model, completes a multi-turn coding session with tool calls,
  and survives a Strata engine restart mid-session (one transparent retry before first token).
- **AC-3 (Windows, LM Link):** A second LM Link device loads the Strata model and chats with it; the first device's
  Strata is swapped only when a different model is requested.
- **AC-4 (coexistence):** Non-Strata GGUF models still load, chat, and unload normally through the fallback engine.
- **AC-5 (ops):** `install` twice = "Nothing to change."; `status` reports all settings; `uninstall` returns LM
  Studio to its pre-install state (engine reselected, links and engine folder removed, patch reverted).
- **AC-6 (tests):** Ported test suite (upstream has 35 tests) passes on Windows, plus new tests for the Windows
  shim paths (lock, listener lookup, process stop, detach).
- **AC-7 (macOS, later):** AC-1..AC-5 on macOS with the same acceptance scripts.
- **AC-8 (same-machine dry-run, protected):** with the live Strata Desktop server marked protected, the bridge
  loads that same model through LM Studio/Bionic and chats without ever stopping or swapping the server; a load of
  a *different* model fails with the "protected server" message. (Pretend-remote: run from the same box, option-
  ally via a second LM Studio profile/LM Link loopback.)
- **AC-9 (generic profile):** a mock OpenAI-compatible server (test harness) registered as a profile model yields a
  working load + streamed chat + tool-call passthrough through LM Studio, proving GUFO/Halogen/remote hosts need
  config only.
- **AC-10 (standalone deploy):** on a clean Windows machine with LM Studio + an engine installed, download the
  release, run one command, and reach AC-1; `uninstall` restores the machine.
- **AC-11 (real remote host, eventual):** topology A or B demonstrated between two physical machines on LM Link,
  including Bionic sessions from the laptop against the GPU box.

## 9. Assumptions

- A1. Same-machine setup on the primary Windows box: Strata desktop app + LM Studio + Bionic all on one RTX 5080
  Laptop machine (verified installed: `~/.lmstudio` with CUDA12/13 backends, Strata under
  `%LOCALAPPDATA%\Programs\Strata` + `~/.strata`).
- A2. Strata's Windows server exposes the same `/health`, `/props`, `/v1/chat/completions` surface as Linux
  (to be confirmed in Phase 0 — OQ-1).
- A3. LM Studio ≥ 0.4.x with engine-protocol runtimes; manifest format still `engine: "llama.cpp"`.
- A4. GPU memory: RTX 5080 Laptop 16 GB — pick Strata packs that fit alongside other models; guardrail warning applies.
- A5. **The active development session (this chat) runs on Strata Desktop with Qwen4-35B-A3B on this machine.**
  Its Strata server is the canonical protected server (FR-10). All work here treats it as untouchable.
- A6. "Pretend remote" testing on one machine is acceptable for interim validation (AC-8); a real second host
  (AC-11) is planned but not a blocker for shipping v1.

## 10. Open questions (resolved in Phase 0)

- **OQ-1.** ~~Does the Windows Strata server answer `/health` (with `model`/`loaded`) and `/props` identically? If
  `/props` is missing, the bridge synthesizes it (context size, slots, template) from the run config.~~
  **ANSWERED (Phase 0 probe):** yes — `/health` unauthenticated with `model`/`loaded`/`status`; `/props`
  (auth required) has `default_generation_settings.n_ctx`, `total_slots`, `model_alias`, `chat_template`.
  No props synthesis needed. Also `/v1/models` already includes `created`/`owned_by` (FR-7 patch unnecessary).
- **OQ-2.** ~~How do we start "Strata serving model X" headlessly on Windows?~~
  **ANSWERED (Phase 0 probe):** `%LOCALAPPDATA%\Strata\components\control\<ver>\python\python.exe -m serve.server
  --engine strata --config <instance.json> --host <h> --port <p> --ready-file <path>`, cwd = control dir;
  per-model configs at `~\.strata\data\native-instances\<uuid>.json`.
- **OQ-3.** ~~How does LM Studio terminate engine processes on Windows (graceful signal equivalent vs TerminateProcess)?
  Determines whether FR-3's "stop on unload" can run in-process or needs stale-managed reaping.~~
  **ANSWERED (Phase 0 spike, 2026-12-12):** on `lms unload`, LM Studio terminates the engine process
  (custom exe gone within seconds, no orphan). No graceful-signal channel exists on Windows; the bridge
  must treat unload as hard termination → keep stale-`managed.json` reaping as the cleanup path for
  engines *it* started, and never assume in-process shutdown hooks run.
- **OQ-4.** ~~Does LM Studio accept a manifest whose program is a Python launcher (`.cmd`/`.exe` wrapper or
  `python.exe` + script args) for a `llama.cpp`/`llama-server` runtime kind on Windows?~~
  **ANSWERED (Phase 0 spike, 2026-12-12):** `.cmd`/`.bat` **fail** — LM Studio is Electron and
  `child_process.spawn` throws `spawn EINVAL` for batch files. The program **must be a real `.exe`**.
  A hand-built C# exe (compiled with the Windows-builtin `csc.exe`, zero dependencies) works end-to-end:
  launched with llama-server-style argv (`--model --host --port --api-key --chat-template-file --ctx-size`
  …), `/health` + `/props` polled, model reports loaded, `/v1/chat/completions` forwarded (as
  `stream:true` — the engine must speak SSE). Manifest acceptance requires a *complete* valid manifest
  (cloning a real one works; stripped-down manifests are silently ignored) and the backends folder is only
  scanned at LM Studio startup. **Design impact:** the Windows engine ships as a small native exe
  (C# via csc, or a bundled runtime), not a script wrapper.
- **OQ-5.** Bionic specifics: does Bionic honor `mmproj` vision linking, and are tool calls from a *remote* LM Link
  device verified end-to-end? (Upstream marks these "not yet verified".)
- **OQ-6.** Should this repo be a fork/PR against upstream, or standalone with a sync strategy? (Default: standalone
  `mike-strata-lmlink-bridge`, MIT, with upstream credits; offer PR later.)
- **OQ-7.** GUFO / Halogen specifics: do they expose plain OpenAI `/v1/chat/completions` (then a generic profile
  works as-is), and do they need `/props` synthesis, special model naming, or vision metadata? Collect docs when
  they're installed; no design change expected.
- **OQ-8.** LM Link addressing for topology B: over LM Link's mesh, is a remote engine's port reachable directly
  (Tailscale-style IP:port), or must the remote hop go through that machine's LM Studio? Determines whether
  generic profiles point at `http://<peer>:<port>` or at the peer's LM Studio server URL.
- **OQ-9.** ~~Second Strata instance on a spare port (for destructive lifecycle testing without touching the
  protected desktop server): does Strata support a second concurrent server instance, and does the 16 GB GPU allow
  two loaded models? If not, lifecycle-management testing waits for the real second host (AC-11).~~
  **ANSWERED (2026-12-13, live test):** Strata **does** support a second concurrent instance — a spare
  Inkling-2-Mini-SQv2-20 (19.4 GB) was launched headless on port 18600 through the bridge's managed-start
  recipe while the live server (pid 11872, port 18500) kept serving untouched. The 16 GB GPU does **not** hold
  two loaded models (the live one uses ~12.9/16.3 GB), so the spare ran RAM-only placement
  (`--vram-experts-gb 0 --ram-experts-gb 24`, max-context 8192) and cold-loaded in ~50 s. The full Windows
  lifecycle was then proven end to end: load → chat round-trip; **hard-kill of the engine** (what LM Studio
  does on unload — no signals exist there) left the spare running as an orphan, and relaunching the same model
  **reused** it (no second start); loading an alias entry **swapped** (old instance stopped, new one started,
  ready in 43 s, chat OK); and an entry pointing at port 18500 was **refused** ("pid 11872 listens on a
  protected port"), live server verified intact afterwards. Destructive lifecycle testing no longer waits for
  a second host; AC-11 (real remote LM Link networking) remains open. The test also exposed a real bug —
  the Windows start recipe passed a bare `--host` before `--port`, which argparse rejects — fixed with a unit
  test (commit `7bb5cf9`).

## 11. References

- [StephenGenusa/strata-lmstudio-bridge](https://github.com/StephenGenusa/strata-lmstudio-bridge) — the Linux original (design + tests to port).
- [Niko1221/Strata](https://github.com/Niko1221/Strata) — Strata engine (Windows/Linux/Mac installers, `strata launch`, OpenAI/Anthropic APIs).
- [LM Studio — Using LM Link](https://lmstudio.ai/docs/developer/core/lmlink) · [LM Link overview](https://lmstudio.ai/link)
- [LM Studio — OpenAI compatibility endpoints](https://lmstudio.ai/docs/developer/openai-compat)
- [LM Studio Bionic](https://lmstudio.ai/) — agent for work and code.