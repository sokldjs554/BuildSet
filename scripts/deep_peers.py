"""Compare individual, pinned functions and CLI checks on shared inputs."""

import csv
import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

from buildset.import_fields import fitted, resistor_value
from buildset.production import _csv, compare_files
from buildset.resistors import assess
from scripts.compare_quantity import COMMIT
from scripts.deep_inputs import source
from scripts.verify_scale import binding


def quantities(repo, commit=COMMIT):
    checkout = repo.resolve()

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", checkout, *args], text=True
        ).strip()

    if git("rev-parse", "HEAD") != commit or git("status", "--porcelain"):
        raise ValueError("expected clean pinned Preflight checkout")
    blob = source("vnaBom").read_bytes()
    pos = source("vnaPos").read_bytes()
    lines = list(csv.reader(io.StringIO(blob.decode())))
    ix = lines[0].index("Quantity")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bom.csv"
        for i in range(len(lines)):
            payload = blob
            if i:
                rows = [r[:] for r in lines]
                rows[i][ix] = str(int(rows[i][ix]) + 1)
                out = io.StringIO()
                csv.writer(out).writerows(rows)
                payload = out.getvalue().encode()
            path.write_bytes(payload)
            run = subprocess.run(
                [
                    sys.executable,
                    str(checkout / "preflight.py"),
                    str(path),
                    "--format",
                    "json",
                ],
                cwd=tmp,
                env={"PATH": os.environ["PATH"], "HOME": tmp},
                text=True,
                capture_output=True,
                timeout=20,
            )
            if run.returncode not in (0, 1, 2):
                raise RuntimeError(run.stderr)
            findings = json.loads(run.stdout)["findings"]
            report = compare_files(binding("vna"), dict(bom=payload, placement=pos))
            yield dict(
                sha256=hashlib.sha256(payload).hexdigest(),
                changed=i + 1 if i else None,
                preflight=sum(f["rule"] == "BOM_QUANTITY_MISMATCH" for f in findings),
                other=sorted(
                    {
                        f["rule"]
                        for f in findings
                        if f["rule"] != "BOM_QUANTITY_MISMATCH"
                    }
                ),
                buildset=[
                    f["bom_line"] for f in report["issues"] if f["reason"] == "quantity"
                ],
            )


def fields(deep_path=None):
    # Only execute the two reviewed, digest-verified pure helpers.
    prism = runpy.run_path(
        str(source("KiCAD-Prism/backend/app/services/supply/bom_fields.py"))
    )["is_fitted"]
    deep = runpy.run_path(
        str(
            deep_path
            or source("deeperc/schematic_checker_poc/steps/component_values.py")
        )
    )["resistance_ohms"]
    resistance = []
    for s, gold in [
        ("4.7K", 4700),
        ("R47", 0.47),
        ("2k2", 2200),
        ("10kR", 10000),
        ("4,7K", 4700),
        ("R_2k2_0402", 2200),
        ("R0402_4K7_1%_0.0625W_100PPM", 4700),
        ("2.2k/R0402", 2200),
        ("50mΩ", 0.05),
        ("50 MΩ", 50000000),
        ("0R", 0),
        ("R_1k_2k", None),
        ("4k7/10k", None),
        ("R0402", None),
        ("10k ±5%", None),
        ("DNP", None),
        ("10k..12k", None),
        ("1,000k", None),
    ]:
        resistance.append(
            dict(
                raw=s,
                gold=gold,
                deeperc=deep(s),
                before=assess(None, s)["ohms"],
                after=resistor_value(s),
            )
        )
    population = []
    for flags, gold in [
        ({}, True),
        ({"DNP": "DNP"}, False),
        ({"DNP": "NO"}, True),
        ({"DNP": "yes"}, False),
        ({"Do Not Place": "1"}, False),
        ({"Do Not Populate": "true"}, False),
        ({"No Stuff": "x"}, False),
        ({"In BOM": "no"}, False),
        ({"Excluded from BOM": "Excluded from BOM"}, False),
        ({"DNP": "?"}, None),
        ({"DNP": "NO", "Do not place": "yes"}, None),
        ({"In BOM": "yes", "DNP": "DNP"}, False),
        ({"DNP": "", "In BOM": "1"}, True),
        ({"DNP": "0"}, True),
    ]:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["Ref", *flags])
        writer.writeheader()
        writer.writerow(dict(Ref="R1", **flags))
        try:
            before = (
                _csv(buf.getvalue().encode(), placement=False)[0]["R1"]["dnp"] != "DNP"
            )
        except ValueError:
            before = None
        population.append(
            dict(
                input=flags,
                gold=gold,
                prism=prism(flags),
                before=before,
                after=fitted(flags),
            )
        )
    return dict(population=population, resistance=resistance)


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                preflight=COMMIT,
                quantity=list(quantities(Path(sys.argv[1]))),
                **fields(),
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
