# TROUBLESHOOTING — Strata ↔ LM Studio / LM Link bridge

> Living document: symptom → cause → fix. **Update this file whenever install, engine, or config
> behavior changes** (note it in the PROGRESS.md journal). Windows-first; macOS differs only in
> link type (symlinks instead of hardlinks) and paths (`~/.lmstudio/...` instead of
> `%USERPROFILE%\.lmstudio\...`).
>
> Last updated: 2026-12-15 16:11 EST (GMT-5).

## How it fits together (30 seconds)

- For Strata models, LM Studio does **not** run the GGUF itself: it loads the bridge runtime
  (`strata-bridge.exe`) as the engine. The bridge answers LM Studio's engine protocol on a local
  port and forwards chat/completions to the **Strata server** (or any OpenAI-compatible upstream).
- The GGUFs it serves are **hardlinks** (Windows) / symlinks (macOS) that the installer creates under
  `<LM Studio models>\strata\<model-name>\` from Strata's run configs. Nothing is copied — the big
  file stays where Strata put it; renaming or deleting one link never touches the original.
- Config the engine reads: `bridge.json` next to `strata-bridge.exe` in
  `%USERPROFILE%\.lmstudio\extensions\backends\strata-windows-x86_64-<version>\`. The installer
  (`install.ps1` → `bridge/installer.py`) writes it **from Strata's run configs**
  (`%USERPROFILE%\.strata\data\native-instances\*.json`): `name` = run-config `model_name`,
  `gguf` = the run config's `--native` path, `url` = `http://127.0.0.1:<port>`,
  `api_key` = the run config's `api_key`.
- Any GGUF **not** listed in `bridge.json` keeps going to LM Studio's regular llama.cpp backend —
  by design, not a bug.

## Where each name comes from

| What you see | Where it comes from | How to change it |
|---|---|---|
| Picker entry name (e.g. `Trunk40`) | The **filename** of the linked GGUF. The installer keeps the source file's name (`trunk40.gguf`). | Rename the link and keep `bridge.json`/engine matching in sync — an installer change; ask before doing it by hand. |
| Loaded model's display name (e.g. `qwen4-35b-a3b-ud`) | Passthrough of Strata's `/props` `model_alias` — the run config's `model_name` (`qwen4-35b-a3b-ud-q4_k_xl`), with LM Studio stripping the quant suffix. **Not** the GGUF's internal metadata (`general.name` is `Qwen4-35B-A3B` and is not used for this). | Change the Strata model or its `model_name`; the display name follows on the next load. |
| `bridge.json` `name`, log lines, `run\` files | Run-config `model_name`. | Strata run config. |

So: if you change the Strata model served on a port, the **loaded** display name changes too
(it is a passthrough). The **picker** entry name only changes when the linked filename changes.

## Symptom: `405 … authentication_error … Invalid or missing API key`

The canonical failure: a **stale API key in `bridge.json`**.

- Strata requires a Bearer key on `/v1/chat/completions` and `/v1/models`. The key lives in the
  server's run config (`%USERPROFILE%\.strata\data\native-instances\*.json`, field `api_key`) and
  Strata **rewrites it** whenever the run config is rewritten (model edits, some restarts).
- The installer copies the key **at install time**. If Strata rotates the key afterwards, the
  installed `bridge.json` silently goes stale and every chat fails.
- Why it still looks healthy: `/health` is **unauthenticated**, so LM Studio's health check and
  `doctor.ps1` / `status.ps1` (which probe `/health`) stay green while every chat POST is rejected.

Diagnose (read-only):

1. Open the run config whose `port` matches `bridge.json`'s `url`; note its `api_key`.
2. Compare with `bridge.json` → `models[].api_key`. Mismatch = found it.
3. Or probe directly (appendix A): `GET /v1/models` with the key → `200` good, `401` stale.

Fix:

1. Easiest: re-run `.\install.ps1` — it re-reads the run configs and re-syncs the key (and links).
2. Or hand-edit `bridge.json` → `models[].api_key` to the current value.
3. In LM Studio, **eject the model and reload it** — the engine reads `bridge.json` only at startup.
4. Verify: `strata-bridge.log` (next to the exe) shows a fresh startup line and successful chat lines.

Related but different: a `401 Invalid API Key` from the **bridge itself** (not Strata) means the
bridge has an incoming `key` configured that LM Studio is not sending — that is split-host /
incoming-auth territory; use `config.ps1` (see "Two computers" in the README).

## Symptom: load fails or hangs — "upstream not reachable"

- Strata is not running, or listens on a different port than `bridge.json`'s `url`. Compare the run
  config's `port` with `url`; fix `url` or re-run the installer.
- Cold loads are slow by design: the engine waits for Strata (`wait_for_strata_s`, default 600 s;
  a big UD model can take several minutes to become ready — `engine_ready_s` measured up to ~960 s
  on the reference box). A "hung" load is often just a slow one.

## Symptom: wrong model shown, or "serving another model"

- `status.ps1` / `doctor.ps1` compare `/health`'s `model` against the `bridge.json` entry name.
  A mismatch means Strata serves a different model on that port than the bridge expects →
  re-run `install.ps1` after changing Strata's model.
- Remember the display name is a passthrough (table above): a different Strata model on the same
  port shows under its own name.

## API keys across two hosts (split-host)

- The key is a property of the **Strata server**, not of LM Studio. The client host's `bridge.json`
  must carry the server's **current** key.
- Today the workflow is manual: the server admin reads the key from the server's run config and
  shares it out-of-band (password manager — not chat, not email, not issues); the client pastes it
  into `bridge.json` → `models[].api_key`, then reloads the model in LM Studio. Repeat whenever the
  server rotates the key.
- `bridge.json` is machine-local and never committed; the public mirror redacts identities and
  URLs. Never paste a live key into a public issue or the mirror.
- Planned, not yet built: installer/doctor key auto-sync, and an authenticated doctor probe so a
  stale key is caught **before** a chat fails (tracked in PROGRESS.md).

## Where the logs live

| Log | Path |
|---|---|
| Bridge engine | `<runtime dir>\strata-bridge.log` |
| Managed Strata spawn (only with `--manage`) | `<runtime dir>\run\strata-<model>.log` |
| Strata's own model log | run config's `log` field (e.g. `%LOCALAPPDATA%\Strata\install\strata-<model>.log`) |
| LM Studio server | `%USERPROFILE%\.lmstudio\server-logs\<month>\` |

## After a reboot or a Strata update — 60-second checklist

1. Strata running? Its port matches `bridge.json`'s `url`?
2. `bridge.json` `api_key` equals the run config's? (Or just re-run `install.ps1`.)
3. Runtime folder current (`strata-windows-x86_64-<version>`)? Reinstall from the newest release zip if not.
4. Re-select the runtime if LM Studio forgot it: `lms runtime select strata-windows-x86_64@<version>`.
5. Reload the model, send a test query, watch `strata-bridge.log`.

## Appendix A — key-check one-liner

```powershell
$cfg = Get-Content "$env:USERPROFILE\.strata\data\native-instances\<id>.json" -Raw | ConvertFrom-Json
Invoke-RestMethod -Uri "http://127.0.0.1:$($cfg.port)/v1/models" -Headers @{ Authorization = "Bearer $($cfg.api_key)" } | ConvertTo-Json -Depth 3
```

`200` with a model list = the key is current. `401` = stale → follow the 405 runbook above.