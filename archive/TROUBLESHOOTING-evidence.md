# TROUBLESHOOTING evidence archive — Strata ↔ LM Studio / LM Link bridge

> Verbose evidence, root-cause walkthroughs and incident write-ups moved out of TROUBLESHOOTING.md on 2026-12-18.
> Append-only: new entries go under the heading of the section they belong to; never rewrite existing ones.

Each block below records the section of TROUBLESHOOTING.md it was condensed from (noted under the heading).

## Where each name comes from

*Moved from TROUBLESHOOTING.md → "## Where each name comes from" (condensed 2026-12-18).*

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

## Symptom: `405 … authentication_error … Invalid or missing API key`

*Moved from TROUBLESHOOTING.md → "## Symptom: `405 … authentication_error … Invalid or missing API key`" (condensed 2026-12-18).*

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

## Symptom: split-host load stalls near the end (~97%), then "Server stopped." / model unloads

*Moved from TROUBLESHOOTING.md → "## Symptom: split-host load stalls near the end (~97%), then \"Server stopped.\" / model unloads" (condensed 2026-12-18).*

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

*Moved from TROUBLESHOOTING.md → "## Symptom: first reply after a load is slow (tens of seconds); later replies are fast" (condensed 2026-12-18).*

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

*Moved from TROUBLESHOOTING.md → "## Symptom: the context-length slider seems ignored — what context actually applies?" (condensed 2026-12-18).*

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

*Moved from TROUBLESHOOTING.md → "## Symptom: Bionic says \"Not enough context space …\" while LM Studio chats fine" (condensed 2026-12-18).*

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
- Bionic's own Settings → Context Override is the other knob to check if the advertised number is
  already right. The placeholder GGUF's missing metadata is a red herring here (the metadata fix -
  `general.architecture` + `<arch>.context_length`, see `GGUF_STUB` - only matters for LM
  Studio's own load settings, which the bridge ignores).
- Duplicate picker entries ("one local icon, one network icon", same name): Bionic can list the
  same LM Studio model through two providers — the direct local one and an LM Link connection.
  Cosmetic only; pick either working entry (same model behind both) and remove the redundant
  provider in Bionic's settings if the duplicates bother you.

## Symptom: Bionic errors "Engine protocol tool call 0 did not return a name"

*Moved from TROUBLESHOOTING.md → "## Symptom: Bionic errors \"Engine protocol tool call 0 did not return a name\"" (condensed 2026-12-18).*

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

*Moved from TROUBLESHOOTING.md → "## Symptom: vision (image input) not offered in Bionic for a bridge-served model" (condensed 2026-12-18).*

Two independent levers — Bionic's image upload needs **both**; the props alone are not enough
(live-tested 2026-12-16 05:43 EST: `props.modalities.vision=true` was set and served, yet Bionic
still said "The current model can't view images").

Since 2026-12-18 the wizard handles the projector search for you: after a split-host install
(fresh or restored from a known-good record), a vision entry with no recorded projector triggers a
search of your models folder for a family match, and one "Y" links it and records it. The manual
steps in TROUBLESHOOTING.md mirror exactly what the installer does for local installs.

## Symptom: switched the model in Strata — LM Studio errors afterwards

*Moved from TROUBLESHOOTING.md → "## Symptom: switched the model in Strata — LM Studio errors afterwards" (condensed 2026-12-18).*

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

Also expect **stale-key rejections after a switch** (the 405/authentication_error section):
the rotated key lives in Strata's run config, and on this machine the installer/wizard re-reads it
(the installer takes the **newest-written** config per port — the live one — since Strata rewrites
it on every switch), and the engine self-heals at load time from `strata-launch.json`. On a
split-host client, get the current key from the server admin.

## Split-host setup: Strata on another machine

*Moved from TROUBLESHOOTING.md → "## Split-host setup: Strata on another machine" (condensed 2026-12-18).*

Full wizard description as originally written (the condensed version keeps the same facts):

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

## Fragments condensed in later passes (2026-12-18)

Minor fragments removed during the second condensation pass, each with its source section noted.

## How it fits together (30 seconds)

*Moved from TROUBLESHOOTING.md → "## How it fits together (30 seconds)" (second pass).*

