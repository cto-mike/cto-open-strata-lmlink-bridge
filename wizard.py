"""wizard.py: guided setup for the Strata bridge (thin wrapper).

    .\\wizard.ps1                  # Windows: right-click -> Run with PowerShell
    python wizard.py               # any platform (macOS/Linux: python3 wizard.py)
    python -m bridge.wizard [options]
"""
import sys

from bridge.wizard import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))