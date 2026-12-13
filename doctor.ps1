# doctor.ps1 - one health picture: install state, selection, settings, protection (SPEC FR-8).
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py (Join-Path $PSScriptRoot "doctor.py") @args
exit $LASTEXITCODE