# clean.ps1 - remove saved connections and dummy (placeholder) models (thin wrapper around clean.py, D8).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "clean.py") @args
exit $LASTEXITCODE