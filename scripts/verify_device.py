"""Replay the original review against one frozen GateMate board, offline."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

from lab import paths
from buildset.applicability import resolve_device


ROOT = Path(__file__).resolve().parents[1]


def replay():
    facts = json.loads((ROOT / "web/facts.json").read_text())
    cases = json.loads((ROOT / "tests/device_cases.json").read_text())
    hashes, checks = {}, {}
    # The submitted scripts import the lab module by its short name.
    with patch.dict(sys.modules, paths=paths):
        for name in ("before", "after"):
            path = ROOT / f"examples/device_review/{name}.py"
            hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            checks[name] = runpy.run_path(str(path))["eligible"]
    rows = []
    for case in cases:
        label = case["label"]
        expected = sorted(facts["scope"]["pulls"]) if case["allow"] else []
        row = dict(label=label, expected=expected)
        for name, check in checks.items():
            snapshot = deepcopy(facts)
            row[name] = check(snapshot, label)
            if snapshot != facts:
                raise ValueError(f"{name} changed input")
        sample = deepcopy(facts)
        sample["parts"][sample["scope"]["driver"]]["board"]["value"] = label
        row["policy"] = resolve_device(sample)["status"]
        rows.append(row)
    correct = {
        name: sum(row[name] == row["expected"] for row in rows) for name in checks
    }
    correct["policy"] = sum(
        (row["policy"] == "matched") == bool(row["expected"]) for row in rows
    )
    return dict(sha256=hashes, cases=len(rows), correct=correct, results=rows)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, ensure_ascii=False))
