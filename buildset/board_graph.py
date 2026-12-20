"""Offline graph over paired EAGLE XML from a verified project revision."""

import re
import xml.etree.ElementTree as ET

from .evidence import Corpus, tokenize


def unique(rows):
    result = {}
    for r in rows:
        name = r.attrib["name"]
        if not name or name in result:
            raise ValueError("invalid or ambiguous name")
        result[name] = r
    return result


class BoardGraph:
    def __init__(self, scope, board, schematic):
        self.scope = scope
        pcb = ET.fromstring(board)
        sch = ET.fromstring(schematic)
        elements = unique(pcb.findall("./drawing/board/elements/element"))
        signals = unique(pcb.findall("./drawing/board/signals/signal"))
        parts = unique(sch.findall("./drawing/schematic/parts/part"))
        nets = {}
        for net in sch.findall(".//sheet/nets/net"):
            nets.setdefault(net.attrib["name"], set()).update(
                p.attrib["part"] for p in net.findall("./segment/pinref")
            )
        if not signals or not parts:
            raise ValueError("paired EAGLE XML required")
        self.pads = {}
        self.edges = {}
        self.uncertain = set()
        self.values = {}
        docs = {}
        for ref, part in parts.items():
            value = part.get("value", "")
            docs["part:" + ref] = dict(
                text=f"{ref} {value} {part.get('deviceset', '')}",
                locator=f"parts/part[@name='{ref}']",
            )
            if ref in elements and value and value == elements[ref].get("value"):
                self.values[ref] = value
        for name, signal in signals.items():
            pins = []
            for p in signal.findall("contactref"):
                ref = p.attrib["element"]
                pad = p.attrib["pad"]
                pins.append(f"{ref} {pad}")
                self.pads.setdefault(ref, []).append(dict(pin=pad, net=name))
                if ref in nets.get(name, set()) and ref in self.values:
                    self.edges.setdefault(name, set()).add(ref)
                elif re.fullmatch(r"R\d+", ref):
                    self.uncertain.add(name)
            schematic_resistors = {
                r for r in nets.get(name, set()) if re.fullmatch(r"R\d+", r)
            }
            if not schematic_resistors.issubset(self.edges.get(name, set())):
                self.uncertain.add(name)
            docs["net:" + name] = dict(
                text=name + " " + " ".join(pins),
                locator=f"signals/signal[@name='{name}']",
            )
        self.index = Corpus(docs)

    def ask(self, scope, signal, mode):
        """Structured net query. Budget two source fragments in every mode."""
        anchor = "net:" + signal
        if (
            scope != self.scope
            or anchor not in self.index.docs
            or signal in self.uncertain
        ):
            return dict(answer=None, evidence=[])
        scores = self.index.scores(tokenize(signal + " resistor resistance value"))
        ranks = []
        for vec in scores:
            ranks.append(
                {
                    self.index.ids[i]: n
                    for n, i in enumerate((-vec).argsort(kind="stable"))
                }
            )
        ranked = sorted(
            self.index.ids, key=lambda k: -sum(1 / (60 + r[k]) for r in ranks)
        )
        refs = sorted(r for r in self.edges.get(signal, []) if re.fullmatch(r"R\d+", r))
        if mode == "graph":
            keys = [anchor] + (["part:" + refs[0]] if len(refs) == 1 else [])
        elif mode == "two_pass":
            # Strong text baseline: extract references from the retrieved snippet,
            # then use an exact token lookup in schematic fragments.
            tokens = set(re.findall(r"\bR[0-9]+\b", self.index.docs[anchor]["text"]))
            matches = [
                k
                for k in ranked
                if k.startswith("part:")
                and self.index.docs[k]["text"].split()[0] in tokens
            ]
            keys = [anchor] + matches[:1]
        elif mode == "anchor":
            keys = [anchor, next(k for k in ranked if k != anchor)]
        elif mode == "hybrid":
            keys = ranked[:2]
        else:
            raise ValueError("unknown retrieval")
        # Shared extractive answer gate. Never use an uncited value to fill a gap.
        answer = None
        if len(refs) == 1 and {anchor, "part:" + refs[0]} <= set(keys):
            answer = [refs[0], self.values[refs[0]]]
        return dict(
            answer=answer, evidence=[self.index.docs[k]["locator"] for k in keys]
        )
