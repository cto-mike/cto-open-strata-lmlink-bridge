# TROUBLESHOOTING — Strata ↔ LM Studio / LM Link bridge

> Living document: symptom → cause → fix. **Update this file whenever install, engine, or config
> behavior changes** (note it in the PROGRESS.md journal). Windows-first; macOS differs only in
> link type (symlinks instead of hardlinks) and paths (`~/.lmstudio/...` instead of
> `%USERPROFILE%\.lmstudio\...`).
>
> Last updated: 2026-12-16 00:47 EST (GMT-5).

## How it fits together (30 seconds)

- For Strata models, LM Studio does **not** run the GGUF itself: it loads the bridge runtime
  (`strata-bridge.exe`) as the engine. The bridge answers LM Studio's engine protocol on a local
  port and forwards chat/completions to the **Strata server** (or any OpenAI-compatible upstream).
- The GGUFs it serves are **hardlinks** (Windows) / symlinks (macOS) that the installer creates under
  `<LM Studio models>\strata\<model-name>\` from Strata's run configs. Nothing is copied — the big
  file stays where Strata put it; renaming or deleting one link never touches the original. The link
  is named after the **model** (`<model-name>/<model-name>.gguf`; split parts keep their
  `-0000N-of-0000M` numbering), never after the source file — so an internal codename like
  `trunk40.gguf` never becomes the name LM Studio / Bionic show.
- Config the engine reads: `bridge.json` next to `strata-bridge.exe` in
  `%USERPROFILE%\.lmstudio\extensions\backends\strata-windows-x86_64-<version>\`. The installer
  (`install.ps1` → `bridge/installer.py`) writes it **from Strata's run configs**
  (`%USERPROFILE%\.strata\data\native-instances\*.json`): `name` = run-config `model_name`,
  `gguf` = the run config's `--native` path, `url` = `http://127.0.0.1:<port>`,
  `api_key` = the run config's `api_key`.
- Any GGUF **not** listed in `bridge.json` keeps going to LM Studio's regular llama.cpp backend —
  by design, not a bug.

## The bridge assumes no changes from the Strata end

> **Warning.** Everything the bridge knows is a snapshot taken at install time: `bridge.json` and
> `strata-launch.json` are written by `wizard.ps1` / `install.ps1` from Strata's run configs.
> Strata can change underneath you at any time — switching the loaded model rewrites the live run
> config **and rotates its api key**; changing the engine/GPU setup does the same. The bridge does
> not follow those changes: after **any** Strata-side change, re-run `wizard.ps1` (or
> `install.ps1`) and restart LM Studio, or the bridge keeps working from the stale snapshot
> (rejected key, wrong model name, give-up exits). On Windows Strata the engine itself is limited:
> you can mix CPU with GPU, or AMD with NVIDIA — one engine at a time — so an engine change is a
> Strata-side change like any other and needs the same re-run. The tested scenarios are Qwen4-35B-
> A3B variants; other models are unverified.

## Where each name comes from

