# config.ps1 - inspect/validate/edit the project's JSON configs (thin wrapper around config.py, D8).
# Usage: .\config.ps1 [subcommand] [options]     (see: python config.py --help)
# Each JSON file is labelled [SERVER] (the Strata machine) or [CLIENT] (the LM Studio / Bionic machine).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "config.py") @args
exit $LASTEXITCODE