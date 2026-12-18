"""Offline differential test. Supply a reviewed checkout of KiCad Preflight."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from buildset.production import Binding, compare_files
from scripts.prepare import raw

COMMIT = "36df0c13f5ac6b8761fa1773bba6169271397e38"


def measure(checkout):
    def git(*args):
        return subprocess.check_output(["git", "-C", checkout, *args], text=True).strip()

    if git("rev-parse", "HEAD") != COMMIT or git("status", "--porcelain"):
        raise ValueError("expected clean pinned Preflight checkout")
    result = {"preflight": COMMIT, "baseline": "3befbfcd5923c77beac4825b8f8a7115dcd6d1a7", "runs": []}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bom.csv"
        for variant in ("base", "full"):
            source = raw("d" + variant + "bom")
            pos = raw("d" + variant + "pos")
            scope = dict(project="MicroDuck", revision="head", variant=variant, origin=variant)
            binding = Binding(bom=scope, placement=scope)
            lines = list(csv.reader(io.StringIO(source.decode())))
            for i in range(len(lines)):
                rows = [r[:] for r in lines]
                if i:
                    rows[i][0] = str(int(rows[i][0]) + 1)
                out = io.StringIO()
                csv.writer(out).writerows(rows)
                payload = out.getvalue().encode()
                path.write_bytes(payload)
                run = subprocess.run(
                    [sys.executable, str(checkout / "preflight.py"), str(path), "--format", "json"],
                    env={"PATH": os.environ["PATH"], "HOME": tmp}, cwd=tmp,
                    text=True, capture_output=True, timeout=15,
                )
                if run.returncode not in (0, 1, 2):
                    raise RuntimeError(run.stderr)
                findings = json.loads(run.stdout)["findings"]
                ours = compare_files(binding, {"bom": payload, "placement": pos})
                result["runs"].append(dict(variant=variant, changed_line=i+1 if i else None,
                    sha256=hashlib.sha256(payload).hexdigest(),
                    preflight_quantity=sum(x["rule"]=="BOM_QUANTITY_MISMATCH" for x in findings),
                    preflight_other=sorted({x["rule"] for x in findings if x["rule"]!="BOM_QUANTITY_MISMATCH"}),
                    buildset_quantity=sum(x["reason"]=="quantity" for x in ours["issues"])))
    return result


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]).resolve()), indent=2))
