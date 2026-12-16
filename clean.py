"""clean.py: remove saved connections and dummy (placeholder) models (thin wrapper, D8).

Lists what is there with no flags; deletes with --connections / --dummies / --all. See
`python clean.py --help` or the `clean` subcommand in bridge/installer.py.
"""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["clean"] + sys.argv[1:]))