# Builds engine\strata-bridge.exe with the C# compiler that ships with Windows
# (C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe, C# 5 — no extra toolchain).
# The installer picks the exe up at engine\strata-bridge.exe (bridge\installer.py, engine_src).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) {
    $csc = Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe"
}
if (-not (Test-Path $csc)) { Write-Error "no .NET Framework csc.exe found"; exit 1 }
$out = Join-Path $root "engine\strata-bridge.exe"
& $csc /nologo /target:exe /reference:System.Management.dll "/out:$out" (Join-Path $root "engine\strata-bridge.cs")
if ($LASTEXITCODE -ne 0) { Write-Error "compile failed"; exit $LASTEXITCODE }
Write-Host "built $out"