"""Dependency hygiene - the v0.5.1 psutil gap catcher (FEEDBACK.md, 2026-12-19).

Every third-party module imported by the shipped code (the bridge package + the root entry
scripts) must be declared in pyproject.toml, and requirements.txt (what the .ps1 wrappers
install when they bootstrap .venv) must list the same dependencies. Either drift fails the
suite here instead of on a user's first run.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _imports_of(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def _pyproject_deps() -> list:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8-sig")
    match = re.search(r"^dependencies\s*=\s*\[(.*)\]", text, re.MULTILINE)
    assert match, "no [project].dependencies found in pyproject.toml"
    return [d.strip().strip("\"'") for d in match.group(1).split(",") if d.strip().strip("\"'")]


def _dep_name(requirement: str) -> str:
    return re.split(r"[<>=!~;\[\s]", requirement, 1)[0].strip()


def _requirements_txt() -> list:
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8-sig")
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_third_party_imports_are_declared():
    stdlib = set(sys.stdlib_module_names)
    local = {"bridge"} | {p.stem for p in ROOT.glob("*.py")}
    declared = {_dep_name(d) for d in _pyproject_deps()}
    files = sorted((ROOT / "bridge").rglob("*.py")) + sorted(ROOT.glob("*.py"))
    assert files, "no source files found"
    undeclared = []
    for path in files:
        for name in _imports_of(path):
            if name in stdlib or name in local or name == "__future__":
                continue
            if name not in declared:
                undeclared.append(f"{path.name}: {name}")
    assert not undeclared, "undeclared third-party imports: " + ", ".join(undeclared)


def test_requirements_txt_matches_pyproject():
    pyproject = sorted(_dep_name(d) for d in _pyproject_deps())
    requirements = sorted(_dep_name(r) for r in _requirements_txt())
    assert requirements == pyproject, (
        f"requirements.txt {requirements} != pyproject dependencies {pyproject}"
    )