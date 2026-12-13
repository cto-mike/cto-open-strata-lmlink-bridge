# install.ps1 - install the Strata bridge backend into LM Studio (thin wrapper around install.py, D8).
# Usage: .\install.ps1 [options]        (see: python install.py --help)
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py (Join-Path $PSScriptRoot "install.py") @args
exit $LASTEXITCODE