# install.ps1 - install the Strata bridge backend into LM Studio (thin wrapper around install.py, D8).
# Usage: .\install.ps1 [options]        (see: python install.py --help)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
& $StrataBridgePy (Join-Path $PSScriptRoot "install.py") @args
exit $LASTEXITCODE