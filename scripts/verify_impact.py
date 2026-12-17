"""Reproduce the whole-board comparison from pinned sources."""

import json
from buildset.adapters import native
from buildset.revisions import compare
from scripts.prepare import txt, manifest


def measure():
    sources = ["gg2pcb", "gfixpcb"]
    report = compare(*(native(txt(k), "pcb")["objects"] for k in sources))
    return {
        "sha256": {k: manifest[k]["sha256"] for k in sources},
        "counts": report["counts"],
        "matches_full": report["matches_full"],
        "mismatches": report["mismatches"],
        "changed": [
            {
                k: r[k]
                for k in (
                    "ref",
                    "uuid",
                    "change",
                    "before_line",
                    "after_line",
                    "ran",
                    "retired",
                    "reused",
                )
            }
            for r in report["rows"]
            if r["change"] != "unchanged"
        ],
    }


if __name__ == "__main__":
    result = measure()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["matches_full"]:
        raise SystemExit(1)
