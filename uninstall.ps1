# uninstall.ps1 - remove the Strata bridge backend from LM Studio (thin wrapper around uninstall.py, D8).
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py (Join-Path $PSScriptRoot "uninstall.py") @args
exit $LASTEXITCODE