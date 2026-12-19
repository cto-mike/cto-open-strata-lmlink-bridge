# bootstrap.ps1 - make sure a Python with the bridge's dependencies is available, then tell
# the caller which interpreter to use. Dot-sourced by every .ps1 wrapper:
#
#   . (Join-Path $PSScriptRoot "bootstrap.ps1")
#   & $StrataBridgePy (Join-Path $PSScriptRoot "wizard.py") @args
#
# Order:
#   1. .venv next to the scripts - created and filled with the dependencies (requirements.txt)
#      on first run if missing; an existing venv missing the deps is repaired. Idempotent.
#   2. system python - fallback only, and only if it can already import the dependencies.
#
# On success $StrataBridgePy holds the interpreter to use. On failure an actionable message is
# printed and the script exits 1 - no more silent fallbacks that surface a raw
# "ModuleNotFoundError: No module named 'psutil'" as a new user's first experience
# (FEEDBACK.md, 2026-12-19, v0.5.1 install on stock Python 3.14).
$venvDir = Join-Path $PSScriptRoot ".venv"
$venvPy  = Join-Path $venvDir "Scripts\python.exe"
$reqFile = Join-Path $PSScriptRoot "requirements.txt"

function Install-BridgeDeps([string]$pythonExe) {
    if (Test-Path $reqFile) {
        & $pythonExe -m pip install --disable-pip-version-check -q -r $reqFile
    } else {
        & $pythonExe -m pip install --disable-pip-version-check -q "psutil>=5.9"
    }
}

$StrataBridgePy = $null

# 1a. venv already present: reuse it, repairing the deps if they went missing.
if (Test-Path $venvPy) {
    & $venvPy -c "import psutil" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $StrataBridgePy = $venvPy
    } else {
        Write-Host "Repairing .venv: installing bridge dependencies ..."
        Install-BridgeDeps $venvPy | Out-Null
        if ($LASTEXITCODE -eq 0) { $StrataBridgePy = $venvPy }
    }
}

# 1b. no venv: self-bootstrap one from a base Python (py launcher preferred).
if (-not $StrataBridgePy) {
    $baseExe = $null
    $baseArgs = @()
    if (Get-Command "py" -ErrorAction SilentlyContinue) { $baseExe = "py"; $baseArgs = @("-3") }
    elseif (Get-Command "python" -ErrorAction SilentlyContinue) { $baseExe = "python" }
    if ($baseExe) {
        Write-Host "Creating .venv with $baseExe $($baseArgs -join ' ') ..."
        & $baseExe @($baseArgs + @("-m", "venv", $venvDir)) 2>$null
        if (Test-Path $venvPy) {
            Write-Host "Installing bridge dependencies (first run; needs network) ..."
            Install-BridgeDeps $venvPy | Out-Null
            if ($LASTEXITCODE -eq 0) { $StrataBridgePy = $venvPy }
        }
    }
}

# 2. last resort: a system python that already has the dependencies.
if (-not $StrataBridgePy) {
    $sys = Get-Command "python" -ErrorAction SilentlyContinue
    if ($sys) {
        & python -c "import psutil" 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Warning "Using system Python ($($sys.Source)) - .venv bootstrap did not succeed."
            $StrataBridgePy = "python"
        }
    }
}

if (-not $StrataBridgePy) {
    Write-Host ""
    Write-Host "No usable Python with the bridge dependencies was found."
    Write-Host "  1. Install Python 3.10+ from https://www.python.org/downloads/"
    Write-Host "     (tick 'Add python.exe to PATH'), then re-run this script."
    Write-Host "  2. Or set up the environment manually:"
    Write-Host "       python -m venv .venv"
    Write-Host "       .venv\Scripts\python.exe -m pip install -r requirements.txt"
    Write-Host "  3. Offline machines: copy a prepared .venv into this folder, or"
    Write-Host "     pre-install the dependencies listed in requirements.txt."
    exit 1
}