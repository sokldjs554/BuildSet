"""Re-run the same cases against the newer snapshots. Use clean, isolated checkouts."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from scripts.deep_peers import fields, quantities

PREFLIGHT = "8133a397566ee584542184b7b6fd0c4fdf916680"
DEEP = "68eaf2c060bd328edfffd08109bee648f43ef9f9"
PRISM = "121f6c9c166e5011cf5dfcef8f15f93f90fa2d30"


def run(preflight, deep):
    path = deep / "schematic_checker_poc/steps/component_values.py"
    if (
        subprocess.check_output(
            ["git", "-C", deep, "rev-parse", "HEAD"], text=True
        ).strip()
        != DEEP
        or hashlib.sha256(path.read_bytes()).hexdigest()
        != "eeb020c8c2e2d4dd8836b2eed49134f0015b697d15a2be844d30006890996b72"
    ):
        raise ValueError("expected pinned DeepERC helper")
    return dict(
        preflight=PREFLIGHT,
        deeperc=DEEP,
        prism=PRISM,
        quantity=list(quantities(preflight, PREFLIGHT)),
        **fields(path),
    )


if __name__ == "__main__":
    print(json.dumps(run(*map(Path, sys.argv[1:])), ensure_ascii=False, indent=1))
