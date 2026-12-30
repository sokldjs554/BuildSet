"""Replay plain serial captures through the same graph and generation pipeline."""

import argparse
import json
import re
from pathlib import Path

from buildset.dc_review import DCRequest, review


def read(text):
    rows = []
    for line in text.strip().splitlines():
        match = re.fullmatch(
            r"A0=([0-9.]+)\s+A1=([0-9.]+)\s+A2=([0-9.]+)", line.strip()
        )
        if not match:
            raise ValueError("expected A0, A1, A2")
        rows.append([float(v) for v in match.groups()])
    return {f"A{i}": list(values) for i, values in enumerate(zip(*rows, strict=True))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("reports/local"))
    opts = parser.parse_args()
    opts.out.mkdir(exist_ok=True, parents=True)
    for filename in opts.files:
        p = Path(filename)
        q = DCRequest(readings=read(p.read_text()))
        result = review(q)
        print(
            p,
            result["status"],
            result["rag"]["status"],
            result["rag"]["answer"],
            flush=True,
        )
        (opts.out / f"dc-probe-{p.stem}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2)
        )
