# End-to-End Example: Windows Bridge → Remote Strata → LM Studio → Bionic

This guide walks through a complete setup from installing the bridge on Windows to testing a conversation in Bionic. It uses the live configuration from the development machine (2026-12-16) as the example.

## Prerequisites

- **Windows 11** machine with LM Studio installed
- **Remote Strata server** running on another machine (example: `strata-server.local:47832`)
- **Bionic** installed and connected to the same LM Studio instance (via LM Link or direct)
- Model loaded on the remote Strata server (example: `inkling-2-mini-sq-20`)

## Step 1: Install the Bridge

Run the installer on the Windows machine:

```powershell
.\install.ps1
```

The installer:
- Copies the bridge runtime to `C:\Users\<user>\.lmstudio\extensions\backends\strata-windows-x86_64-0.2.0\`
- Creates `bridge.json` (the configuration file)
- Sets up the llama.cpp fallback runtime

## Step 2: Get the Remote Strata URL and API Key

On the **remote Strata server** machine:

1. Find the Strata server's address and port (example: `http://strata-server.local:47832`)
2. Get the API key from the Strata UI or the run config file (usually in `~/.strata/instances/*.json`)

**Note:** The API key rotates when you switch models in Strata. If you get a 401 error, refresh the key.

## Step 3: Run the Wizard

On the **Windows machine**, run the wizard:

```powershell
.\wizard.ps1
```

The wizard will:
1. Ask if Strata runs on this machine or a remote one
2. For split-host: ask for the remote server's address, port, and API key
3. Ask for the model name (what LM Studio and Bionic will show)
4. Ask for the GGUF path (or offer to generate a 24-byte placeholder)
5. Probe the remote server and record the model's context window automatically

**Example wizard session:**

```
Strata bridge installer
=======================

Does Strata run on this machine? [Y/n] n

Remote Strata server address (e.g., 192.168.1.50): strata-server.local
Port: 47832
API key: ****...**** (hidden)

Probing http://strata-server.local:47832...
  /health: (no /health endpoint - 404; that's fine)
  /v1/models: serves: inkling-2-mini-sq-20
  context: 131072 tokens - the wizard records this as the entry's props.context_length

Model name to register (what LM Studio and Bionic will show) [inkling-2-mini-sq-20]: pc2-inkling-2-mini-sq-20
The upstream serves 'inkling-2-mini-sq-20'. Record this as the served id? [Y/n] y

Path to the model file (GGUF) on THIS machine (Enter for a placeholder): 
Generate a 24-byte placeholder GGUF? [Y/n] y
  wrote placeholder: C:\Users\mikeomni\.lmstudio\extensions\backends\strata-windows-x86_64-0.2.0\pc2-inkling-2-mini-sq-20.gguf

Installing...
  wrote bridge.json
  created model link: D:\AI\lmstudio\models\strata\pc2-inkling-2-mini-sq-20\cslb-pc2-inkling-2-mini-sq-20.gguf

Done. Next steps:
  1. Restart LM Studio (backends are scanned at startup).
  2. Load the model from the "strata" folder; Bionic connects through LM Link.
```

**Key points:**
- The wizard auto-records `context_length: 131072` from the upstream's `/v1/models` response
- The picker link is named `cslb-pc2-inkling-2-mini-sq-20.gguf` (the `cslb-` prefix distinguishes bridge-served models)
- The entry records `serves: inkling-2-mini-sq-20` so the bridge knows which model to request from the upstream

## Step 4: Restart LM Studio

Close and reopen LM Studio. The backend is scanned at startup.

## Step 5: Load the Model in LM Studio

1. In LM Studio, go to the **Model Search** tab
2. Find the model under the `strata` folder (it will show as `cslb-pc2-inkling-2-mini-sq-20`)
3. Click **Load**

![LM Studio Context Length](images/lmstudio-context-length.svg)

*The red box around 131072 is LM Studio's UI flagging the value for the placeholder GGUF. The bridge's `props.context_length` is what Bionic reads — and the log will confirm it's correct.*

**Expected behavior:**
- The bridge starts and probes the remote Strata server
- The log (`strata-bridge.log`) shows:
  ```
  [2026-12-16 05:03:11] start: model=D:\AI\lmstudio\models\strata\pc2-inkling-2-mini-sq-20\cslb-pc2-inkling-2-mini-sq-20.gguf -> http://strata-server.local:47832 name=pc2-inkling-2-mini-sq-20 port=50310
  [2026-12-16 05:03:11] listening on 127.0.0.1:50310
  [2026-12-16 05:03:12] ready: upstream serves inkling-2-mini-sq-20
  [2026-12-16 05:03:12] props: n_ctx=131072 slots=1
  ```
