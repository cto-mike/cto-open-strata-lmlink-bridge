"""doctor.py: one health picture — install state, selection, settings, protection (SPEC FR-8)."""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["doctor"] + sys.argv[1:]))