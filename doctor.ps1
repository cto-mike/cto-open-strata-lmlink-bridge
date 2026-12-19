# doctor.ps1 - one health picture: install state, selection, settings, protection (SPEC FR-8).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "doctor.py") @args
exit $LASTEXITCODE