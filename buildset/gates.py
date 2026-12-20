"""Resolve two-pad resistor gates without assuming all pins share a channel."""

from collections import defaultdict
from xml.parsers.expat import ParserCreate

from .network import resistor


def bindings(blob):
    libs = defaultdict(list)
    parts = {}
    path = []
    parser = ParserCreate()

    def enter(name, attrs):
        path.append((name, attrs))
        if name == "part" and resistor(attrs.get("name", "")):
            parts[attrs["name"]] = (
                attrs["library"],
                attrs["deviceset"],
                attrs["device"],
            )
        if name == "connect" and path[-2][0] == "connects":
            nodes = {tag: fields for tag, fields in path}
            if not {"library", "deviceset", "device"} <= nodes.keys():
                return
            key = tuple(nodes[n]["name"] for n in ("library", "deviceset", "device"))
            libs[key].append(
                dict(
                    gate=attrs["gate"],
                    logical=attrs["pin"],
                    pad=attrs["pad"],
                    line=parser.CurrentLineNumber,
                )
            )

    parser.StartElementHandler = enter
    parser.EndElementHandler = lambda name: path.pop()
    parser.Parse(blob, True)
    return {ref: libs[key] for ref, key in parts.items()}


def channels(board, signal, ref):
    unique = {}
    for row in board["pads"].get(ref, []):
        if row["pin"] in unique and unique[row["pin"]]["net"] != row["net"]:
            return None
        unique[row["pin"]] = row
    rows = list(unique.values())
    binding = board["binding"].get(ref, [])
    result = []
    for row in rows:
        if row["net"] != signal:
            continue
        pad = row["pin"]
        match = [x for x in binding if x["pad"] == pad]
        if len(match) != 1:
            return None
        here = match[0]
        others = [
            x
            for x in binding
            if x["gate"] == here["gate"] and x["logical"] != here["logical"]
        ]
        if len(others) != 1 or others[0]["pad"] == pad:
            return None
        other = others[0]
        if sum(x["pad"] == other["pad"] for x in binding) != 1:
            return None
        nets = [p["net"] for p in rows if p["pin"] == other["pad"]]
        if len(nets) != 1:
            return None
        result.append(
            dict(
                gate=here["gate"],
                start=pad,
                end=other["pad"],
                net=nets[0],
                line=here["line"],
                other_line=other["line"],
            )
        )
    return result or None
