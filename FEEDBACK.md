# Install Feedback - Windows, v0.5.1 (2026-12-19)

Environment: Windows 11 (build 22631), stock Python 3.14.3 from python.org, LM Studio + `lms` CLI installed, no local Strata (`%USERPROFILE%\.strata` absent - split-host candidate machine). Followed the README quick start verbatim after unzipping the release asset.

## What worked well
- Release zip downloads cleanly; SHA-256 of `strata-lmlink-bridge-0.5.1-windows-x86_64.zip` matches the digest published via the releases API (verified before unzip).
- The v0.5.1 packaging fix is confirmed: `wizard.ps1` / `wizard.py` are present in the zip and run.
- Docs are clear; the quick start, flags summary and split-host notes made it obvious what to expect.

## Main friction: missing Python dependency (no auto-install)
The release zip ships **no `.venv`, no `requirements.txt`, and no `uv.lock`** (`uv.lock` exists in the repo but not in the package). On stock Python 3.14, the first thing a user does - `python wizard.py` - dies immediately:

```
ModuleNotFoundError: No module named 'psutil'
```

`pyproject.toml` declares `psutil>=5.9`, and `wizard.ps1` / `install.ps1` look for `.venv\Scripts\python.exe` first, but nothing ever creates that venv or installs the dependency. A user who doesn't know to read `pyproject.toml` gets a raw traceback as their very first experience with the tool.

Suggested fixes (any one of these would do):
1. Have `install.ps1` / `wizard.ps1` self-bootstrap: if `.venv\Scripts\python.exe` is missing, create it and `pip install psutil` before running. The venv-detection logic is already there - only the creation step is missing.
2. Ship a `requirements.txt` (or the `uv.lock`) in the release zip and add one line to the README quick start.
3. Vendor `psutil` into the package.

Note: `psutil` appears to be the **only** runtime dependency needed - after installing it, `wizard.py --help` runs clean on Python 3.14. Worth adding a CI smoke test that runs the wizard's import path against stock Python + declared deps only, which would have caught this.

## Minor
- The `.ps1` wrappers fall back silently to system `python` when no `.venv` exists; at minimum they should print an actionable message ("run install.ps1 first / create venv") instead of letting the traceback surface.
- No other issues: extraction is clean, all scripts present, detection logic behaved sensibly on a machine with LM Studio but no Strata (wizard correctly heads toward the split-host flow).

_Happy to test a fix if one lands - this box (no local Strata) is a good split-host repro._
