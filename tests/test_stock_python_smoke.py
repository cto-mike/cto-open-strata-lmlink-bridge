"""Stock-Python smoke test (FEEDBACK.md, 2026-12-19, shrapnelrp).

Runs the entry scripts' import paths (`wizard.py` / `install.py --help`) on a stock
Python with ONLY the declared runtime dependencies installed - the exact scenario
that broke the first run of the v0.5.1 release zips on a clean machine
(`ModuleNotFoundError: psutil`). Creates a throwaway venv from the system Python
(never the repo's .venv), installs requirements.txt, then runs the scripts.

Skipped when no usable system Python exists or pip cannot reach the index, so
offline dev machines stay green; the static hygiene test (test_dependencies.py)
still guards the declarations themselves.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _system_python():
    """A Python that is NOT the repo venv - the smoke must run on 'stock' Python."""
    exe = shutil.which("python")
    if not exe:
        return None
    resolved = Path(exe).resolve()
    venv_root = (ROOT / ".venv").resolve()
    if str(resolved).lower().startswith(str(venv_root).lower()):
        return None
    return str(resolved)


@pytest.fixture(scope="module")
def smoke_venv(tmp_path_factory):
    base = _system_python()
    if base is None:
        pytest.skip("no system Python outside the repo venv found")
    venv_dir = tmp_path_factory.mktemp("stock") / "venv"
    r = subprocess.run([base, "-m", "venv", str(venv_dir)],
                       capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        pytest.skip(f"venv creation failed: {r.stderr[-400:]}")
    py = venv_dir / "Scripts" / "python.exe"
    if not py.exists():  # POSIX layout guard (release machines are Windows)
        py = venv_dir / "bin" / "python"
    req = subprocess.run([str(py), "-m", "pip", "install", "-q", "-r",
                          str(ROOT / "requirements.txt")],
                         capture_output=True, text=True, timeout=600)
    if req.returncode != 0:
        pytest.skip(f"pip install of declared deps failed (offline?): "
                    f"{(req.stderr or req.stdout)[-400:]}")
    return str(py)


@pytest.mark.parametrize("script", ["wizard.py", "install.py"])
def test_entry_script_runs_on_stock_python_with_declared_deps_only(smoke_venv, script):
    r = subprocess.run([smoke_venv, str(ROOT / script), "--help"],
                       capture_output=True, text=True, timeout=180, cwd=str(ROOT))
    assert r.returncode == 0, (
        f"{script} --help failed on stock python + declared deps only:\n"
        f"{r.stdout[-800:]}\n{r.stderr[-800:]}"
    )
    assert "usage" in r.stdout.lower(), (
        f"{script} --help output unexpected:\n{r.stdout[-400:]}"
    )