| What you see | Where it comes from | How to change it |
|---|---|---|
| Picker entry name | The **filename** of the linked GGUF. The installer names it after the run config's `model_name` with a distinctive `cslb-` prefix (e.g. `cslb-qwen4-35b-a3b-ud-q4_k_xl.gguf`) — **not** the source file's name, so a codename like `Trunk40` no longer surfaces, and bridge-served models are tellable apart from real local GGUFs in Bionic. A `link_name` field in the `bridge.json` entry overrides it (kept as-is, no prefix); `name_prefix` at the top of `bridge.json` changes or disables the prefix (`""`). | `config.ps1 add-model --name <n> --set link_name=<name>`, then re-run `install.ps1` (the override is kept across reinstalls; the old link is pruned) and reload the model in LM Studio. |
| Loaded model's display name (e.g. `qwen4-35b-a3b-ud`) | Passthrough of Strata's `/props` `model_alias` — the run config's `model_name` (`qwen4-35b-a3b-ud-q4_k_xl`), with LM Studio stripping the quant suffix. **Not** the GGUF's internal metadata (`general.name` is `Qwen4-35B-A3B` and is not used for this). | Change the Strata model or its `model_name`; the display name follows on the next load. |
| `bridge.json` `name`, log lines, `run\` files | Run-config `model_name`. | Strata run config. |

So: if you change the Strata model served on a port, the **loaded** display name changes too
(it is a passthrough). The **picker** entry name follows the linked filename — which follows
`model_name` (or `link_name`) — and updates on the next `install.ps1` run.

In LM Studio itself the source column badges Strata-served entries (`strata`), but **Bionic over
LM Link shows only the name LM Studio indexed** — the badge does not travel. Since 2026-12-16 the
installer prefixes bridge-served picker names automatically (`cslb-`, from `"name_prefix"` in
`bridge.json`; `""` disables it, an explicit `link_name` wins as-is), so Bionic entries are
self-identifying out of the box — `cslb-inkling-2-mini-sq-20` instead of a bare name that looks
like a local GGUF. Re-run `install.ps1` once after upgrading to rename existing entries (the old
link is pruned), restart LM Studio, and pick the **new** entry in Bionic (the orphaned old id is
harmless — see below). A custom marker is still available via `link_name`, e.g.
`config.ps1 add-model --name <n> --set link_name=<n>-via-strata-bridge`.

**After a rename, Bionic may keep the old name around.** LM Link/Bionic caches the indexed model
id (`strata/<folder>/<file>.gguf`). When the installer renames or relinks the GGUF, the old id is
orphaned: selecting it fails with `Indexed model not found`, and restarting Bionic does **not**
clear it (observed on the dev machine, 2026-12-15). Fix: in Bionic, pick the **new** entry — its
name matches LM Studio's picker — and it connects immediately. The orphaned old entry is harmless;
remove it from Bionic's model list where that option exists. This is Bionic-side caching, not a
bridge fault, and behaves the same on macOS.

## When to re-run `install.ps1` (and when you don't need to)

Every run re-reads Strata's run configs and re-syncs everything the bridge consumes: entry and link
name (`model_name` / `link_name`), the `--native` GGUF path + shards, the vision mmproj, the port
(`url`), the `api_key`, and the `strata-launch.json` record the engine uses to self-heal keys.

Re-run it when:

- you **swap the model** served on a port — the entry name, GGUF link and key all come from that
  run config; without a re-run the bridge keeps the old link and `doctor`/`status` flag the
  `/health` model mismatch;
- you **add a model / instance** in Strata (new run config → new entry + links);
- Strata **moves or renames the GGUF** it points at;
- Strata creates a **new run-config file** for the same model — the launch record would still point
  at the old file, so key self-heal would read a stale key;
- you installed a **new bridge version**, or the runtime files changed (the installer refreshes the
  backend folder and re-links the llama.cpp fallback).

You do **not** need to re-run it when:

- Strata **rotates the key by rewriting the existing run config in place** — on the same machine
  the engine re-reads the live key at request time (self-heal, see the 405 runbook below).
  Re-running is still harmless and also refreshes `bridge.json`;
- nothing on the Strata side changed — LM Studio keeps serving; do nothing.

After **any** re-run: restart LM Studio (or at least eject + reload the model). The engine reads
`bridge.json` only at startup, and LM Studio builds its model-library index at startup — picker and
link-name changes appear only after a restart.

Note on the `skipped … port <port> is already taken` lines: stale run configs claiming a port a
live instance already owns are deduplicated by design; the live config wins.

## Symptom: leftover state after experiments — stale saved connections, phantom picker entries

Wizard runs and interrupted installs can leave state behind: **known-good records** (the wizard's
saved connections — they hold the server address and, on split-host setups, the api key **in
plaintext**) and **dummy models** (registry entries backed by the 24-byte placeholder GGUF, with a
picker link under `models\strata\<name>\`).

`.\clean.ps1` lists exactly what is there and changes nothing. To remove it:

```powershell
.\clean.ps1 --connections   # delete the saved connection records (also clears the stored api keys)
.\clean.ps1 --dummies       # delete each dummy fully: placeholder GGUF + picker link + registry entry
.\clean.ps1 --all           # both
```

It only touches placeholder-backed entries — real models and the installed engine are never touched
— and `strata-launch.json` (the key self-heal record) is left alone. Deleting the records only
removes the wizard's one-pick reload list; nothing else reads them. After removing dummy models,
restart LM Studio so the picker re-indexes. (If a *real* model's picker entry is what you want gone,
that is an uninstall/reinstall concern, not `clean`.)

## Symptom: `405 … authentication_error … Invalid or missing API key`

The canonical failure: a **stale API key in `bridge.json`**.

- Strata requires a Bearer key on `/v1/chat/completions` and `/v1/models`. The key lives in the
  server's run config (`%USERPROFILE%\.strata\data\native-instances\*.json`, field `api_key`) and
  Strata **rewrites it** whenever the run config is rewritten (model edits, some restarts).
- The installer copies the key **at install time**. If Strata rotates the key afterwards, the
  installed `bridge.json` silently goes stale and every chat fails.
- Why it still looks healthy: `/health` is **unauthenticated**, so LM Studio's health check and
  `doctor.ps1` / `status.ps1` (which probe `/health`) stay green while every chat POST is rejected.
- **The bridge now self-heals this on the same machine**: when the upstream rejects the key (401, or
  Strata's 405 + authentication_error body), the engine re-reads the current key from Strata's run
  config — the path is recorded in `strata-launch.json` next to the exe — and retries the request
  once, silently. `strata-bridge.log` shows `retry: the upstream rejected the api key; …`. Where no
  run config exists on this machine (a split-host client), the error LM Studio shows instead carries
  the fix hint, and `doctor.ps1` reports the stale key as **WARN before** any chat fails.

Diagnose (read-only):

1. Quickest: `.\doctor.ps1` — it probes `/v1/models` **with** each configured key and reports
   `accepted`, **REJECTED** (stale/wrong) or **MISSING** (upstream wants one, none configured).
2. Open the run config whose `port` matches `bridge.json`'s `url`; note its `api_key`.
3. Compare with `bridge.json` → `models[].api_key`. Mismatch = found it.
4. Or probe directly (appendix A): `GET /v1/models` with the key → `200` good, `401`/`405` stale.

Fix:

1. Easiest: re-run `.\install.ps1` — it re-reads the run configs and re-syncs the key (and links).
2. Or hand-edit `bridge.json` → `models[].api_key` to the current value.
3. In LM Studio, **eject the model and reload it** — the engine reads `bridge.json` only at startup.
4. Verify: `strata-bridge.log` (next to the exe) shows a fresh startup line and successful chat lines.

Related but different: a `401 Invalid API Key` from the **bridge itself** (not Strata) means the
bridge has an incoming `key` configured that LM Studio is not sending — that is split-host /
incoming-auth territory; use `config.ps1` (see "Two computers" in the README).

## Symptom: `error loading model: unknown model architecture: ''`

Seen 2026-12-17 after updating the engine 0.2.0 → 0.3.0: LM Studio loads the bridge's
placeholder GGUF with its **native llama.cpp** instead of starting the bridge, and llama.cpp
reports the empty architecture of the 24-byte stub. The bridge was never invoked (no
`strata-bridge.log` appears in the engine folder).

- **Cause:** LM Studio's engine selection is per `name@version`. A version bump installs a new
  runtime folder and the selection falls back to the default llama.cpp runtime. Same happens on a
  fresh machine where the final select step was skipped.
- **Fix:** `lms runtime select strata-windows-x86_64@<version>` (the exact command is printed by
  the installer's WARNING when the selection is not Strata, offered by the wizard at the end, and
  flagged by `doctor.ps1`), then restart LM Studio / Bionic.
- **Verify:** `lms runtime ls` shows the ✓ on `strata-windows-x86_64@<version>`, and a
  `strata-bridge.log` appears in the engine folder after a load attempt.

## Symptom: load fails or hangs — "upstream not reachable"

- The bridge is a **pure forwarder**: it never starts Strata itself. Something must already be
  listening at the entry's `url` — for Strata, that is Strata Desktop's **server mode**. If server
  mode is off (or the server died), loads and chats fail with connection errors. Fix: open Strata
  Desktop, turn server mode on, then `config.ps1 probe <url>` to confirm.
- `install.ps1` installs with `managed: false` by default, so the expectation above always holds.
  The managed mode (`install --manage`, same-machine only) is the exception: the engine then starts
  and swaps the Strata server process itself when LM Studio loads a model — and never stops a
  server it did not start (FR-10). Split-host entries (`--config` / `add-model`) never carry a
  start recipe: a remote server must be running and reachable; nothing on the client can start it.
- Any OpenAI-compatible server works behind the `url` (llama.cpp server, vLLM, Ollama…): the bridge
  only requires something to listen; it does not care what answers.
- Strata is running but listens on a different port than `bridge.json`'s `url`. Compare the run
  config's `port` with `url`; fix `url` or re-run the installer.
- Cold loads are slow by design: the engine waits for Strata (`wait_for_strata_s`, default 600 s;
  a big UD model can take several minutes to become ready — `engine_ready_s` measured up to ~960 s
  on the reference box). A "hung" load is often just a slow one.

## Symptom: split-host load stalls near the end (~97%), then "Server stopped." / model unloads

Observed on the live split-host test (2026-12-16 ~02:00 EST): the remote Strata
(`strata-server.local:47832`) was up and serving, the wizard install was clean (placeholder GGUF), but
LM Studio's load bar stalled near 100%, then showed "Server stopped." and unloaded the model. The
remote server was fine - this was an older bridge readiness gate:

- The engine treated **only** a `/health` answer with `loaded: true` as "upstream ready". Some
  Strata builds (including the remote test build) have no `/health` at all (404), so the gate never
  opened: LM Studio polled the engine's `/health` (503 "Loading model"), stalled, and eventually
  aborted the load, killing the engine (server log: `[19MS] Server stopped.`).
- **Fixed 2026-12-16 (02:16 EST):** readiness now falls back to `/v1/models` - if the server lists
  the model the entry expects, that is the "up and serving" signal (the same check
  `config.ps1 probe` uses). A rejected key (401/403/405) fails the load immediately with a fix
  hint instead of hanging. An upstream `/props` 404 is synthesized instead of relayed (a relayed
  404 also read as a failed load). If you hit this with an installed bridge: update, re-run
  `install.ps1` / the wizard, restart LM Studio.
- **Renamed entries:** if the picker name differs from the id Strata serves (split-host Bionic
  naming, e.g. `pc2-inkling-2-mini-sq-20` vs `inkling-2-mini-sq-20`), the load would still fail as
  "serving another model" by design. The wizard now offers to record the mapping: the entry gets a
  `"serves"` field in `bridge.json`, and the bridge matches the entry against the served id (and
  sends chat requests under it). The field can also be added by hand; the wrong-model error names
  both ids and mentions `serves`.

## Symptom: first reply after a load is slow (tens of seconds); later replies are fast

Expected, not a fault. Observed on the dev machine: first chat ~22 s, subsequent chats ~3 s.
Where the first reply's time goes (from `strata-bridge.log` + timestamps):

1. Engine start + upstream health check: **under 1 s** (the log's `start` and `ready` lines share
   a second) — the bridge is not the bottleneck.
2. ~10–15 s before the first request even reaches the engine: LM Studio spawning the engine
   process and Bionic establishing its mesh session for the new conversation.
3. Cold **prefill** of the full system prompt + tool schemas (tens of thousands of tokens — the
   dev-machine session showed ~35.7K context on turn one).
4. Later turns reuse the warm KV cache and the session is already up → a few seconds.

So there is no recurring "handshake delay" in the bridge protocol — only the first turn after a
(re)load pays for session setup + cold prefill. If **every** reply is slow, look elsewhere: a cold
Strata model load (section above) or the upstream's own latency.

## Symptom: the context-length slider seems ignored — what context actually applies?

For bridge-served models the LM Studio **context-length slider is cosmetic**. Inference runs on
Strata's side and the bridge is a pass-through proxy: it forwards chat requests unchanged, so the
window that really applies is the one Strata loaded the model with — the run config's
`--max-context` (131072 = **128K** on the dev machine). The bridge reports that same value to LM
Studio through `/props` (`strata-bridge.log` line `props: n_ctx=131072`).

The slider's ceiling (e.g. "Model supports up to 1848576 tokens") comes from what LM Studio derives
from the indexed GGUF's own metadata — the file declares a 1M training context — not from Strata.
Proof the slider is not enforced: on the dev machine a Bionic session ran at ~36K context while the
slider sat at its 8192 default.

So: leave the slider alone. To change the effective window, change the context setting in Strata
for that model/instance and restart the Strata instance, then reload the model in LM Studio.
Conversations that exceed Strata's window fail upstream, not at the bridge.

## Symptom: Bionic says "Not enough context space …" while LM Studio chats fine

- This Strata build has no `/props` endpoint (404), so the bridge **synthesizes** one for LM
  Studio from the `bridge.json` entry: the advertised window is the entry's
  `props.context_length`, **defaulting to 4096** when absent. LM Studio's `--ctx-size` load
  setting does NOT feed this number - observed 2026-12-16: with the engine launched at
  `--ctx-size 1310` the log still read `props: n_ctx=4096 slots=1`.
- Bionic pre-checks the conversation against that **advertised** number before sending anything,
  so a chat whose system prompt + tools + history exceed 4K tokens is refused client-side:
  "Not enough context space …". LM Studio itself copes at 4096 by trimming history, which is why
  the same conversation works there while Bionic errors.
- The **real** window is unchanged and usually much larger — the upstream Strata reported
  `context_length: 131072` (128K) for `inkling-2-mini-sq-20` via `/v1/models` in the same session.
  Nothing about the bridge shrinks it; only the locally advertised number matters to the client.
- Fix for an existing entry: record the upstream's number and reload the model in LM Studio (the
  engine reads the entry at startup):
  1. `.\config.ps1 probe http://<server>:<port> --api-key <key>` — the `context:` line shows the
     window upstream reports (Strata's `/v1/models` includes `context_length` per model).
  2. `.\config.ps1 add-model --name <entry-name> --set props.context_length=<that number>`
     (upserts the entry; the other fields stay untouched).
  3. Reload the model in LM Studio, then start a **fresh** chat - the old conversation may still
     exceed even a bigger window once tools are counted. `strata-bridge.log` should then show
     `props: n_ctx=<the number>`.
- New registrations need no step: the wizard probes `/v1/models` during split-host setup and
  records the reported `context_length` in the entry as `props` automatically (same for the
  known-good reload path, which prefers a fresh probe over a stale record).
- Bionic's own Settings → Context Override is the other knob to check if the advertised number is
  already right. The placeholder GGUF's missing metadata is a red herring here (the metadata fix -
  `general.architecture` + `<arch>.context_length`, see `GGUF_STUB` - only matters for LM
  Studio's own load settings, which the bridge ignores).
- Duplicate picker entries ("one local icon, one network icon", same name): Bionic can list the
  same LM Studio model through two providers — the direct local one and an LM Link connection.
  Cosmetic only; pick either working entry (same model behind both) and remove the redundant
  provider in Bionic's settings if the duplicates bother you.

## Symptom: Bionic errors "Engine protocol tool call 0 did not return a name"

- A **LM Studio-side bug**, not the bridge or Strata (validated live 2026-12-18 18:25 EST):
  LM Studio's engine-protocol runtime assembles the model's streamed tool calls by index, and
  sometimes loses the `function.name` that arrived in the stream's first delta — the turn aborts
  with that error (critical, `internal_server_error`).
- What was verified, so you don't have to re-verify: the upstream's stream is textbook OpenAI
  (`name` only in the first delta of each tool call, continuation deltas carry `arguments`
  fragments only — the standard shape), and the bridge relays the response byte-faithfully
  (it only re-serializes the *request*; responses pass through raw after the first token).
- **It is intermittent: press Retry** — the identical stream shape succeeds on the next attempt.
  The same glitch can also hit Bionic's shell-approval reviewer companion session, which is why
  the "Confirm shell command" dialog can appear with "Approval reviewer failed: …" inside it —
  the dialog itself was created; only the reviewer's engine call failed.
- Filed upstream 2026-12-18: [lmstudio-bug-tracker #2785](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/2785)
  — this exact symptom (name dropped from a streamed tool call, reproduced on the current
  0.4.31+1). Related-but-closed history: [#1922](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/1922)
  (corrupted tool_call *arguments*, 0.4.14 era, fixed mid-2026 — a different failure mode) and
  [#649](https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/649) (the server-side mirror
  image, fixed 2025). Comments/upvotes on #2785 help prioritize the fix.
- If it ever becomes worth working around locally: the bridge could repeat `name`/`id`/`type` in
  every tool-call delta it relays (legal OpenAI, robust against overwrite-style assemblers) —
  a C# engine change on the streaming path, deliberately not done yet (2026-12-18).
- Tracked in this repo as **issue #1**:
  <https://github.com/cto-mike/cto-open-strata-lmlink-bridge/issues/1> (the canonical internal
  Forgejo repo carries the same issue).

## Symptom: vision (image input) not offered in Bionic for a bridge-served model

Two independent levers — Bionic's image upload needs **both**; the props alone are not enough
(live-tested 2026-12-16 05:43 EST: `props.modalities.vision=true` was set and served, yet Bionic
still said "The current model can't view images").

### 1. The projector file (what Bionic/LM Studio actually keys on)

LM Studio decides a model can take images by the presence of an **`mmproj-*.gguf` file next to the
model GGUF** in its models folder — not from `/props`. Split-host entries have no projector linked
by default, so the model looks text-only. Since 2026-12-18 the wizard handles this for you: after
a split-host install (fresh or restored from a known-good record), a vision entry with no recorded
projector triggers a search of your models folder for a family match, and one "Y" links it and
records it. For an existing entry, or if you declined the offer, do it by hand (mirrors what the
installer does for local installs):

1. Find the model's projector file, e.g.
   `D:\AI\lmstudio\models\unsloth\Inkling-2-Mini-GGUF\mmproj-F32.gguf`
   (search your models dir for `mmproj*`; any same-family projector works — LM Studio only checks
   the filename prefix for the image button). The file is **never loaded locally** for a
   bridge-served model — vision inference happens on the Strata server; the file only flips LM
   Studio's image button.
2. Hard-link (or copy) it into the entry's picker folder, named `mmproj-...`:
   `New-Item -ItemType HardLink -Path "D:\AI\lmstudio\models\strata\<entry>\mmproj-<name>.gguf" -Target "<projector path>"`
3. Record **the picker-folder copy** in the entry — not the original — so the setup is
   self-contained and survives the original folder being deleted or moved:
   `.\config.ps1 add-model --name <entry-name> --mmproj "D:\AI\lmstudio\models\strata\<entry>\mmproj-<name>.gguf"`
   (since 2026-12-18; before that, `--set "mmproj=..."` works the same. `config sync` also links a
   family-matched projector automatically when the server reports vision and the entry has none.)
   (Since 2026-12-16 the installer also keeps an in-folder projector when a recorded source path
   is missing, instead of pruning it.)
4. Reload the model in LM Studio, then start a fresh Bionic chat.

### 2. The advertised props (entry `props.modalities`)

- The bridge synthesizes `/props` with `modalities: {vision: false, video: false, audio: false}`
  as **defaults**, because most upstreams are text-only. A vision-capable model behind the bridge
  looks text-only to clients that read `/props` unless the entry says otherwise.
- The upstream does report it: Strata's `/v1/models` includes `architecture.input_modalities` per
  model (e.g. `["text", "image"]` for `inkling-2-mini-sq-20`, observed 2026-12-16). Since
  2026-12-16 the wizard probes this and records the entry's `props.modalities` automatically when
  the listed models agree and something beyond text is present; the bridge merges entry modalities
  over its defaults.
- Fix for an **existing** entry (installed before this change):
  1. `.\config.ps1 probe http://<server>:<port> --api-key <key>` — check the model's input
     modalities (Strata's `/v1/models` reports them per model).
  2. `.\config.ps1 add-model --name <entry-name> --set props.modalities.vision=true`
     (upserts the entry; `--set` handles nested keys, other fields stay untouched).
  3. Reload the model in LM Studio — the bridge reads the entry at startup.
- Tool-use is a separate thing: the bridge already forwards chat requests' `tools` unchanged (the
  log line shows `tools=N`), and it works in either direction; this stack has no `/props` field
  that advertises tool support, so a client that hides its tool options for this model is doing
  client-side detection, not following the bridge.

## Symptom: wrong model shown, or "serving another model"

- `status.ps1` / `doctor.ps1` compare `/health`'s `model` against the `bridge.json` entry name.
  A mismatch means Strata serves a different model on that port than the bridge expects →
  re-run `install.ps1` after changing Strata's model.
- Remember the display name is a passthrough (table above): a different Strata model on the same
  port shows under its own name.
- For a **renamed entry** - picker name differs from the served id (split-host Bionic naming) -
  record the served id as `"serves"` in the entry: comparisons and the load check then use
  `serves or name`, and chats are sent under the served id. The wizard offers this during setup;
  without it a rename reads as a model mismatch by design.

## Symptom: switched the model in Strata — LM Studio errors afterwards

Strata serves **one model per port**, and switching models rewrites the live run config *and
rotates its api key*. Three things then look like bugs but are the design (observed 2026-12-15,
all confirmed in `strata-bridge.log`):

- **"Engine protocol runtime llama-server … exited before becoming healthy. exitCode=1"** — the
  bridge started, asked upstream what it serves, found a different model than the entry's, and gave
  up on purpose: the log says `giving up: Strata is serving 'X', not 'Y'`. The old entry cannot
  load until Strata serves `Y` again, or the new model is registered and loaded instead. Not a
  crash — a guard, so LM Studio shows a clear failure instead of proxying to the wrong model.
- **The new model never appears in the picker.** Links into the models folder are scanned at LM
  Studio startup, and the registry only gains an entry when the installer runs. So: let Strata
  settle on the new model, re-run `wizard.ps1` (it now prints the newest run config's model name,
  and after installing it probes what upstream actually serves and tells you if they disagree),
  then **restart LM Studio**. `lms runtime select` alone changes nothing about entries or links.
- **`check_tensor_dims: tensor '…' not found` on load.** That error is LM Studio's *native*
  llama.cpp loader, not the bridge — the bridge never parses GGUFs, and `strata-bridge.log` stays
  silent when this happens. It means the load went through the llama.cpp runtime: either
  "Reload last used model" fell back to the default engine, or the entry's engine was reset.
  Strata's stored GGUFs may not be loadable by your llama.cpp build at all (new architectures
  like Inkling-2-Mini's `per_layer_token_embd` tensors need a newer runtime; Strata's own copies
  may carry tensors the loader rejects). Strata-served entries must load **through the strata
  runtime**: `lms runtime select <alias>`, restart LM Studio, load from the `strata` folder.
  Confirmed 2026-12-15 22:13 EST: this also happens with a perfectly fresh registry when the
  strata runtime is not the *selected* engine - a restart alone is not enough. The wizard now
  runs `lms runtime select` for you at the end of setup (and if `lms` is missing there, copies
  the command to the clipboard and opens a PowerShell window with it), so the step is no longer
  easy to forget.

Also expect **stale-key rejections after a switch** (the 405/authentication_error section above):
the rotated key lives in Strata's run config, and on this machine the installer/wizard re-reads it
(the installer takes the **newest-written** config per port — the live one — since Strata rewrites
it on every switch), and the engine self-heals at load time from `strata-launch.json`. On a
split-host client, get the current key from the server admin.

**Recovery after a switch, same machine:** let Strata finish loading the new model → run
`wizard.ps1` → restart LM Studio → load the model that is now served. If you want the old model
back, switch Strata back and reload the entry; no reinstall needed as long as Strata keeps serving
the entry's model.

## Split-host setup: Strata on another machine

The README's claim — *the Strata host does not need LM Studio or LM Link* — is true **at runtime**:
the server machine needs only Strata listening on `0.0.0.0:<port>` (plus a firewall rule for that
port), and the bridge inside LM Studio on the **client** machine proxies the chat requests over
HTTP. LM Studio must run on *some* machine of the mesh (the client), because LM Link only exposes
models LM Studio has indexed.

But the **installer is a same-machine tool**, and that trips people up:

- `install.ps1` reads Strata's run configs — which only exist where Strata Desktop ran — plus
  LM Studio's settings, and it hardlinks the GGUFs from Strata's local model store. On a machine
  with no Strata it exits: *"no Strata run configs found … run Strata's setup first, or pass
  `--config`"* (`bridge/installer.py`).
- It also needs LM Studio installed with at least one llama.cpp runtime present (the Strata backend
  borrows that runtime's libraries); without one it exits: *"no llama.cpp backend found to fall
  back to"*.
- `config.ps1 add-model` needs an installed `bridge.json` ("run install first"), so it cannot be
  the first step on a fresh client either — `install.ps1 --no-models` can (below).

The working split-host procedure with the current code:

> **Prefer a guided flow?** `.\wizard.ps1` (Windows; macOS/Linux: `python3 wizard.py`) covers
> steps 1–3 as questions: it detects whether this is a split-host machine, asks for the server's
> address/port/api key, probes it and offers the model names it serves, asks where the GGUF is —
> empty offers a generated 24-byte placeholder (the file's contents are never read; declining
> installs backend-only), writes the stand-in config below, installs, and prints the
> verification steps. Same code paths as the commands — it only picks the answers. It also offers
> to run `lms runtime select` for you, and saves a **known-good record** of every configuration
> that installs cleanly (split-host address + key included); on a later run it lists the records
> and can reload one from a number — handy when moving between hosts or re-installing after a
> Strata reinstall.

1. **A local GGUF file — or a placeholder.** LM Studio only exposes models it has *indexed*, and
   index entries come from files; but the bridge never reads the file's contents (pure proxy — it
   forwards inference upstream and matches the file's *path*), so the local file need not be a real
   copy of the model. The wizard generates a 24-byte placeholder (valid GGUF header, no tensors) in
   the bridge's working directory when you leave the GGUF prompt empty — by hand, any file at the
   stand-in's `--native` path works. Copying the real GGUF (~24 GB for the dev machine's Qwen4) is
   only needed if you want that local file to be the model itself.
2. **Write a minimal stand-in run config** — `install.ps1 --config` accepts any file with this
   shape (`model_name` and `--native` are required):

   ```json
   {
     "model_name": "qwen4-35b-a3b-ud",
     "host": "192.168.1.50",
     "port": 18500,
     "api_key": "<the key the server admin shares>",
     "args": ["--native", "D:\\models\\local-copy.gguf"]
   }
   ```

   `host` must be the **server's real address**: the installer rewrites `0.0.0.0` to `127.0.0.1`
   (a same-machine convenience), so copying a server run config verbatim would point the bridge at
   the client itself.
3. **Install:** `.\install.ps1 --config client-model.json` — backend, GGUF link and `bridge.json`
   (with `url` = `http://<server>:<port>` and the `api_key`) are written from that file.
4. **Verify:** `.\config.ps1 probe http://<server>:<port> --api-key <key>` — must list the served
   model under `serves:` and exit 0 (a missing `/health` endpoint is fine — see "Verifying a remote
   Strata address" below).
5. `lms runtime select strata-windows-x86_64-<version>`, restart LM Studio, load the model.

**Runtime first, model later?** If the GGUF has not arrived yet (or you want to prove the runtime
works before copying 24 GB), install the backend alone: `.\install.ps1 --no-models` — no exit
about missing run configs, empty registry, and it never touches existing entries or links. Then
either re-run the `--config` install above, or copy the GGUF into LM Studio's models directory
under `strata\<model-name>\` and register it by hand:
`.\config.ps1 add-model --name <model> --url http://<server>:<port> --api-key <key>` — the engine
matches a GGUF inside `strata\<entry-name>\` to the entry of that name, so no `gguf` field is
needed.

Afterwards the entry behaves like any other: `doctor.ps1` probes the key from the client (REJECTED
= the server rotated it → push the new key with `config.ps1 add-model --api-key …`), and renaming
for Bionic uses the same `link_name` mechanism (set it, re-run `install.ps1 --config …`, restart
LM Studio — remember Bionic keeps orphaned old names, see above). Key lifecycle differs from
same-machine: **no self-heal** — the client has no run config to re-read — so a rotated key must be
pushed manually; see the next section.

*(Not yet field-tested on real split hardware — the dev box runs Strata + LM Studio + Bionic on one
host. The procedure above is verified against the code; the `--no-models` flag is covered by unit
tests (backend-only install, registry kept, idempotent); Phase 4b will confirm the whole path on a
second machine.)*

### Verifying a remote Strata address (before or after the wizard)

Three things that look like failures but are not:

- **A browser at `http://<server>:<port>/v1` says "Not found"** — expected: `/v1` is not a route.
  The server's real endpoints are `/health` (optional — some builds answer `404` there) and
  `/v1/models` (needs the api key: `401` without one, the model list with one). A `401` is proof the
  server is **reachable** and only wants the key.
- **"Could not reach" means a connection-level failure only** — timeout, refused connection, or DNS.
  An HTTP answer of any status (a missing `/health`, a `401` on `/v1/models`) counts as reachable.
  A timeout usually means the server is still starting or Strata is loading a model (its HTTP layer
  can be unresponsive during a large load); the bridge waits for upstream at load time, so
  installing now and starting the server later is safe. (Older wizard versions also called a
  reachable-but-keyless server "could not reach" — re-run the wizard for the honest answer.)
- **Pasting the api key shows nothing** — the prompt hides input by design. After you press Enter
  the wizard prints a fingerprint (`key received: N characters (ab...xy)`); check the length and the
  first/last characters match what you pasted. The key itself is never echoed.

To verify the connection yourself at any time:

```powershell
.\config.ps1 probe http://<server>:<port> --api-key <key>
```

Reading the output: `serves: <model id>` + exit 0 = ready for the wizard. `REJECTED` in the hint =
stale/wrong key (get the server admin's current key). "wants an api key" = no key was sent.
`FAILED (…)` with no HTTP answer at all = the server is not listening or a firewall blocks the port.
A `404` on `/health` alone is fine — some Strata builds do not expose it; the probe says so and moves
on to `/v1/models`.

## API keys across two hosts (split-host)

- The key is a property of the **Strata server**, not of LM Studio. The client host's `bridge.json`
  must carry the server's **current** key.
- Today the workflow is manual: the server admin reads the key from the server's run config and
  shares it out-of-band (password manager — not chat, not email, not issues); the client runs
  `config.ps1 add-model --name <n> --api-key <key>` (or hand-edits `bridge.json` →
  `models[].api_key`), then reloads the model in LM Studio. Repeat whenever the server rotates the
  key. There is no way around this on a split host: the client machine has no run config to re-read,
  and the server should not expose its key file on the network.
- What is automatic: `doctor.ps1` verifies the key against the live server (a stale one shows WARN
  before a chat fails), and the engine's error messages carry the fix hint. The same-machine
  self-heal above (re-reading Strata's run config) does **not** apply across machines.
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
2. Key current? `doctor.ps1` checks it for you (**REJECTED**/**MISSING** = stale; or just re-run
   `install.ps1`, which re-reads the run configs).
3. Runtime folder current (`strata-windows-x86_64-<version>`)? Reinstall from the newest release zip if not.
4. Re-select the runtime if LM Studio forgot it: `lms runtime select strata-windows-x86_64@<version>`.
5. Reload the model, send a test query, watch `strata-bridge.log`.

## Appendix A — key-check one-liner

```powershell
$cfg = Get-Content "$env:USERPROFILE\.strata\data\native-instances\<id>.json" -Raw | ConvertFrom-Json
Invoke-RestMethod -Uri "http://127.0.0.1:$($cfg.port)/v1/models" -Headers @{ Authorization = "Bearer $($cfg.api_key)" } | ConvertTo-Json -Depth 3
```

`200` with a model list = the key is current. `401` — or `405` with an authentication_error body
(Strata's shape for a stale key) — = stale → follow the 405 runbook above.