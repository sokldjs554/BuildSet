"""Replay public boards pinned by SHA-256. Use --fetch to populate a new cache."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

from buildset.board_review import Case, review
from buildset.graph_io import canonical, envelope, restore
from buildset.multi_board import kicad

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "data/board-suite.json").read_text())


def get_case(key, cache, fetch=False):
    data = CATALOG[key].copy()
    folder = cache / key
    folder.mkdir(exist_ok=True, parents=True)
    kind = data.pop("kind")
    for name, src in data.pop("files").items():
        path = folder / name
        if fetch and not path.exists():
            with urllib.request.urlopen(src["url"], timeout=50) as r:
                blob = r.read()
            if hashlib.sha256(blob).hexdigest() != src["sha256"]:
                raise ValueError("source digest mismatch " + name)
            path.write_bytes(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest() != src["sha256"]:
            raise ValueError("invalid local file " + name)
    paths = {field: folder / name for field, name in data.pop("paths").items()}
    if kind == "kicad":
        target = folder / "derived.xml"
        subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                target,
                paths.pop("sheet"),
            ],
            check=True,
        )
        paths["schematic"] = target
    return Case(
        **data,
        **{k: p.read_bytes().decode("utf-8-sig") for k, p in paths.items()},
        include_graph=True,
    )


def replay(key, case, native):
    result = review(case)
    doc = result.pop("graph")
    graph = restore(doc)
    if envelope(graph) != doc:
        raise RuntimeError("graph replay failed")
    result["round_trip"] = True
    if native and CATALOG[key]["kind"] != "eagle":
        with tempfile.TemporaryDirectory() as tmp:
            pcb = Path(tmp) / "input.kicad_pcb"
            pcb.write_text(case.pcb)
            target = Path(tmp) / "native.json"
            subprocess.run(
                [native, ROOT / "whole/native_pads.py", pcb, target], check=True
            )
            observed = json.loads(target.read_text())
            # Older KiCad boards have no pad UUID. Compare multiplicities, including empty pads.
            b = kicad(case.pcb)
            values = Counter(
                (ref, p["pin"], p["net"])
                for ref, part in b["parts"].items()
                for p in part["pads"]
            )
            other = Counter(map(tuple, observed.values()))
            result["native"] = {
                "total": len(observed),
                "missing": sum((other - values).values()),
                "extra": sum((values - other).values()),
            }
            if other != values:
                raise RuntimeError(
                    (
                        key,
                        (other - values).most_common(4),
                        (values - other).most_common(4),
                    )
                )
    return result


def run():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, default=ROOT / "raw/boards")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--native-python")
    p.add_argument("keys", nargs="*", default=sorted(CATALOG))
    opts = p.parse_args()
    reports = {}
    for key in opts.keys:
        source = get_case(key, opts.cache, opts.fetch)
        result = replay(key, source, opts.native_python)
        reports[key] = result
        print(
            key,
            result["stats"]["nodes"],
            result["connections"]["checked"],
            len(result["connections"]["issues"]),
            result["electrical"]["counts"],
            flush=True,
        )
    opts.out.write_bytes(canonical(reports) + b"\n")


if __name__ == "__main__":
    run()
