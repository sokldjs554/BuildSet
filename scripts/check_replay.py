"""Check reported metrics against this checkout. Does not authenticate a person or run."""

import argparse
import json
from pathlib import Path
import subprocess
import re

from scripts.audit_final import audit, read
from scripts.reproduce import SOURCES, stable


def validate(report, commit):
    if not isinstance(report, dict) or report.get("commit") != commit:
        raise ValueError("commit differs from the checked-out version")
    if (
        report.get("tracked_changes") is not False
        or type(report.get("full")) is not bool
    ):
        raise ValueError("unconfirmed checkout or validation scope")
    for field in ("python", "system", "arch"):
        if not isinstance(report.get(field), str) or not report[field].strip():
            raise ValueError("missing environment metadata")
    full = report["full"]
    groups = SOURCES if full else ["final-boards"]
    expected = sum(len(json.loads(Path(f"data/{k}.json").read_text())) for k in groups)
    if report.get("checked_files") != expected:
        raise ValueError("source count differs")
    if full:
        if not all(
            isinstance(report.get(k), str) and report[k].strip()
            for k in ("node", "ocr", "python_tests")
        ):
            raise ValueError("full run metadata missing")
        if not re.fullmatch(
            r"[1-9][0-9]* passed(?:, [0-9]+ warnings?)? in .+", report["python_tests"]
        ):
            raise ValueError("incomplete Python test run")
    for k, want in [
        ("saved_metrics", audit()),
        ("dev", read("dev")["total"]),
        ("held", read("held")["total"]),
    ]:
        # Canonical JSON distinguishes booleans from integer counts.
        def comparable(v):
            return json.dumps(stable(v), sort_keys=True, allow_nan=False)

        if comparable(report.get(k)) != comparable(want):
            raise ValueError(f"{k} metric mismatch")
    return "full" if full else "boards"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    version = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    try:
        result = validate(
            json.loads(args.path.read_text(encoding="utf-8-sig")), version
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(
        f"Matched board summary ({result}) at {version}. Identity and execution are not verified."
    )


if __name__ == "__main__":
    main()
