# wizard.ps1 - guided setup for the Strata bridge: answers questions, then installs.
# Usage: right-click -> Run with PowerShell (the window stays open until you press Enter).
# Add --no-pause to skip the final "press Enter" (scripts/CI). Other options: python wizard.py --help
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$wizArgs = @($args | Where-Object { $_ -ne "--no-pause" })
& $py (Join-Path $PSScriptRoot "wizard.py") @wizArgs
$code = $LASTEXITCODE
if ($args -notcontains "--no-pause") { Read-Host "Press Enter to close" }
exit $code