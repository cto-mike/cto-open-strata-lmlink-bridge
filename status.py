"""status.py: show what is installed, selected and running (thin wrapper, D8)."""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["status"] + sys.argv[1:]))