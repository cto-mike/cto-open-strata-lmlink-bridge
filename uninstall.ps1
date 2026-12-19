# uninstall.ps1 - remove the Strata bridge backend from LM Studio (thin wrapper around uninstall.py, D8).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "uninstall.py") @args
exit $LASTEXITCODE