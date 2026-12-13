"""install.py: install the Strata engine into LM Studio (thin wrapper, D8).

    .\\install.ps1                 # or: python install.py [options]
    python -m bridge.installer install [options]
"""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["install"] + sys.argv[1:]))