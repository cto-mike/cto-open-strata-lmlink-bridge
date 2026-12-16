# clean.ps1 - remove saved connections and dummy (placeholder) models (thin wrapper around clean.py, D8).
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py (Join-Path $PSScriptRoot "clean.py") @args
exit $LASTEXITCODE