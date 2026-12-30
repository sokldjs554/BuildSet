"""Generate synthetic ADC captures from independent ngspice OP solves.
The ground-truth label is retained outside the diagnostic input.
"""

import json
import random
from collections import Counter
from pathlib import Path

from buildset.dc import CIRCUITS, cases, diagnose
from scripts.dc_spice import simulate


def benchmark():
    rng = random.Random(2231)
    lines = ["BuildSet seeded synthetic DC sweeps"]
    samples = []
    measures = []
    for name, c in CIRCUITS.items():
        for case in cases(c, True):
            for _ in range(20):
                prefix = f"x{len(samples)}"
                for n, v in case.fixed:
                    lines.append(f"V{prefix}{n} {prefix}{n} 0 {v}")
                actual = {}
                for r, a, b, w in case.edges:
                    w = w * rng.uniform(0.95, 1.05)
                    actual[r] = w
                    lines.append(f"R{prefix}{r} {prefix}{a} {prefix}{b} {w:.12g}")
                measures.extend(prefix + n for n in c.nodes)
                samples.append((name, case.key, actual))
    volts = iter(simulate(lines, measures))
    records = []
    stats = {}
    for name, key, actual in samples:
        c = CIRCUITS[name]
        data = {}
        for n in c.nodes:
            v = next(volts)
            data[n] = [
                min(1023, max(0, round(1023 * v / c.volts + rng.uniform(-1, 1))))
                for _ in range(6)
            ]
        record = dict(board=name, actual=actual, key=key, adc=data)
        for mode, inputs in [("A0", {"A0": data["A0"]}), ("all", data)]:
            report = diagnose(c, inputs, True)
            matched = report["candidates"]
            record[mode] = matched
            for group in ("total", name):
                counter = stats.setdefault(group, {}).setdefault(mode, Counter())
                counter["samples"] += 1
                counter["true_in_set"] += int(key in matched)
                counter["correct_unique"] += int(matched == [key])
                counter["wrong_unique"] += int(len(matched) == 1 and key not in matched)
                counter["ambiguous"] += int(len(matched) > 1)
                counter["no_match"] += int(not matched)
        records.append(record)
    out = Path("reports")
    (out / "dc-synthetic.json").write_text(
        json.dumps(dict(seed=2231, stats=stats, records=records), indent=1)
    )
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    benchmark()
