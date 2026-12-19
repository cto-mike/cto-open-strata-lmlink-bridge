# wizard.ps1 - guided setup for the Strata bridge: answers questions, then installs.
# Usage: right-click -> Run with PowerShell (the window stays open until you press Enter).
# Add --no-pause to skip the final "press Enter" (scripts/CI). Other options: python wizard.py --help
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "bootstrap.ps1")   # sets $StrataBridgePy; self-bootstraps .venv on first run
$wizArgs = @($args | Where-Object { $_ -ne "--no-pause" })
& $StrataBridgePy (Join-Path $PSScriptRoot "wizard.py") @wizArgs
$code = $LASTEXITCODE
if ($args -notcontains "--no-pause") { Read-Host "Press Enter to close" }
exit $code