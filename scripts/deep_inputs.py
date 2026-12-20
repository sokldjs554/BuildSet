"""Verify pinned inputs before use. Download only on explicit request."""

import hashlib
import json
import os
import urllib.request
from pathlib import Path

root = Path(os.getenv("DEEP_RAW", "raw/deep"))
manifest = json.loads(Path("data/deep.json").read_text())


def source(name, fetch=False):
    item = manifest[name]
    p = root / name
    if not p.exists() and fetch:
        with urllib.request.urlopen(item["url"], timeout=100) as response:
            blob = response.read(100_000_000)
        if hashlib.sha256(blob).hexdigest() == item["sha256"]:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)
    if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(f"Digest mismatch: {name}")
    return p


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    for key in manifest:
        source(key, args.fetch)