- The model loads in ~1 second (the bridge uses `/v1/models` for readiness, not `/health`)

**Troubleshooting:**
- If you see "Not enough context space …" in Bionic, check that the log shows `props: n_ctx=131072` (or whatever the upstream reports). If it shows `n_ctx=4096`, the entry is missing `props.context_length` — fix with `.\config.ps1 add-model --name pc2-inkling-2-mini-sq-20 --set props.context_length=131072` and reload the model.
- If the model doesn't appear, restart LM Studio (backends are scanned at startup).

## Step 6: Test a Chat in LM Studio

1. Go to the **Chat** tab
2. Select the loaded model
3. Send a test message: "Hello, are you working?"

**Expected:** The model responds. The bridge log shows:
```
[2026-12-16 05:03:24] chat: 1 messages stream=True max_tokens=None
```

## Step 7: Load the Same Model in Bionic

1. Open Bionic
2. In the model picker, find the model. You'll see **two entries** with the same name:
   - One with a **local icon** (direct LM Studio connection)
   - One with a **network icon** (LM Link connection)

![Bionic Two Entries](images/bionic-two-entries.svg)

   **This is expected:** Bionic can list the same LM Studio model through two providers. Pick either one — they're the same model behind both. Remove the redundant provider in Bionic's settings if the duplicates bother you.

3. Select the model and start a new conversation.

## Step 8: Test a Conversation in Bionic

Send a test message: **"Make me an SVG of a Pelican riding a bicycle."**

**Expected:** The model generates a response. The bridge log shows the chat with tools:
```
[2026-12-16 05:03:58] chat: 2 messages stream=True max_tokens=None tools=30
```

**Vision / tool-use notes:**
- **Vision (image input)** needs two things. (1) The entry's advertised props: since 2026-12-16 the wizard captures the model's `architecture.input_modalities` from `/v1/models` and records `props.modalities`. For an entry installed **before** that: `.\config.ps1 add-model --name <entry> --set props.modalities.vision=true`. (2) Bionic's image button actually keys off an **`mmproj-*.gguf` file next to the picker GGUF** — link the model's projector into `models\strata\<entry>\` and record it with `--set "mmproj=<path>"`. Both levers, then reload in LM Studio. Details: TROUBLESHOOTING "vision … not offered".
- **Tool-use:** chat requests' `tools` are forwarded unchanged (the log shows `tools=N`) and work in either direction. This stack has no `/props` field for tool support, so if a client hides its tool options for a bridge-served model that is client-side detection, not a bridge limitation.

## Diagram: The Complete Flow

![Bridge Flow](images/bridge-flow.svg)

The bridge sits between the remote Strata server and LM Studio, synthesizing the `/props` response that LM Studio (and Bionic via LM Link) reads. The context window advertised to clients comes from the entry's `props.context_length` in `bridge.json`, not from LM Studio's own load settings.

## File Locations

- **Bridge runtime:** `C:\Users\<user>\.lmstudio\extensions\backends\strata-windows-x86_64-0.2.0\`
- **Configuration:** `bridge.json` (in the same folder)
- **Log:** `strata-bridge.log` (in the same folder)
- **Model picker link:** `D:\AI\lmstudio\models\strata\pc2-inkling-2-mini-sq-20\cslb-pc2-inkling-2-mini-sq-20.gguf`
- **Placeholder GGUF:** `C:\Users\<user>\.lmstudio\extensions\backends\strata-windows-x86_64-0.2.0\pc2-inkling-2-mini-sq-20.gguf` (24 bytes)

## Useful Commands

```powershell
# Probe the remote Strata server
.\config.ps1 probe http://strata-server.local:47832 --api-key <key>

# Add or update a model entry
.\config.ps1 add-model --name pc2-inkling-2-mini-sq-20 --url http://strata-server.local:47832 --api-key <key> --set props.context_length=131072

# Check the bridge status
.\status.ps1

# Run diagnostics
.\doctor.ps1
```

## Troubleshooting

See `TROUBLESHOOTING.md` for detailed diagnostics on:
- "Not enough context space …" (Bionic context window)
- Load stalls near the end (readiness gate)
- Wrong model shown (entry name vs. served id)
- Duplicate picker entries (local vs. network icon)

---

**Last updated:** 2026-12-16 05:17 EST (GMT-5)  
**Tested on:** Windows 11 dev machine → remote Strata `strata-server.local:47832`, model `inkling-2-mini-sq-20`, bridge suite 123 green (commit `3ca164e`).