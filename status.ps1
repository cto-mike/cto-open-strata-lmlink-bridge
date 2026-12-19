# status.ps1 - show what is installed, selected and running (thin wrapper around status.py, D8).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "status.py") @args
exit $LASTEXITCODE