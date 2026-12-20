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


def pin_references(blob):
    """Collect observed logical pin nets separately from library connect records."""
    pins = defaultdict(list)
    parser = ParserCreate()
    path = []

    def start(tag, attrs):
        path.append((tag, attrs))
        if tag != "pinref" or not resistor(attrs["part"]):
            return
        if [t for t, _ in path[-5:]] != ["sheet", "nets", "net", "segment", "pinref"]:
            return
        pins[attrs["part"]].append(
            dict(
                gate=attrs["gate"],
                logical=attrs["pin"],
                net=path[-3][1]["name"],
                line=parser.CurrentLineNumber,
            )
        )

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda _: path.pop()
    parser.Parse(blob, True)
    return dict(pins)


def swap_candidate(board, signal, ref):
    """Choose a reproducible cross-gate swap without consulting the schematic nets."""
    pads = board["pads"].get(ref, [])
    starts = [p["pin"] for p in pads if p["net"] == signal]
    rules = board["binding"].get(ref, [])
    gates = {r["gate"] for r in rules if r["pad"] in starts}
    others = {p["pin"] for p in pads if p["net"] != signal}
    if starts and gates:
        for rule in rules:
            if rule["gate"] not in gates and rule["pad"] in others:
                return [starts[0], rule["pad"]]
    return None


def inspect_channel(board, signal, ref, simulate=False):
    """Gate the entire package on agreement of recorded pin and pad assignments."""
    rules = board["binding"].get(ref, [])
    candidate = swap_candidate(board, signal, ref)
    if simulate:
        if not candidate:
            raise ValueError("no distinct channel for this swap")
        a, b = candidate
        rules = [dict(r, pad={a: b, b: a}.get(r["pad"], r["pad"])) for r in rules]
        board = dict(board, binding={ref: rules})
    pins = board.get("pinrefs", {}).get(ref, [])
    pads = board["pads"].get(ref, [])
    # Identical repeated observations do not imply a second connection.
    observed = {(p["gate"], p["logical"], p["net"]): p["line"] for p in pins}
    physical = {(p["pin"], p["net"]) for p in pads}
    evidence = []
    audit = dict(
        status="review",
        reason="mapping",
        evidence=evidence,
        same_net=[],
        swap=candidate,
        simulated=simulate,
    )
    mapped = {(r["gate"], r["logical"]) for r in rules}
    if (
        not rules
        or len(mapped) != len(rules)
        or len({r["pad"] for r in rules}) != len(rules)
        or not {p for p, n in physical} <= {r["pad"] for r in rules}
        or not {(g, l) for g, l, n in observed} <= mapped
    ):
        return None, audit
    for rule in rules:
        gate, logical, pad = rule["gate"], rule["logical"], rule["pad"]
        actual = {n for p, n in physical if p == pad}
        stated = [
            (n, line)
            for (g, l, n), line in observed.items()
            if (g, l) == (gate, logical)
        ]
        if not actual and not stated:
            continue
        if len(actual) != 1 or len(stated) != 1:
            audit["reason"] = "missing" if not actual or not stated else "ambiguous"
            return None, audit
        net = next(iter(actual))
        expected, line = stated[0]
        evidence.append(dict(**rule, pcb=net, schematic=expected, pin_line=line))
    if any(p["pcb"] != p["schematic"] for p in evidence):
        audit["reason"] = "conflict"
        return None, audit
    paths = channels(board, signal, ref)
    if not paths:
        return None, audit
    same = {}
    for path in paths:
        if path["net"] == signal:
            same.setdefault(path["gate"], path)
    audit.update(status="verified", reason=None, same_net=list(same.values()))
    return [p for p in paths if p["net"] != signal], audit
