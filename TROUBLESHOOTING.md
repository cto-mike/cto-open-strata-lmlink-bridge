# TROUBLESHOOTING — Strata ↔ LM Studio / LM Link bridge

> Living document: symptom → cause → fix. **Update this file whenever install, engine, or config
> behavior changes** (note it in the PROGRESS.md journal). Windows-first; macOS differs only in
> link type (symlinks instead of hardlinks) and paths (`~/.lmstudio/...` vs `%USERPROFILE%\.lmstudio\...`).
>
> Detailed evidence and full incident write-ups: [archive/TROUBLESHOOTING-evidence.md](archive/TROUBLESHOOTING-evidence.md).
>
> Last updated: 2026-12-18 EST (GMT-5) — condensed; verbose evidence moved to the archive above.

## How it fits together (30 seconds)

- LM Studio loads the bridge runtime (`strata-bridge.exe`) as the engine for Strata models; it
  answers LM Studio's engine protocol locally and forwards chat/completions to the **Strata
  server** (or any OpenAI-compatible upstream).
- Served GGUFs are **hardlinks** (Windows) / symlinks (macOS) under
  `<LM Studio models>\strata\<model-name>\`, created from Strata's run configs — nothing is copied.
  Links are named after the **model** (`<model-name>/<model-name>.gguf`), never the source file.
- The engine reads `bridge.json` next to the exe in
  `%USERPROFILE%\.lmstudio\extensions\backends\strata-windows-x86_64-<version>\`, written by
  `install.ps1` → `bridge/installer.py` **from Strata's run configs**
  (`%USERPROFILE%\.strata\data\native-instances\*.json`): `name` = `model_name`, `gguf` = the
  `--native` path, `url` = `http://127.0.0.1:<port>`, `api_key` = the run config's.
- GGUFs **not** listed in `bridge.json` go to LM Studio's regular llama.cpp backend — by design.

## The bridge assumes no changes from the Strata end

> **Warning.** The bridge only knows a snapshot taken at install time: `bridge.json` and
> `strata-launch.json`, written by `wizard.ps1` / `install.ps1` from Strata's run configs. Strata
> can change underneath you at any time — switching the loaded model rewrites the live run config
> **and rotates its api key**; engine/GPU changes do the same. After **any** Strata-side change,
> re-run `wizard.ps1` (or `install.ps1`) and restart LM Studio, or the bridge keeps working from
> the stale snapshot. Tested: Qwen4-35B-A3B variants; other models unverified.

## Where each name comes from

| What you see | Where it comes from | How to change it |
|---|---|---|
| Picker entry name | Linked GGUF's **filename** — named from the run config's `model_name` with a `cslb-` prefix (codenames like `Trunk40` no longer surface). Entry `link_name` overrides as-is; `name_prefix` in `bridge.json` changes/disables it (`""`). | `config.ps1 add-model --name <n> --set link_name=<name>`, re-run `install.ps1`, reload in LM Studio. |
| Loaded model's display name | Passthrough of Strata's `/props` `model_alias` — the run config's `model_name` with the quant suffix stripped. **Not** the GGUF's internal metadata. | Change the Strata model / `model_name`; follows on the next load. |

- Bionic over LM Link shows only the indexed name; since 2026-12-16 bridge-served names get the
  `cslb-` prefix automatically — after upgrading, re-run `install.ps1` once, restart LM Studio,
  pick the **new** Bionic entry.
- **After a rename, Bionic may keep the old name** (cached id → `Indexed model not found`; a Bionic
  restart does not clear it): pick the **new** entry; the orphan is harmless.

## When to re-run `install.ps1` (and when you don't need to)

Every run re-reads Strata's run configs and re-syncs entry/link name, the `--native` GGUF path +
shards, the vision mmproj, the port (`url`), the `api_key`, and the `strata-launch.json` self-heal
record.

Re-run it when:

- you **swap the model** served on a port (else the bridge keeps the old link and `doctor`/`status`
  flag the `/health` mismatch);
- you **add a model / instance** in Strata (new run config → new entry + links);
- Strata **moves or renames the GGUF**, or creates a **new run-config file** for the same model
  (self-heal would read a stale key);
