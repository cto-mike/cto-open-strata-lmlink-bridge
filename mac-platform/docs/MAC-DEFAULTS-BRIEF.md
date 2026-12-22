# Brief to the Mac Agent — fixing the Mac-side defaults so a revert is not needed

**Written:** 2026-12-20 09:30 EST (GMT-5) = 2026-12-20 22:30 GMT+8, by mikeomni (Windows side).
**Audience:** whoever drives the `mac-platform/` code line (shrapnelrp or his agent).
**Context:** shrapnelrp could not load the model on his Mac even with the fallback procedure
and is considering reverting to the old (legacy symlink) code line. This brief is the review
of the mac code line and the concrete fix list. **The recommendation is: do not revert.**
Every failure observed so far traces to defaults and discovery logic in `engine.sh`, not to
the engine-mode architecture, and the parity goal — *serving does not have to live on the
same host as the bridge*, exactly like the Windows variant — is a small, well-defined port
because `bridge/core.py` already supports it end to end.

---

## 1. What actually happened on the Mac (evidence, not guesses)

From the repo record (PROGRESS.md 2026-12-18 20:38 EST entry, issue #2 on both trackers):

- Symptom: engine mode, IQ3_XXS chosen on the Mac, Bionic stuck at 98% then
  `llama-server did not become healthy: Engine protocol healthCheck request returned 503:
  "Loading model (upstream not reachable at http://127.0.0.1:8080)"`.
- Q4_K_XL had loaded fine (~2 min) before the 12-17/18 engine-mode edits.
- The 503 body is produced by **our own bridge** (`bridge/core.py` `/health` ->
  `Engine.upstream_health()` connection failure). The bridge process is alive and answering
  LM Studio; the dead leg is bridge -> Strata server.
- `127.0.0.1:8080` is the **fallback default** for an entry with no usable url:
  `core.py` L64 `entry.get("url", "http://127.0.0.1:8080")`, and `engine.sh`
  `cfg_json()` defaults `int(c.get("port") or 8080)` (L504) while `cmd_engine_enable`
  falls back to `url="http://127.0.0.1:$port"` (L702).

So the first-order question is: why did the entry end up pointing at a port where nothing
answers? The mac defaults give at least four ways to get there, and none of them produce an
error *before* the load is attempted. That is the real defect class: **the mac code line
picks silent defaults where the Windows line probes and asks.**

## 2. Root-cause review of the mac defaults (file:line)

Ordered by how directly they explain shrapnelrp's failure.

### D1 — `cfg_json()` throws away the url/host fields the run config carries
`mac-platform/strata-bridge/engine.sh` L487-507: the embedded python reads only
`model_name`, `port`, `--max-context`, `api_key`. It ignores `url` (full URL incl. https
tunnels), `host` (may carry `://`), and the `host: 0.0.0.0` convention.

The Windows line handles exactly these in `bridge/installer.py` `run_configs()` L399-409:
explicit `url` wins (normalized via `config.normalize_url`, trailing `/v1` dropped), else
`host` containing `://`, else `http://host:port` with `0.0.0.0` rewritten to `127.0.0.1`,
else `port` (default 8080). The mac engine duplicates a *worse* subset of that logic in
awk/python instead of reusing the package it already bundles.

**Fix:** make `cfg_json()` print the same url the installer would compute. Cheapest correct
version: have it call the bundled package (`from bridge.installer import run_configs` with
`manage=False`) and print `name|url|ctx|has_key|path`. One code path, one semantics.

### D2 — No split-host path at all on the mac side
`resolve_cfg()` (engine.sh L511-536) hard-fails with "No Strata run configs found" when
`~/.local/share/strata/install` is empty. There is no mac equivalent of the Windows wizard's
split-host flow (`bridge/wizard.py` `run_split_host()` L651+): ask for the server address /
full tunnel URL + api key, `probe_server()` it live, write a stand-in config, install with
`start: null` (unmanaged), `protected: true`, optional `serves` rename and `props`.

`cmd_engine_enable [model] [url]` *accepts* a url argument (L686, L695-704) but the model
name still must resolve from a **local** run config — so a Mac without a local Strata server
cannot use engine mode at all. If shrapnelrp's "fallback procedure" meant exactly this dead
end, that alone explains the revert temptation.

The good news: **`bridge/core.py` already does everything needed for a remote upstream**:
- `entry.get("start")` absent -> "not managed: whoever runs the upstream chooses the model"
  (L224), so the bridge never tries to start or stop a remote server;
- `upstream_health()` falls back from `/health` to `/v1/models` for remote Strata builds
  that 404 `/health` (L112-143);
- https/tunnel urls work (normalize_url; engine uses stdlib http.client — and on POSIX
  `bridge/shim.py` is stdlib-only, psutil is Windows-gated, so no dependency risk);
- `serves` decouples the picker name from the id the upstream reports (L69, L384);
- api-key self-heal on 401/403/405 (L133-134, key_rejected_msg).

**Fix:** add an `engine-add-remote <name> <url> [api-key]` command to engine.sh (and a menu
item "Add remote Strata server…") that: probes the url with `bridge.wizard.probe_server`,
refuses to install if the probe shows a different model than `<name>` (or records `serves`),
writes the placeholder GGUF stub exactly like `cmd_engine_enable` does, then calls
`python -m bridge.installer config add-model --name ... --url ... --gguf ... --protected`
with **no** `start` block. That is roughly 40 lines of bash reusing functions that already
exist in this file and in the bundled package.

### D3 — `cmd_engine_enable` picks a url without probing when nothing is serving
L695-704: existing entry's url wins *only if it is already serving*; otherwise the config's
port wins. If Strata Desktop serves the model on a port that differs from the run config's
`port` (Strata rotates/rewrites configs; see also the stale `.headless.pid` risk), the
enable silently registers a dead url and the failure surfaces minutes later as the 98%-stall
503. `engine-start` then starts a *second* server or collides on a port (no lsof check).

**Fix:** when neither the existing url nor the config port answers, do not choose silently —
print both candidates with what was probed and require `engine-enable <model> <url>` with an
explicit url (or add a `choose from list` step in the AppleScript). Also have `engine-start`
check `lsof -iTCP:<port> -sTCP:LISTEN` first and report the owning pid instead of colliding.

### D4 — GGUF engine selection resets are detected but not repaired
The known symptom family ("unknown model architecture: ''" on Windows, recorded in
PROGRESS.md 2026-12-20 08:02 EST): LM Studio falls back to native llama.cpp, the 24-byte
placeholder stub goes to the native loader, load fails. On mac this is *documented*
(`mac-platform/strata-bridge/README.md` "Notes & limitations": re-run Enable or
`lms runtime select strata-macos-arm64@0.4.0`) and *detected* by `cmd_engine_status`
(L653-661) — but nothing repairs it before a load attempt, and the fix string hardcodes
`@0.4.0`.

**Fix:** `engine-status` should print the exact ready-to-run repair line computed from the
*installed* backend folder (`backend_dir()` already knows the version — use
`strata-macos-arm64@<version-from-folder>`, never a hardcoded one), and `engine-enable`
should always re-assert the selection at the end (it passes `--select`, but a later LM
Studio restart can still reset it — so status/doctor must keep flagging it).

### D5 — Wait-for-upstream default is too small for mac cold loads
`core.py` `wait_for_strata_s` defaults to 600 s (L266). The Windows line derives it from
the run config: `max(600, engine_ready_s * 3 // 2 + 120)` (PROGRESS 2026-12-12 23:58; live
cold load measured 960 s). A 24 GB Mac cold-loading a 37 GB model can exceed 600 s; the
bridge then gives up mid-load ("upstream did not become ready within 600 s") while Strata
is still loading — indistinguishable from a real failure to the user.

**Fix:** in `cmd_engine_enable`, read `engine_ready_s` from the run config (cfg_json can
carry it) and pass `--set wait_for_strata_s=<derived>` (or write it into bridge.json) with
the Windows formula. Same formula, same floor.

### D6 — IQ3_XXS completeness is a legacy-mode concept only
Legacy mode has the sha256-verified `COMPAT_TABLE` for the missing IQ3_XXS shard 2
(engine.sh L63-65), and `scan()` refuses incomplete sets. Engine mode registers by run
config *name* and never checks whether Strata itself can load the model — an incomplete
set means the Strata server never becomes ready, i.e. exactly the bridge-side 503.
(`mac-platform/strata-bridge/README.md` already notes "IQ3_XXS needs its missing shard
downloaded before it can serve".)

**Fix:** `engine-list` should annotate each run config whose `--native` GGUF set fails the
`scan()`-style completeness check with `[INCOMPLETE — shard N missing; legacy compat table
may cover it, engine mode cannot]`. Cheaper alternative: when the watch loop times out,
the bridge's give-up message should point at both the headless log AND a shard-completeness
check. The root fix for shrapnelrp is still: finish the shard-2 download (open item from
v0.4.0, PROGRESS watch list).

### D7 — Legacy paths ignore LM Studio's configured downloads folder
`engine.sh` L46-47 hardcode `LMS_MODELS="$HOME/.lmstudio/models"` and
`BRIDGE_ROOT="$LMS_MODELS/strata-bridge"`, while the engine-mode half already resolves the
real folder via `models_root()` (settings.json `downloadsFolder`, L556-568). A user who
moved their model store gets legacy links that LM Studio never indexes — silent.

**Fix:** resolve `BRIDGE_ROOT` under `models_root()` at runtime (fallback to the default
when settings.json is absent). Keep the deletion-safety rules unchanged (they are keyed on
the Strata source path, not the link folder, so they survive this).

### D8 — Interpreter and install-dir discovery are single-shot
`find_py` (L466-472) tries Strata's bundled python3.12 then `python3` from PATH; on old
macOS `python3` may be < 3.10 and the bridge package needs >= 3.10 — the ERR message exists
but the fallback still tries a doomed interpreter. `STRATA_INSTALL` (L458) and
`STRATA_CONTROL` (L459) are hardcoded with no env override, unlike `LMS_HOME`
(`LMS_LMSTUDIO_HOME`).

**Fix:** version-check the PATH candidate (`python3 -c 'import sys; sys.exit(sys.version_info < (3,10))'`)
before accepting it; add `STRATA_INSTALL_DIR` / `STRATA_CONTROL_DIR` env overrides for
non-standard installs.

## 3. The parity goal, stated plainly (for the brief's reader)

Windows architecture: the bridge is a *router*. `bridge.json` entries carry a `url` (any
host, any scheme), an optional `api_key`, an optional `start` block (bridge-managed
upstream), and `protected`/`serves`/`props` metadata. Same-host and split-host are the same
code path; the only difference is who runs the server.

Mac today: engine mode assumes same-host by *construction* — models come from local run
configs, urls default to `127.0.0.1`, and there is no way to register a remote upstream
without hand-editing bridge.json. **The fix is not a new mechanism; it is to stop
re-deriving the Windows url logic in bash and to expose the remote-entry path that the
bundled `bridge/` package already implements.** Items D1-D3 above are the whole of it.

## 4. Suggested order of work

1. **D1 + D3** — url/host parity in `cfg_json()` + no-silent-default enable. (Smallest
   change that directly addresses the reported 8080 failure.)
2. **D5** — derived `wait_for_strata_s`. (Prevents the "gave up while still loading"
   false-failure class on 24 GB machines.)
3. **D2** — `engine-add-remote` + menu item. (The split-host parity feature; unlocks the
   "serving elsewhere" topology shrapnelrp wants.)
4. **D4 + D6 + D7 + D8** — repair-line honesty, completeness annotation, downloads-folder
   resolution, interpreter/dir discovery.
5. Rebuild the app: the currently shipped `StrataBridge.dmg` on both releases is a
   **v0.4.0 build whose bundled `bridge/` snapshot predates `config sync`** (PROGRESS
   watch item "v0.4.0 mac follow-up"). After these changes, cut a mac build matched to the
   repo version (0.5.x) via `build.sh`, and record a TESTED.md row (rule 6) for the
   re-verification below.

## 5. Acceptance checks (mac side, after the fixes)

- `engine-list` shows the *same* url for a config as `bridge/installer.py run_configs()`
  would compute (unit-testable on any OS by feeding fixture configs).
- Enable against a dead port fails fast with an actionable message naming both probed
  candidates — not a silent 8080 registration.
- `engine-add-remote <name> <https-tunnel-url>` installs an unmanaged, protected entry;
  loading it in LM Studio proxies to the remote server; `engine-disable`/`uninstall` never
  attempt to stop the remote.
- Cold load longer than 600 s no longer trips the watch deadline (derived wait).
- `engine-status` repair line carries the installed backend version, and a simulated
  engine-selection reset is caught by status before any load.
- Legacy `enable`/`disable` cycle still passes with a non-default `downloadsFolder`.
- Bionic-over-LM-Link end-to-end from a second host against the mac-served model
  (the standing PLAN 4b proposal) — now possible with serving on a third machine too.

## 6. Conventions reminder (repo rules that apply to this work)

- All wall-clock times in docs/journal entries carry explicit UTC offsets (rule 5).
- PROGRESS.md is append-only; TESTED.md row in the same commit as the journal entry (rule 6).
- FR-10/NFR-7 safety: never stop/swap a server the bridge did not start — remote entries
  must always be `protected` with no `start` block.
- Public-mirror redaction: no private hostnames/LAN IPs/credential paths in mac docs
  (rule 8); `tools/make_public_mirror.ps1` verify patterns apply to anything new here.
- ASCII-only in shipped docs (PHASE5-BRIEF precedent).