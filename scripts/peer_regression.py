"""Time only the already-reviewed isolated tasks, never a whole competing application."""

from time import perf_counter_ns
import csv, io, json, os, runpy, subprocess, sys, tempfile
from pathlib import Path
from statistics import median
from buildset.import_fields import fitted, resistor_value, field_text
from buildset.resistors import assess
from buildset.production import compare_files
from scripts.deep_inputs import source
from scripts.final_peers import run
from scripts.verify_scale import binding


def elapsed(fn):
    start = perf_counter_ns()
    value = fn()
    return value, (perf_counter_ns() - start) / 1e6


def main(preflight, deep):
    out = run(preflight, deep)
    if out != json.loads(Path("reports/final/peers.json").read_text()):
        raise ValueError("peer outputs changed")
    # Independent repeats of cold CLI invocation vs warm library call. Not a speed ranking.
    original = source("vnaBom").read_bytes()
    pos = source("vnaPos").read_bytes()
    rows = list(csv.reader(io.StringIO(original.decode())))
    cli = []
    lib = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bom.csv"
        for j in (0, 1, len(rows) // 2, len(rows) - 1):
            edited = [x[:] for x in rows]
            i = rows[0].index("Quantity")
            if j:
                edited[j][i] = str(int(edited[j][i]) + 1)
            buf = io.StringIO()
            csv.writer(buf).writerows(edited)
            data = buf.getvalue().encode() if j else original
            path.write_bytes(data)
            for _ in range(3):
                raw, a = elapsed(
                    lambda: subprocess.run(
                        [
                            sys.executable,
                            str(preflight.resolve() / "preflight.py"),
                            str(path),
                            "--format",
                            "json",
                        ],
                        cwd=folder,
                        env={"PATH": os.environ["PATH"], "HOME": folder},
                        capture_output=True,
                        timeout=20,
                    )
                )
                result, b = elapsed(
                    lambda: compare_files(binding("vna"), dict(bom=data, placement=pos))
                )
                assert (
                    sum(
                        f["rule"] == "BOM_QUANTITY_MISMATCH"
                        for f in json.loads(raw.stdout)["findings"]
                    )
                    == sum(f["reason"] == "quantity" for f in result["issues"])
                    == int(bool(j))
                )
                cli.append(a)
                lib.append(b)

    def full_check(s):
        return assess(None, field_text(s))["ohms"]

    assert all(
        full_check(r["raw"]) == resistor_value(r["raw"]) for r in out["resistance"]
    )
    timing = dict(preflight_cli_ms=cli, buildset_library_ms=lib)
    for name, fn, kind, key in [
        (
            "prism",
            runpy.run_path(
                str(source("KiCAD-Prism/backend/app/services/supply/bom_fields.py"))
            )["is_fitted"],
            "population",
            "input",
        ),
        ("buildset_fit", fitted, "population", "input"),
        (
            "deeperc",
            runpy.run_path(
                str(deep / "schematic_checker_poc/steps/component_values.py")
            )["resistance_ohms"],
            "resistance",
            "raw",
        ),
        ("buildset_full_check", full_check, "resistance", "raw"),
        ("buildset_resistance", resistor_value, "resistance", "raw"),
    ]:
        batch = [x[key] for x in out[kind]]
        timing[name + "_batch_ms"] = [
            elapsed(lambda: [fn(x) for x in batch])[1] for _ in range(31)
        ]
    return dict(
        matched="reports/final/peers.json",
        median={k: round(median(v), 6) for k, v in timing.items()},
        samples=timing,
    )


if __name__ == "__main__":
    print(json.dumps(main(*map(Path, sys.argv[1:])), indent=1))
