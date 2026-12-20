"""Post-hoc consistency checks. Uses pinref in the audit, not a blind prediction."""

import json
import os
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from buildset.gates import bindings, inspect_channel, pin_references
from buildset.network import resistor
from scripts.transfer import read


def cases(brd, sch):
    pads = defaultdict(list)
    for n in ET.fromstring(brd).findall("./drawing/board/signals/signal"):
        for c in n.findall("contactref"):
            if resistor(c.get("element")):
                pads[c.get("element")].append(dict(pin=c.get("pad"), net=n.get("name")))
    library = bindings(sch)
    pinrefs = pin_references(sch)
    # Build the expected set by gate, not by selecting a returned path by gate.
    groups = defaultdict(set)
    for net in ET.fromstring(sch).findall(".//sheet/nets/net"):
        for pin in net.iter("pinref"):
            if resistor(pin.get("part")):
                groups[pin.get("part"), pin.get("gate")].add(
                    (pin.get("pin"), net.get("name"))
                )
    queries = defaultdict(set)
    for (ref, gate), pins in sorted(groups.items()):
        nets = [n for _, n in sorted(pins)]
        if len(nets) == 2 and len(set(nets)) == 2:
            a, b = nets
            queries[ref, a].add((gate, b))
            queries[ref, b].add((gate, a))
    for (ref, signal), truth in sorted(queries.items()):
        board = dict(
            binding={ref: library[ref]},
            pinrefs={ref: pinrefs[ref]},
            pads={ref: pads[ref]},
        )
        yield ref, signal, board, truth


def measure():
    results = {}
    js_cases = []
    expected = []
    for manifest, env in [("transfer", "TRANSFER_RAW"), ("final-boards", "FINAL_RAW")]:
        files = json.loads(Path(f"data/{manifest}.json").read_text())
        root = Path(os.environ[env])
        stats = Counter()
        for k in sorted(n[:-4] for n in files if n.endswith(".brd")):
            b, s = (read(k + "." + ext, False, files, root) for ext in ("brd", "sch"))
            stats["boards"] += 1
            for ref, signal, board, truth in cases(b, s):

                def check(data, simulate=False):
                    ans = inspect_channel(data, signal, ref, simulate)
                    js_cases.append([data, signal, ref, simulate])
                    expected.append(list(ans))
                    return ans

                paths, audit = check(board)
                stats["queries"] += 1
                stats["matches"] += int(
                    paths is not None
                    and {(p["gate"], p["net"]) for p in paths} == truth
                )
                stats["loops"] += len(audit["same_net"])
                rows = board["pads"][ref]
                row = next(p for p in rows if p["net"] == signal)
                for label, extra in [
                    ("duplicate", row),
                    ("collision", dict(row, net="__injected__")),
                ]:
                    assert all(x["net"] != "__injected__" for x in rows)
                    found, report = check(dict(board, pads={ref: [*rows, extra]}))
                    stats[label] += int(
                        (found, report) == (paths, audit)
                        if label == "duplicate"
                        else found is None and report["reason"] == "ambiguous"
                    )
                removed = [r for r in board["binding"][ref] if r["pad"] != row["pin"]]
                found, report = check(dict(board, binding={ref: removed}))
                stats["missing"] += int(found is None and report["status"] == "review")
                if audit["swap"]:
                    stats["swaps"] += 1
                    found, report = check(board, True)
                    stats["held_swaps"] += int(
                        found is None and report["reason"] == "conflict"
                    )
        results[manifest] = dict(stats)
    proc = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            """
    import {readFileSync} from 'node:fs'
    import {inspectChannel} from './web/workbench.mjs'
    const cases=JSON.parse(readFileSync(0))
    console.log(JSON.stringify(cases.map(args=>inspectChannel(...args))))
    """,
        ],
        input=json.dumps(js_cases),
        capture_output=True,
        text=True,
        check=True,
    )
    for index, (actual, want) in enumerate(
        zip(json.loads(proc.stdout), expected, strict=True)
    ):
        if actual != want:
            raise ValueError(f"browser differs on case {index}")
    results["paired_checks"] = len(js_cases)
    return results


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
