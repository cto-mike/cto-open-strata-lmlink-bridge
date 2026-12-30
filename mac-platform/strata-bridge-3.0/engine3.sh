#!/bin/bash
# StrataBridge 3.0 prototype wrapper - macOS (shrapnelrp's environment).
#
# Locates a suitable Python and execs engine3.py. No hardcoded build/source paths
# ever end up in an LM Studio manifest (2026-12-22 incident lesson): everything
# resolves relative to this script's own location, and the backend launcher it
# installs must do the same (SCRIPT_DIR-based, see PROPOSAL.md rule R3/install).
#
# Usage: engine3.sh <command> [args]
#   list / enable / disable / status / doctor        (engine mode)
#   start-server <name> / stop-server <name>         (only servers we started)
#   fallback [key] / link [key] / unlink             (symlink mode + one-step rollback)
#   serve --entry <name> --port <n>                  (engine protocol; LM Studio calls this)
#
# Env overrides:
#   STRATA_BRIDGE3_PYTHON   interpreter to use (must be >= 3.10)
#   STRATA_BRIDGE3_STATE_DIR / STRATA3_MODELS_DIR / LMS3_MODELS_DIR / STRATA3_INSTALL_DIR
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"

pick_python() {
  if [ -n "${STRATA_BRIDGE3_PYTHON:-}" ] && "$STRATA_BRIDGE3_PYTHON" -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null; then
    echo "$STRATA_BRIDGE3_PYTHON"; return 0
  fi
  # Strata's bundled python (production default on the Mac; discovered from the run
  # config's start_command_macos in production - prototype tries the common layout).
  for c in "$HOME"/.local/share/strata/components/control/*/python/python3 \
           "$HOME"/.local/share/strata/python/python3 \
           /Applications/Strata.app/Contents/Resources/control/python/bin/python3; do
    [ -x "$c" ] && "$c" -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null && { echo "$c"; return 0; }
  done
  # PATH python3 with a version gate (D8: old macOS python3 is too old; fail loudly, not late)
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null; then
    echo python3; return 0
  fi
  return 1
}

PY="$(pick_python)" || {
  echo "[NOT_INSTALLED] no Python >= 3.10 found."
  echo "  next: install Python 3.12+, or set STRATA_BRIDGE3_PYTHON=/path/to/python3"
  echo "  (symlink mode needs no python beyond this wrapper; engine mode does)"
  exit 2
}

exec "$PY" "$HERE/engine3.py" "$@"