"""Cross-check independent ngspice operating points for the fixed examples only."""

import ctypes as ct
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from buildset.dc import CIRCUITS, cases, dictionary


def deck():
    lines = ["BuildSet - independent parallel test circuits"]
    measures = []
    for name, c in CIRCUITS.items():
        for i, (scenario, model) in enumerate(
            zip(cases(c, True), dictionary(c, True), strict=True)
        ):
            prefix = f"{name}{i}"

            def net(n):
                return f"{prefix}_{n.lower()}"

            for n, v in scenario.fixed:
                lines.append(f"V{net(n)} {net(n)} 0 {v}")
            for ref, a, b, r in scenario.edges:
                lines.append(f"R{prefix}_{ref} {net(a)} {net(b)} {r}")
            for n, p in model["points"].items():
                measures.append([net(n), name, scenario.key, n, p["v"]])
    return lines, measures


def simulate(lines, nets):
    lines = lines + [".control", "set wr_singlescale", "set numdgt=14", "op"]
    for i in range(0, len(nets), 12):
        vectors = " ".join("v(" + n + ")" for n in nets[i : i + 12])
        lines.append(f"wrdata m{i}.dat {vectors}")
    text = "\n".join(lines + [".endc", ".end", ""])
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            if shutil.which("ngspice"):
                Path("dc.cir").write_text(text.replace(".endc", "quit 0\n.endc"))
                subprocess.run(
                    ["ngspice", "-b", "dc.cir"], check=True, capture_output=True
                )
            else:
                lib = ct.CDLL("libngspice.so.0")

                @ct.CFUNCTYPE(ct.c_int, ct.c_char_p, ct.c_int, ct.c_void_p)
                def output(msg, *_):
                    return 0

                Path("dc.cir").write_text(text)
                if lib.ngSpice_Init(
                    output, None, None, None, None, None, None
                ) or lib.ngSpice_Command(b"source dc.cir"):
                    raise RuntimeError("ngspice failure")
            points = []
            for i in range(0, len(nets), 12):
                values = list(map(float, Path(f"m{i}.dat").read_text().split()))[1:]
                if len(values) != len(nets[i : i + 12]):
                    raise ValueError("missing ngspice output")
                points.extend(values)
            return points
        finally:
            os.chdir(cwd)


def run():
    lines, measures = deck()
    values = simulate(lines, [r[0] for r in measures])
    rows = []
    for (_, board, key, n, p), v in zip(measures, values, strict=True):
        if not abs(p - v) < 1e-7:
            raise ValueError((board, key, n, p, v))
        rows.append(
            dict(board=board, case=key, node=n, computed=p, ngspice=v, delta=abs(p - v))
        )
    return dict(
        cases=len({(r["board"], r["case"]) for r in rows}),
        nodes=len(rows),
        max_delta_v=max(r["delta"] for r in rows),
        rows=rows,
    )


if __name__ == "__main__":
    result = run()
    Path("reports/dc-spice.json").write_text(json.dumps(result, indent=2))
    print({k: v for k, v in result.items() if k != "rows"})
