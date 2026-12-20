"""Score all named schematic nets and time board lookups after XML parsing."""

import argparse
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from buildset.network import CircuitIndex, facts
from scripts import transfer

DEV = {*range(9), 18, 19, 24}
MODES = ("two_pass", "exhaustive", "graph", "eager_graph")


def profile(pair, expected):
    stats = {k: [] for k in MODES}
    answers = {}
    for i in range(8):
        for mode in MODES[i % 4 :] + MODES[: i % 4]:
            name = "graph" if mode == "eager_graph" else mode
            t = perf_counter_ns()
            idx = CircuitIndex(*pair)
            if mode in ("eager_graph", "two_pass"):
                _ = idx.bm
            t2 = perf_counter_ns()
            result = {q: idx.lookup(q, name) for q in expected}
            t3 = perf_counter_ns()
            stats[mode].append((t2 - t, t3 - t2, t3 - t))
            assert answers.setdefault(name, result) == result
    record = dict(
        positive=sum(map(bool, expected.values())),
        negative=sum(not v for v in expected.values()),
    )
    for mode, rows in stats.items():
        pred = answers["graph" if mode == "eager_graph" else mode]
        record[mode] = dict(
            exact=sum(bool(v) and pred[q] == v for q, v in expected.items()),
            withheld=sum(bool(v) and pred[q] is None for q, v in expected.items()),
            fp=sum(not v and bool(pred[q]) for q, v in expected.items()),
            unknown=sum(not v and pred[q] is None for q, v in expected.items()),
            **{
                k: round(median(v) / 1e6, 5)
                for k, v in zip(("index_ms", "query_ms", "total_ms"), zip(*rows))
            },
        )
    record["trials"] = [
        dict(net=q, gold=v, **{m: a[q] for m, a in answers.items()})
        for q, v in sorted(expected.items())
        if v or any(a[q] != [] for a in answers.values())
    ]
    return record


def measure(split, fetch):
    manifest = json.loads(Path("data/final-boards.json").read_text())
    root = Path(os.getenv("FINAL_RAW", "raw/final"))
    boards = {}
    for name in sorted(manifest):
        if not name.endswith(".brd") or (int(name[1:3]) in DEV) != (split == "dev"):
            continue
        b, s = (
            transfer.read(name[:-3] + ext, fetch, manifest, root)
            for ext in ["brd", "sch"]
        )
        pair = facts(b, s)
        boards[name[:-4]] = profile(pair, transfer.key(s))
    total = {k: sum(v[k] for v in boards.values()) for k in ("positive", "negative")}
    for m in MODES:
        total[m] = {
            k: round(sum(v[m][k] for v in boards.values()), 5)
            for k in boards[next(iter(boards))][m]
        }
    return dict(split=split, total=total, boards=boards)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "held"])
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.split, args.fetch), ensure_ascii=False, indent=1))