Split parts keep their `-0000N-of-0000M` numbering, and links are never named after the source
file — so an internal codename like `trunk40.gguf` never becomes the name LM Studio / Bionic show.

## The bridge assumes no changes from the Strata end

*Moved from TROUBLESHOOTING.md → "## The bridge assumes no changes from the Strata end" (second pass).*

On Windows Strata the engine itself is limited: you can mix CPU with GPU, or AMD with NVIDIA — one
engine at a time — so an engine change is a Strata-side change like any other and needs the same
re-run. Stale-snapshot symptoms: rejected key, wrong model name, give-up exits.

## Where each name comes from

*Moved from TROUBLESHOOTING.md → "## Where each name comes from" (second pass).*

- LM Link/Bionic shows only the name LM Studio indexed; LM Studio's `strata` badge does not
  travel. A custom marker is still available:
  `config.ps1 add-model --name <n> --set link_name=<n>-via-strata-bridge`.
- Table row dropped from the condensed doc: `bridge.json` `name`, bridge log lines, and `run\`
  files all use the run-config `model_name` (change it in the Strata run config).
- Renaming: the installer keeps the `link_name` override across reinstalls and prunes the old
  link. The orphaned-old-id observation was recorded 2026-12-15.

## When to re-run `install.ps1` (and when you don't need to)

*Moved from TROUBLESHOOTING.md → "## When to re-run `install.ps1` (and when you don't need to)" (second pass).*

`skipped … port <port> is already taken` lines during install are by design: stale run configs
claiming a port a live instance already owns are deduplicated; the live config wins.

## Symptom: leftover state after experiments — stale saved connections, phantom picker entries

*Moved from TROUBLESHOOTING.md → "## Symptom: leftover state after experiments — stale saved connections, phantom picker entries" (second pass).*

Removing a *real* model's picker entry is an uninstall/reinstall concern, not `clean`.

## Symptom: `405 … authentication_error … Invalid or missing API key`

*Moved from TROUBLESHOOTING.md → "## Symptom: `405 … authentication_error … Invalid or missing API key`" (second pass).*

- Why it still looks healthy: `/health` is **unauthenticated**, so LM Studio's health check and
  `doctor.ps1` / `status.ps1` (which probe `/health`) stay green while every chat POST is rejected.
- On a split-host client the error LM Studio shows carries the fix hint.
- Related but different: a `401 Invalid API Key` from the **bridge itself** (not Strata) means the
  bridge has an incoming `key` configured that LM Studio is not sending — that is split-host /
  incoming-auth territory; use `config.ps1` (see "Two computers" in the README).

## Symptom: `error loading model: unknown model architecture: ''`

*Moved from TROUBLESHOOTING.md → "## Symptom: `error loading model: unknown model architecture: ''`" (second pass).*

The exact `lms runtime select` command is printed by the installer's WARNING, offered by the
wizard at the end of setup, and flagged by `doctor.ps1`.

## Symptom: split-host load stalls near the end (~97%), then "Server stopped." / model unloads

*Moved from TROUBLESHOOTING.md → "## Symptom: split-host load stalls near the end (~97%), then \"Server stopped.\" / model unloads" (second pass).*

**Renamed entries:** if the picker name differs from the id Strata serves (split-host Bionic
naming, e.g. `pc2-inkling-2-mini-sq-20` vs `inkling-2-mini-sq-20`), the load would fail as
"serving another model" by design. The wizard offers to record the mapping: the entry gets a
`"serves"` field in `bridge.json` (also addable by hand), and the bridge matches the entry against
the served id (and sends chat requests under it). The wrong-model error names both ids and
mentions `serves`. (In TROUBLESHOOTING.md this guidance lives in the "wrong model shown" section.)

## Symptom: first reply after a load is slow (tens of seconds); later replies are fast

*Moved from TROUBLESHOOTING.md → "## Symptom: first reply after a load is slow (tens of seconds); later replies are fast" (second pass).*

Observed on the dev machine: first chat ~22 s, subsequent chats ~3 s. The engine itself starts in
under 1 s (log `start` and `ready` lines share a second) — the bridge is not the bottleneck. There
is no recurring "handshake delay" in the bridge protocol — only the first turn after a (re)load
pays for session setup + cold prefill.

## Symptom: the context-length slider seems ignored — what context actually applies?

*Moved from TROUBLESHOOTING.md → "## Symptom: the context-length slider seems ignored — what context actually applies?" (second pass).*

Proof the slider is not enforced: on the dev machine a Bionic session ran at ~36K context while
the slider sat at its 8192 default.

## Symptom: Bionic says "Not enough context space …" while LM Studio chats fine

*Moved from TROUBLESHOOTING.md → "## Symptom: Bionic says \"Not enough context space …\" while LM Studio chats fine" (second pass).*

- …Bionic refuses client-side; LM Studio copes at 4096 by trimming history — hence the same
  conversation works in LM Studio while Bionic errors.
- Duplicate picker entries ("one local icon, one network icon", same name): Bionic can list the
  same LM Studio model through two providers — the direct local one and an LM Link connection.
  Cosmetic only; pick either working entry and remove the redundant provider in Bionic's settings.

## Symptom: Bionic errors "Engine protocol tool call 0 did not return a name"

*Moved from TROUBLESHOOTING.md → "## Symptom: Bionic errors \"Engine protocol tool call 0 did not return a name\"" (second pass).*

- What was verified: the upstream's stream is textbook OpenAI (`name` only in the first delta of
  each tool call, continuation deltas carry `arguments` fragments only) and the bridge relays the
  response byte-faithfully (it only re-serializes the *request*).
- Reviewer glitch detail: the dialog itself was created; only the reviewer's engine call failed.
- If it ever becomes worth working around locally: the bridge could repeat `name`/`id`/`type` in
  every tool-call delta it relays (legal OpenAI, robust against overwrite-style assemblers) — a C#
  engine change on the streaming path, deliberately not done yet (2026-12-18).

## Symptom: vision (image input) not offered in Bionic for a bridge-served model

*Moved from TROUBLESHOOTING.md → "## Symptom: vision (image input) not offered in Bionic for a bridge-served model" (second pass).*

- LM Studio only checks the projector filename prefix when deciding image support.
- Tool-use is separate: the bridge already forwards chat requests' `tools` unchanged (the log line
  shows `tools=N`), and it works in either direction; there is no `/props` field that advertises
  tool support, so a client that hides its tool options is doing client-side detection.
- `config sync` also links a family-matched projector automatically when the server reports vision
  and the entry has none. Since 2026-12-16 the installer keeps an in-folder projector when a
  recorded source path is missing, instead of pruning it.

## Symptom: wrong model shown, or "serving another model"

*Moved from TROUBLESHOOTING.md → "## Symptom: wrong model shown, or \"serving another model\"" (second pass).*

Remember the display name is a passthrough: a different Strata model on the same port shows under
its own name.

## Symptom: switched the model in Strata — LM Studio errors afterwards

*Moved from TROUBLESHOOTING.md → "## Symptom: switched the model in Strata — LM Studio errors afterwards" (second pass).*

- Strata's stored GGUFs may not be loadable by your llama.cpp build at all (new architectures like
  Inkling-2-Mini's `per_layer_token_embd` tensors need a newer runtime; Strata's own copies may
  carry tensors the loader rejects).
- Stale-key self-heal detail: the engine self-heals at load time from `strata-launch.json`; the
  installer takes the **newest-written** config per port (Strata rewrites it on every switch).

## Split-host setup: Strata on another machine

*Moved from TROUBLESHOOTING.md → "## Split-host setup: Strata on another machine" (second pass).*

- Copying the real GGUF (~24 GB for the dev machine's Qwen4) is only needed if you want that local
  file to be the model itself.
- `.\install.ps1 --no-models` produces an empty registry and never touches existing entries or links.
- The wizard offers to run `lms runtime select` for you (and if `lms` is missing there, copies the
  command to the clipboard and opens a PowerShell window with it), so the step is no longer easy to
  forget.
- *(Not yet field-tested on real split hardware — the dev box runs Strata + LM Studio + Bionic on
  one host. The procedure is verified against the code; the `--no-models` flag is covered by unit
  tests; Phase 4b will confirm the whole path on a second machine.)*

## API keys across two hosts (split-host)

*Moved from TROUBLESHOOTING.md → "## API keys across two hosts (split-host)" (second pass).*

There is no way around a manual key push on a split host: the client machine has no run config to
re-read, and the server should not expose its key file on the network.