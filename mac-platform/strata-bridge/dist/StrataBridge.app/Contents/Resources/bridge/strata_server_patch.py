"""bridge.strata_server_patch: add "created" and "owned_by" to the model Strata's /v1/models lists.

Ported from upstream strata_server_patch.py (StephenGenusa/strata-lmstudio-bridge, MIT), with one change:
on Windows, Strata's serve/server.py is found under the installed control component
(%LOCALAPPDATA%\\Strata\\components\\control\\<version>\\serve\\server.py) instead of a source checkout.

Strict OpenAI clients (Bionic, LM Studio's openai-compat-endpoint plugin) drop Strata's model list without both
fields. Idempotent: apply changes the file only when the patch is missing, revert only removes this patch (marked),
and a second run of either says "unchanged". When Strata's code already lists both fields (the fix made upstream —
true for the 0.1.78 control component on Windows), the file is left alone.

  python -m bridge.strata_server_patch apply|revert|status [--strata-dir DIR]
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

MARKER = "(StrataBridge patch)"
ORIGINAL = re.compile(r'^(?P<i>[ \t]*)model = \{"id": svc\.model, "object": "model", "status": \{"value": "loaded"\},\n',
                      re.M)
PATCHED = re.compile(r'^(?P<i>[ \t]*)# [^\n]*' + re.escape(MARKER) + r'\n'
                     r'[ \t]*model = \{"id": svc\.model, "object": "model", "created": int\(svc\.started_at\), '
                     r'"owned_by": "strata",\n[ \t]*"status": \{"value": "loaded"\},\n', re.M)


def patched_text(i: str) -> str:
    return (f'{i}# created/owned_by are required by the OpenAI schema: strict clients (LM Studio, Bionic) drop the '
            f'list without them {MARKER}\n'
            f'{i}model = {{"id": svc.model, "object": "model", "created": int(svc.started_at), "owned_by": "strata",\n'
            f'{i}         "status": {{"value": "loaded"}},\n')


def original_text(i: str) -> str:
    return f'{i}model = {{"id": svc.model, "object": "model", "status": {{"value": "loaded"}},\n'


def _windows_control_serve() -> Path | None:
    """Newest installed Strata control component's serve/server.py, if any."""
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Strata" / "components" / "control"
    if not root.is_dir():
        return None
    best = None
    for d in root.iterdir():
        cand = d / "serve" / "server.py"
        if d.is_dir() and cand.is_file():
            if best is None or [int(x) for x in d.name.split(".") if x.isdigit()] > \
                    [int(x) for x in best.name.split(".") if x.isdigit()]:
                best = d
    return best / "serve" / "server.py" if best else None


def server_py(strata_dir: str | None = None) -> Path:
    """Where Strata's serve/server.py lives on this platform."""
    if strata_dir:
        return Path(strata_dir).expanduser().resolve() / "serve" / "server.py"
    if os.environ.get("STRATA_DIR"):
        return Path(os.environ["STRATA_DIR"]).expanduser().resolve() / "serve" / "server.py"
    if sys.platform == "win32":
        win = _windows_control_serve()
        if win is not None:
            return win
    if sys.platform == "darwin":
        ctl = Path("/Applications/Strata.app/Contents/Resources/control") / "serve" / "server.py"
        if ctl.is_file():
            return ctl                                         # the Strata app bundles its control component
    return Path.home() / "Strata" / "serve" / "server.py"          # upstream default (../Strata source checkout)


def state(text: str) -> str:
    """'applied' (this patch is in), 'missing' (it can be applied), 'upstream' (Strata lists both fields
    itself) or 'unknown' (the code changed: this patcher does not know where the patch goes)."""
    if len(PATCHED.findall(text)) == 1:
        return "applied"
    models = text.find('"/v1/models"')
    if models >= 0 and '"owned_by"' in text[models:models + 1500]:
        return "upstream"
    if len(ORIGINAL.findall(text)) == 1 and "self.started_at" in text:
        return "missing"
    return "unknown"


def save(path: Path, text: str) -> None:
    compile(text, str(path), "exec")                       # never write a server.py that does not parse
    tmp = path.with_name(path.name + ".strata-bridge.tmp")
    tmp.write_text(text)
    try:
        os.chmod(tmp, path.stat().st_mode & 0o7777)
    except OSError:
        pass                                               # Windows: no meaningful POSIX mode bits
    os.replace(tmp, path)


def apply(path: Path) -> str:
    """Patch path if needed; returns 'patched', 'unchanged', 'upstream' or 'unknown'."""
    text = path.read_text()
    s = state(text)
    if s == "missing":
        save(path, ORIGINAL.sub(lambda m: patched_text(m["i"]), text, count=1))
        return "patched"
    return "unchanged" if s == "applied" else s


def revert(path: Path) -> str:
    """Take this patch out of path; returns 'reverted' or 'unchanged'."""
    if not path.is_file():
        return "unchanged"
    text = path.read_text()
    if state(text) != "applied":
        return "unchanged"
    save(path, PATCHED.sub(lambda m: original_text(m["i"]), text, count=1))
    return "reverted"


EXPLAIN = {
    "applied": "patched: /v1/models lists created and owned_by",
    "patched": "patched: /v1/models lists created and owned_by",
    "missing": "not patched: /v1/models lacks created and owned_by (the installer patches it)",
    "upstream": "Strata's own /v1/models lists created and owned_by: no patch needed",
    "unknown": "the /v1/models code changed: not patched (Strata's model may not show in strict OpenAI clients)",
    "unchanged": "unchanged",
    "reverted": "patch removed",
}


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "revert", "status"))
    ap.add_argument("--strata-dir", help="Strata source folder (default: $STRATA_DIR, else the installed component)")
    a = ap.parse_args(argv)
    path = server_py(a.strata_dir)
    if not path.is_file():
        print(f"{path} not found", file=sys.stderr)
        return 2
    what = {"apply": apply, "revert": revert, "status": lambda p: state(p.read_text())}[a.cmd](path)
    print(f"{path}: {EXPLAIN[what]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())