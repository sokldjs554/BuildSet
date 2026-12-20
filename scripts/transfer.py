"""Isolate a schematic-only scoring key from the board retrieval path."""

import argparse
import hashlib
import json
import os
import time
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from buildset.network import CircuitIndex, facts

manifest = json.loads(Path("data/transfer.json").read_text())
root = Path(os.getenv("TRANSFER_RAW", "raw/transfer"))


def key(blob):
    tree = ET.fromstring(blob)
    connections = defaultdict(set)
    adjacent = defaultdict(set)
    values = {p.get("name"): p.get("value", "") for p in tree.findall(".//parts/part")}
    for net in tree.findall(".//sheet/nets/net"):
        n = net.get("name")
        connections[n]
        for pin in net.iter("pinref"):
            r = pin.get("part")
            if r.startswith("R") and r[1:].isdigit():
                connections[n].add(r)
                adjacent[r].add(n)
    return {
        n: sorted([[r, values[r], sorted(adjacent[r] - {n})] for r in refs])
        for n, refs in connections.items()
    }


def read(name, fetch, manifest=manifest, root=root):
    cfg = manifest[name]
    f = root / name
    if fetch and not f.exists():
        import urllib.request

        with urllib.request.urlopen(cfg["url"], timeout=45) as resp:
            b = resp.read(20_000_000)
        if hashlib.sha256(b).hexdigest() != cfg["sha256"]:
            raise ValueError(name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    b = f.read_bytes()
    if hashlib.sha256(b).hexdigest() != cfg["sha256"]:
        raise ValueError(name)
    return b


def measure(split, fetch=False):
    result = {}
    for k in sorted(x[:-4] for x in manifest if x.endswith(".brd")):
        if (int(k[1:]) >= 6) != (split == "held"):
            continue
        board, sch = (read(k + "." + e, fetch) for e in ["brd", "sch"])
        graph = CircuitIndex(*facts(board, sch))
        expected = key(sch)
        out = dict(
            nets=len(graph.nets),
            parts=len(graph.parts),
            positive=sum(bool(v) for v in expected.values()),
            negative=sum(not v for v in expected.values()),
        )
        for mode in ["single", "two_pass", "exhaustive", "graph"]:
            t = time.perf_counter()
            answers = {q: graph.lookup(q, mode) for q in expected}
            ms = round((time.perf_counter() - t) * 1000, 3)
            out[mode] = dict(
                exact=sum(bool(v) and answers[q] == v for q, v in expected.items()),
                miss=sum(bool(v) and answers[q] is None for q, v in expected.items()),
                false=sum(not v and bool(answers[q]) for q, v in expected.items()),
                unknown=sum(not v and answers[q] is None for q, v in expected.items()),
                ms=ms,
            )
        out["trials"] = [
            dict(
                net=q,
                gold=v,
                **{
                    m: graph.lookup(q, m)
                    for m in ["single", "two_pass", "exhaustive", "graph"]
                },
            )
            for q, v in sorted(expected.items())
            if v or graph.lookup(q, "graph") != []
        ]
        result[k] = out
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=["dev", "held"])
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    print(json.dumps(measure(args.split, args.fetch), ensure_ascii=False, indent=1))
