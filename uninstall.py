"""uninstall.py: remove the Strata engine from LM Studio (thin wrapper, D8)."""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["uninstall"] + sys.argv[1:]))