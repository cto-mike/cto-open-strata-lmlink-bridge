# Builds the standalone release zip: dist/strata-lmlink-bridge-<version>-windows-x86_64.zip
# Everything a user needs to install/uninstall/status/doctor/clean on a clean machine, nothing else
# (no .git, no upstream reference clone, no venvs, no caches, no dist).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$pyproject = Get-Content pyproject.toml -Raw
if ($pyproject -match 'version\s*=\s*"([^"]+)"') { $version = $Matches[1] } else { $version = "0.0.0" }

$include = @(
    "bridge", "engine", "config", "tests", "tools",
    "install.py", "uninstall.py", "status.py", "doctor.py", "config.py", "clean.py", "wizard.py",
    "install.ps1", "uninstall.ps1", "status.ps1", "doctor.ps1", "config.ps1", "clean.ps1", "wizard.ps1",
    "bootstrap.ps1", "requirements.txt",
    "pyproject.toml", "README.md", "LICENSE", "SPEC.md", "PLAN.md", "PROGRESS.md",
    "CHANGELOG.md", "docs"
)
$exclude = @("__pycache__", "*.pyc", ".venv", ".managed", ".pytest_cache", "*.egg-info")

$staging = Join-Path ([System.IO.Path]::GetTempPath()) ("strata-pkg-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $staging | Out-Null
try {
    foreach ($item in $include) {
        $src = Join-Path $root $item
        if (-not (Test-Path $src)) { Write-Warning "missing, skipped: $item"; continue }
        Copy-Item $src -Destination $staging -Recurse -Force
    }
    # strip caches/venvs that came along
    Get-ChildItem $staging -Recurse -Directory |
        Where-Object { $exclude -contains $_.Name -or $_.Name -like "*.egg-info" } |
        Sort-Object FullName -Descending |
        ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    Get-ChildItem $staging -Recurse -File |
        Where-Object { $exclude -contains $_.Name -or $_.Name -like "*.pyc" } |
        Remove-Item -Force -ErrorAction SilentlyContinue

    $dist = Join-Path $root "dist"
    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    $zip = Join-Path $dist "strata-lmlink-bridge-$version-windows-x86_64.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path (Join-Path $staging "*") -DestinationPath $zip
    Write-Host "built $zip ($([math]::Round((Get-Item $zip).Length / 1KB)) KB)"
}
finally {
    Remove-Item $staging -Recurse -Force -ErrorAction SilentlyContinue
}