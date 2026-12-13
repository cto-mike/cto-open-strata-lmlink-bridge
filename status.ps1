# status.ps1 - show what is installed, selected and running (thin wrapper around status.py, D8).
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py (Join-Path $PSScriptRoot "status.py") @args
exit $LASTEXITCODE