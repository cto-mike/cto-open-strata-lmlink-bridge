# Phase 5 brief - macOS port (tester: shrapnelrp)

This brief is the kickoff document for the macOS port of the Strata / LM Studio bridge.
It is written for a human tester **and** for the tester's local Strata agent: if you are an
agent, follow this file top to bottom and obey section 4 before touching anything.

- **Repo:** [private-repo-url] (public;
  cloning works without a login)
- **Base:** latest `main` (at the time of writing: `7640e8f` plus the commit carrying this brief)
- **Branch:** `phase5-macos`, finished as a pull request. Do not push to `main` directly.

## 1. What this project is

A bridge that lets LM Studio (and Bionic) load models served by **Strata** as engine-protocol
runtimes, with a generic OpenAI-compatible fallback for other upstreams (GUFO, Halogen, remote
hosts). Phases 0-4a built and validated the Windows path (v0.1.0 released). Phase 5 ports the
same architecture to macOS.

## 2. Machine requirements (the tester's Mac)

- macOS on Apple Silicon (preferred; the PLAN says "any Apple Silicon machine with Strata +
  LM Studio")
- **Strata** desktop app installed and working. It must expose the same OpenAI-compatible API
  as the Windows build: `/health`, `/v1/models`, `/v1/chat/completions`
- **LM Studio** installed
- Python 3.11+ and `uv` (or pip + venv), and `git`
- At least one GGUF model on disk for the acceptance chat/tool-call test
- Read-only probe first (section 9, step 4) to confirm the API shape before writing code

## 3. Access and workflow

1. Clone: `git clone [private-repo-url]`
   (public - no account needed to read or download).
2. Pushing: `shrapnelrp` is a repo collaborator (added before the repo owner transfer from
   `[redacted-account]` to `mikeomni`; collaborator lists survive ownership transfer - verify under
   Settings -> Collaborators if a push is rejected).
3. Work on branch `phase5-macos`; open a pull request against `main`. No direct pushes to
   `main`, no force-pushes.

## 4. Safety rules - read before touching anything

- **FR-10 / NFR-7:** never stop, restart, or swap a live Strata server that is serving an
  active session - **including your own assistant session**. The Windows build implements
  protected ports (`bridge.json` -> `protected_ports`) and refuses to stop anything on them;
  keep that behaviour and apply it on macOS.
- During exploration keep the bridge **unmanaged** (`managed: false` in bridge.json): LM Studio
  only talks to an already-running Strata and never starts/stops it. Enable management only
  after the lifecycle has been proven on a spare instance.
- Destructive lifecycle tests (hard-kill, swap, unload) run only against **spare Strata
  instances on spare ports** or against mocks. See the OQ-9 journal entry in `PROGRESS.md`
  for the proven pattern on Windows.
- Never run `lms unload --all` or any equivalent bulk action.

## 5. Read first, in this order

1. `README.md` - what the bridge does. (The quick start is Windows-only on purpose; macOS
   docs are a Phase 5 deliverable.)
2. `SPEC.md` section 8 - acceptance criteria, especially AC-1, AC-5, AC-6, AC-7.
3. `PLAN.md` - the Phase 5 section (scope) and the risk register.
4. `PROGRESS.md` - the build journal. "Resume here" plus the OQ-9 and config-helper entries
   show the working style and the hard-won lessons (BOM tolerance, start-recipe argv shape,
   protected refusal ordering).

## 6. Scope (PLAN.md, Phase 5)

- **Shim macOS branch:** psutil everywhere, `fcntl`-based lock, real signals (SIGTERM/SIGINT
  process control), `run-*.sh` or the Strata app CLI for per-model launch, Mach-O
  `llama-server` fallback engine.
- **Installer adaptation:** `bridge/installer.py` carries Windows paths and logic (LM Studio
  home, backend folder layout, engine registration). Port what macOS needs; verify the real
  `~/.lmstudio` layout on the target machine rather than assuming.
- **Engine entry point:** Windows uses a compiled C# exe (`engine/`). On macOS a Python entry
  point or a small launcher is acceptable - decide during implementation and document the
  choice in the journal.
- **Docs:** extend the README quick start with a macOS section; record results (below).
- **Tests:** keep the existing suite green on macOS; add macOS-specific tests for the shim
  paths (lock, listener lookup, process stop, detach) - the macOS mirror of what AC-6 did
  for Windows.

## 7. Exit criteria (SPEC section 8)

**AC-7: AC-1..AC-5 on macOS with the same acceptance scripts.** Concretely:

- **AC-1:** after install, a Strata model appears in LM Studio, loads, and streams a chat in
  the LM Studio UI; tool calls work; unload stops the bridge-started Strata.
- **AC-4:** non-Strata GGUF models still load, chat, and unload normally through the fallback
  engine.
- **AC-5:** `install` twice reports "Nothing to change."; `status` reports all settings;
  `uninstall` returns LM Studio to its pre-install state.
- **AC-6 (test mirror):** the ported suite passes on macOS plus new tests for the macOS shim
  paths.

Record results in `docs/VALIDATION.md` (create it; include macOS version, Apple Silicon model,
LM Studio version, Strata version, and the model used) **and** a `PROGRESS.md` journal entry.

## 8. Conventions (keep the repo consistent)

- Conventional commits: `feat:`, `fix:`, `test:`, `docs:`; short subject, body explains why.
- `PROGRESS.md` is **append-only**: add journal entries, update "Resume here" and
  "Last updated"; never rewrite earlier entries.
- Timestamps span time zones (mikeomni: GMT-5; shrapnelrp and the Forgejo server: GMT+8;
  others may differ): write explicit UTC offsets for wall-clock times in journal entries and
  docs, e.g. "21:17 EST (GMT-5)" - never a bare HH:MM.
- CLI output is **ASCII only** (em dashes render as mojibake under redirected console
  codepages; the rest of the codebase is ASCII).
- JSON: read with `utf-8-sig` (BOM tolerance), write **without BOM**
  (`Path.write_text(..., encoding="utf-8")`).
- Python environment: `uv` or `.venv` per `pyproject.toml`; tests run with
  `python -m pytest tests -q`.
- The PowerShell 5.1 quirks noted in PROGRESS.md are Windows-only; on macOS use
  bash/zsh equivalents.

## 9. Suggested first steps for the local agent

1. Clone the repo; create branch `phase5-macos` from `main`.
2. Run the baseline: `python -m pytest tests -q`. The core is platform-agnostic (73 tests at
   the time of writing); note pass/fail **before** changing anything, so later red is known
   to be yours.
3. Read the five documents in section 5; append a short plan to `PROGRESS.md` as a journal
   entry.
4. Probe the local Strata **read-only** (`python config.py probe http://127.0.0.1:<port>` or
   `curl http://127.0.0.1:<port>/health`) and confirm the API shape matches the Windows build
   before writing any code.
5. Implement the macOS shim branch incrementally; tests first where practical; keep the
   suite green at every step.
6. When AC-1 and AC-5 are demonstrated on the Mac: write `docs/VALIDATION.md`, add the
   journal entry, and open the pull request.

## 10. Repo map

| Path | What it is |
|---|---|
| `bridge/` | the package: `core.py` (protocol + profile registry), `shim.py` (OS layer), `installer.py` (LM Studio integration), `configtool.py` (config helper: validate/add-model/checklist/probe), `config.py` (registry schema), `strata_server_patch.py` (optional /v1/models field patcher) |
| `engine/` | engine entry points (Windows C# today; macOS choice is Phase 5 work) |
| `tests/` | pytest suite (5 files, 73 tests at time of writing) |
| `upstream/` | reference clone of the original cross-platform project - read-only reference, do not modify |
| `config/bridge.example.json` | example profile registry |
| `tools/make_release.ps1` | release packaging (Windows; extend or mirror for macOS as needed) |
| `SPEC.md`, `PLAN.md`, `PROGRESS.md` | requirements, phase plan, build journal |

## 11. Prompt template (paste into your local Strata)

> Read `docs/PHASE5-BRIEF.md` in this repository and follow it. You are performing Phase 5
> (the macOS port) of the Strata / LM Studio bridge. Obey the safety rules in section 4
> before touching anything. Start with the first steps in section 9, and append every
> meaningful step to `PROGRESS.md` as you go.