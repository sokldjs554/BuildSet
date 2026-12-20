"""Extractive signal questions over paired, pinned EAGLE sources."""

import re
from functools import cached_property
from collections import defaultdict
from xml.etree import ElementTree as ET

from rank_bm25 import BM25Okapi


def resistor(name):
    return bool(re.fullmatch(r"R[0-9]+", name))


def facts(board, schematic):
    pcb = ET.fromstring(board)
    sch = ET.fromstring(schematic)
    nets = {}
    parts = {}
    for element in sch.findall("./drawing/schematic/parts/part"):
        ref = element.attrib["name"]
        if ref in parts:
            raise ValueError("ambiguous reference")
        parts[ref] = element.get("value", "")
    for signal in pcb.findall("./drawing/board/signals/signal"):
        name = signal.attrib["name"]
        if name in nets:
            raise ValueError("ambiguous signal")
        nets[name] = sorted({p.attrib["element"] for p in signal.findall("contactref")})
    return nets, parts


class CircuitIndex:
    """Answer with a complete set or abstain when schematic evidence is absent."""

    def __init__(self, nets, parts):
        self.nets = nets
        self.parts = parts
        self.reverse = defaultdict(set)
        for net, refs in nets.items():
            for ref in refs:
                self.reverse[ref].add(net)

    @cached_property
    def docs(self):
        return [("net", n, [n, *refs]) for n, refs in self.nets.items()] + [
            ("part", r, [r, value]) for r, value in self.parts.items()
        ]

    @cached_property
    def bm(self):
        return BM25Okapi([row[2] for row in self.docs])

    def lookup(self, signal, mode):
        if signal not in self.nets:
            return None
        refs = [r for r in self.nets[signal] if resistor(r)]
        if not refs:
            return []
        if mode == "graph":
            found = {r: self.reverse[r] for r in refs}
        elif mode == "exhaustive":
            # Strong text join. Do not truncate the fan-out of resistor arrays.
            found = {
                r: {n for n, words in self.nets.items() if r in words}
                for r in refs
                if r in self.parts
            }
        elif mode in ("single", "two_pass"):
            query = [signal] if mode == "single" else refs
            scores = self.bm.get_scores(query)
            # Permit one part + one other net per requested component.
            hits = [
                self.docs[i]
                for i in (-scores).argsort(kind="stable")
                if scores[i] > 0 and self.docs[i][:2] != ("net", signal)
            ][: 2 * len(refs)]
            found = {
                r: {n for typ, n, words in hits if typ == "net" and r in words}
                for t, r, _ in hits
                if t == "part" and r in refs
            }
        else:
            raise ValueError("unknown retrieval mode")
        # A blank raw value still identifies a package. It supplies no resistance.
        if any(r not in found or not isinstance(self.parts.get(r), str) for r in refs):
            return None
        return sorted([[r, self.parts[r], sorted(found[r] - {signal})] for r in refs])