- you installed a **new bridge version**, or the runtime files changed.

You do **not** need to re-run it when Strata **rotates the key in place** (the engine re-reads the
live key at request time — self-heal, see the 405 runbook; re-running is harmless), or when nothing
on the Strata side changed.

After **any** re-run: restart LM Studio (or eject + reload the model) — the engine reads
`bridge.json` only at startup, and LM Studio indexes the library at startup.

## Symptom: leftover state after experiments — stale saved connections, phantom picker entries

Wizard runs and interrupted installs can leave **known-good records** (saved connections — server
address and, on split hosts, the api key **in plaintext**) and **dummy models** (registry entries
backed by the 24-byte placeholder GGUF, picker link under `models\strata\<name>\`). `.\clean.ps1`
lists what is there and changes nothing; to remove it:

```powershell
.\clean.ps1 --connections   # delete the saved connection records (also clears the stored api keys)
.\clean.ps1 --dummies       # delete each dummy fully: placeholder GGUF + picker link + registry entry
.\clean.ps1 --all           # both
```

It only touches placeholder-backed entries — never real models or the installed engine — and
leaves `strata-launch.json` alone. After removing dummies, restart LM Studio to re-index.

## Symptom: `405 … authentication_error … Invalid or missing API key`

Canonical failure: a **stale API key in `bridge.json`**.

- Strata requires a Bearer key on `/v1/chat/completions` and `/v1/models`; the key lives in the run
  config (`%USERPROFILE%\.strata\data\native-instances\*.json`, field `api_key`) and Strata
  **rewrites it** whenever the run config is rewritten — the installer copies it **at install time**
  only. It looks healthy because `/health` is **unauthenticated**: health checks stay green while
  chat POSTs are rejected.
- The bridge **self-heals on the same machine**: on a key rejection (401, or 405 +
  authentication_error) it re-reads the current key from Strata's run config (path in
  `strata-launch.json`) and retries once, silently (`strata-bridge.log`: `retry: the upstream
  rejected the api key; …`). A split-host client has no run config to read — `doctor.ps1` reports
  the stale key as **WARN before** any chat fails.

Diagnose (read-only):

1. `.\doctor.ps1` — probes `/v1/models` **with** each configured key: `accepted`, **REJECTED**
   (stale/wrong), or **MISSING** (upstream wants one, none configured).
2. Open the run config whose `port` matches `bridge.json`'s `url`; note its `api_key`.
3. Compare with `bridge.json` → `models[].api_key`. Mismatch = found it.
4. Or probe directly (appendix A): `GET /v1/models` → `200` good, `401`/`405` stale.

Fix:

1. Easiest: re-run `.\install.ps1` — re-reads the run configs and re-syncs the key (and links).
2. Or hand-edit `bridge.json` → `models[].api_key` to the current value.
3. In LM Studio, **eject the model and reload it** — the engine reads `bridge.json` only at startup.
4. Verify: `strata-bridge.log` shows a fresh startup line and successful chat lines.

## Symptom: `error loading model: unknown model architecture: ''`

- Cause (seen 2026-12-17, engine 0.2.0 → 0.3.0): engine selection is per `name@version` — a
  version bump installs a new runtime folder and the selection falls back to native llama.cpp,
  which loads the 24-byte placeholder and reports its empty architecture (the bridge is never
  invoked — no `strata-bridge.log`). Same on a fresh machine where the final select was skipped.
- **Fix:** `lms runtime select strata-windows-x86_64@<version>` (printed by the installer's
  WARNING; also flagged by `doctor.ps1`), then restart LM Studio / Bionic.
- **Verify:** `lms runtime ls` shows the ✓ on `strata-windows-x86_64@<version>`; a
  `strata-bridge.log` appears after a load attempt.

## Symptom: load fails or hangs — "upstream not reachable"

- The bridge is a **pure forwarder**: something must already be listening at the entry's `url` —
  for Strata, Desktop's **server mode**. If off (or dead), loads and chats fail with connection
  errors. Fix: turn server mode on, then `config.ps1 probe <url>` to confirm.
- `install.ps1` defaults to `managed: false`. Managed mode (`install --manage`, same-machine only)
  starts/swaps the Strata server on load — and never stops a server it did not start (FR-10).
  Split-host entries never carry a start recipe.
- Any OpenAI-compatible server works behind the `url` (llama.cpp server, vLLM, Ollama…).
- Strata on a different port than `bridge.json`'s `url`: compare the run config's `port` with
  `url`; fix `url` or re-run the installer.
- Cold loads are slow by design: the engine waits for Strata (`wait_for_strata_s`, default 600 s;
  `engine_ready_s` measured up to ~960 s on the reference box). "Hung" is often just slow.

## Symptom: split-host load stalls near the end (~97%), then "Server stopped." / model unloads

- Observed 2026-12-16 ~02:00 EST: remote Strata up and serving, clean install, but the load bar
  stalled near 100% → "Server stopped." Cause: an older readiness gate accepted **only** `/health`
  `loaded: true`; some Strata builds have no `/health` (404).
- **Fixed 2026-12-16 (02:16 EST):** readiness falls back to `/v1/models` (same check
  `config.ps1 probe` uses); a rejected key (401/403/405) fails the load immediately with a fix
  hint; an upstream `/props` 404 is synthesized. If you hit this: update, re-run
  `install.ps1`/wizard, restart LM Studio.

## Symptom: first reply after a load is slow (tens of seconds); later replies are fast

- Expected, not a fault: LM Studio spawns the engine + Bionic's mesh session (~10–15 s), then a
  cold **prefill** of the system prompt + tool schemas (~35.7K context on turn one); later turns
  reuse the warm KV cache. If **every** reply is slow, look elsewhere: a cold Strata model load or
  upstream latency.

## Symptom: the context-length slider seems ignored — what context actually applies?

- For bridge-served models the slider is **cosmetic**: the effective window is the run config's
  `--max-context` (131072 = **128K** on the dev machine), reported via `/props`
  (`strata-bridge.log`: `props: n_ctx=131072`). The slider's ceiling comes from the indexed GGUF's
  metadata, not Strata.
- Leave the slider alone. To change the window: change the context setting in Strata for that
  model/instance, restart the Strata instance, reload in LM Studio.

## Symptom: Bionic says "Not enough context space …" while LM Studio chats fine

- This Strata build has no `/props` (404), so the bridge **synthesizes** one from the entry:
  advertised window = `props.context_length`, **defaulting to 4096** (LM Studio's `--ctx-size` does
  NOT feed it — observed 2026-12-16: `--ctx-size 1310` still logged `props: n_ctx=4096 slots=1`).
  Bionic pre-checks against the **advertised** number and refuses client-side; LM Studio copes by
  trimming history.
- The **real** window is unchanged and usually much larger — upstream reported
  `context_length: 131072` (128K) for `inkling-2-mini-sq-20` via `/v1/models` in the same session.
- Fix for an existing entry:
  1. `.\config.ps1 probe http://<server>:<port> --api-key <key>` — the `context:` line shows the
     upstream window.
  2. `.\config.ps1 add-model --name <entry-name> --set props.context_length=<that number>`
     (upserts; other fields untouched).
  3. Reload in LM Studio, then start a **fresh** chat; the log should show `props: n_ctx=<number>`.
- New registrations need no step (the wizard records `props` from `/v1/models` automatically). Also
  check Bionic's Settings → Context Override. The placeholder GGUF's missing metadata is a red
  herring (the `GGUF_STUB` fix only matters for LM Studio's own load settings).

## Symptom: Bionic errors "Engine protocol tool call 0 did not return a name"

- A **LM Studio-side bug**, not the bridge or Strata (validated live 2026-12-18 18:25 EST): the
  engine-protocol runtime sometimes loses the `function.name` from a streamed tool call's first
  delta and aborts the turn (critical, `internal_server_error`).
- **It is intermittent: press Retry** — the same stream shape succeeds next attempt. It can also
  hit Bionic's shell-approval reviewer session ("Approval reviewer failed: …" inside the "Confirm
  shell command" dialog).
- Filed upstream 2026-12-18:
  [lmstudio-bug-tracker #2785](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/2785)
  (reproduced on 0.4.31+1). Related-but-closed:
  [#1922](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/1922) (corrupted tool_call
  *arguments*, 0.4.14 era — different failure mode);
  [#649](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/649) (server-side mirror
  image, fixed 2025). Upvotes on #2785 help.
- Tracked in this repo as **issue #1**:
  <https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/1> (the canonical internal
  Forgejo repo carries the same issue).

## Symptom: vision (image input) not offered in Bionic for a bridge-served model

Two independent levers — Bionic's image upload needs **both**; props alone are not enough (live-
tested 2026-12-16 05:43 EST: `props.modalities.vision=true` set and served, yet Bionic still said
"can't view images").

### 1. The projector file (what Bionic/LM Studio actually keys on)

LM Studio decides image support by an **`mmproj-*.gguf` next to the model GGUF** — not `/props`.
The file is **never loaded locally** (inference happens on the Strata server); it only flips the
image button. Since 2026-12-18 the wizard searches for a family match after a split-host install
and links/records it on one "Y". By hand:

1. Find a projector, e.g.
   `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf` (search your models dir for
   `mmproj*`; any same-family projector works).
2. Hard-link (or copy) into the entry's picker folder:
   `New-Item -ItemType HardLink -Path "D:\AI\lmstudio\models\strata\<entry>\mmproj-<name>.gguf" -Target "<projector path>"`
3. Record **the picker-folder copy** (survives the original being moved/deleted):
   `.\config.ps1 add-model --name <entry-name> --mmproj "D:\AI\lmstudio\models\strata\<entry>\mmproj-<name>.gguf"`
   (since 2026-12-18; before that `--set "mmproj=..."` works the same).
4. Reload in LM Studio, then start a fresh Bionic chat.

### 2. The advertised props (entry `props.modalities`)

- The bridge synthesizes `/props` with `modalities: {vision: false, video: false, audio: false}`
  **defaults**, so a vision-capable model looks text-only unless the entry says otherwise.
- Strata's `/v1/models` reports `architecture.input_modalities` per model (e.g. `["text", "image"]`
  for `inkling-2-mini-sq-20`, observed 2026-12-16); since 2026-12-16 the wizard records
  `props.modalities` automatically.
- Fix for an **existing** entry:
  1. `.\config.ps1 probe http://<server>:<port> --api-key <key>` — check input modalities.
  2. `.\config.ps1 add-model --name <entry-name> --set props.modalities.vision=true` (`--set`
     handles nested keys).
  3. Reload in LM Studio — the bridge reads the entry at startup.

## Symptom: wrong model shown, or "serving another model"

- `status.ps1` / `doctor.ps1` compare `/health`'s `model` against the `bridge.json` entry name; a
  mismatch means Strata serves a different model on that port → re-run `install.ps1` after changing
  Strata's model.
- For a **renamed entry** (picker name differs from the served id, e.g.
  `pc2-inkling-2-mini-sq-20` vs `inkling-2-mini-sq-20`), record the served id as `"serves"` in the
  entry (wizard offers it; addable by hand): comparisons and the load check use `serves or name`,
  chats go under the served id. Without it a rename reads as a mismatch by design.

## Symptom: switched the model in Strata — LM Studio errors afterwards

Strata serves **one model per port**; switching rewrites the live run config *and rotates its api
key*. Three design behaviors (observed 2026-12-15, confirmed in `strata-bridge.log`):

- **"…llama-server … exited before becoming healthy. exitCode=1"** — the bridge found a different
  model upstream and gave up on purpose (`giving up: Strata is serving 'X', not 'Y'`). A guard,
  not a crash.
- **The new model never appears in the picker** — links are scanned at LM Studio startup and the
  registry only gains entries when the installer runs. Let Strata settle, re-run `wizard.ps1`, then
  **restart LM Studio** (`lms runtime select` alone changes nothing).
- **`check_tensor_dims: tensor '…' not found`** — LM Studio's *native* llama.cpp loader, not the
  bridge (`strata-bridge.log` stays silent): the load went through the llama.cpp runtime instead of
  the strata runtime (Strata's GGUFs may need a newer runtime than yours). Fix:
  `lms runtime select <alias>`, restart, load from the `strata` folder — a restart alone is not
  enough when the strata runtime is not the *selected* engine (confirmed 2026-12-15 22:13 EST).
  The wizard now runs `lms runtime select` for you.

Also expect **stale-key rejections after a switch** (see the 405 section); the installer takes the
**newest-written** run config per port. On a split-host client, get the current key from the server
admin.

**Recovery, same machine:** Strata finishes loading → `wizard.ps1` → restart LM Studio → load the
served model. To revert: switch Strata back and reload — no reinstall needed.

## Split-host setup: Strata on another machine

The README's claim — *the Strata host does not need LM Studio or LM Link* — is true **at runtime**:
the server needs only Strata listening on `0.0.0.0:<port>` (+ firewall rule); the bridge in LM
Studio on the **client** proxies chat over HTTP. LM Studio must run on *some* mesh machine (LM
Link only exposes models LM Studio has indexed).

But the **installer is a same-machine tool**:

- `install.ps1` reads Strata's run configs and hardlinks GGUFs from Strata's local store; without
  them it exits: *"no Strata run configs found … run Strata's setup first, or pass `--config`"*
  (`bridge/installer.py`).
- It needs LM Studio with at least one llama.cpp runtime, else: *"no llama.cpp backend found to
  fall back to"*.
- `config.ps1 add-model` needs an installed `bridge.json` ("run install first") — it cannot be the
  first step on a fresh client; `install.ps1 --no-models` can.

> **Prefer a guided flow?** `.\wizard.ps1` (macOS/Linux: `python3 wizard.py`) asks the questions
> for steps 1–3 (address/port/key, probe + model names, GGUF — empty → 24-byte placeholder),
> installs, verifies, and saves a **known-good record** of every clean install (address + key),
> reloadable from a number later.

1. **A local GGUF — or a placeholder.** The bridge never reads the file's contents (pure proxy;
   matches the *path*), so it need not be a real copy. The wizard generates a 24-byte placeholder
   (valid GGUF header, no tensors) when the prompt is empty; by hand, any file at the stand-in's
   `--native` path works.
2. **Write a minimal stand-in run config** (`model_name` and `--native` required):

   ```json
   {
     "model_name": "qwen4-35b-a3b-ud",
     "host": "192.168.1.50",
     "port": 18500,
     "api_key": "<the key the server admin shares>",
     "args": ["--native", "D:\\models\\local-copy.gguf"]
   }
   ```

   `host` must be the **server's real address**: the installer rewrites `0.0.0.0` to `127.0.0.1`,
   so copying a server run config verbatim would point the bridge at the client itself.
3. **Install:** `.\install.ps1 --config client-model.json` — backend, GGUF link and `bridge.json`
   come from that file.
4. **Verify:** `.\config.ps1 probe http://<server>:<port> --api-key <key>` — must list the served
   model under `serves:` and exit 0 (missing `/health` is fine — see below).
5. `lms runtime select strata-windows-x86_64-<version>`, restart LM Studio, load the model.

**Runtime first, model later?** `.\install.ps1 --no-models` installs the backend alone (never
touches existing entries). Then re-run the `--config` install, or copy the GGUF under
`strata\<model-name>\` and register it: `.\config.ps1 add-model --name <model> --url
http://<server>:<port> --api-key <key>` (no `gguf` field needed — the engine matches a GGUF inside
`strata\<entry-name>\` to that entry).

Afterwards: `doctor.ps1` probes the key (REJECTED = rotated → push the new key with
`config.ps1 add-model --api-key …`); Bionic renaming uses the same `link_name` mechanism. **No
self-heal** on split hosts (next section).

### Verifying a remote Strata address (before or after the wizard)

Three things that look like failures but are not: a browser at `http://<server>:<port>/v1` saying
"Not found" (expected — `/v1` is not a route; real endpoints are `/health`, optional — some builds
404 — and `/v1/models`, which needs the key: `401` without it proves the server is **reachable**);
a "Could not reach" message (connection-level only — timeout, refused, DNS; any HTTP answer counts
as reachable, so installing before the server is up is safe); and a key prompt that echoes nothing
(input is hidden — after Enter the wizard prints a fingerprint `key received: N characters
(ab...xy)`; check length and first/last chars).

To verify at any time:

```powershell
.\config.ps1 probe http://<server>:<port> --api-key <key>
```

Output: `serves: <model id>` + exit 0 = ready. `REJECTED` = stale/wrong key. "wants an api key" =
no key sent. `FAILED (…)` with no HTTP answer = not listening or a firewall blocks the port. A
`404` on `/health` alone is fine.

## API keys across two hosts (split-host)

- The key is a property of the **Strata server**, not of LM Studio. The client's `bridge.json`
  must carry the server's **current** key.
- Manual workflow: the server admin shares the key out-of-band (password manager — not chat, not
  email, not issues); the client runs `config.ps1 add-model --name <n> --api-key <key>` (or
  hand-edits `bridge.json` → `models[].api_key`), then reloads in LM Studio. Repeat on every
  rotation — there is no way around it on a split host.
- Automatic: `doctor.ps1` verifies the key against the live server (stale → WARN before a chat
  fails); engine errors carry the fix hint. Same-machine self-heal does **not** apply across hosts.
- `bridge.json` is machine-local and never committed; the public mirror redacts identities and
  URLs. Never paste a live key into a public issue or the mirror.

## Where the logs live

| Log | Path |
|---|---|
| Bridge engine | `<runtime dir>\strata-bridge.log` |
| Managed Strata spawn (only with `--manage`) | `<runtime dir>\run\strata-<model>.log` |
| Strata's own model log | run config's `log` field (e.g. `%LOCALAPPDATA%\Strata\install\strata-<model>.log`) |
| LM Studio server | `%USERPROFILE%\.lmstudio\server-logs\<month>\` |

## After a reboot or a Strata update — 60-second checklist

1. Strata running? Its port matches `bridge.json`'s `url`?
2. Key current? `doctor.ps1` checks it (**REJECTED**/**MISSING** = stale; or just re-run
   `install.ps1`, which re-reads the run configs).
3. Runtime folder current (`strata-windows-x86_64-<version>`)? Reinstall from the newest release zip if not.
4. Re-select the runtime if LM Studio forgot it: `lms runtime select strata-windows-x86_64@<version>`.
5. Reload the model, send a test query, watch `strata-bridge.log`.

## Probing directly: engine ports, the LM Studio server, small token budgets

Three facts from live diagnosis on 2026-12-18/19. None of them is a bug:

1. **The engine's HTTP port rejects everything but LM Studio itself.** `strata-bridge.exe` compares
   the incoming `Authorization` header against a per-session token LM Studio hands it at load time
   (engine source: the incoming-header check in `strata-bridge.cs`). The `api_key` in `bridge.json`
   authenticates *upstream*, not the engine's own port — so an external probe carrying the registry
   key gets a **401** by design. To verify an engine, read `strata-bridge.log` (`ready: upstream
   serves …`, the relayed `chat:` lines) or go through LM Studio's REST API.
2. **LM Studio's "Enable Local LLM Service" toggle can desync from reality.** The UI showed ON while
   `lms status` said **Server: OFF** and nothing listened on the REST port. Source of truth is
   `lms status` (reports ON/OFF + port); the configured port lives in
   `~/.lmstudio/.internal/http-server-config.json` (1234 by default); `lms server start|stop`
   syncs reality. Do not confuse it with LM Studio's other ports: `http-server.json` (internal UI
   server) and `local-inference.json` (token-protected WebSocket inference endpoint) serve no
   OpenAI-compatible REST API.
3. **Reasoning models eat small `max_tokens` budgets.** A `max_tokens=8` completion against a
   reasoning model (e.g. Inkling) returned `finish_reason: stop` with **empty content** — the whole
   budget went to thinking. Use a realistic budget (64+) or read `reasoning_content`; empty content
   with `stop` is not an upstream failure.

## Appendix A — key-check one-liner

```powershell
$cfg = Get-Content "$env:USERPROFILE\.strata\data\native-instances\<id>.json" -Raw | ConvertFrom-Json
Invoke-RestMethod -Uri "http://127.0.0.1:$($cfg.port)/v1/models" -Headers @{ Authorization = "Bearer $($cfg.api_key)" } | ConvertTo-Json -Depth 3
```

`200` with a model list = the key is current. `401` — or `405` with an authentication_error body
(Strata's shape for a stale key) — = stale → follow the 405 runbook above.