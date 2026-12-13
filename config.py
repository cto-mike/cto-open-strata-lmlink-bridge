"""config.py: inspect, validate and edit the project's JSON configs (thin wrapper, D8).

Every JSON file is labelled with the machine it belongs to:
  [SERVER]  the Strata machine (the model server)  — Strata run configs
  [CLIENT]  the LM Studio / Bionic machine         — bridge.json, strata-launch.json, settings.json

    .\\config.ps1 [subcommand] [options]      # or: python config.py [subcommand] [options]
    python -m bridge.installer config [subcommand] [options]

Subcommands: validate · show · add-model · remove-model · checklist · probe
Run with no arguments for the split-machine setup guide:  python config.py checklist
"""
import sys

from bridge.installer import main

if __name__ == "__main__":
    sys.exit(main(["config"] + sys.argv[1:]))